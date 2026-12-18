"""Authenticated loopback API. Client receives projections, never filesystem handles."""
from __future__ import annotations

import json
import queue
import sqlite3
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from g2_commands import Service
from g2_domain import Problem, require, find
from g2_store import file_hash
from g2_exchange import ExchangeError
from g2_stream import install_guard, receive, PACKAGE_LIMIT

BASE = "/api/v07"
STATUS = {"MALFORMED": 400, "SCOPE": 403, "MISSING": 404, "CONFLICT": 409, "STALE": 409,
          "LIMIT": 413, "INVALID": 422, "UNSUPPORTED": 422, "BUSY": 503, "STORAGE": 507}
MESSAGES = {"SCOPE": "身份或授权范围不匹配", "CONFLICT": "内容冲突，请核对原件或之前的回执",
            "STALE": "预览或版本已过期，请重新核对", "LIMIT": "超过容量上限，请分批处理",
            "INVALID": "资料、引用、包签名或输入不符合要求", "UNSUPPORTED": "不支持该交换版本或特性",
            "BUSY": "工作库繁忙，请稍后重试", "STORAGE": "无法持久化，请检查磁盘和目录权限"}


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "MALFORMED")
    return result


async def body(request):
    require(request.headers.get("content-type", "").split(";")[0].lower() == "application/json", "MALFORMED")
    data = json.loads((await request.body()).decode("utf8"), object_pairs_hook=unique)
    require(type(data) is dict, "MALFORMED")
    request.state.request_id = data.get("request_id")
    return data


