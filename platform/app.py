"""Chinese local workspace HTTP application. Bind loopback by default."""
from __future__ import annotations

import argparse
import atexit
import base64
import hashlib
import io
import json
import os
import secrets
import socket
import tempfile
import threading
import webbrowser
import zipfile
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import urlopen

from flask import Flask, jsonify, request, send_file
from werkzeug.exceptions import HTTPException

from exports import build_legacy_export, send_export_file
from local_server import LocalServer
from migrations.supply_v04 import is_v04_migrated
from processing import OFFICE_CONVERT_EXT, WEB_3D_EXT, Processor, classify, extract_zip_entries, ocr_crop, save_image
from sample import CASE_RELATIVE, import_case
from storage import Conflict, Store, relative_name, uid
from supply_api import create_supply_blueprint
from supply_store import SupplyStore

ROOT = Path(__file__).resolve().parent
WORKSPACE = ROOT.parent


def public_asset(asset: dict) -> dict:
    hidden = {"storage_path", "annotation_json", "suggestions_json", "table_data_json", "table_headers_json", "model_meta_json"}
    annotation = json.loads(asset["annotation_json"])
    fields = annotation.get("fields", {})
    return {key: value for key, value in asset.items() if key not in hidden} | {
        "tags": fields.get("tags", []),
        "display_stage": fields.get("stage") or asset["stage"] or "待归类",
        "region_count": len(annotation.get("regions", [])),
        "relation_count": len(annotation.get("relations", [])),
        "object_count": len(annotation.get("objects", [])),
        "thumbnail_url": asset.get("thumbnail_url"),
    }


