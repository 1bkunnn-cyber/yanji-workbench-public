"""G2 loopback guard and single-file, bounded multipart staging."""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import os
import re
import tempfile
from pathlib import Path

from fastapi import HTTPException, Request
from python_multipart import MultipartParser
from python_multipart.exceptions import MultipartParseError
from python_multipart.multipart import parse_options_header
from starlette.datastructures import Headers
from starlette.requests import ClientDisconnect
from starlette.responses import JSONResponse

JSON_LIMIT = 8 * 1024**2
HEADER_LIMIT = 16 * 1024
PACKAGE_LIMIT = 2 * 1024**3
BLOCK = 128 * 1024
_CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' blob: data:; media-src 'self' blob:; worker-src 'self' blob:; connect-src 'self' blob:; "
        "object-src 'none'; base-uri 'none'; frame-src 'none'; frame-ancestors 'none'; "
        "form-action 'self'")


class _Guard:
    def __init__(self, app, token):
        self.app = app
        self.digest = hashlib.sha256(token.encode()).digest()

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            if scope["type"] == "websocket":
                await send({"type": "websocket.close", "code": 1008})
                return
            return await self.app(scope, receive, send)

        async def respond(message):
            if message["type"] == "http.response.start":
                message["headers"] = [
                    (k, v) for k, v in message["headers"] if k.lower() != b"cache-control"
                ] + [
                    (b"cache-control", b"no-store"),
                    (b"x-content-type-options", b"nosniff"),
                    (b"referrer-policy", b"no-referrer"),
                    (b"content-security-policy", _CSP.encode()),
                    (b"cross-origin-resource-policy", b"same-origin"),
                    (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
                ]
            await send(message)

        async def reject(status, code):
            return await JSONResponse(
                {"code": code, "request_id": None, "retryable": False}, status
            )(scope, receive, respond)

        h = Headers(scope=scope)
        if any(len(h.getlist(k)) > 1 for k in (
            "host", "origin", "x-yanji-token", "content-length", "content-type"
        )):
            return await reject(400, "MALFORMED")
        server = scope.get("server")
        client = scope.get("client")
        if (not server or server[0] != "127.0.0.1" or scope["scheme"] != "http"
                or (client and client[0] not in {"127.0.0.1", "testclient"})):
            return await reject(403, "SCOPE")
        host = f"127.0.0.1:{server[1]}"
        if h.get("host") != host or h.get("sec-fetch-site") in {"cross-site", "same-site"}:
            return await reject(403, "SCOPE")
        write = scope["method"] not in {"GET", "HEAD"}
        if (write or "origin" in h) and h.get("origin") != f"http://{host}":
            return await reject(403, "SCOPE")
        if write or scope["path"].startswith("/api/") or scope["path"] == "/api":
            supplied = hashlib.sha256(h.get("x-yanji-token", "").encode()).digest()
            if not hmac.compare_digest(self.digest, supplied):
                return await reject(403, "SCOPE")
        if h.get("content-encoding", "identity").lower() != "identity":
            return await reject(400, "MALFORMED")
        multipart = h.get("content-type", "").split(";", 1)[0].strip().lower() == "multipart/form-data"
        size = PACKAGE_LIMIT + JSON_LIMIT + HEADER_LIMIT if multipart else JSON_LIMIT
        length = h.get("content-length", "0")
        if not re.fullmatch(r"[0-9]{1,20}", length):
            return await reject(400, "MALFORMED")
        if int(length) > size:
            return await reject(413, "LIMIT")
        total = 0

        async def bounded():
            nonlocal total
            msg = await receive()
            total += len(msg.get("body", b""))
            # A multipart header alone must never grant a JSON route a 2 GiB buffer.
            if total > (size if scope.get("yanji.multipart") else JSON_LIMIT):
                raise HTTPException(413, "LIMIT")
            return msg

        await self.app(scope, bounded, respond)


def install_guard(app, token: str):
    if not token:
        raise ValueError("empty session")
    app.add_middleware(_Guard, token=token)


class _Part:
    def __init__(self, output, limit):
        self.output, self.limit = output, limit
        self.headers = {}
        self.field, self.value = bytearray(), bytearray()
        self.filename = None
        self.size = self.header_bytes = 0
        self.ended = self.complete = False
        self.fields = {}
        self.text_size = 0

    def on_part_begin(self):
        self.headers.clear()
        self.name = None
        self.ended = False
        self.text = bytearray()

    def header(self, dst, data, start, end):
        self.header_bytes += end - start
        if self.header_bytes > HEADER_LIMIT:
            raise HTTPException(413, "LIMIT")
        dst.extend(data[start:end])

    def on_header_field(self, *args):
        self.header(self.field, *args)

    def on_header_value(self, *args):
        self.header(self.value, *args)

    def on_header_end(self):
        name = bytes(self.field).lower()
        if name in self.headers or name not in (b"content-disposition", b"content-type"):
            raise HTTPException(400, "MALFORMED")
        self.headers[name] = bytes(self.value)
        self.field.clear()
        self.value.clear()

    def on_headers_finished(self):
        disposition, options = parse_options_header(self.headers.get(b"content-disposition", b""))
        self.name = options.get(b"name", b"").decode("ascii")
        if (disposition != b"form-data" or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", self.name)
                or self.name in self.fields):
            raise HTTPException(400, "MALFORMED")
        if self.name != "file":
            if b"filename" in options:
                raise HTTPException(400, "MALFORMED")
            return
        if self.filename is not None:
            raise HTTPException(400, "MALFORMED")
        filename = options.get(b"filename", b"").decode("utf-8")
        if (not filename.strip() or filename in {".", ".."} or len(filename) > 255
                or re.search(r'[\x00-\x1f\\/:*?"<>|]', filename)):
            raise HTTPException(422, "INVALID")
        self.filename = filename

    def on_part_data(self, data, start, end):
        if not self.name or self.ended:
            raise HTTPException(400, "MALFORMED")
        if self.name != "file":
            self.text_size += end - start
            if self.text_size > JSON_LIMIT:
                raise HTTPException(413, "LIMIT")
            self.text.extend(data[start:end])
            return
        if self.size + end - start > self.limit:
            raise HTTPException(413, "LIMIT")
        self.output.write(memoryview(data)[start:end])
        self.size += end - start

    def on_part_end(self):
        if self.name != "file":
            self.fields[self.name] = self.text.decode("utf-8")
        self.ended = True

    def on_end(self):
        self.complete = True


async def receive(request: Request, directory: Path, limit: int) -> tuple[Path, str]:
    """Transfer ownership only after a complete, single, valid part."""
    media, opts = parse_options_header(request.headers.get("content-type", ""))
    boundary = opts.get(b"boundary", b"")
    if media != b"multipart/form-data" or not re.fullmatch(rb"[a-zA-Z0-9'()+_,./:=?-]{1,70}", boundary):
        raise HTTPException(400, "MALFORMED")
    limit = min(limit, PACKAGE_LIMIT)
    size = int(request.headers.get("content-length", 0))
    if size > limit + JSON_LIMIT + HEADER_LIMIT:
        raise HTTPException(413, "LIMIT")
    request.scope["yanji.multipart"] = True
    path = None
    ok = False
    try:
        directory.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=directory, prefix="g2-", suffix=".part", delete=False) as out:
            path = Path(out.name)
            part = _Part(out, limit)
            parser = MultipartParser(boundary, {
                name: getattr(part, name) for name in dir(part) if name.startswith("on_")
            })
            total = 0
            tail = b""
            closing = b"\r\n--" + boundary + b"--"
            terminator = None
            async for chunk in request.stream():
                total += len(chunk)
                if total > limit + JSON_LIMIT + HEADER_LIMIT:
                    raise HTTPException(413, "LIMIT")
                for start in range(0, len(chunk), BLOCK):
                    buf = chunk[start:start + BLOCK]
                    if terminator is None:
                        parser.write(buf)
                        if part.complete:
                            _, found, terminator = (tail + buf).partition(closing)
                            if not found:
                                raise HTTPException(400, "MALFORMED")
                        tail = (tail + buf[-80:])[-80:]
                    else:
                        terminator += buf
                    if terminator is not None and terminator not in (b"", b"\r", b"\r\n"):
                        raise HTTPException(400, "MALFORMED")
                    await asyncio.sleep(0)
            parser.finalize()
            if (not part.ended or not part.complete or not part.filename
                    or terminator not in (b"", b"\r\n")
                    or (size and size != total)):
                raise HTTPException(400, "MALFORMED")
            if not part.size:
                raise HTTPException(422, "INVALID")
            out.flush()
            os.fsync(out.fileno())
        ok = True
        request.state.fields = part.fields
        return path, part.filename
    except (MultipartParseError, ClientDisconnect, ValueError) as exc:
        raise HTTPException(400, "MALFORMED") from exc
    except OSError as exc:
        raise HTTPException(507, "STORAGE") from exc
    finally:
        if path is not None and not ok:
            path.unlink(missing_ok=True)