def create_app(root: Path, token: str, initial_file=None):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    service = Service(root)
    app.state.service = service
    pending = app.state.pending = queue.Queue()
    if initial_file:
        pending.put(Path(initial_file))
    install_guard(app, token)

    async def failure(request, exc):
        code = "MALFORMED"
        if isinstance(exc, (ExchangeError, Problem)):
            code = exc.code
        elif isinstance(exc, HTTPException):
            code = exc.detail if isinstance(exc.detail, str) and exc.detail in STATUS else "INVALID"
        elif isinstance(exc, PermissionError):
            code = "SCOPE"
            exc = Problem("SCOPE", "请核对对端指纹、系统时间和撤销记录，更新授权后重新打开。")
        elif isinstance(exc, sqlite3.Error):
            code = "BUSY" if getattr(exc, "sqlite_errorcode", 0) in (5, 6) else "STORAGE"
        elif isinstance(exc, OSError):
            code = "STORAGE"
        msg = exc.message if isinstance(exc, Problem) and exc.message != "字段或资料位置无效" else MESSAGES.get(code, "请求格式无效")
        rid = getattr(request.state, "request_id", None)
        return JSONResponse(dict(code=code, message=msg, request_id=rid if isinstance(rid, str) else None,
                                 retryable=code in ("BUSY", "STORAGE")), STATUS.get(code, 422))

    for error in (Problem, ExchangeError, HTTPException, KeyError, TypeError, ValueError,
                  AttributeError, IndexError, sqlite3.Error, OSError, OverflowError, RecursionError):
        app.add_exception_handler(error, failure)

    @app.get(BASE + "/projects")
    def projects():
        return dict(service.listing(), pending=not pending.empty())

    @app.post(BASE + "/projects", status_code=201)
    async def create(request: Request):
        return await run_in_threadpool(service.command, "", "projects", await body(request))

    @app.get(BASE + "/projects/{pid}/snapshot")
    def snapshot(pid: str):
        return service.snapshot(pid)

    @app.get(BASE + "/projects/{pid}/history/{target}")
    def history(pid: str, target: str):
        return service.history(pid, target)

    @app.get(BASE + "/projects/{pid}/requests/{rid}")
    def result(pid: str, rid: str):
        return service.original(pid, rid)

    @app.get(BASE + "/requests/{rid}")
    def root_result(rid: str):
        return service.original("", rid)

    @app.get(BASE + "/projects/{pid}/assets/{aid}")
    def media(pid: str, aid: str):
        path, label = service.asset(pid, aid)
        return attachment(path, label)

    @app.post(BASE + "/projects/{pid}/ocr/{aid}")
    async def ocr(pid: str, aid: str, request: Request):
        from g3_ocr import recognize
        source = await run_in_threadpool(service.asset, pid, aid)
        result = await run_in_threadpool(recognize, await body(request))
        require(source == await run_in_threadpool(service.asset, pid, aid), "STALE")
        return result

    @app.get(BASE + "/projects/{pid}/renditions/{aid}")
    @app.get(BASE + "/projects/{pid}/inbox/{receipt_id}/renditions/{aid}")
    def rendition(pid: str, aid: str, receipt_id: str | None = None):
        from g3_media import render
        source = received_asset(pid, receipt_id, aid) if receipt_id else service.asset(pid, aid)
        content = render(service, *source)
        require(source == (received_asset(pid, receipt_id, aid) if receipt_id else service.asset(pid, aid)), "STALE")
        mime = "model/gltf-binary" if Path(source[1]).suffix.lower() in (".obj", ".stl") else "application/pdf"
        return Response(content, media_type=mime, headers={"Cache-Control": "no-store"})

    @app.get(BASE + "/projects/{pid}/inbox/{receipt_id}/assets/{aid}")
    def received_media(pid: str, receipt_id: str, aid: str):
        return attachment(*received_asset(pid, receipt_id, aid))

    @app.get(BASE + "/projects/{pid}/inbox/{receipt_id}/sheets/{aid}")
    def received_table(pid: str, receipt_id: str, aid: str):
        from g2_media import sheet
        return sheet(*received_asset(pid, receipt_id, aid))

    def received_asset(pid, receipt_id, aid):
        entry = find(service.snapshot(pid)["inbox"], "receipt_id", receipt_id)
        asset = find(entry["data"]["assets"], "asset_id", aid)
        require(asset["included"], "SCOPE")
        path = service.objects / asset["sha256"]
        require(path.is_file() and file_hash(path) == asset["sha256"], "CONFLICT")
        return path, asset["label"]

    def attachment(path, label):
        types = {".pdf": "application/pdf", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
                 ".png": "image/png", ".webp": "image/webp", ".txt": "text/plain"}
        return FileResponse(path, media_type=types.get(Path(label).suffix.lower(), "application/octet-stream"),
                            filename=label)

    @app.get(BASE + "/projects/{pid}/sheets/{aid}")
    def table(pid: str, aid: str):
        from g2_media import sheet
        return sheet(*service.asset(pid, aid))

    @app.get(BASE + "/projects/{pid}/exports/{package}")
    def download(pid: str, package: str):
        return FileResponse(service.output(pid, package), filename=package+".yanji",
                            media_type="application/octet-stream")

    @app.post(BASE + "/projects/{pid}/assets", status_code=201)
    async def upload(pid: str, request: Request):
        service.auth()
        path, name = await receive(request, service.temp, 512 << 20)
        try:
            fields = request.state.fields
            fields["snapshot_revision"] = int(fields["snapshot_revision"])
            request.state.request_id = fields["request_id"]
            return await run_in_threadpool(service.command, pid, "assets", fields, (path, name))
        finally:
            path.unlink(missing_ok=True)

    @app.post(BASE + "/imports/preview")
    async def preview(request: Request):
        service.auth()
        path, _ = await receive(request, service.temp, PACKAGE_LIMIT)
        try:
            return await run_in_threadpool(service.preview_import, path)
        finally:
            path.unlink(missing_ok=True)

    @app.post(BASE + "/pending/preview")
    def opening():
        try:
            path = pending.get_nowait()
        except queue.Empty:
            raise Problem("MISSING", "暂无待打开的任务包")
        return service.preview_import(path)

    @app.post(BASE + "/imports", status_code=201)
    async def commit(request: Request):
        return await run_in_threadpool(service.command, "", "imports", await body(request))

    @app.post(BASE + "/projects/{pid}/{op:path}")
    async def command(pid: str, op: str, request: Request):
        require(op in ("drafts", "records", "decisions", "source-checks", "rename", "annotations", "annotations/preview",
                       "candidates", "exports/preview", "exports", "receipts", "coverage", "classify"), "MISSING")
        data = await body(request)
        result = await run_in_threadpool(service.command, pid, op, data)
        created = op in ("exports", "receipts", "decisions", "source-checks", "candidates", "annotations") or (
            op == "records" and not data.get("record_id"))
        return JSONResponse(result, 201 if created else 200)

    dist = Path(__file__).resolve().parent / "static" / "g2" / "dist"
    if dist.is_dir():
        app.mount("/", StaticFiles(directory=dist, html=True), name="workbench")
    return app