def create_app(config: dict | None = None) -> Flask:
    app = Flask(__name__, static_folder=str(ROOT / "static"), static_url_path="/static")
    app.config.update(
        DATA_DIR=os.environ.get("HAIER_PLATFORM_DATA", str(ROOT / "data")),
        MAX_CONTENT_LENGTH=128 * 1024 * 1024,
        # 200 paths of 1000 characters may exceed 2 MB after JSON surrogate escaping.
        MAX_FORM_MEMORY_SIZE=4 * 1024 * 1024,
        SYNC_PROCESSING=False,
        TESTING=False,
        ENABLE_SUPPLY_V04=os.environ.get("ENABLE_SUPPLY_V04", "0") == "1",
    )
    if config:
        app.config.update(config)
    app.json.ensure_ascii = False
    store = Store(Path(app.config["DATA_DIR"]))
    supply = SupplyStore(store, mark_fresh=bool(app.config.get("ENABLE_SUPPLY_V04")))
    processor = Processor(
        store,
        app.config["SYNC_PROCESSING"],
        app.config.get("ENABLE_OCR", not app.config["TESTING"]),
        app.config.get("ENABLE_OFFICE_CONVERT", not app.config["TESTING"]),
    )
    app.extensions["store"] = store
    app.extensions["supply"] = supply
    app.extensions["processor"] = processor
    app.register_blueprint(create_supply_blueprint(store, supply))
    token = secrets.token_urlsafe(32)
    sample_lock = threading.Lock()

    @app.before_request
    def check_request():
        # Block DNS rebinding and cross-origin reads/writes on this local-only edition.
        hostname = request.host.split(":")[0].lower()
        if hostname not in {"127.0.0.1", "localhost", "[::1]"}:
            return jsonify(error="本机版仅支持localhost或127.0.0.1访问"), 403
        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            origin = request.headers.get("Origin")
            if origin and urlparse(origin).netloc != request.host:
                return jsonify(error="不接受跨站修改请求"), 403
            if request.headers.get("X-Workspace-Token") != token:
                return jsonify(error="页面会话已失效，请刷新后重试"), 403

    @app.after_request
    def security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["X-Frame-Options"] = "DENY"
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        if "Content-Security-Policy" not in response.headers:
            response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; connect-src 'self'; worker-src 'self' blob:; font-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'"
        return response

    @app.errorhandler(Exception)
    def handle_error(exc):
        if isinstance(exc, Conflict):
            return jsonify(error=str(exc)), 409
        if isinstance(exc, KeyError):
            return jsonify(error=str(exc.args[0])), 404
        if isinstance(exc, (ValueError, TypeError)):
            return jsonify(error=str(exc)), 400
        if isinstance(exc, HTTPException):
            message = "单次上传上限为128MB，请将大资料分批上传" if exc.code == 413 else exc.description
            return jsonify(error=message), exc.code
        app.logger.exception("平台处理异常")
        return jsonify(error="处理未完成，原件与已保存记录保留，请查看运行日志"), 500

    def body() -> dict:
        value = request.get_json(silent=True)
        if not isinstance(value, dict):
            raise ValueError("请求应为JSON对象")
        return value

    def detail(aid: str) -> dict:
        asset = store.asset(aid)
        pages = []
        for page in store.pages(aid):
            pages.append({k: v for k, v in page.items() if k != "preview_path"} | {"url": f"/api/pages/{page['id']}/image"})
        model_meta = json.loads(asset.get("model_meta_json") or "{}")
        if asset["extension"] in WEB_3D_EXT:
            model_meta["model_url"] = f"/api/assets/{aid}/model/{asset['filename']}"
        has_pdf = asset["extension"] == ".pdf" or (store.root / "previews" / aid / "document.pdf").is_file()
        gid = asset.get("version_group_id") or aid
        with store.connection() as db:
            ver_rows = [
                dict(r) for r in db.execute(
                    "SELECT id,filename,size,version_number,is_current_version,revision,checked,updated FROM assets WHERE version_group_id=? AND package_id=? ORDER BY version_number DESC,created DESC",
                    (gid, asset["package_id"]),
                ).fetchall()
            ]
        return {
            "asset": public_asset(asset),
            "pages": pages,
            "suggestions": json.loads(asset["suggestions_json"]),
            "annotation": store.annotation(aid),
            "table_data": json.loads(asset.get("table_data_json") or "[]"),
            "model_meta": model_meta,
            "comments": store.comments(aid),
            "versions": ver_rows,
            "has_pdf": has_pdf,
            "document_pdf_url": f"/api/assets/{aid}/document-pdf" if has_pdf else None,
        }

    def listing(pid: str) -> list[dict]:
        assets = store.assets(pid)
        with store.connection() as db:
            covers = {row["asset_id"]: row["id"] for row in db.execute("SELECT p.asset_id,p.id FROM pages p JOIN assets a ON a.id=p.asset_id WHERE a.package_id=? ORDER BY p.position DESC", (pid,))}
            comment_counts = {row["asset_id"]: row["cnt"] for row in db.execute("SELECT asset_id,count(*) cnt FROM comments WHERE package_id=? AND status='open' GROUP BY asset_id", (pid,))}
        return [
            public_asset(a) | {
                "thumbnail_url": f"/api/pages/{covers[a['id']]}/image" if a["id"] in covers else None,
                "comment_count": comment_counts.get(a["id"], 0),
            }
            for a in assets
        ]

    @app.get("/")
    def index():
        return app.send_static_file("index.html")

    @app.get("/api/health")
    def health():
        return jsonify(service="haier-collection-workspace", version="0.6.3" if app.config.get("ENABLE_SUPPLY_V04") else "0.3.1")

    @app.get("/api/state")
    def state():
        with store.connection() as db:
            v04_ready = is_v04_migrated(db)
        return jsonify(
            packages=store.packages(),
            stats=store.stats(),
            events=store.events(),
            templates=store.templates(),
            csrf_token=token,
            version="0.6.3" if app.config.get("ENABLE_SUPPLY_V04") else "0.3.1",
            enable_supply_v04=bool(app.config.get("ENABLE_SUPPLY_V04")),
            v04_migrated=v04_ready,
            import_available=(WORKSPACE / CASE_RELATIVE).is_dir(),
        )

    @app.get("/api/issues")
    def issues():
        return jsonify(store.issues(request.args.get("package_id", ""), request.args.get("status", "")))

    @app.get("/api/templates")
    def templates():
        return jsonify(templates=store.templates())

    @app.route("/api/templates/<category>", methods=["GET", "PATCH"])
    def template_detail(category):
        if request.method == "PATCH":
            return jsonify(template=store.update_template(category, body()))
        return jsonify(template=store.template(category))

    @app.post("/api/packages")
    def create_package():
        return jsonify(package=store.create_package(body())), 201

    @app.route("/api/packages/<pid>", methods=["GET", "PATCH"])
    def package(pid):
        if request.method == "PATCH":
            return jsonify(package=store.update_package(pid, body()))
        return jsonify(package=store.package(pid), assets=listing(pid), tags=store.tags(pid))

    @app.route("/api/packages/<pid>/tags", methods=["GET", "POST"])
    def tags(pid):
        if request.method == "POST":
            return jsonify(tag=store.save_tag(pid, body())), 201
        return jsonify(tags=store.tags(pid))

    @app.delete("/api/packages/<pid>/tags/<tid>")
    def delete_tag(pid, tid):
        store.delete_tag(pid, tid)
        return jsonify(ok=True)

    @app.post("/api/packages/<pid>/batch-annotate")
    def batch_annotate(pid):
        changed = store.batch_annotate(pid, body())
        return jsonify(changed=changed, assets=listing(pid), package=store.package(pid))

    @app.post("/api/packages/<pid>/files")
    def upload(pid):
        store.package(pid)
        files = request.files.getlist("files")
        if not files or len(files) > 200:
            raise ValueError("请选择1至200个文件，文件夹可分批上传")
        paths = json.loads(request.form.get("paths", "[]"))
        if not isinstance(paths, list) or (paths and len(paths) != len(files)):
            raise ValueError("文件与路径数量不一致")
        safe_paths = [relative_name(paths[i] if paths else file.filename or "未命名文件") for i, file in enumerate(files)]
        added = []
        reused = 0
        for file, path in zip(files, safe_paths):
            target = store.root / "originals" / uid()
            file.save(target)
            kind, stage = classify(path)
            try:
                asset, created = store.add_asset(pid, path, target, kind=kind, stage=stage)
            except Exception:
                target.unlink(missing_ok=True)
                raise
            if created:
                processor.submit(asset["id"])
            else:
                reused += 1
                target.unlink(missing_ok=True)
            added.append(public_asset(store.asset(asset["id"])))
        store.event("接收文件", pid, detail=f"本批{len(added)}个文件，重复复用{reused}个")
        return jsonify(assets=added, reused=reused), 201

    @app.post("/api/packages/<pid>/upload-zip")
    def upload_zip(pid):
        store.package(pid)
        archive_file = request.files.get("file")
        if not archive_file:
            raise ValueError("请选择需要解包的ZIP压缩文件")
        prefix = request.form.get("prefix", "").strip()
        raw_bytes = archive_file.read()
        try:
            entries = extract_zip_entries(io.BytesIO(raw_bytes), prefix=prefix)
        except zipfile.BadZipFile:
            raise ValueError("上传文件不是有效的ZIP压缩包")
        if not entries:
            raise ValueError("压缩包内没有可导入的文件")
        added = []
        reused = 0
        for rel_path, content in entries:
            target = store.root / "originals" / uid()
            target.write_bytes(content)
            kind, stage = classify(rel_path)
            try:
                asset, created = store.add_asset(pid, rel_path, target, source_mode="zip_unpack", kind=kind, stage=stage)
            except Exception:
                target.unlink(missing_ok=True)
                raise
            if created:
                processor.submit(asset["id"])
            else:
                reused += 1
                target.unlink(missing_ok=True)
            added.append(public_asset(store.asset(asset["id"])))
        store.event("ZIP解包接收", pid, detail=f"展开{len(added)}个文件，重复复用{reused}个")
        return jsonify(assets=added, reused=reused), 201

    @app.get("/api/assets/<aid>")
    def asset(aid):
        return jsonify(detail(aid))

    @app.put("/api/assets/<aid>/annotation")
    def annotation(aid):
        if app.config.get("ENABLE_SUPPLY_V04"):
            with store.connection() as db:
                if is_v04_migrated(db):
                    mapped = db.execute("SELECT 1 FROM supply_migration_map WHERE asset_id=? LIMIT 1", (aid,)).fetchone()
                    has_v04_ev = db.execute("SELECT 1 FROM supply_evidence WHERE asset_id=? LIMIT 1", (aid,)).fetchone()
                    if mapped or has_v04_ev:
                        raise Conflict("该资料已纳入 V0.4 对象证据模型，旧写接口已关闭；请刷新后使用 V0.4 工作台保存")
        return jsonify(annotation=store.save_annotation(aid, body()), comments=store.comments(aid))

    @app.post("/api/assets/<aid>/reprocess")
    def reprocess(aid):
        value = store.asset(aid)
        # Existing imported evidence remains untouched until a new conversion is complete.
        processor.submit(aid)
        store.event("重新整理", value["package_id"], aid)
        return jsonify(queued=True), 202

    @app.post("/api/assets/<aid>/pages/snapshot")
    def add_snapshot_page(aid):
        store.asset(aid)
        image_bytes = b""
        label = "补充截图页"
        source_origin = "user_paste"
        if request.files.get("file"):
            upload_file = request.files["file"]
            image_bytes = upload_file.read()
            label = request.form.get("label", label) or label
            source_origin = request.form.get("source_origin", source_origin) or source_origin
        else:
            payload = body()
            data_url = payload.get("image_data_url", "")
            if not isinstance(data_url, str) or ";base64," not in data_url:
                raise ValueError("请提供有效的截图Base64数据")
            header, b64 = data_url.split(";base64,", 1)
            if not header.startswith("data:image/"):
                raise ValueError("仅支持图片格式截图")
            try:
                image_bytes = base64.b64decode(b64, validate=True)
            except Exception:
                raise ValueError("截图编码格式无效")
            label = str(payload.get("label", label) or label)
            source_origin = str(payload.get("source_origin", source_origin) or source_origin)
        if not image_bytes or len(image_bytes) > 20 * 1024 * 1024:
            raise ValueError("截图大小无效或超过20MB限制")
        directory = store.root / "previews" / aid
        directory.mkdir(parents=True, exist_ok=True)
        out_path = directory / f"manual-{uid()[:12]}.jpg"
        try:
            width, height = save_image(image_bytes, out_path)
        except (OSError, ValueError):
            out_path.unlink(missing_ok=True)
            raise ValueError("无法识别截图图像格式")
        locator = f"{'三维视角截图' if source_origin == '3d_snapshot' else '工程师补充截图'} {out_path.stem}"
        page = store.add_manual_page(aid, label=label, locator=locator, preview_path=out_path, width=width, height=height, source_origin=source_origin)
        pages = [{k: v for k, v in p.items() if k != "preview_path"} | {"url": f"/api/pages/{p['id']}/image"} for p in store.pages(aid)]
        return jsonify(page={k: v for k, v in page.items() if k != "preview_path"} | {"url": f"/api/pages/{page['id']}/image"}, pages=pages), 201

    @app.post("/api/assets/<aid>/ocr-region")
    def region_ocr(aid):
        payload = body()
        page_id = payload.get("page_id")
        pages = {p["id"]: p for p in store.pages(aid)}
        if page_id not in pages:
            raise ValueError("预览页不存在于当前文件")
        preview_path = Path(pages[page_id]["preview_path"])
        if not preview_path.is_file():
            raise KeyError("预览图片不可用")
        try:
            extracted = ocr_crop(preview_path, payload)
        except Exception:
            extracted = ""
        return jsonify(text=extracted)

    @app.route("/api/assets/<aid>/comments", methods=["GET", "POST"])
    def asset_comments(aid):
        if request.method == "POST":
            return jsonify(comment=store.add_comment(aid, body())), 201
        return jsonify(comments=store.comments(aid))

    @app.route("/api/comments/<cid>", methods=["PATCH", "DELETE"])
    def comment_item(cid):
        if request.method == "DELETE":
            store.delete_comment(cid)
            return jsonify(ok=True)
        return jsonify(comment=store.update_comment(cid, body()))

    @app.get("/api/assets/<aid>/document-pdf")
    def document_pdf(aid):
        value = store.asset(aid)
        if value["extension"] == ".pdf":
            path = Path(value["storage_path"])
        else:
            path = store.root / "previews" / aid / "document.pdf"
        if not path.is_file():
            raise KeyError("暂无可连续阅览的PDF，可尝试转为整页预览")
        return send_file(path, as_attachment=False, mimetype="application/pdf", conditional=True)

    @app.patch("/api/assets/<aid>/table-header")
    def update_table_header(aid):
        payload = body()
        table_data = store.set_table_header(aid, payload.get("header_row"), sheet_id=payload.get("sheet_id"))
        return jsonify(table_data=table_data)

    @app.patch("/api/assets/<aid>/version-active")
    def set_version_active(aid):
        updated = store.set_current_version(aid)
        return jsonify(asset=public_asset(updated), assets=listing(updated["package_id"]))

    @app.post("/api/assets/<aid>/migrate-annotation")
    def migrate_annotation(aid):
        payload = body()
        source_aid = payload.get("source_asset_id", "")
        if not isinstance(source_aid, str) or not source_aid:
            raise ValueError("请指定源版本文件标识")
        annotation = store.migrate_annotation(source_aid, aid, overwrite=bool(payload.get("overwrite", False)))
        return jsonify(annotation=annotation)

    @app.post("/api/packages/<pid>/render-office")
    def render_package_office(pid):
        queued = []
        for a in store.assets(pid):
            if a["extension"] in OFFICE_CONVERT_EXT:
                cached = store.root / "previews" / a["id"] / "document.pdf"
                if not cached.is_file():
                    processor.submit(a["id"])
                    queued.append(a["id"])
        return jsonify(queued=queued, count=len(queued)), 202

    @app.get("/api/assets/<aid>/model/<path:filename>")
    def model_stream(aid, filename):
        value = store.asset(aid)
        if value["extension"] not in WEB_3D_EXT:
            raise ValueError("该文件不支持网页三维直接预览")
        path = Path(value["storage_path"])
        if not path.is_file():
            raise KeyError("原件不可用")
        return send_file(path, as_attachment=False, mimetype="application/octet-stream", conditional=True)

    @app.get("/api/pages/<page_id>/image")
    def image(page_id):
        page = store.page(page_id)
        path = Path(page["preview_path"])
        if not path.is_file():
            raise KeyError("预览文件不可用，可重新整理或补充截图")
        # Only server-generated rasters or validated case rasters are registered here.
        return send_file(path, mimetype="image/png" if path.suffix.lower() == ".png" else "image/jpeg", conditional=True)

    @app.get("/api/assets/<aid>/original")
    def original(aid):
        value = store.asset(aid)
        path = Path(value["storage_path"])
        if not path.is_file():
            raise KeyError("原件已移动，请补交文件")
        response = send_file(path, as_attachment=True, download_name=value["filename"], mimetype="application/octet-stream")
        response.headers["Content-Security-Policy"] = "sandbox; default-src 'none'"
        return response

    @app.post("/api/import-case")
    def seed():
        with sample_lock:
            result = import_case(store, WORKSPACE)
        return jsonify(result)

    def filtered_export_assets(pid: str):
        assets = store.assets(pid)
        filters: dict[str, str | None] = {
            "kind": request.args.get("kind"),
            "checked": request.args.get("checked"),
            "record_filter": request.args.get("record_filter"),
            "query": request.args.get("query"),
            "stage": request.args.get("stage"),
            "current_only": request.args.get("current_only"),
            "asset_ids": request.args.get("asset_ids"),
        }
        if filters["asset_ids"]:
            wanted = {x.strip() for x in filters["asset_ids"].split(",") if x.strip()}
            assets = [a for a in assets if a["id"] in wanted]
        if filters["kind"]:
            assets = [a for a in assets if a["kind"] == filters["kind"]]
        if filters["checked"] == "1":
            assets = [a for a in assets if a["checked"]]
        elif filters["checked"] == "0":
            assets = [a for a in assets if not a["checked"]]
        if filters["record_filter"] == "checked":
            assets = [a for a in assets if a["checked"]]
        elif filters["record_filter"] == "annotated":
            assets = [a for a in assets if a["revision"] > 0]
        elif filters["record_filter"] == "empty":
            assets = [a for a in assets if a["revision"] == 0]
        if filters["stage"]:
            assets = [a for a in assets if (json.loads(a["annotation_json"]).get("fields", {}).get("stage") or a["stage"] or "待归类") == filters["stage"]]
        if filters["query"]:
            q = filters["query"].lower()
            assets = [a for a in assets if q in " ".join([a["filename"], a["relative_path"], *(json.loads(a["annotation_json"]).get("fields", {}).get("tags", []))]).lower()]
        if filters["current_only"] == "1":
            assets = [a for a in assets if a.get("is_current_version", 1)]
        return assets, filters

    @app.get("/api/packages/<pid>/export-preview")
    def export_preview(pid):
        all_assets = store.assets(pid)
        selected_assets, filters = filtered_export_assets(pid)
        selected_ids = {a["id"] for a in selected_assets}
        open_comments = sum(1 for c in store.package_comments(pid) if c["status"] == "open" and c["asset_id"] in selected_ids)
        return jsonify(
            total_files=len(all_assets),
            selected_files=len(selected_assets),
            checked_count=sum(1 for a in selected_assets if a["checked"]),
            draft_count=sum(1 for a in selected_assets if a["revision"] > 0 and not a["checked"]),
            open_comments=open_comments,
            filters=filters,
        )

    @app.get("/api/packages/<pid>/export")
    def export(pid):
        assets, filters = filtered_export_assets(pid)
        include_originals = request.args.get("originals", "1") == "1"
        archive_path = build_legacy_export(store, pid, assets, filters, include_originals=include_originals)
        return send_export_file(archive_path, f"海尔资料包-{pid[:8]}.zip")

    return app


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8890)
    parser.add_argument("--open", action="store_true")
    parser.add_argument("--import-case", action="store_true")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("端口必须在1到65535之间")
    url = f"http://127.0.0.1:{args.port}/"
    with socket.socket() as probe:
        probe.settimeout(.7)
        occupied = probe.connect_ex(("127.0.0.1", args.port)) == 0
    if occupied:
        try:
            with urlopen(url + "api/health", timeout=1) as response:
                existing = json.load(response)
            if existing.get("service") != "haier-collection-workspace":
                raise ValueError("其他服务")
        except Exception:
            raise SystemExit(f"端口{args.port}已被其他服务占用，可用 --port 指定其他端口")
        print("平台已经运行：" + url, flush=True)
        if args.open:
            webbrowser.open(url)
        return
    app = create_app()
    if args.import_case:
        if (WORKSPACE / CASE_RELATIVE).is_dir():
            result = import_case(app.extensions["store"], WORKSPACE)
            print(f"案例已接收：新增{result['added']}个文件", flush=True)
        else:
            print("未发现附带案例，已启动空资料库，可自行新建资料包", flush=True)
    atexit.register(app.extensions["processor"].shutdown)
    if args.open:
        threading.Timer(1, lambda: webbrowser.open(url)).start()
    print("海尔资料与知识采集平台：" + url, flush=True)
    server = LocalServer(app, args.port)
    try:
        server.serve_forever()
    finally:
        server.shutdown()


if __name__ == "__main__":
    main()
