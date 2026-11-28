"""V0.4 HTTP API blueprint (/api/v04) with strict revision checking and legacy-write isolation."""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from flask import Blueprint, current_app, jsonify, request

from exports import build_v04_export, compare_v04_exports, preview_v04_export, send_export_file
from migrations.supply_v04 import has_legacy_annotations, is_v04_migrated
from storage import Conflict, Store
from supply_store import SupplyStore


def _body() -> dict[str, Any]:
    val = request.get_json(silent=True)
    if not isinstance(val, dict):
        raise ValueError("请求体必须为 JSON 对象")
    return val


def create_supply_blueprint(store: Store, supply: SupplyStore) -> Blueprint:
    bp = Blueprint("supply_v04", __name__, url_prefix="/api/v04")

    @bp.before_request
    def check_v04_ready():
        if not current_app.config.get("ENABLE_SUPPLY_V04"):
            return jsonify(error="V0.4 新工作台接口尚未在此实例开启"), 403
        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            with store.connection() as db:
                if has_legacy_annotations(db) and not is_v04_migrated(db):
                    return jsonify(error="当前库尚有旧版标注未执行 V0.4 迁移，已拒绝新接口写入；请先演练并完成迁移"), 409

    @bp.route("/packages/<pid>/objects", methods=["GET", "POST"])
    def objects_route(pid: str):
        if request.method == "POST":
            return jsonify(object=supply.create_object(pid, _body())), 201
        include_archived = request.args.get("include_archived") == "1"
        q = request.args.get("q", "")
        return jsonify(objects=supply.objects(pid, q=q, include_archived=include_archived))

    @bp.route("/objects/<oid>", methods=["PATCH", "DELETE"])
    def object_detail_route(oid: str):
        payload = _body()
        if request.method == "DELETE":
            payload = {**payload, "archived": True}
        return jsonify(object=supply.patch_object(oid, payload))

    @bp.route("/packages/<pid>/evidence", methods=["GET", "POST"])
    def evidence_route(pid: str):
        if request.method == "POST":
            return jsonify(evidence=supply.create_evidence(pid, _body())), 201
        return jsonify(
            evidence=supply.evidence_list(
                pid,
                asset_id=request.args.get("asset_id", ""),
                object_id=request.args.get("object_id", ""),
                include_archived=request.args.get("include_archived") == "1",
            )
        )

    @bp.patch("/evidence/<eid>")
    def evidence_patch_route(eid: str):
        return jsonify(evidence=supply.patch_evidence(eid, _body()))

    @bp.route("/packages/<pid>/records", methods=["GET", "POST"])
    def records_route(pid: str):
        if request.method == "POST":
            return jsonify(record=supply.create_record(pid, _body())), 201
        return jsonify(
            records=supply.records(
                pid,
                object_id=request.args.get("object_id", ""),
                record_kind=request.args.get("record_kind", ""),
                review_state=request.args.get("review_state", ""),
                include_archived=request.args.get("include_archived") == "1",
            )
        )

    @bp.route("/records/<rid>", methods=["PATCH", "DELETE"])
    def record_detail_route(rid: str):
        payload = _body()
        if request.method == "DELETE":
            payload = {**payload, "archived": True}
        return jsonify(record=supply.patch_record(rid, payload))

    @bp.get("/records/<rid>/history")
    def record_history_route(rid: str):
        return jsonify(history=supply.record_history(rid))

    @bp.route("/packages/<pid>/relations", methods=["GET", "POST"])
    def relations_route(pid: str):
        if request.method == "POST":
            return jsonify(relation=supply.create_relation(pid, _body())), 201
        return jsonify(relations=supply.relations(pid, include_archived=request.args.get("include_archived") == "1"))

    @bp.patch("/relations/<rid>")
    def relation_patch_route(rid: str):
        return jsonify(relation=supply.patch_relation(rid, _body()))

    @bp.route("/assets/<aid>/progress", methods=["GET", "PATCH"])
    def asset_progress_route(aid: str):
        if request.method == "PATCH":
            return jsonify(progress=supply.patch_asset_progress(aid, _body()))
        return jsonify(progress=supply.asset_progress(aid))

    @bp.get("/packages/<pid>/progress")
    def package_progress_route(pid: str):
        return jsonify(supply.package_progress(pid))

    @bp.put("/assets/<aid>/annotation")
    def asset_geometry_route(aid: str):
        payload = _body()
        asset = store.asset(aid)
        old_ann = store.annotation(aid)
        fields = dict(old_ann.get("fields") or {})
        if "file_tags" in payload:
            fields["tags"] = payload["file_tags"]
        if "notes" in payload:
            fields["description"] = str(payload["notes"] or "")
        if "stage" in payload:
            fields["stage"] = str(payload["stage"] or "")
        updated_payload = {
            "revision": payload.get("revision"),
            "fields": fields,
            "objects": old_ann.get("objects", []),
            "regions": payload.get("regions", old_ann.get("regions", [])),
            "relations": payload.get("relations", old_ann.get("relations", [])),
            "checked": bool(payload.get("checked", old_ann.get("checked", False))),
            "author": str(payload.get("author", old_ann.get("author", "本机工程师"))),
        }
        return jsonify(annotation=store.save_annotation(aid, updated_payload), comments=store.comments(aid))

    @bp.post("/assets/<aid>/bind-region")
    def bind_region_route(aid: str):
        return jsonify(supply.bind_region(aid, _body()))

    @bp.get("/packages/<pid>/candidates")
    def candidates_route(pid: str):
        return jsonify(
            candidates=supply.candidates(
                pid,
                state=request.args.get("state", ""),
                asset_id=request.args.get("asset_id", ""),
            )
        )

    @bp.post("/candidates/<cid>/resolve")
    def candidate_resolve_route(cid: str):
        return jsonify(supply.resolve_candidate(cid, _body()))

    @bp.post("/assets/<aid>/extract-candidates")
    def extract_candidates_route(aid: str):
        return jsonify(created=supply.extract_candidates_for_asset(aid))

    @bp.get("/packages/<pid>/issues")
    def package_issues_route(pid: str):
        return jsonify(supply.package_issues(pid, include_history=request.args.get("include_history") == "1"))

    @bp.get("/packages/<pid>/context")
    def context_route(pid: str):
        return jsonify(
            supply.asset_context(
                pid,
                aid=request.args.get("asset_id", ""),
                explicit_role=request.args.get("explicit_role", ""),
                object_type_key=request.args.get("object_type_key", ""),
            )
        )

    @bp.patch("/assets/<aid>/context")
    def context_patch_route(aid: str):
        return jsonify(supply.patch_asset_context(aid, _body()))

    @bp.route("/packages/<pid>/fields", methods=["GET", "POST"])
    def fields_route(pid: str):
        if request.method == "POST":
            return jsonify(field=supply.create_field_definition(pid, _body())), 201
        return jsonify(fields=supply.field_definitions(pid, include_archived=request.args.get("include_archived") == "1"))

    @bp.route("/fields/<fid>", methods=["PATCH", "DELETE"])
    def field_detail_route(fid: str):
        payload = _body()
        if request.method == "DELETE":
            payload = {**payload, "archived": True}
        return jsonify(field=supply.patch_field_definition(fid, payload))

    @bp.route("/packages/<pid>/profiles", methods=["GET", "PATCH"])
    def profiles_route(pid: str):
        if request.method == "PATCH":
            return jsonify(profiles=supply.patch_profile_override(pid, _body()))
        return jsonify(profiles=supply.profile_overrides(pid))

    @bp.post("/assets/<aid>/migration-preview")
    def migration_preview_route(aid: str):
        payload = _body()
        source_aid = str(payload.get("source_asset_id", "")).strip()
        if not source_aid:
            raise ValueError("请指定源版本文件标识")
        return jsonify(supply.preview_migration(source_aid, aid))

    @bp.post("/assets/<aid>/migration-apply")
    def migration_apply_route(aid: str):
        return jsonify(supply.apply_migration(aid, _body()))

    @bp.post("/packages/<pid>/export-preview")
    def export_preview_route(pid: str):
        return jsonify(preview_v04_export(store, supply, pid, _body()))

    @bp.get("/packages/<pid>/exports")
    def exports_route(pid: str):
        return jsonify(exports=supply.list_exports(pid))

    @bp.get("/packages/<pid>/export-diff")
    def export_diff_route(pid: str):
        return jsonify(compare_v04_exports(supply, pid, request.args.get("before", ""), request.args.get("after", "")))

    @bp.post("/packages/<pid>/export")
    def export_build_route(pid: str):
        payload = _body()
        return jsonify(
            build_v04_export(
                store,
                supply,
                pid,
                str(payload.get("preview_id", "")).strip(),
                str(payload.get("snapshot_revision", "")).strip(),
            )
        )

    @bp.get("/exports/<export_id>/download")
    def export_download_route(export_id: str):
        rec = supply.get_export_record(export_id)
        if time.time() > float(rec["expires_at"]) or not Path(rec["file_path"]).is_file():
            return jsonify(error="导出快照已过期或已清理，请重新生成预览并导出"), 410
        return send_export_file(Path(rec["file_path"]), f"研集供数交付-v04-{rec['package_id'][:8]}.zip")

    return bp
