"""Shared record admission and evidence lifecycle rules, independent of HTTP/UI."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Any

RECORD_KINDS = {
    "property",
    "manufacturing_constraint",
    "engineering_verification",
    "design_intent",
    "expert_judgement",
    "user_feedback",
    "requirement",
    "review_finding",
    "legacy",
}
OBJECT_RELATION_KINDS = {"uses", "fits", "constrains", "replaces", "evolves_from"}
SOURCE_KINDS = {"document", "engineer", "user_feedback", "model", "legacy_unknown"}
REVIEW_STATES = {"unreviewed", "confirmed", "legacy"}
GEOMETRY_KEYS = ("type", "x", "y", "width", "height", "points")


def validate_record(payload: dict[str, Any]) -> dict[str, Any]:
    result = dict(payload)
    for key, allowed, default, message in (
        ("record_kind", RECORD_KINDS, "", "专业记录类型无效"),
        ("source_kind", SOURCE_KINDS, "engineer", "记录来源类型无效"),
        ("review_state", REVIEW_STATES, "unreviewed", "复核状态无效"),
    ):
        value = payload.get(key, default)
        if not isinstance(value, str) or value.strip() not in allowed:
            raise ValueError(message)
        result[key] = value.strip()
    for key in ("content", "applicability"):
        value = payload.get(key, {})
        if not isinstance(value, dict):
            raise ValueError(f"{key} 必须为对象")
        result[key] = value
    ids = payload.get("evidence_ids", [])
    if not isinstance(ids, list) or any(not isinstance(eid, str) or not eid.strip() for eid in ids):
        raise ValueError("evidence_ids 必须为有效标识数组")
    result["evidence_ids"] = list(dict.fromkeys(ids))
    result["object_id"] = str(payload.get("object_id") or "").strip()
    result["certainty"] = str(payload.get("certainty") or "未知").strip()[:60]
    result["author"] = str(payload.get("author") or "本机工程师").strip()[:80]
    return result


def evidence_anchor_current(db: sqlite3.Connection, ev: sqlite3.Row) -> bool:
    if ev["archived"]:
        return False
    if ev["locator_kind"] == "text":
        locator = json.loads(ev["locator_json"])
        anchor = locator.get("text_anchor")
        if isinstance(anchor, dict) and anchor.get("sha256"):
            asset = db.execute("SELECT sha256,text FROM assets WHERE id=?", (ev["asset_id"],)).fetchone()
            if not asset or asset["sha256"] != anchor["sha256"]:
                return False
            if ev["extraction_method"] in {"plain_text", "ocr", "extracted_text"}:
                # PDF text-layer offsets are page-local and validated in the reader adapter.
                # Plain/OCR text offsets refer directly to the preserved extracted text.
                exact = anchor.get("exact")
                start = anchor.get("start")
                if not isinstance(exact, str) or not exact or type(start) is not int or start < 0:
                    return False
                if asset["text"][start:start + len(exact)] != exact:
                    return False
    if ev["locator_kind"] != "region":
        return True
    asset = db.execute("SELECT annotation_json FROM assets WHERE id=?", (ev["asset_id"],)).fetchone()
    locator = json.loads(ev["locator_json"])
    region = next((r for r in json.loads(asset["annotation_json"] or "{}").get("regions", [])
                   if r.get("id") == locator.get("region_id")), None) if asset else None
    return bool(region and region.get("page_id") == locator.get("page_id")
                and {k: region[k] for k in GEOMETRY_KEYS if k in region}
                == {k: v for k, v in locator.get("geometry", {}).items() if k in GEOMETRY_KEYS}
                and (region.get("object_id", "") == locator["region_object_id"] if "region_object_id" in locator
                     else not ev["object_id"] or not region.get("object_id") or ev["object_id"] == region["object_id"]))


def validate_record_evidence(db: sqlite3.Connection, pid: str, ids: list[str], confirming: bool = False) -> None:
    for eid in ids:
        ev = db.execute("SELECT * FROM supply_evidence WHERE id=?", (eid,)).fetchone()
        if not ev or ev["package_id"] != pid or ev["archived"]:
            raise ValueError("记录依据不存在、已归档或不属于当前资料包")
        if confirming and not evidence_anchor_current(db, ev):
            if ev["locator_kind"] == "region":
                raise ValueError("依据区域已改变或删除，请重新选择并更新依据后核实")
            raise ValueError("依据原文已改变或定位失效，请重新选择并更新依据后核实")


def invalidate_evidence_records(db: sqlite3.Connection, evidence_ids: list[str], reason: str) -> None:
    """Runs inside the caller's write transaction; retains old anchor and record snapshots."""
    ids = set(evidence_ids)
    if not ids:
        return
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    record_ids: set[str] = set()
    asset_ids: set[str] = set()
    for eid in ids:
        record_ids.update(r[0] for r in db.execute("SELECT record_id FROM supply_record_evidence WHERE evidence_id=?", (eid,)))
        row = db.execute("SELECT asset_id FROM supply_evidence WHERE id=?", (eid,)).fetchone()
        if row:
            asset_ids.add(row[0])
    for rid in record_ids:
        row = db.execute("SELECT * FROM supply_records WHERE id=? AND review_state='confirmed'", (rid,)).fetchone()
        if not row:
            continue
        snapshot = dict(row)
        links = [r[0] for r in db.execute("SELECT evidence_id FROM supply_record_evidence WHERE record_id=? ORDER BY evidence_id", (rid,))]
        snapshot["_evidence_ids"] = links
        snapshot["_evidence_snapshots"] = [dict(db.execute("SELECT * FROM supply_evidence WHERE id=?", (eid,)).fetchone()) for eid in links]
        snapshot["_correction_reason"] = reason
        db.execute("INSERT INTO supply_history(package_id,entity_kind,entity_id,action,previous_revision,snapshot_json,author,created) VALUES(?,'record',?,?,?,?,?,?)",
                   (row["package_id"], rid, "依据变化，需重新核实", row["revision"], json.dumps(snapshot, ensure_ascii=False), "系统依据检查", stamp))
        db.execute("UPDATE supply_records SET review_state='unreviewed',revision=revision+1,updated=? WHERE id=?", (stamp, rid))
        asset_ids.update(r[0] for r in db.execute("SELECT e.asset_id FROM supply_evidence e JOIN supply_record_evidence l ON l.evidence_id=e.id WHERE l.record_id=?", (rid,)))
    for aid in asset_ids:
        row = db.execute("SELECT * FROM supply_asset_progress WHERE asset_id=? AND professional='confirmed'", (aid,)).fetchone()
        if row:
            db.execute("INSERT INTO supply_history(package_id,entity_kind,entity_id,action,previous_revision,snapshot_json,author,created) VALUES(?,'asset_progress',?,?,?,?,?,?)",
                       (row["package_id"], aid, reason, row["revision"], json.dumps(dict(row), ensure_ascii=False), "系统依据检查", stamp))
            db.execute("UPDATE supply_asset_progress SET professional='in_progress',revision=revision+1,updated=? WHERE asset_id=?", (stamp, aid))
