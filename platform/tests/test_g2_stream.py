"""Only generated multipart bytes and private temporary workspaces."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import queue
import sys
import time

import pytest
from fastapi import FastAPI, HTTPException, Request
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import g2_stream as stream

BASE = "http://127.0.0.1:8123"
HEADERS = {"Origin": BASE, "X-Yanji-Token": "unit-token"}
PREFIX = b'--zz\r\nContent-Disposition: form-data; name="file"; filename="a.yanji"\r\n\r\n'
SUFFIX = b"\r\n--zz--\r\n"


@pytest.fixture
def service(tmp_path):
    app = FastAPI()
    stream.install_guard(app, "unit-token")

    @app.get("/api/status")
    def status():
        return {"ok": True}

    @app.post("/api/json")
    async def echo(request: Request):
        return len(await request.body())

    @app.post("/api/files")
    async def upload(request: Request):
        path, name = await stream.receive(request, tmp_path, 1024)
        try:
            assert path.parent == tmp_path and path.name != name
            return {"size": path.stat().st_size, "name": name, "fields": request.state.fields}
        finally:
            path.unlink()

    with TestClient(app, base_url=BASE) as client:
        yield client
    assert not list(tmp_path.iterdir())


def test_guard(service):
    assert service.get("/api/status").status_code == 403
    answer = service.get("/api/status", headers=HEADERS)
    assert answer.status_code == 200
    assert answer.headers["cache-control"] == "no-store"
    assert "frame-ancestors 'none'" in answer.headers["content-security-policy"]
    for extra in ({"Host": "localhost:8123"}, {"Host": "127.0.0.1:8124"},
                  {"Origin": "http://127.0.0.1:8124"}, {"Origin": "null"},
                  {"Sec-Fetch-Site": "same-site"}, {"X-Yanji-Token": "expired"}):
        assert service.post("/api/json", headers={**HEADERS, **extra}).status_code == 403
    assert service.post("/api/json", headers={"X-Yanji-Token": "unit-token"}).status_code == 403
    assert service.post("/api/json", headers=[*HEADERS.items(), ("Origin", BASE)]).status_code == 400


def test_limits(service, monkeypatch):
    monkeypatch.setattr(stream, "JSON_LIMIT", 8)
    assert service.post("/api/json", headers=HEADERS, content=b"a" * 8).status_code == 200
    assert service.post("/api/json", headers=HEADERS, content=iter([b"a" * 9])).status_code == 413
    spoof = {**HEADERS, "content-type": "multipart/form-data; boundary=zz"}
    assert service.post("/api/json", headers=spoof, content=b"a" * 9).status_code == 413
    for n, status in ((1023, 200), (1024, 200), (1025, 413)):
        parts = [("first", (None, "123")), ("file", ("材料.yanji", b"x" * n)),
                 ("last", (None, "45678"))]
        answer = service.post("/api/files", headers=HEADERS, files=parts)
        assert answer.status_code == status
        if status == 200:
            assert answer.json() == {"name": "材料.yanji", "size": n,
                                     "fields": {"first": "123", "last": "45678"}}
    parts[-1] = ("last", (None, "456789"))
    parts[1] = ("file", ("a", b"x"))
    assert service.post("/api/files", headers=HEADERS, files=parts).status_code == 413


@pytest.mark.parametrize("parts", [
    [("file", ("a", b"a")), ("file", ("b", b"b"))],
    [("other", ("a", b"a"))],
    [("file", ("../other", b"a"))],
    [("file", ("a", b""))],
    [("file", ("a", b"a")), ("extra", (None, "1")), ("extra", (None, "2"))],
])
def test_bad_forms(service, parts):
    assert service.post("/api/files", headers=HEADERS, files=parts).status_code in (400, 422)


def test_reject_trailing_data(service):
    data = PREFIX + b"sample" + SUFFIX + b"more" + SUFFIX
    h = {**HEADERS, "Content-Type": "multipart/form-data; boundary=zz"}
    assert service.post("/api/files", headers=h, content=data).status_code == 400


@pytest.mark.parametrize("mode", ["disconnect", "cancel", "truncated", "complete", "overflow"])
def test_stream_boundaries(tmp_path, mode):
    chunk = b"x" * stream.BLOCK
    packets = iter([PREFIX[:3], PREFIX[3:], chunk, None, SUFFIX[:5], SUFFIX[5:]])

    async def read():
        b = next(packets)
        if b is None:
            # The first block must already be on disk before EOF.
            assert next(tmp_path.glob("*.part")).stat().st_size > 0
            if mode == "cancel":
                raise asyncio.CancelledError()
            if mode == "disconnect":
                return {"type": "http.disconnect"}
            if mode == "truncated":
                return {"type": "http.request", "body": b"", "more_body": False}
            b = b"y" if mode == "overflow" else b""
        return {"type": "http.request", "body": b, "more_body": b != SUFFIX[5:]}

    req = Request({"type": "http", "headers": [(b"content-type", b"multipart/form-data; boundary=zz")]}, read)
    op = stream.receive(req, tmp_path, len(chunk))
    if mode == "complete":
        path, _ = asyncio.run(op)
        assert path.read_bytes() == chunk
        path.unlink()
    elif mode == "cancel":
        with pytest.raises(asyncio.CancelledError):
            asyncio.run(op)
    else:
        with pytest.raises(HTTPException) as err:
            asyncio.run(op)
        assert err.value.status_code == (413 if mode == "overflow" else 400)
    assert not list(tmp_path.iterdir())


@pytest.mark.skipif(sys.platform != "win32", reason="Windows DPAPI and byte-range lock")
def test_handoff(tmp_path):
    from g2_desktop import Instance, package_path
    package = tmp_path / "本地 空格.yanji"
    package.write_bytes(b"synthetic")
    inbox = queue.Queue()
    with Instance(tmp_path, "first") as owner:
        assert owner.primary
        with Instance(tmp_path, "second") as other:
            assert not other.primary
            with pytest.raises(PermissionError):
                other.send(package)
        with Instance(tmp_path, "first") as client, ThreadPoolExecutor(1) as pool:
            assert not client.primary
            task = pool.submit(client.send, package)
            for _ in range(200):
                if owner.poll(inbox):
                    break
                time.sleep(.02)
            task.result(timeout=3)
            assert inbox.get_nowait() == package_path(package)
            assert inbox.empty()
    with Instance(tmp_path, "first") as restarted:
        assert restarted.primary and not restarted.poll(inbox)
