"""Export archive generation and reliable HTTP download delivery."""
from __future__ import annotations

import hashlib
import json
import time
import zipfile
from pathlib import Path

from flask import send_file

from storage import Store, relative_name, uid

EXPORT_TTL_SECONDS = 1800


def _write_archive_file(archive: zipfile.ZipFile, source: Path, name: str) -> str:
    """Hash the bytes actually archived, avoiding a hash-then-reopen race."""
    digest = hashlib.sha256()
    with source.open("rb") as stream, archive.open(name, "w", force_zip64=True) as target:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
            target.write(block)
    return digest.hexdigest()


def prune_stale_exports(export_dir: Path, max_age_seconds: int = EXPORT_TTL_SECONDS) -> None:
    if not export_dir.is_dir():
        return
    cutoff = time.time() - max_age_seconds
    for entry in export_dir.iterdir():
        if not entry.is_file():
            continue
        try:
            if entry.stat().st_mtime < cutoff:
                entry.unlink(missing_ok=True)
        except OSError:
            continue


def build_legacy_export(
    store: Store,
    pid: str,
    assets: list[dict],
    filters: dict,
    include_originals: bool = True,
) -> Path:
    """Create a complete finished ZIP archive on disk before sending HTTP response."""
    package = store.package(pid)
    export_dir = store.root / "exports"
    export_dir.mkdir(parents=True, exist_ok=True)
    prune_stale_exports(export_dir)

    exported_ids = {a["id"] for a in assets}
    out_path = export_dir / f"legacy-{pid[:8]}-{uid()[:12]}.zip"
    tmp_path = export_dir / f".tmp-{out_path.name}"
    records = []
    try:
        with zipfile.ZipFile(tmp_path, "w", zipfile.ZIP_DEFLATED, compresslevel=3) as archive:
            for value in assets:
                row = {k: v for k, v in value.items() if k not in {"storage_path", "suggestions_json", "annotation_json", "table_data_json", "model_meta_json", "table_headers_json"}}
                row["suggestions"] = json.loads(value["suggestions_json"])
                row["annotation"] = store.annotation(value["id"])
                row["comments"] = store.comments(value["id"])
                row["pages"] = []
                for page in store.pages(value["id"]):
                    preview = Path(page["preview_path"])
                    public_page = {k: v for k, v in page.items() if k != "preview_path"}
                    public_page["preview_in_archive"] = None
                    if preview.is_file():
                        preview_name = "previews/" + page["id"] + (".png" if preview.suffix.lower() == ".png" else ".jpg")
                        preview_hash = _write_archive_file(archive, preview, preview_name)
                        public_page["preview_in_archive"] = preview_name
                        public_page["sha256"] = preview_hash
                    row["pages"].append(public_page)
                row["original_in_archive"] = None
                if include_originals:
                    source = Path(value["storage_path"])
                    if not source.is_file():
                        raise ValueError(f"原件不可用：{value['filename']}；请补交后导出")
                    internal = "originals/" + value["id"] + "/" + relative_name(value["relative_path"])
                    if _write_archive_file(archive, source, internal) != value["sha256"]:
                        raise ValueError(f"原件已改变：{value['filename']}；请作为新版本重新导入")
                    row["original_in_archive"] = internal
                records.append(row)
            comments = [c for c in store.package_comments(pid) if c["asset_id"] in exported_ids]
            manifest = {
                "schema_version": "0.3",
                "platform_version": "0.4.0-m0",
                "package": package,
                "tag_definitions": store.tags(pid),
                "file_count": len(records),
                "comment_count": len(comments),
                "includes_originals": include_originals,
                "notice": "包含待确认候选与人工记录；工程师检查不等于量产或用户感知已验证。区域坐标为相对固定预览的0至1数值。",
                "filters": filters,
            }
            archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
            archive.writestr("records.jsonl", "\n".join(json.dumps(row, ensure_ascii=False) for row in records))
            archive.writestr("comments.jsonl", "\n".join(json.dumps(item, ensure_ascii=False) for item in comments))
            archive.writestr("说明.txt", "原件位于originals目录；records.jsonl按文件保存候选、人工字段、对象与工艺参数、圈画、感性评价、区域关系与来源定位；comments.jsonl保存圈画留话与讲解。\n未确认内容保留原状态，不是训练金标。\n")
        tmp_path.replace(out_path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        out_path.unlink(missing_ok=True)
        raise

    store.event("导出资料包", pid, detail=f"{len(records)}个文件；包含原件：{include_originals}")
    return out_path


def send_export_file(path: Path, download_name: str):
    """Serve a completed ZIP file from disk with accurate Content-Length."""
    return send_file(path, as_attachment=True, download_name=download_name, mimetype="application/zip", conditional=False, max_age=0)


def compare_v04_exports(supply, pid: str, before: str, after: str) -> dict:
    snapshots = [supply.get_export_record(eid) for eid in (before, after)]
    if any(s["package_id"] != pid for s in snapshots):
        raise ValueError("仅支持比较同一资料包的快照")
    if any(time.time() > float(s["expires_at"]) or not Path(s["file_path"]).is_file() for s in snapshots):
        raise ValueError("快照已过期或不存在，请重新导出")
    result = {"before": before, "after": after, "warning": "范围不同时，增减可能仅反映导出范围变化；请核对各自清单。"}
    with zipfile.ZipFile(snapshots[0]["file_path"]) as first, zipfile.ZipFile(snapshots[1]["file_path"]) as second:
        for kind in ("assets", "objects", "records", "evidence", "relations"):
            def read(z):
                filename = kind + ".jsonl"
                if filename not in z.namelist():
                    return {}
                return {v["id"]: v for v in (json.loads(line) for line in z.read(filename).decode("utf-8").splitlines() if line.strip())}
            left, right = read(first), read(second)
            result[kind] = {"added": sorted(right.keys() - left.keys()), "removed": sorted(left.keys() - right.keys()), "changed": sorted(k for k in left.keys() & right.keys() if left[k] != right[k])}
    return result


def _export_snapshot_signature(db, pid: str) -> str:
    # Content hashes also cover changes within the same timestamp and tables without revisions.
    digest = hashlib.sha256()
    queries = [("packages", "SELECT * FROM packages WHERE id=?")]
    queries += [(table, f"SELECT * FROM {table} WHERE package_id=? ORDER BY {order}")
                for table, order in (("assets", "id"), ("supply_objects", "id"),
                    ("supply_records", "id"), ("supply_evidence", "id"),
                    ("supply_relations", "id"), ("supply_asset_progress", "asset_id"),
                    ("supply_candidates", "id"), ("comments", "id"), ("supply_history", "id"))]
    queries += [("pages", "SELECT * FROM pages WHERE asset_id IN (SELECT id FROM assets WHERE package_id=?) ORDER BY id"),
                ("record_evidence", "SELECT * FROM supply_record_evidence WHERE record_id IN (SELECT id FROM supply_records WHERE package_id=?) ORDER BY record_id,evidence_id")]
    for table, query in queries:
        digest.update((table + "\n").encode())
        for row in db.execute(query, (pid,)):
            digest.update((json.dumps(dict(row), sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8"))
    return digest.hexdigest()


def preview_v04_export(store: Store, supply, pid: str, payload: dict) -> dict:
    from supply_snapshot import frozen_supply
    with frozen_supply(store, supply) as (view, domain):
        return _preview_v04_export(view, domain, pid, payload)


def _preview_v04_export(store: Store, supply, pid: str, payload: dict) -> dict:
    """Compute finite dependency closure and snapshot signature before generating ZIP."""
    package = store.package(pid)
    scope = str(payload.get("scope", "all") or "all").strip()
    dependency_mode = str(payload.get("dependency_mode", "include") or "include").strip()
    if dependency_mode not in {"include", "declare"}:
        raise ValueError("dependency_mode 必须为 include 或 declare")
    include_originals = bool(payload.get("originals", True))

    all_assets = store.assets(pid)
    asset_map = {a["id"]: a for a in all_assets}

    if scope == "selected":
        wanted = set(payload.get("asset_ids") or [])
        target_assets = [a for a in all_assets if a["id"] in wanted]
    elif scope == "current":
        target_assets = [a for a in all_assets if a.get("is_current_version", 1)]
    elif scope == "filtered":
        wanted = set(payload.get("asset_ids") or [])
        target_assets = [a for a in all_assets if a["id"] in wanted] if wanted else list(all_assets)
        if payload.get("kind"):
            target_assets = [a for a in target_assets if a["kind"] == payload["kind"]]
        if payload.get("current_only"):
            target_assets = [a for a in target_assets if a.get("is_current_version", 1)]
    else:
        scope = "all"
        target_assets = list(all_assets)

    target_ids = {a["id"] for a in target_assets}
    all_objs = supply.objects(pid, include_archived=True)
    obj_map = {o["id"]: o for o in all_objs}
    all_evs = supply.evidence_list(pid, include_archived=True)
    ev_map = {e["id"]: e for e in all_evs}
    all_recs = supply.records(pid, include_archived=True)
    all_cands = supply.candidates(pid)
    all_comments = store.package_comments(pid)
    all_relations = supply.relations(pid, include_archived=True)

    is_full = scope == "all" and len(target_ids) == len(all_assets)
    if is_full:
        selected_recs = all_recs
        selected_evs = all_evs
        selected_obj_ids = {o["id"] for o in all_objs}
        dep_asset_ids: set[str] = set()
        declared_deps: list[dict] = []
        unattached_count = sum(1 for r in all_recs if not r.get("object_id"))
        excluded_related_recs = 0
    else:
        direct_ev_ids = {e["id"] for e in all_evs if e["asset_id"] in target_ids}
        selected_recs = [r for r in all_recs if any(eid in direct_ev_ids for eid in (r.get("evidence_ids") or []))]
        needed_ev_ids = set(direct_ev_ids)
        for r in selected_recs:
            needed_ev_ids.update(r.get("evidence_ids") or [])
        selected_evs = [ev_map[eid] for eid in needed_ev_ids if eid in ev_map]

        # Finite 1-hop evidence asset dependency + parent_id object chain (cycle-safe)
        dep_asset_ids = {ev["asset_id"] for ev in selected_evs if ev["asset_id"] in asset_map and ev["asset_id"] not in target_ids}
        declared_deps = []
        for aid in sorted(dep_asset_ids):
            da = asset_map[aid]
            declared_deps.append({
                "asset_id": aid,
                "filename": da["filename"],
                "relative_path": da["relative_path"],
                "version_number": da.get("version_number", 1),
                "is_current_version": bool(da.get("is_current_version", 1)),
                "reason": "证据引用依赖",
            })
        selected_obj_ids = {r["object_id"] for r in selected_recs if r.get("object_id")} | {e["object_id"] for e in selected_evs if e.get("object_id")}
        # Parent chain closure without pulling unrelated children
        frontier = list(selected_obj_ids)
        while frontier:
            cur = frontier.pop()
            parent = (obj_map.get(cur) or {}).get("parent_id")
            if parent and parent in obj_map and parent not in selected_obj_ids:
                selected_obj_ids.add(parent)
                frontier.append(parent)
        unattached_count = sum(1 for r in all_recs if not r.get("object_id") and not (r.get("evidence_ids") or []))
        selected_rec_ids = {r["id"] for r in selected_recs}
        excluded_related_recs = sum(1 for r in all_recs if r["id"] not in selected_rec_ids and r.get("object_id") in selected_obj_ids)

    final_asset_ids = set(target_ids)
    if dependency_mode == "include":
        final_asset_ids.update(dep_asset_ids)
    selected_relations = [r for r in all_relations if r["from_asset_id"] in final_asset_ids and r["to_asset_id"] in final_asset_ids]
    excluded_relations = sum(1 for r in all_relations if (r["from_asset_id"] in final_asset_ids) != (r["to_asset_id"] in final_asset_ids))
    selected_ev_ids = {e["id"] for e in selected_evs}
    for item in [*selected_relations, *(c for c in all_cands if c["asset_id"] in final_asset_ids)]:
        for eid in item.get("evidence_ids", []):
            if eid in ev_map and eid not in selected_ev_ids:
                selected_evs.append(ev_map[eid])
                selected_ev_ids.add(eid)
    frontier = [r["object_id"] for r in selected_relations if r.get("object_id")] + [e["object_id"] for e in selected_evs if e.get("object_id")]
    while frontier:
        oid = frontier.pop()
        if oid in selected_obj_ids or oid not in obj_map:
            continue
        selected_obj_ids.add(oid)
        if obj_map[oid].get("parent_id"):
            frontier.append(obj_map[oid]["parent_id"])
    current_evidence_ids = {e["id"] for e in selected_evs}
    historical_evidence_ids = {eid for record in selected_recs for history in supply.record_history(record["id"]) for eid in history["snapshot"].get("_evidence_ids", [])}
    historical_evidence_outside_scope = sorted(historical_evidence_ids - current_evidence_ids)
    historical_dependencies = [{"evidence_id": eid, "asset_id": ev_map.get(eid, {}).get("asset_id", ""), "relative_path": asset_map.get(ev_map.get(eid, {}).get("asset_id", ""), {}).get("relative_path", ""), "reason": "历史记录引用的依据未随本次导出"} for eid in historical_evidence_outside_scope]

    with store.connection() as db:
        snap_rev = _export_snapshot_signature(db, pid)

    preview_id = uid()
    result = {
        "preview_id": preview_id,
        "package_id": pid,
        "package_name": package["name"],
        "scope": scope,
        "dependency_mode": dependency_mode,
        "includes_originals": include_originals,
        "snapshot_revision": snap_rev,
        "target_asset_ids": sorted(target_ids),
        "included_dependency_asset_ids": sorted(dep_asset_ids) if dependency_mode == "include" else [],
        "final_asset_ids": sorted(final_asset_ids),
        "declared_dependencies": declared_deps if dependency_mode == "declare" else [],
        "selected_file_count": len(target_ids),
        "final_file_count": len(final_asset_ids),
        "object_count": len(selected_obj_ids),
        "record_count": len(selected_recs),
        "evidence_count": len(selected_evs),
        "relation_count": len(selected_relations),
        "excluded_relation_count": excluded_relations,
        "historical_evidence_outside_scope": historical_evidence_outside_scope,
        "historical_dependencies": historical_dependencies,
        "records_without_evidence": sum(1 for r in selected_recs if not r.get("evidence_ids")),
        "records_unreviewed": sum(1 for r in selected_recs if r.get("review_state") == "unreviewed"),
        "unattached_record_count": unattached_count,
        "excluded_related_record_count": excluded_related_recs,
        "subset_warning": "" if is_full else "子集导出仅覆盖所选文件关联对象与1跳依据，未包含同对象的其余未选记录。",
        "all_candidate_count": len([c for c in all_cands if c["asset_id"] in final_asset_ids]),
        "all_comment_count": len([c for c in all_comments if c["asset_id"] in final_asset_ids]),
    }
    supply.save_export_preview(result)
    return result


def build_v04_export(store: Store, supply, pid: str, preview_id: str, snapshot_revision: str, ttl_seconds: int = 86400) -> dict:
    from supply_snapshot import frozen_supply
    with frozen_supply(store, supply) as (view, domain):
        return _build_v04_export(view, domain, pid, preview_id, snapshot_revision, ttl_seconds, store, supply)


def _build_v04_export(store: Store, supply, pid: str, preview_id: str, snapshot_revision: str,
                      ttl_seconds: int, live_store: Store, live_supply) -> dict:
    """Materialize a persistent Schema 0.4 ZIP snapshot after validating snapshot_revision."""
    from storage import Conflict

    pv = supply.get_export_preview(pid, preview_id)
    with store.connection() as db:
        current_sig = _export_snapshot_signature(db, pid)
    if pv["snapshot_revision"] != snapshot_revision or current_sig != snapshot_revision:
        raise Conflict("导出预览后资料包内容或记录已发生变化，请重新生成导出预览")

    package = store.package(pid)
    export_dir = store.root / "exports"
    export_dir.mkdir(parents=True, exist_ok=True)
    prune_stale_exports(export_dir, max_age_seconds=ttl_seconds)

    all_assets = {a["id"]: a for a in store.assets(pid)}
    final_assets = [all_assets[aid] for aid in pv["final_asset_ids"] if aid in all_assets]
    final_id_set = {a["id"] for a in final_assets}
    include_originals = bool(pv["includes_originals"])

    all_objs = {o["id"]: o for o in supply.objects(pid, include_archived=True)}
    all_evs = supply.evidence_list(pid, include_archived=True)
    all_recs = supply.records(pid, include_archived=True)
    is_full = pv["scope"] == "all" and len(final_id_set) == len(all_assets)

    if is_full:
        out_recs = all_recs
        out_evs = all_evs
        out_objs = list(all_objs.values())
    else:
        ev_by_id = {e["id"]: e for e in all_evs}
        direct_evs = {e["id"] for e in all_evs if e["asset_id"] in set(pv["target_asset_ids"])}
        out_recs = [r for r in all_recs if any(eid in direct_evs for eid in (r.get("evidence_ids") or []))]
        needed_ev_ids = set(direct_evs)
        for r in out_recs:
            needed_ev_ids.update(r.get("evidence_ids") or [])
        out_evs = [ev_by_id[eid] for eid in needed_ev_ids if eid in ev_by_id]
        obj_ids = {r["object_id"] for r in out_recs if r.get("object_id")} | {e["object_id"] for e in out_evs if e.get("object_id")}
        frontier = list(obj_ids)
        while frontier:
            cur = frontier.pop()
            parent = (all_objs.get(cur) or {}).get("parent_id")
            if parent and parent in all_objs and parent not in obj_ids:
                obj_ids.add(parent)
                frontier.append(parent)
        out_objs = [all_objs[oid] for oid in obj_ids if oid in all_objs]

    out_cands = [c for c in supply.candidates(pid) if c["asset_id"] in final_id_set]
    out_comments = [c for c in store.package_comments(pid) if c["asset_id"] in final_id_set]
    out_relations = [r for r in supply.relations(pid, include_archived=True) if r["from_asset_id"] in final_id_set and r["to_asset_id"] in final_id_set]
    out_obj_id_set = {o["id"] for o in out_objs}
    out_obj_relations = [r for r in supply.object_relations(pid, include_archived=True) if r["source_object_id"] in out_obj_id_set and r["target_object_id"] in out_obj_id_set]
    if not is_full:
        ev_by_id = {e["id"]: e for e in all_evs}
        out_ev_ids = {e["id"] for e in out_evs}
        for item in [*out_relations, *out_cands]:
            for eid in item.get("evidence_ids", []):
                if eid in ev_by_id and eid not in out_ev_ids:
                    out_evs.append(ev_by_id[eid])
                    out_ev_ids.add(eid)
        out_obj_ids = {o["id"] for o in out_objs}
        frontier = [r["object_id"] for r in out_relations if r.get("object_id")] + [e["object_id"] for e in out_evs if e.get("object_id")]
        while frontier:
            oid = frontier.pop()
            if oid in out_obj_ids or oid not in all_objs:
                continue
            out_obj_ids.add(oid)
            out_objs.append(all_objs[oid])
            if all_objs[oid].get("parent_id"):
                frontier.append(all_objs[oid]["parent_id"])
    out_history = [item for record in out_recs for item in supply.record_history(record["id"])]

    export_id = uid()
    out_path = export_dir / f"v04-{pid[:8]}-{export_id[:10]}.zip"
    tmp_path = export_dir / f".tmp-{out_path.name}"
    asset_entries = []
    try:
        with zipfile.ZipFile(tmp_path, "w", zipfile.ZIP_DEFLATED, compresslevel=3) as archive:
            for value in final_assets:
                row = {k: v for k, v in value.items() if k not in {"storage_path", "suggestions_json", "annotation_json", "table_data_json", "model_meta_json", "table_headers_json"}}
                row["supply_progress"] = supply.asset_progress(value["id"])
                row["pages"] = []
                for page in store.pages(value["id"]):
                    preview = Path(page["preview_path"])
                    public_page = {k: v for k, v in page.items() if k != "preview_path"}
                    public_page["preview_in_archive"] = None
                    if preview.is_file():
                        preview_name = "previews/" + page["id"] + (".png" if preview.suffix.lower() == ".png" else ".jpg")
                        preview_hash = _write_archive_file(archive, preview, preview_name)
                        public_page["preview_in_archive"] = preview_name
                        public_page["sha256"] = preview_hash
                    row["pages"].append(public_page)
                row["original_in_archive"] = None
                if include_originals:
                    source = Path(value["storage_path"])
                    if not source.is_file():
                        raise ValueError(f"原件不可用：{value['filename']}；请补交后导出")
                    internal = "originals/" + value["id"] + "/" + relative_name(value["relative_path"])
                    if _write_archive_file(archive, source, internal) != value["sha256"]:
                        raise ValueError(f"原件已改变：{value['filename']}；请作为新版本重新导入")
                    row["original_in_archive"] = internal
                asset_entries.append(row)

            manifest = {
                "schema_version": "0.4",
                "platform_version": "0.6.3",
                "export_id": export_id,
                "delivery_contract": "yanji.delivery/1",
                "hash_algorithm": "sha256",
                "package": package,
                "scope": pv["scope"],
                "dependency_mode": pv["dependency_mode"],
                "includes_originals": include_originals,
                "snapshot_revision": snapshot_revision,
                "included_dependency_assets": pv["included_dependency_asset_ids"],
                "declared_dependencies": pv["declared_dependencies"],
                "historical_evidence_outside_scope": pv["historical_evidence_outside_scope"],
                "historical_dependencies": pv["historical_dependencies"],
                "excluded_relation_count": pv["excluded_relation_count"],
                "counts": {
                    "assets": len(asset_entries),
                    "objects": len(out_objs),
                    "records": len(out_recs),
                    "evidence": len(out_evs),
                    "relations": len(out_relations),
                    "object_relations": len(out_obj_relations),
                    "candidates": len(out_cands),
                    "comments": len(out_comments),
                },
                "notice": "V0.4 交付快照区分系统候选、历史迁移(legacy)与人工确认状态；不包含ZIP自动回灌承诺。",
                "subset_warning": pv["subset_warning"],
            }
            archive.writestr("assets.jsonl", "\n".join(json.dumps(x, ensure_ascii=False) for x in asset_entries))
            archive.writestr("objects.jsonl", "\n".join(json.dumps(x, ensure_ascii=False) for x in out_objs))
            archive.writestr("evidence.jsonl", "\n".join(json.dumps(x, ensure_ascii=False) for x in out_evs))
            archive.writestr("records.jsonl", "\n".join(json.dumps(x, ensure_ascii=False) for x in out_recs))
            archive.writestr("record_history.jsonl", "\n".join(json.dumps(x, ensure_ascii=False) for x in out_history))
            archive.writestr("relations.jsonl", "\n".join(json.dumps(x, ensure_ascii=False) for x in out_relations))
            archive.writestr("object_relations.jsonl", "\n".join(json.dumps(x, ensure_ascii=False) for x in out_obj_relations))
            archive.writestr("candidates.jsonl", "\n".join(json.dumps(x, ensure_ascii=False) for x in out_cands))
            archive.writestr("comments.jsonl", "\n".join(json.dumps(x, ensure_ascii=False) for x in out_comments))
            archive.writestr("说明.txt", "V0.5 结构化供数快照（兼容 schema 0.4 并含扩展文件）。assets 中的 supply_progress 分别表示清点、可读性和专业核实；records 为当前记录，record_history 保存更正前快照及原因；relations 为资料间的业务对应，unreviewed 表示待确认。evidence 保存来源定位，candidates 包含待确认、暂缓、已采纳与已拒绝的候选，decisions 为可用的处置历史。采纳后请按 accepted_record_id 对照 records，并单独检查 review_state。manifest 列出范围和未随包的历史依据。快照不保证自动回灌；未确认内容不得视为量产事实或真实用户反馈。\n")
            manifest["resources"] = []
            for member in archive.infolist():
                digest = hashlib.sha256()
                with archive.open(member) as stream:
                    for block in iter(lambda: stream.read(1024 * 1024), b""):
                        digest.update(block)
                manifest["resources"].append({"path": member.filename, "bytes": member.file_size, "sha256": digest.hexdigest()})
            archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
        tmp_path.replace(out_path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        out_path.unlink(missing_ok=True)
        raise

    expires_at = time.time() + ttl_seconds
    live_supply.register_export_file(export_id, pid, preview_id, str(out_path), manifest, expires_at)
    live_store.event("V0.4交付导出", pid, detail=f"{len(asset_entries)}文件/{len(out_recs)}记录 ({pv['dependency_mode']})")
    return {
        "export_id": export_id,
        "download_url": f"/api/v04/exports/{export_id}/download",
        "manifest_summary": manifest,
    }
