"""Transactional V0.4 supply domain store: package objects, provenance evidence, records, and candidates."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from typing import Any

from migrations.supply_v04 import V04_SCHEMA_VERSION, ensure_supply_schema, has_legacy_annotations, is_v04_migrated
from storage import Conflict, Store, now, uid
from supply_rules import (RECORD_KINDS, OBJECT_RELATION_KINDS, SOURCE_KINDS, REVIEW_STATES,
                          validate_record, validate_record_evidence, invalidate_evidence_records, evidence_anchor_current)
from task_profiles import ROLE_LABELS, infer_capabilities, load_builtin_config, propose_role, resolve_task_profile

LOCATOR_KINDS = {"file", "region", "text", "table_row", "model_view"}
CANDIDATE_STATES = {"pending", "accepted", "rejected", "deferred"}
FIELD_VALUE_TYPES = {"text", "select", "multi_select", "number_unit", "textarea", "boolean"}


def _json_loads(raw: str | None, fallback: Any) -> Any:
    if not raw:
        return fallback
    try:
        return json.loads(raw)
    except Exception:
        return fallback


class SupplyStore:
    """Shared-transaction store managing V0.4 supply objects, evidence, records, and candidates."""

    def __init__(self, store: Store, mark_fresh: bool = False) -> None:
        self.store = store
        self._migration_previews: dict[str, dict] = {}
        self._export_previews: dict[str, dict] = {}
        with self.store.connection() as db:
            ensure_supply_schema(db)
            if mark_fresh and not is_v04_migrated(db) and not has_legacy_annotations(db):
                db.execute(
                    "INSERT OR IGNORE INTO schema_migrations(version,applied_at,details_json) VALUES(?,?,?)",
                    (V04_SCHEMA_VERSION, now(), '{"mode":"fresh_init"}'),
                )

    def _conn(self) -> sqlite3.Connection:
        return self.store.connection()

    @staticmethod
    def _invalidate_confirmed_progress(db: sqlite3.Connection, evidence_ids: list[str]) -> None:
        for eid in set(evidence_ids):
            row = db.execute("SELECT p.* FROM supply_asset_progress p JOIN supply_evidence e ON e.asset_id=p.asset_id WHERE e.id=? AND p.professional='confirmed'", (eid,)).fetchone()
            if row:
                SupplyStore._history(db, row['package_id'], 'asset_progress', row['asset_id'], '关联记录变化，需重新核实', row['revision'], dict(row))
                db.execute("UPDATE supply_asset_progress SET professional='in_progress', revision=revision+1, updated=? WHERE asset_id=?", (now(), row['asset_id']))

    @staticmethod
    def _history(db: sqlite3.Connection, pid: str, entity_kind: str, entity_id: str, action: str, prev_rev: int, snapshot: Any, author: str = "本机工程师") -> None:
        db.execute(
            "INSERT INTO supply_history(package_id,entity_kind,entity_id,action,previous_revision,snapshot_json,author,created) VALUES(?,?,?,?,?,?,?,?)",
            (pid, entity_kind, entity_id, action, prev_rev, json.dumps(snapshot, ensure_ascii=False), author[:80], now()),
        )

    @staticmethod
    def _would_cycle(db: sqlite3.Connection, pid: str, child_id: str, parent_id: str) -> bool:
        cur = parent_id
        seen = {child_id}
        while cur:
            if cur in seen:
                return True
            seen.add(cur)
            row = db.execute("SELECT parent_id FROM supply_objects WHERE id=? AND package_id=?", (cur, pid)).fetchone()
            if not row:
                raise ValueError("父对象不存在或不属于同一资料包")
            cur = row["parent_id"]
        return False

    @staticmethod
    def _row_to_object(row: sqlite3.Row) -> dict:
        return dict(row)

    @staticmethod
    def _row_to_evidence(row: sqlite3.Row) -> dict:
        d = dict(row)
        d["locator"] = _json_loads(d.pop("locator_json", "{}"), {})
        return d

    @staticmethod
    def _row_to_record(db: sqlite3.Connection, row: sqlite3.Row) -> dict:
        d = dict(row)
        d["content"] = _json_loads(d.pop("content_json", "{}"), {})
        d["applicability"] = _json_loads(d.pop("applicability_json", "{}"), {})
        d["evidence_ids"] = [r[0] for r in db.execute("SELECT evidence_id FROM supply_record_evidence WHERE record_id=? ORDER BY evidence_id", (d["id"],)).fetchall()]
        d["stale_evidence_ids"] = [ev["id"] for ev in db.execute(
            "SELECT e.* FROM supply_evidence e JOIN supply_record_evidence l ON l.evidence_id=e.id WHERE l.record_id=?", (d["id"],)).fetchall()
            if not evidence_anchor_current(db, ev)]
        d["evidence_needs_review"] = bool(d["stale_evidence_ids"])
        return d

    @staticmethod
    def _row_to_candidate(row: sqlite3.Row) -> dict:
        d = dict(row)
        d["proposed_content"] = _json_loads(d.pop("proposed_content_json", "{}"), {})
        d["evidence_ids"] = _json_loads(d.pop("evidence_ids_json", "[]"), [])
        return d

    def objects(self, pid: str, q: str = "", include_archived: bool = False) -> list[dict]:
        self.store.package(pid)
        with self._conn() as db:
            cond = "WHERE package_id=?" + ("" if include_archived else " AND archived=0")
            params: list[Any] = [pid]
            if q.strip():
                cond += " AND (name LIKE ? OR type_key LIKE ?)"
                like = f"%{q.strip()}%"
                params.extend([like, like])
            rows = db.execute(f"SELECT * FROM supply_objects {cond} ORDER BY created, id", params).fetchall()
            return [self._row_to_object(r) for r in rows]

    def get_object(self, oid: str) -> dict:
        with self._conn() as db:
            row = db.execute("SELECT * FROM supply_objects WHERE id=?", (oid,)).fetchone()
            if not row:
                raise KeyError("对象不存在")
            return self._row_to_object(row)

    def create_object(self, pid: str, payload: dict) -> dict:
        self.store.package(pid)
        name = str(payload.get("name", "")).strip()
        if not name or len(name) > 120:
            raise ValueError("对象名称需为1至120字")
        type_key = str(payload.get("type_key", "component") or "component").strip()[:60]
        parent_id = str(payload.get("parent_id", "") or "").strip()
        oid = uid()
        stamp = now()
        with self._conn() as db:
            db.execute("BEGIN IMMEDIATE")
            if parent_id:
                self._would_cycle(db, pid, oid, parent_id)
            db.execute(
                "INSERT INTO supply_objects(id,package_id,name,type_key,parent_id,revision,archived,created,updated) VALUES(?,?,?,?,?,1,0,?,?)",
                (oid, pid, name, type_key, parent_id, stamp, stamp),
            )
            self._history(db, pid, "object", oid, "新建对象", 0, {"name": name, "type_key": type_key, "parent_id": parent_id}, str(payload.get("author", "本机工程师")))
            row = db.execute("SELECT * FROM supply_objects WHERE id=?", (oid,)).fetchone()
        return self._row_to_object(row)

    def patch_object(self, oid: str, payload: dict) -> dict:
        rev = payload.get("revision")
        if type(rev) is not int:
            raise ValueError("缺少有效对象修订号")
        with self._conn() as db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute("SELECT * FROM supply_objects WHERE id=?", (oid,)).fetchone()
            if not old:
                raise KeyError("对象不存在")
            if old["revision"] != rev:
                raise Conflict("对象已被其他操作更新，请刷新后重试")
            name = str(payload["name"]).strip() if "name" in payload else old["name"]
            if not name or len(name) > 120:
                raise ValueError("对象名称需为1至120字")
            type_key = str(payload["type_key"]).strip()[:60] if "type_key" in payload else old["type_key"]
            parent_id = str(payload["parent_id"] or "").strip() if "parent_id" in payload else old["parent_id"]
            if parent_id and self._would_cycle(db, old["package_id"], oid, parent_id):
                raise ValueError("父子对象关系不能形成循环")
            archived = int(bool(payload["archived"])) if "archived" in payload else old["archived"]
            self._history(db, old["package_id"], "object", oid, "更新对象", rev, dict(old), str(payload.get("author", "本机工程师")))
            db.execute(
                "UPDATE supply_objects SET name=?,type_key=?,parent_id=?,archived=?,revision=revision+1,updated=? WHERE id=?",
                (name, type_key, parent_id, archived, now(), oid),
            )
            row = db.execute("SELECT * FROM supply_objects WHERE id=?", (oid,)).fetchone()
        return self._row_to_object(row)

    def evidence_list(self, pid: str, asset_id: str = "", object_id: str = "", include_archived: bool = False) -> list[dict]:
        self.store.package(pid)
        with self._conn() as db:
            cond = "WHERE package_id=?" + ("" if include_archived else " AND archived=0")
            params: list[Any] = [pid]
            if asset_id:
                cond += " AND asset_id=?"
                params.append(asset_id)
            if object_id:
                cond += " AND object_id=?"
                params.append(object_id)
            rows = db.execute(f"SELECT * FROM supply_evidence {cond} ORDER BY created, id", params).fetchall()
            return [self._row_to_evidence(r) for r in rows]

    def create_evidence(self, pid: str, payload: dict) -> dict:
        self.store.package(pid)
        with self._conn() as db:
            db.execute("BEGIN IMMEDIATE")
            return self._create_evidence(db, pid, payload)

    def _create_evidence(self, db: sqlite3.Connection, pid: str, payload: dict) -> dict:
        aid = str(payload.get("asset_id", "")).strip()
        object_id = str(payload.get("object_id", "") or "").strip()
        locator_kind = str(payload.get("locator_kind", "")).strip()
        if locator_kind not in LOCATOR_KINDS:
            raise ValueError("证据定位类型无效")
        locator = payload.get("locator")
        if locator is None:
            locator = {}
        if not isinstance(locator, dict):
            raise ValueError("证据定位参数需为对象")
        quote = str(payload.get("quote", "") or "")
        if len(quote) > 2000:
            raise ValueError("摘录引文过长")
        extraction_method = str(payload.get("extraction_method", "manual") or "manual")[:60]
        eid = uid()
        stamp = now()
        asset = db.execute("SELECT id, package_id, annotation_json FROM assets WHERE id=?", (aid,)).fetchone()
        if not asset or asset["package_id"] != pid:
            raise ValueError("证据所指文件不存在或不属于当前资料包")
        if locator_kind == "region":
            regions = _json_loads(asset["annotation_json"], {}).get("regions", [])
            region = next((r for r in regions if r.get("id") == locator.get("region_id")), None)
            if not region or not locator.get("page_id") or region.get("page_id") != locator["page_id"]:
                raise ValueError("区域未保存、已撤销或页码不匹配，请重新选择有效区域")
            locator = {**locator, "region_object_id": region.get("object_id", ""), "geometry": {k: region[k] for k in ("x", "y", "width", "height", "type", "points") if k in region}}
        if object_id:
            obj = db.execute("SELECT id, package_id FROM supply_objects WHERE id=?", (object_id,)).fetchone()
            if not obj or obj["package_id"] != pid:
                raise ValueError("证据所指对象不存在或不属于当前资料包")
        db.execute(
            "INSERT INTO supply_evidence(id,package_id,asset_id,object_id,locator_kind,locator_json,quote,extraction_method,revision,archived,created,updated) VALUES(?,?,?,?,?,?,?,?,1,0,?,?)",
            (eid, pid, aid, object_id, locator_kind, json.dumps(locator, ensure_ascii=False), quote, extraction_method, stamp, stamp),
        )
        self._history(db, pid, "evidence", eid, "新建证据定位", 0, {"asset_id": aid, "object_id": object_id, "locator_kind": locator_kind, "locator": locator}, str(payload.get("author", "本机工程师")))
        row = db.execute("SELECT * FROM supply_evidence WHERE id=?", (eid,)).fetchone()
        return self._row_to_evidence(row)

    def patch_evidence(self, eid: str, payload: dict) -> dict:
        rev = payload.get("revision")
        if type(rev) is not int:
            raise ValueError("缺少有效证据修订号")
        with self._conn() as db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute("SELECT * FROM supply_evidence WHERE id=?", (eid,)).fetchone()
            if not old:
                raise KeyError("证据记录不存在")
            if old["revision"] != rev:
                raise Conflict("证据已被修改，请刷新后重试")
            object_id = str(payload.get("object_id", old["object_id"]) or "").strip()
            if object_id:
                obj = db.execute("SELECT package_id FROM supply_objects WHERE id=?", (object_id,)).fetchone()
                if not obj or obj["package_id"] != old["package_id"]:
                    raise ValueError("不能绑定其他资料包或不存在的对象")
            quote = str(payload.get("quote", old["quote"]) or "")[:2000]
            archived = int(bool(payload["archived"])) if "archived" in payload else old["archived"]
            locator_json = old["locator_json"]
            if "locator" in payload:
                if not isinstance(payload["locator"], dict):
                    raise ValueError("定位详情格式无效")
                locator = dict(payload["locator"])
                if old["locator_kind"] == "region":
                    asset = db.execute("SELECT annotation_json FROM assets WHERE id=?", (old["asset_id"],)).fetchone()
                    region = next((r for r in _json_loads(asset["annotation_json"], {}).get("regions", []) if r.get("id") == locator.get("region_id")), None)
                    if not region or not locator.get("page_id") or region.get("page_id") != locator["page_id"]:
                        raise ValueError("区域未保存、已撤销或页码不匹配，请重新选择有效区域")
                    locator["geometry"] = {k: region[k] for k in ("type", "x", "y", "width", "height", "points") if k in region}
                    locator["region_object_id"] = region.get("object_id", "")
                locator_json = json.dumps(locator, ensure_ascii=False)
            changed = (object_id != old["object_id"] or quote != old["quote"] or archived != old["archived"]
                       or json.loads(locator_json) != json.loads(old["locator_json"]))
            if changed:
                invalidate_evidence_records(db, [eid], "依据定位、摘录或归属变化")
            self._history(db, old["package_id"], "evidence", eid, "更新证据", rev, dict(old), str(payload.get("author", "本机工程师")))
            db.execute(
                "UPDATE supply_evidence SET object_id=?,quote=?,locator_json=?,archived=?,revision=revision+1,updated=? WHERE id=?",
                (object_id, quote, locator_json, archived, now(), eid),
            )
            row = db.execute("SELECT * FROM supply_evidence WHERE id=?", (eid,)).fetchone()
        return self._row_to_evidence(row)

    def bind_region(self, aid: str, payload: dict) -> dict:
        """Atomically bind a canvas region to a SupplyObject and record region Evidence."""
        oid = str(payload.get("object_id", "")).strip()
        reg_id = str(payload.get("region_id", "")).strip()
        ann_rev = payload.get("annotation_revision")
        if not oid or not reg_id or type(ann_rev) is not int:
            raise ValueError("请提供有效对象标识、区域标识和标注修订号")
        stamp = now()
        eid = uid()
        with self._conn() as db:
            db.execute("BEGIN IMMEDIATE")
            asset = db.execute("SELECT * FROM assets WHERE id=?", (aid,)).fetchone()
            if not asset:
                raise KeyError("文件不存在")
            pid = asset["package_id"]
            if asset["revision"] != ann_rev:
                raise Conflict("文件标注修订已过期，已回滚区域绑定；请刷新后重试")
            obj = db.execute("SELECT * FROM supply_objects WHERE id=? AND package_id=?", (oid, pid)).fetchone()
            if not obj:
                raise ValueError("对象不存在或不属于同一资料包")
            ann = json.loads(asset["annotation_json"] or "{}")
            regions = ann.get("regions") or []
            target_reg = next((r for r in regions if r.get("id") == reg_id), None)
            if not target_reg:
                raise ValueError("指定的圈画区域不存在，请先保存区域后再绑定")
            if target_reg.get("object_id", "") != oid:
                affected = [r["id"] for r in db.execute("SELECT id,locator_json FROM supply_evidence WHERE asset_id=? AND locator_kind='region'", (aid,))
                            if _json_loads(r["locator_json"], {}).get("region_id") == reg_id]
                invalidate_evidence_records(db, affected, "区域对象绑定变化")
            target_reg["object_id"] = oid
            target_reg["label"] = target_reg.get("label") or obj["name"]
            db.execute(
                "UPDATE assets SET annotation_json=?,revision=revision+1,updated=? WHERE id=?",
                (json.dumps(ann, ensure_ascii=False), stamp, aid),
            )
            loc = {
                "page_id": target_reg.get("page_id", ""),
                "region_id": reg_id,
                "region_object_id": oid,
                "geometry": {k: target_reg[k] for k in ("type", "x", "y", "width", "height", "points", "label") if k in target_reg},
            }
            db.execute(
                "INSERT INTO supply_evidence(id,package_id,asset_id,object_id,locator_kind,locator_json,quote,extraction_method,revision,archived,created,updated) VALUES(?,?,?,?,?,?,?,?,1,0,?,?)",
                (eid, pid, aid, oid, "region", json.dumps(loc, ensure_ascii=False), target_reg.get("label", "")[:200], "manual_region_bind", stamp, stamp),
            )
            self._history(db, pid, "evidence", eid, "区域绑定对象", ann_rev, {"asset_id": aid, "region_id": reg_id, "object_id": oid})
            ev_row = db.execute("SELECT * FROM supply_evidence WHERE id=?", (eid,)).fetchone()
        return {"annotation": self.store.annotation(aid), "evidence": self._row_to_evidence(ev_row)}

    def records(self, pid: str, object_id: str = "", record_kind: str = "", review_state: str = "", include_archived: bool = False) -> list[dict]:
        self.store.package(pid)
        with self._conn() as db:
            cond = "WHERE package_id=?" + ("" if include_archived else " AND archived=0")
            params: list[Any] = [pid]
            if object_id:
                cond += " AND object_id=?"
                params.append(object_id)
            if record_kind:
                cond += " AND record_kind=?"
                params.append(record_kind)
            if review_state:
                cond += " AND review_state=?"
                params.append(review_state)
            rows = db.execute(f"SELECT * FROM supply_records {cond} ORDER BY updated DESC, id", params).fetchall()
            return [self._row_to_record(db, r) for r in rows]

    def create_record(self, pid: str, payload: dict) -> dict:
        self.store.package(pid)
        payload = validate_record(payload)
        with self._conn() as db:
            db.execute("BEGIN IMMEDIATE")
            if "evidence" in payload:
                if not isinstance(payload["evidence"], dict):
                    raise ValueError("evidence 必须为对象")
                ev = self._create_evidence(db, pid, payload["evidence"])
                payload["evidence_ids"] = [*payload["evidence_ids"], ev["id"]]
            return self._create_record(db, pid, payload)

    def _create_record(self, db: sqlite3.Connection, pid: str, payload: dict, action: str = "新建专业记录") -> dict:
        payload = validate_record(payload)
        record_kind = str(payload.get("record_kind", "")).strip()
        if record_kind not in RECORD_KINDS:
            raise ValueError("专业记录类型无效")
        source_kind = str(payload.get("source_kind", "engineer") or "engineer").strip()
        if source_kind not in SOURCE_KINDS:
            raise ValueError("记录来源类型无效")
        review_state = str(payload.get("review_state", "unreviewed") or "unreviewed").strip()
        if review_state not in REVIEW_STATES:
            raise ValueError("复核状态无效")
        object_id = str(payload.get("object_id", "") or "").strip()
        certainty = str(payload.get("certainty", "未知") or "未知").strip()[:60]
        author = str(payload.get("author", "本机工程师") or "本机工程师").strip()[:80]
        content = payload.get("content") if isinstance(payload.get("content"), dict) else {}
        applicability = payload.get("applicability") if isinstance(payload.get("applicability"), dict) else {}
        evidence_ids = payload.get("evidence_ids") or []
        if not isinstance(evidence_ids, list):
            raise ValueError("evidence_ids 必须为数组")
        rid = uid()
        stamp = now()
        if object_id:
            obj = db.execute("SELECT package_id,archived FROM supply_objects WHERE id=?", (object_id,)).fetchone()
            if not obj or obj["package_id"] != pid or obj["archived"]:
                raise ValueError("记录关联的对象不存在、已归档或不属于当前资料包")
        validate_record_evidence(db, pid, evidence_ids, review_state == "confirmed")
        db.execute(
            "INSERT INTO supply_records(id,package_id,object_id,record_kind,content_json,source_kind,applicability_json,certainty,review_state,author,revision,archived,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?,1,0,?,?)",
            (rid, pid, object_id, record_kind, json.dumps(content, ensure_ascii=False), source_kind, json.dumps(applicability, ensure_ascii=False), certainty, review_state, author, stamp, stamp),
        )
        for eid in dict.fromkeys(evidence_ids):
            db.execute("INSERT OR IGNORE INTO supply_record_evidence(record_id,evidence_id) VALUES(?,?)", (rid, eid))
        self._invalidate_confirmed_progress(db, evidence_ids)
        self._history(db, pid, "record", rid, action, 0, payload, author)
        row = db.execute("SELECT * FROM supply_records WHERE id=?", (rid,)).fetchone()
        return self._row_to_record(db, row)

    def patch_record(self, rid: str, payload: dict) -> dict:
        rev = payload.get("revision")
        if type(rev) is not int:
            raise ValueError("缺少有效记录修订号")
        with self._conn() as db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute("SELECT * FROM supply_records WHERE id=?", (rid,)).fetchone()
            if not old:
                raise KeyError("专业记录不存在")
            if old["revision"] != rev:
                raise Conflict("专业记录已被修改，请刷新后重试")
            validate_record({**self._row_to_record(db, old), **payload})
            pid = old["package_id"]
            if "evidence" in payload:
                if not isinstance(payload["evidence"], dict):
                    raise ValueError("evidence 必须为对象")
                ev = self._create_evidence(db, pid, payload["evidence"])
                previous_ids = [r[0] for r in db.execute("SELECT evidence_id FROM supply_record_evidence WHERE record_id=?", (rid,))]
                payload = {**payload, "evidence_ids": [*payload.get("evidence_ids", previous_ids), ev["id"]]}
            object_id = str(payload.get("object_id", old["object_id"]) or "").strip()
            if object_id:
                obj = db.execute("SELECT package_id FROM supply_objects WHERE id=?", (object_id,)).fetchone()
                if not obj or obj["package_id"] != pid:
                    raise ValueError("关联对象不属于当前资料包")
            source_kind = str(payload.get("source_kind", old["source_kind"])).strip()
            if source_kind not in SOURCE_KINDS:
                raise ValueError("记录来源类型无效")
            substantive = any(k in payload for k in ("content", "object_id", "source_kind", "applicability", "certainty", "evidence_ids"))
            review_state = "unreviewed" if substantive else str(payload.get("review_state", old["review_state"])).strip()
            if review_state not in REVIEW_STATES:
                raise ValueError("复核状态无效")
            certainty = str(payload.get("certainty", old["certainty"]) or "未知").strip()[:60]
            content_json = json.dumps(payload["content"], ensure_ascii=False) if isinstance(payload.get("content"), dict) else old["content_json"]
            app_json = json.dumps(payload["applicability"], ensure_ascii=False) if isinstance(payload.get("applicability"), dict) else old["applicability_json"]
            archived = int(bool(payload["archived"])) if "archived" in payload else old["archived"]
            author = str(payload.get("author", old["author"]) or "本机工程师").strip()[:80]
            snapshot = dict(old)
            snapshot["_correction_reason"] = str(payload.get("correction_reason", "") or "").strip()[:1000]
            snapshot["_evidence_ids"] = [r[0] for r in db.execute("SELECT evidence_id FROM supply_record_evidence WHERE record_id=? ORDER BY evidence_id", (rid,)).fetchall()]
            if not (payload.get("archived") is True and not substantive):
                validate_record_evidence(db, pid, payload.get("evidence_ids", snapshot["_evidence_ids"]), review_state == "confirmed")
            snapshot["_evidence_snapshots"] = [dict(db.execute("SELECT * FROM supply_evidence WHERE id=?", (eid,)).fetchone()) for eid in snapshot["_evidence_ids"]]
            self._history(db, pid, "record", rid, "更新专业记录", rev, snapshot, author)
            db.execute(
                "UPDATE supply_records SET object_id=?,content_json=?,source_kind=?,applicability_json=?,certainty=?,review_state=?,author=?,archived=?,revision=revision+1,updated=? WHERE id=?",
                (object_id, content_json, source_kind, app_json, certainty, review_state, author, archived, now(), rid),
            )
            if "evidence_ids" in payload:
                ev_ids = payload["evidence_ids"]
                if not isinstance(ev_ids, list):
                    raise ValueError("evidence_ids 必须为数组")
                for eid in ev_ids:
                    ev = db.execute("SELECT package_id FROM supply_evidence WHERE id=?", (eid,)).fetchone()
                    if not ev or ev["package_id"] != pid:
                        raise ValueError("证据不属于当前资料包")
                db.execute("DELETE FROM supply_record_evidence WHERE record_id=?", (rid,))
                for eid in dict.fromkeys(ev_ids):
                    db.execute("INSERT OR IGNORE INTO supply_record_evidence(record_id,evidence_id) VALUES(?,?)", (rid, eid))
            if substantive:
                self._invalidate_confirmed_progress(db, snapshot["_evidence_ids"] + (payload.get("evidence_ids") or []))
            row = db.execute("SELECT * FROM supply_records WHERE id=?", (rid,)).fetchone()
            return self._row_to_record(db, row)

    def package_progress(self, pid: str) -> dict:
        self.store.package(pid)
        with self._conn() as db:
            rows = db.execute("""SELECT a.id, a.filename, a.relative_path, a.version_number,
                coalesce(p.inventory,'pending') inventory, coalesce(p.readability,'unknown') readability,
                coalesce(p.professional,'unreviewed') professional, coalesce(p.note,'') note
                FROM assets a LEFT JOIN supply_asset_progress p ON p.asset_id=a.id
                WHERE a.package_id=? AND a.is_current_version=1 ORDER BY a.relative_path""", (pid,)).fetchall()
            items = [dict(row) for row in rows]
            return {"items": items, "counts": {"total": len(items),
                "inventory_checked": sum(r["inventory"] == "checked" for r in items),
                "readable": sum(r["readability"] == "readable" for r in items),
                "unreadable": sum(r["readability"] == "unreadable" for r in items),
                "professional_confirmed": sum(r["professional"] == "confirmed" for r in items)}}

    def asset_progress(self, aid: str) -> dict:
        asset = self.store.asset(aid)
        with self._conn() as db:
            row = db.execute("SELECT * FROM supply_asset_progress WHERE asset_id=?", (aid,)).fetchone()
            return dict(row) if row else {"asset_id": aid, "package_id": asset["package_id"], "inventory": "pending", "readability": "unknown", "professional": "unreviewed", "note": "", "revision": 0, "updated": ""}

    def patch_asset_progress(self, aid: str, payload: dict) -> dict:
        asset = self.store.asset(aid)
        rev = payload.get("revision")
        if type(rev) is not int:
            raise ValueError("缺少有效状态修订号")
        defaults = {"inventory": "pending", "readability": "unknown", "professional": "unreviewed", "note": ""}
        allowed = {"inventory": {"pending", "checked"}, "readability": {"unknown", "readable", "unreadable"}, "professional": {"unreviewed", "in_progress", "confirmed"}}
        with self._conn() as db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute("SELECT * FROM supply_asset_progress WHERE asset_id=?", (aid,)).fetchone()
            if (old["revision"] if old else 0) != rev:
                raise Conflict("资料状态已被修改，请刷新后重试")
            values = {key: str(payload.get(key, old[key] if old else default) or "").strip() for key, default in defaults.items()}
            if any(values[k] not in v for k, v in allowed.items()):
                raise ValueError("资料状态无效")
            values["note"] = values["note"][:2000]
            if old:
                self._history(db, asset["package_id"], "asset_progress", aid, "更新资料状态", rev, dict(old))
                db.execute("UPDATE supply_asset_progress SET inventory=?,readability=?,professional=?,note=?,revision=revision+1,updated=? WHERE asset_id=?", (*values.values(), now(), aid))
            else:
                db.execute("INSERT INTO supply_asset_progress(asset_id,package_id,inventory,readability,professional,note,updated) VALUES(?,?,?,?,?,?,?)", (aid, asset["package_id"], *values.values(), now()))
            return dict(db.execute("SELECT * FROM supply_asset_progress WHERE asset_id=?", (aid,)).fetchone())

    def relations(self, pid: str, include_archived: bool = False) -> list[dict]:
        self.store.package(pid)
        with self._conn() as db:
            where = "" if include_archived else " AND archived=0"
            return [self._row_to_relation(r) for r in db.execute("SELECT * FROM supply_relations WHERE package_id=?" + where + " ORDER BY created,id", (pid,)).fetchall()]

    @staticmethod
    def _row_to_relation(row: sqlite3.Row) -> dict:
        result = dict(row)
        result["evidence_ids"] = _json_loads(result.pop("evidence_ids_json", "[]"), [])
        return result

    def create_relation(self, pid: str, payload: dict) -> dict:
        self.store.package(pid)
        first = str(payload.get("from_asset_id", "")).strip()
        second = str(payload.get("to_asset_id", "")).strip()
        kind = str(payload.get("relation_kind", "")).strip()
        object_id = str(payload.get("object_id", "") or "").strip()
        evidence_ids = payload.get("evidence_ids") or []
        if not isinstance(evidence_ids, list):
            raise ValueError("证据必须为列表")
        if not first or not second or first == second:
            raise ValueError("请选择两份不同资料")
        if kind not in {"responds_to", "same_scheme_view", "reviews", "adopts", "supersedes", "related"}:
            raise ValueError("业务关系类型无效")
        rid, stamp = uid(), now()
        with self._conn() as db:
            db.execute("BEGIN IMMEDIATE")
            for aid in (first, second):
                asset = db.execute("SELECT package_id FROM assets WHERE id=?", (aid,)).fetchone()
                if not asset or asset["package_id"] != pid:
                    raise ValueError("关联资料不属于当前资料包")
            if object_id:
                obj = db.execute("SELECT package_id FROM supply_objects WHERE id=? AND archived=0", (object_id,)).fetchone()
                if not obj or obj["package_id"] != pid:
                    raise ValueError("关联对象不属于当前资料包")
            for eid in evidence_ids:
                ev = db.execute("SELECT package_id,asset_id FROM supply_evidence WHERE id=? AND archived=0", (eid,)).fetchone()
                if not ev or ev["package_id"] != pid or ev["asset_id"] not in (first, second):
                    raise ValueError("依据须属于当前关系的资料")
            db.execute("INSERT INTO supply_relations(id,package_id,from_asset_id,to_asset_id,relation_kind,object_id,evidence_ids_json,note,author,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?,?)", (rid, pid, first, second, kind, object_id, json.dumps(list(dict.fromkeys(evidence_ids))), str(payload.get("note", "") or "").strip()[:2000], str(payload.get("author", "本机工程师") or "本机工程师").strip()[:80], stamp, stamp))
            return self._row_to_relation(db.execute("SELECT * FROM supply_relations WHERE id=?", (rid,)).fetchone())

    def patch_relation(self, rid: str, payload: dict) -> dict:
        rev = payload.get("revision")
        if type(rev) is not int:
            raise ValueError("缺少有效关系修订号")
        with self._conn() as db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute("SELECT * FROM supply_relations WHERE id=?", (rid,)).fetchone()
            if not old:
                raise KeyError("业务关系不存在")
            if old["revision"] != rev:
                raise Conflict("业务关系已被修改，请刷新后重试")
            state = "unreviewed" if "note" in payload else str(payload.get("review_state", old["review_state"]))
            if state not in {"unreviewed", "confirmed"}:
                raise ValueError("确认状态无效")
            note = str(payload.get("note", old["note"]) or "").strip()[:2000]
            if "archived" in payload and not isinstance(payload["archived"], bool):
                raise ValueError("归档状态无效")
            archived = int(payload["archived"]) if "archived" in payload else old["archived"]
            author = str(payload.get("author", old["author"]) or "本机工程师").strip()[:80]
            self._history(db, old["package_id"], "relation", rid, "更新业务对应", rev, dict(old), author)
            db.execute("UPDATE supply_relations SET note=?, review_state=?, author=?, archived=?, revision=revision+1, updated=? WHERE id=?", (note, state, author, archived, now(), rid))
            return self._row_to_relation(db.execute("SELECT * FROM supply_relations WHERE id=?", (rid,)).fetchone())

    def record_history(self, rid: str) -> list[dict]:
        with self._conn() as db:
            if not db.execute("SELECT 1 FROM supply_records WHERE id=?", (rid,)).fetchone():
                raise KeyError("专业记录不存在")
            rows = db.execute("SELECT * FROM supply_history WHERE entity_kind='record' AND entity_id=? AND previous_revision > 0 ORDER BY id", (rid,)).fetchall()
            result = []
            for row in rows:
                item = dict(row)
                snapshot = _json_loads(item.pop("snapshot_json"), {})
                item["reason"] = snapshot.pop("_correction_reason", "")
                item["snapshot"] = snapshot
                result.append(item)
            return result

    @staticmethod
    def _row_to_field(row: sqlite3.Row) -> dict:
        d = dict(row)
        d["options"] = _json_loads(d.pop("options_json", "[]"), [])
        d["unit_options"] = _json_loads(d.pop("unit_options_json", "[]"), [])
        d["revision"] = d.get("revision", 1)
        return d

    def field_definitions(self, pid: str, include_archived: bool = False) -> list[dict]:
        self.store.package(pid)
        builtin = load_builtin_config()["builtin_fields"]
        with self._conn() as db:
            cond = "WHERE package_id=?" + ("" if include_archived else " AND archived=0")
            rows = [self._row_to_field(r) for r in db.execute(f"SELECT * FROM supply_field_definitions {cond} ORDER BY created, id", (pid,)).fetchall()]
        by_key = {f["key"]: {**f, "package_id": "", "revision": 1, "archived": 0} for f in builtin}
        for row in rows:
            if row["key"] in by_key and not row["archived"]:
                # Merge package extensions safely with builtin defaults
                merged = dict(by_key[row["key"]])
                merged.update({k: v for k, v in row.items() if k != "options"})
                merged["options"] = list(dict.fromkeys([*(by_key[row["key"]].get("options") or []), *(row.get("options") or [])]))
                merged["unit_options"] = list(dict.fromkeys([*(by_key[row["key"]].get("unit_options") or []), *(row.get("unit_options") or [])]))
                by_key[row["key"]] = merged
            else:
                by_key[row["id"]] = row
        result = list(by_key.values())
        return result if include_archived else [r for r in result if not r.get("archived")]

    def create_field_definition(self, pid: str, payload: dict) -> dict:
        self.store.package(pid)
        key = str(payload.get("key", "")).strip()
        label = str(payload.get("label", "")).strip()
        value_type = str(payload.get("value_type", "text") or "text").strip()
        group_name = str(payload.get("group_name", "general") or "general").strip()[:60]
        if not key or len(key) > 60:
            raise ValueError("字段标识需为1至60字符")
        if not label or len(label) > 80:
            raise ValueError("字段名称需为1至80字")
        if value_type not in FIELD_VALUE_TYPES:
            raise ValueError(f"不支持的字段类型：{value_type}")
        options = payload.get("options") or []
        unit_options = payload.get("unit_options") or []
        if not isinstance(options, list) or any(not isinstance(x, str) or not x.strip() for x in options):
            raise ValueError("选项列表必须为非空文本数组")
        if not isinstance(unit_options, list) or any(not isinstance(x, str) or not x.strip() for x in unit_options):
            raise ValueError("单位列表必须为非空文本数组")
        options = list(dict.fromkeys(x.strip()[:60] for x in options))[:200]
        unit_options = list(dict.fromkeys(x.strip()[:30] for x in unit_options))[:60]
        fid = uid()
        stamp = now()
        with self._conn() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM supply_field_definitions WHERE scope='package' AND package_id=? AND key=?", (pid, key)).fetchone():
                raise ValueError(f"本资料包已存在标识为 {key} 的字段定义")
            db.execute(
                "INSERT INTO supply_field_definitions(id,key,scope,package_id,label,value_type,options_json,unit_options_json,group_name,revision,archived,created,updated) VALUES(?,?,?,?,?,?,?,?,?,1,0,?,?)",
                (fid, key, "package", pid, label, value_type, json.dumps(options, ensure_ascii=False), json.dumps(unit_options, ensure_ascii=False), group_name, stamp, stamp),
            )
            row = db.execute("SELECT * FROM supply_field_definitions WHERE id=?", (fid,)).fetchone()
            return self._row_to_field(row)

    def patch_field_definition(self, fid: str, payload: dict) -> dict:
        rev = payload.get("revision")
        if type(rev) is not int:
            raise ValueError("缺少有效字段定义修订号")
        with self._conn() as db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute("SELECT * FROM supply_field_definitions WHERE id=?", (fid,)).fetchone()
            if not old:
                # Allow extending a built-in field cleanly inside the specified package_id
                pid = str(payload.get("package_id", "") or "").strip()
                builtin = next((f for f in load_builtin_config()["builtin_fields"] if f["id"] == fid or f["key"] == fid), None)
                if not builtin or not pid:
                    raise KeyError("字段定义不存在")
                self.store.package(pid)
                existing_pkg = db.execute("SELECT * FROM supply_field_definitions WHERE scope='package' AND package_id=? AND key=?", (pid, builtin["key"])).fetchone()
                if existing_pkg:
                    old = existing_pkg
                    fid = existing_pkg["id"]
                    if old["revision"] != rev:
                        raise Conflict("字段定义已被修改，请刷新后重试")
                else:
                    stamp = now()
                    new_id = uid()
                    add_opt = str(payload.get("add_option", "") or "").strip()[:60]
                    opts = list(dict.fromkeys([*(builtin.get("options") or []), *([add_opt] if add_opt else [])]))
                    db.execute(
                        "INSERT INTO supply_field_definitions(id,key,scope,package_id,label,value_type,options_json,unit_options_json,group_name,revision,archived,created,updated) VALUES(?,?,?,?,?,?,?,?,?,1,0,?,?)",
                        (new_id, builtin["key"], "package", pid, builtin["label"], builtin["value_type"], json.dumps(opts, ensure_ascii=False), json.dumps(builtin.get("unit_options") or [], ensure_ascii=False), builtin["group_name"], stamp, stamp),
                    )
                    row = db.execute("SELECT * FROM supply_field_definitions WHERE id=?", (new_id,)).fetchone()
                    return self._row_to_field(row)
            if old["revision"] != rev:
                raise Conflict("字段定义已被修改，请刷新后重试")
            label = str(payload.get("label", old["label"])).strip()
            if not label or len(label) > 80:
                raise ValueError("字段名称需为1至80字")
            value_type = str(payload.get("value_type", old["value_type"])).strip()
            if value_type not in FIELD_VALUE_TYPES:
                raise ValueError(f"不支持的字段类型：{value_type}")
            opts = _json_loads(old["options_json"], [])
            if "options" in payload:
                raw_opts = payload["options"]
                if not isinstance(raw_opts, list) or any(not isinstance(x, str) or not x.strip() for x in raw_opts):
                    raise ValueError("选项列表必须为非空文本数组")
                opts = list(dict.fromkeys(x.strip()[:60] for x in raw_opts))[:200]
            if payload.get("add_option"):
                opt = str(payload["add_option"]).strip()[:60]
                if not opt:
                    raise ValueError("新增选项不能为空")
                if opt not in opts:
                    opts.append(opt)
            unit_opts = _json_loads(old["unit_options_json"], [])
            if "unit_options" in payload:
                raw_units = payload["unit_options"]
                if not isinstance(raw_units, list) or any(not isinstance(x, str) or not x.strip() for x in raw_units):
                    raise ValueError("单位列表必须为非空文本数组")
                unit_opts = list(dict.fromkeys(x.strip()[:30] for x in raw_units))[:60]
            archived = int(bool(payload["archived"])) if "archived" in payload else old["archived"]
            db.execute(
                "UPDATE supply_field_definitions SET label=?,value_type=?,options_json=?,unit_options_json=?,archived=?,revision=revision+1,updated=? WHERE id=?",
                (label, value_type, json.dumps(opts, ensure_ascii=False), json.dumps(unit_opts, ensure_ascii=False), archived, now(), fid),
            )
            row = db.execute("SELECT * FROM supply_field_definitions WHERE id=?", (fid,)).fetchone()
            return self._row_to_field(row)

    def profile_overrides(self, pid: str) -> dict[str, Any]:
        self.store.package(pid)
        with self._conn() as db:
            rows = db.execute("SELECT * FROM supply_profiles WHERE package_id=?", (pid,)).fetchall()
            return {r["profile_key"]: {"id": r["id"], "revision": r["revision"], "overrides": _json_loads(r["overrides_json"], {}), "updated": r["updated"]} for r in rows}

    def patch_profile_override(self, pid: str, payload: dict) -> dict[str, Any]:
        self.store.package(pid)
        pkey = str(payload.get("profile_key", "")).strip()
        if not pkey or pkey not in load_builtin_config()["profiles"]:
            raise ValueError("任务配置名称无效")
        overrides = payload.get("overrides")
        if not isinstance(overrides, dict):
            raise ValueError("overrides 必须为对象")
        rev = payload.get("revision")
        stamp = now()
        with self._conn() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("SELECT * FROM supply_profiles WHERE package_id=? AND profile_key=?", (pid, pkey)).fetchone()
            if existing:
                if type(rev) is not int or existing["revision"] != rev:
                    raise Conflict("任务配置已被修改，请刷新后重试")
                db.execute(
                    "UPDATE supply_profiles SET overrides_json=?,revision=revision+1,updated=? WHERE id=?",
                    (json.dumps(overrides, ensure_ascii=False), stamp, existing["id"]),
                )
            else:
                db.execute(
                    "INSERT INTO supply_profiles(id,package_id,profile_key,overrides_json,revision,updated) VALUES(?,?,?,?,1,?)",
                    (uid(), pid, pkey, json.dumps(overrides, ensure_ascii=False), stamp),
                )
        return self.profile_overrides(pid)

    def asset_context(self, pid: str, aid: str = "", explicit_role: str = "", object_type_key: str = "") -> dict[str, Any]:
        pkg = self.store.package(pid)
        overrides_map = {k: v["overrides"] for k, v in self.profile_overrides(pid).items()}
        objs = self.objects(pid)
        versions = []
        capabilities: dict[str, Any] = {}
        confirmed_role = ""
        suggested_role = "generic_neutral"
        context_revision = 0
        if aid:
            asset = self.store.asset(aid)
            if asset["package_id"] != pid:
                raise ValueError("文件不属于当前资料包")
            pages = self.store.pages(aid)
            table_data = json.loads(asset.get("table_data_json") or "[]")
            model_meta = json.loads(asset.get("model_meta_json") or "{}")
            has_pdf = asset["extension"] == ".pdf" or (self.store.root / "previews" / aid / "document.pdf").is_file()
            capabilities = infer_capabilities(asset, pages, table_data, model_meta, has_pdf)
            suggested_role = propose_role(asset, pkg, capabilities)
            confirmed_role = asset.get("document_role") or ""
            context_revision = int(asset.get("context_revision") or 0)
            gid = asset.get("version_group_id") or aid
            with self._conn() as db:
                versions = [
                    dict(r)
                    for r in db.execute(
                        "SELECT id,filename,size,version_number,is_current_version,revision,checked,updated FROM assets WHERE version_group_id=? AND package_id=? ORDER BY version_number DESC,created DESC",
                        (gid, pid),
                    ).fetchall()
                ]
        profile = resolve_task_profile(
            {
                "category": pkg.get("category", ""),
                "explicit_role": explicit_role,
                "confirmed_role": confirmed_role,
                "suggested_role": suggested_role,
                "object_type_key": object_type_key,
            },
            overrides={k: v for k, v in overrides_map.items()},
        )
        return {
            "package_id": pid,
            "package_category": pkg.get("category", ""),
            "asset_id": aid,
            "capabilities": capabilities,
            "suggested_role": suggested_role,
            "role": confirmed_role or suggested_role,
            "confirmed_role": confirmed_role,
            "context_revision": context_revision,
            "role_labels": ROLE_LABELS,
            "profile": profile,
            "fields": self.field_definitions(pid),
            "objects": objs,
            "versions": versions,
        }

    def patch_asset_context(self, aid: str, payload: dict) -> dict[str, Any]:
        rev = payload.get("revision")
        if type(rev) is not int:
            raise ValueError("缺少有效上下文修订号")
        role = str(payload.get("role", "") or "").strip()
        if role and role not in load_builtin_config()["profiles"]:
            raise ValueError("指定的资料用途无效")
        with self._conn() as db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute("SELECT id, package_id, context_revision FROM assets WHERE id=?", (aid,)).fetchone()
            if not old:
                raise KeyError("文件不存在")
            if int(old["context_revision"] or 0) != rev:
                raise Conflict("文件用途上下文已被修改，请刷新后重试")
            db.execute("UPDATE assets SET document_role=?,context_revision=context_revision+1,updated=? WHERE id=?", (role, now(), aid))
        return self.asset_context(old["package_id"], aid=aid)

    def candidates(self, pid: str, state: str = "", asset_id: str = "") -> list[dict]:
        self.store.package(pid)
        with self._conn() as db:
            cond = "WHERE package_id=?"
            params: list[Any] = [pid]
            if state:
                cond += " AND state=?"
                params.append(state)
            if asset_id:
                cond += " AND asset_id=?"
                params.append(asset_id)
            rows = db.execute(f"SELECT * FROM supply_candidates {cond} ORDER BY created, id", params).fetchall()
            items = [self._row_to_candidate(r) for r in rows]
            by_id = {c["id"]: c for c in items}
            for event in db.execute(
                "SELECT entity_id,snapshot_json,created FROM supply_history "
                "WHERE package_id=? AND entity_kind='candidate' ORDER BY id", (pid,)
            ):
                if event["entity_id"] in by_id:
                    by_id[event["entity_id"]].setdefault("decisions", []).append({
                        **_json_loads(event["snapshot_json"], {}), "created": event["created"]
                    })
            return items

    def resolve_candidate(self, cid: str, payload: dict) -> dict:
        rev = payload.get("revision")
        decision = str(payload.get("decision", "")).strip()
        request_id = str(payload.get("request_id", "") or "").strip()
        if type(rev) is not int:
            raise ValueError("缺少有效候选修订号")
        if decision not in {"accepted", "rejected", "deferred"}:
            raise ValueError("候选处理动作必须为 accepted / rejected / deferred")
        stamp = now()
        with self._conn() as db:
            db.execute("BEGIN IMMEDIATE")
            cand = db.execute("SELECT * FROM supply_candidates WHERE id=?", (cid,)).fetchone()
            if not cand:
                raise KeyError("候选记录不存在")
            if request_id and cand["request_id"] == request_id and cand["state"] == decision:
                rec = None
                if cand["accepted_record_id"]:
                    rrow = db.execute("SELECT * FROM supply_records WHERE id=?", (cand["accepted_record_id"],)).fetchone()
                    rec = self._row_to_record(db, rrow) if rrow else None
                return {"candidate": self._row_to_candidate(cand), "record": rec}
            if cand["revision"] != rev:
                raise Conflict("候选状态已被更新，请刷新后重试")
            if cand["accepted_record_id"]:
                raise Conflict("候选已生成正式记录，请在原记录中更正，避免重复采纳")
            if cand["state"] == "rejected":
                raise Conflict("已拒绝的候选不能重复处理")
            reason = str(payload.get("reason") or "").strip()
            if len(reason) > 2000:
                raise ValueError("处置说明不能超过 2000 字")
            created_rec = None
            accepted_rec_id = cand["accepted_record_id"]
            if decision == "accepted":
                patch = payload.get("record_patch") if isinstance(payload.get("record_patch"), dict) else {}
                proposed = _json_loads(cand["proposed_content_json"], {})
                ev_ids = _json_loads(cand["evidence_ids_json"], [])
                if not isinstance(patch.get("content", {}), dict):
                    raise ValueError("content 必须为对象")
                content = {**proposed, **(patch.get("content") or {}), "candidate_id": cid, "raw_proposed": proposed}
                rec_kind = patch.get("record_kind", cand["proposed_kind"])
                object_id = str(patch.get("object_id", cand["object_id"]) or "").strip()
                if object_id:
                    obj = db.execute("SELECT package_id FROM supply_objects WHERE id=?", (object_id,)).fetchone()
                    if not obj or obj["package_id"] != cand["package_id"]:
                        raise ValueError("候选目标对象不属于当前资料包")
                created_rec = self._create_record(db, cand["package_id"], {
                    **patch, "object_id": object_id, "record_kind": rec_kind,
                    "content": content, "source_kind": patch.get("source_kind", "document"),
                    "certainty": patch.get("certainty", "参考"),
                    "review_state": patch.get("review_state", "unreviewed"),
                    "evidence_ids": ev_ids,
                }, "采纳系统候选")
                accepted_rec_id = created_rec["id"]
            self._history(db, cand["package_id"], "candidate", cid, "处理候选", rev,
                          {"previous_state": cand["state"], "decision": decision,
                           "reason": reason, "revision": rev + 1, "record_id": accepted_rec_id})
            db.execute(
                "UPDATE supply_candidates SET state=?,accepted_record_id=?,request_id=?,revision=revision+1,updated=? WHERE id=?",
                (decision, accepted_rec_id, request_id, stamp, cid),
            )
            crow = db.execute("SELECT * FROM supply_candidates WHERE id=?", (cid,)).fetchone()
            return {"candidate": self._row_to_candidate(crow), "record": created_rec}

    def extract_candidates_for_asset(self, aid: str) -> list[dict]:
        """Generate provenance-bound pending candidates from extracted text/tables without mutating existing decisions."""
        from processing import extract_supply_candidates

        asset = self.store.asset(aid)
        pid = asset["package_id"]
        table_data = _json_loads(asset.get("table_data_json"), [])
        extracted = extract_supply_candidates(asset, asset.get("text") or "", table_data)
        stamp = now()
        created: list[dict] = []
        with self._conn() as db:
            db.execute("BEGIN IMMEDIATE")
            for item in extracted:
                cid = hashlib.sha256(item["seed"].encode("utf-8")).hexdigest()[:32]
                if db.execute("SELECT 1 FROM supply_candidates WHERE id=?", (cid,)).fetchone():
                    continue
                ev_id = hashlib.sha256(("ev:" + item["seed"]).encode("utf-8")).hexdigest()[:32]
                if not db.execute("SELECT 1 FROM supply_evidence WHERE id=?", (ev_id,)).fetchone():
                    db.execute(
                        "INSERT INTO supply_evidence(id,package_id,asset_id,object_id,locator_kind,locator_json,quote,extraction_method,revision,archived,created,updated) VALUES(?,?,?,?,?,?,?,?,1,0,?,?)",
                        (ev_id, pid, aid, "", item["locator_kind"], json.dumps(item["locator"], ensure_ascii=False), item["quote"], item["extraction_method"], stamp, stamp),
                    )
                db.execute(
                    "INSERT INTO supply_candidates(id,package_id,asset_id,object_id,proposed_kind,proposed_content_json,evidence_ids_json,state,accepted_record_id,request_id,revision,created,updated) VALUES(?,?,?,?,?,?,?,'pending','','',1,?,?)",
                    (cid, pid, aid, "", item["proposed_kind"], json.dumps(item["proposed_content"], ensure_ascii=False), json.dumps([ev_id]), stamp, stamp),
                )
                row = db.execute("SELECT * FROM supply_candidates WHERE id=?", (cid,)).fetchone()
                created.append(self._row_to_candidate(row))
        return created

    def package_issues(self, pid: str, include_history: bool = False) -> dict[str, Any]:
        """Aggregate root comment threads (ignoring replies on resolved roots) and unconfirmed items."""
        pkg = self.store.package(pid)
        with self._conn() as db:
            rows = [
                dict(r)
                for r in db.execute(
                    "SELECT c.*, a.filename, a.relative_path, a.is_current_version, a.version_number FROM comments c "
                    "JOIN assets a ON a.id=c.asset_id WHERE c.package_id=? ORDER BY c.created, c.id",
                    (pid,),
                ).fetchall()
            ]
            by_id = {r["id"]: r for r in rows}
            replies_by_root: dict[str, list[dict]] = {}
            roots: list[dict] = []
            for r in rows:
                pid_parent = r.get("parent_id") or ""
                if pid_parent and pid_parent in by_id:
                    replies_by_root.setdefault(pid_parent, []).append(r)
                elif not pid_parent:
                    roots.append(r)

            threads: list[dict] = []
            for root in roots:
                if not include_history and root.get("is_current_version", 1) == 0:
                    continue
                reps = replies_by_root.get(root["id"], [])
                threads.append({
                    **root,
                    "reply_count": len(reps),
                    "replies": reps,
                    "jump_target": {
                        "asset_id": root["asset_id"],
                        "page_id": root.get("page_id", ""),
                        "region_id": root.get("region_id", ""),
                        "object_id": root.get("object_id", ""),
                        "record_id": root.get("record_id", ""),
                        "evidence_id": root.get("evidence_id", ""),
                    },
                })
            open_threads = [t for t in threads if t["status"] == "open"]
            cand_cond = "WHERE c.package_id=? AND c.state='pending'" + ("" if include_history else " AND a.is_current_version=1")
            pending_cands = [
                self._row_to_candidate(r)
                for r in db.execute(
                    f"SELECT c.* FROM supply_candidates c JOIN assets a ON a.id=c.asset_id {cand_cond} ORDER BY c.created",
                    (pid,),
                ).fetchall()
            ]
            unreviewed_records = db.execute(
                "SELECT count(*) FROM supply_records WHERE package_id=? AND archived=0 AND review_state='unreviewed'",
                (pid,),
            ).fetchone()[0]
        return {
            "package_id": pid,
            "missing": pkg.get("missing", ""),
            "threads": threads,
            "open_threads": open_threads,
            "open_thread_count": len(open_threads),
            "pending_candidates": pending_cands,
            "pending_candidate_count": len(pending_cands),
            "unreviewed_record_count": unreviewed_records,
        }

    def save_export_preview(self, preview: dict) -> None:
        self._export_previews[preview["preview_id"]] = preview

    def get_export_preview(self, pid: str, preview_id: str) -> dict:
        pv = self._export_previews.get(preview_id)
        if not pv or pv["package_id"] != pid:
            raise KeyError("导出预览不存在或已过期，请重新生成预览")
        return pv

    def register_export_file(self, eid: str, pid: str, preview_id: str, file_path: str, manifest: dict, expires_at: float) -> None:
        with self._conn() as db:
            db.execute(
                "INSERT INTO supply_exports(id,package_id,preview_id,file_path,manifest_summary_json,created,expires_at) VALUES(?,?,?,?,?,?,?)",
                (eid, pid, preview_id, file_path, json.dumps(manifest, ensure_ascii=False), now(), expires_at),
            )

    def get_export_record(self, eid: str) -> dict:
        with self._conn() as db:
            row = db.execute("SELECT * FROM supply_exports WHERE id=?", (eid,)).fetchone()
            if not row:
                raise KeyError("导出快照不存在")
            return dict(row)

    def list_exports(self, pid: str) -> list[dict]:
        self.store.package(pid)
        with self._conn() as db:
            rows = db.execute("SELECT id,package_id,created,expires_at,manifest_summary_json FROM supply_exports WHERE package_id=? ORDER BY rowid DESC LIMIT 50", (pid,)).fetchall()
            return [{**{k: r[k] for k in ("id", "package_id", "created", "expires_at")}, "manifest": _json_loads(r["manifest_summary_json"], {})} for r in rows]

    def preview_migration(self, source_aid: str, target_aid: str) -> dict[str, Any]:
        """Compute non-destructive migration diff between versions in the same version group."""
        src = self.store.asset(source_aid)
        dst = self.store.asset(target_aid)
        if src["package_id"] != dst["package_id"]:
            raise ValueError("仅支持同一资料包内的版本迁移")
        if (src.get("version_group_id") or src["id"]) != (dst.get("version_group_id") or dst["id"]):
            raise ValueError("仅支持同一版本族文件之间迁移标注")
        src_pages = self.store.pages(source_aid)
        dst_pages = self.store.pages(target_aid)
        page_count_changed = len(src_pages) != len(dst_pages)
        page_size_changed = any(
            i >= len(dst_pages) or (sp.get("width"), sp.get("height")) != (dst_pages[i].get("width"), dst_pages[i].get("height"))
            for i, sp in enumerate(src_pages)
        )
        src_evs = self.evidence_list(src["package_id"], asset_id=source_aid)
        dst_evs = self.evidence_list(dst["package_id"], asset_id=target_aid)
        src_ann = self.store.annotation(source_aid)
        dst_ann = self.store.annotation(target_aid)

        items: list[dict] = []
        for idx, ev in enumerate(src_evs):
            needs_recheck = ev["locator_kind"] == "region" and (page_count_changed or page_size_changed)
            items.append({
                "item_id": f"ev:{ev['id']}",
                "kind": "evidence",
                "locator_kind": ev["locator_kind"],
                "object_id": ev.get("object_id", ""),
                "quote": ev.get("quote", ""),
                "locator": ev.get("locator", {}),
                "needs_recheck": needs_recheck,
                "auto_checked": False,
                "reason": "目标版本页序或尺寸已变化，不可直接继承已检查定位" if needs_recheck else "可作为待核对草稿复制",
            })
        for r in src_ann.get("regions", []):
            if not any(i.get("locator", {}).get("region_id") == r["id"] for i in items):
                needs_recheck = page_count_changed or page_size_changed
                items.append({
                    "item_id": f"reg:{r['id']}",
                    "kind": "region",
                    "locator_kind": "region",
                    "object_id": r.get("object_id", ""),
                    "quote": r.get("label", ""),
                    "region": r,
                    "needs_recheck": needs_recheck,
                    "auto_checked": False,
                    "reason": "目标版本页序或尺寸已变化，需人工重新核对位置" if needs_recheck else "几何草稿",
                })

        with self._conn() as db:
            dst_recs = db.execute("SELECT count(*) FROM supply_records r JOIN supply_record_evidence re ON re.record_id=r.id JOIN supply_evidence e ON e.id=re.evidence_id WHERE e.asset_id=? AND r.archived=0", (target_aid,)).fetchone()[0]
        target_has_edits = dst["revision"] > 0 or bool(dst_evs) or dst_recs > 0 or bool(dst_ann.get("regions"))
        snapshot_rev = f"{dst['revision']}:{len(dst_evs)}:{dst_recs}"
        preview_id = uid()
        pv = {
            "preview_id": preview_id,
            "source_asset_id": source_aid,
            "target_asset_id": target_aid,
            "snapshot_revision": snapshot_rev,
            "target_revision": dst["revision"],
            "page_count_changed": page_count_changed,
            "page_size_changed": page_size_changed,
            "target_has_existing_edits": target_has_edits,
            "items": items,
        }
        self._migration_previews[preview_id] = pv
        return pv

    def apply_migration(self, target_aid: str, payload: dict) -> dict[str, Any]:
        """Apply human-selected migration items onto target version without overwriting target or mutating source evidence."""
        preview_id = str(payload.get("preview_id", "")).strip()
        target_rev = payload.get("target_revision")
        request_id = str(payload.get("request_id", "") or "").strip()
        selected = set(payload.get("selected_item_ids") or [])
        preserve_existing = bool(payload.get("preserve_existing", True))
        pv = self._migration_previews.get(preview_id)
        if not pv or pv["target_asset_id"] != target_aid:
            raise KeyError("迁移预览不存在或已失效，请重新生成预览")

        dst = self.store.asset(target_aid)
        dst_evs = self.evidence_list(dst["package_id"], asset_id=target_aid)
        with self._conn() as db:
            dst_recs = db.execute("SELECT count(*) FROM supply_records r JOIN supply_record_evidence re ON re.record_id=r.id JOIN supply_evidence e ON e.id=re.evidence_id WHERE e.asset_id=? AND r.archived=0", (target_aid,)).fetchone()[0]
        current_snap = f"{dst['revision']}:{len(dst_evs)}:{dst_recs}"
        if type(target_rev) is not int or dst["revision"] != target_rev or current_snap != pv["snapshot_revision"]:
            raise Conflict("生成迁移预览后目标版本已被修改，请刷新差异预览后再应用")

        # Idempotent shortcut via request_id stored in migration preview cache
        if request_id and pv.get("applied_request_id") == request_id:
            return pv["applied_result"]

        chosen_items = [it for it in pv["items"] if not selected or it["item_id"] in selected]
        src_pages = {p["id"]: i for i, p in enumerate(self.store.pages(pv["source_asset_id"]))}
        dst_pages = self.store.pages(target_aid)
        created_evidence_ids: list[str] = []
        stamp = now()
        with self._conn() as db:
            db.execute("BEGIN IMMEDIATE")
            for it in chosen_items:
                loc = dict(it.get("locator") or {})
                if it["locator_kind"] == "region" and dst_pages:
                    old_pid = loc.get("page_id") or (it.get("region") or {}).get("page_id", "")
                    pos = src_pages.get(old_pid, 0)
                    loc["page_id"] = dst_pages[min(pos, len(dst_pages) - 1)]["id"]
                eid = uid()
                db.execute(
                    "INSERT INTO supply_evidence(id,package_id,asset_id,object_id,locator_kind,locator_json,quote,extraction_method,revision,archived,created,updated) VALUES(?,?,?,?,?,?,?,?,1,0,?,?)",
                    (eid, dst["package_id"], target_aid, it.get("object_id", ""), it["locator_kind"], json.dumps(loc, ensure_ascii=False), it.get("quote", ""), "version_migration_draft", stamp, stamp),
                )
                created_evidence_ids.append(eid)
            self._history(db, dst["package_id"], "migration", target_aid, "差量迁移版本依据", dst["revision"], {"preview_id": preview_id, "preserve_existing": preserve_existing, "created_evidence_ids": created_evidence_ids})
        res = {"target_asset_id": target_aid, "migrated_count": len(created_evidence_ids), "created_evidence_ids": created_evidence_ids, "preserve_existing": preserve_existing}
        if request_id:
            pv["applied_request_id"] = request_id
            pv["applied_result"] = res
        return res

    # ---------- V0.6: Table batch candidates, batch resolve, object relations, settings & LLM candidates ----------

    def create_table_batch_candidates(self, aid: str, payload: dict) -> dict[str, Any]:
        """Batch-map rows from a parsed table sheet into pending SupplyCandidates with table_row evidence."""
        asset = self.store.asset(aid)
        pid = asset["package_id"]
        sheets = _json_loads(asset.get("table_data_json"), [])
        if not sheets:
            raise ValueError("该文件暂无可映射的结构化表格数据")
        sheet_id = str(payload.get("sheet_id", "") or "").strip()
        sheet = next((s for i, s in enumerate(sheets) if (s.get("sheet_id") or f"sheet-{i}") == sheet_id or s.get("name") == sheet_id), None) if sheet_id else sheets[0]
        if sheet is None:
            raise ValueError("指定工作表不存在，请重新选择来源工作表")
        actual_sid = sheet.get("sheet_id") or f"sheet-{sheets.index(sheet)}"
        record_kind = str(payload.get("record_kind", "property") or "property").strip()
        if record_kind not in RECORD_KINDS or record_kind == "legacy":
            raise ValueError("目标记录类型无效")
        col_map = payload.get("column_map")
        if not isinstance(col_map, dict) or not any(v not in (None, "", -1) for v in col_map.values()):
            raise ValueError("请至少配置一列字段映射")
        headers = sheet.get("headers") or []
        rows = sheet.get("rows") or []
        h_row = int(sheet.get("header_row") or 0)
        raw_indices = sheet.get("raw_row_indices") or []
        indices = payload.get("row_indices")
        if indices is not None and (not isinstance(indices, list) or not indices or
                                    any(type(i) is not int or not 0 <= i < len(rows) for i in indices)):
            raise ValueError("筛选行为空或已失效，请重新筛选")
        if payload.get("header_row", h_row) != h_row:
            raise Conflict("表头已更改，请重新核对映射")
        for column in col_map.values():
            if column not in (None, "", -1) and (not str(column).isdigit() or int(column) >= len(headers)):
                raise ValueError("来源列无效，请重新核对映射")
        selected = sorted(set(indices)) if indices is not None else list(range(len(rows)))
        auto_create_obj = bool(payload.get("auto_create_objects", True))
        if "limit" in payload:
            selected = selected[:max(0, int(payload["limit"]))]
        if len(selected) > 500:
            raise ValueError("每批最多 500 行，请先按列筛选后分批生成")
        skipped = 0

        def cell(row: list, key: str) -> str:
            idx = col_map.get(key)
            if idx in (None, "", -1):
                return ""
            try:
                ci = int(idx)
            except (TypeError, ValueError):
                return ""
            if 0 <= ci < len(row):
                return str(row[ci] if row[ci] is not None else "").strip()
            return ""

        created: list[dict] = []
        created_objects: list[dict] = []
        stamp = now()
        with self._conn() as db:
            db.execute("BEGIN IMMEDIATE")
            existing_objs = {
                r["name"].strip().lower(): r["id"]
                for r in db.execute("SELECT id,name FROM supply_objects WHERE package_id=? AND archived=0", (pid,)).fetchall()
            }
            current = db.execute("SELECT table_data_json FROM assets WHERE id=?", (aid,)).fetchone()
            if not current or current[0] != asset.get("table_data_json"):
                raise Conflict("工作表已更新，请刷新后重新核对")
            for ri in selected:
                row = rows[ri]
                if not any(str(x if x is not None else "").strip() for x in row):
                    continue
                content: dict[str, Any] = {}
                if record_kind == "property":
                    mats = [x.strip() for x in cell(row, "material").replace("、", ",").replace("，", ",").split(",") if x.strip()]
                    procs = [x.strip() for x in cell(row, "process").replace("、", ",").replace("，", ",").split(",") if x.strip()]
                    if mats:
                        content["materials"] = mats
                    if procs:
                        content["processes"] = procs
                    if cell(row, "color_name"):
                        content["color_name"] = cell(row, "color_name")
                    if cell(row, "color_code"):
                        content["color_code"] = cell(row, "color_code")
                    if cell(row, "finish_effect"):
                        content["finish_effect"] = cell(row, "finish_effect")
                    pname, pval, punit = cell(row, "param_name"), cell(row, "param_value"), cell(row, "param_unit")
                    if pname or pval:
                        content["params"] = [{"name": pname or "参数", "value": pval, "unit": punit, "condition": cell(row, "condition")}]
                        content["param_name"] = pname or "参数"
                        content["param_value"] = pval
                        content["param_unit"] = punit
                    if cell(row, "note") or cell(row, "summary"):
                        content["note"] = cell(row, "note") or cell(row, "summary")
                elif record_kind == "manufacturing_constraint":
                    content["constraint_category"] = cell(row, "constraint_category")
                    content["condition"] = cell(row, "condition")
                    content["limit_spec"] = cell(row, "limit_spec") or cell(row, "param_value")
                    content["consequence"] = cell(row, "consequence")
                    content["mitigation"] = cell(row, "mitigation")
                    content["bom_impact"] = cell(row, "bom_impact")
                    content["summary"] = cell(row, "summary") or cell(row, "note") or content["limit_spec"]
                elif record_kind == "engineering_verification":
                    content["stage"] = cell(row, "stage")
                    content["verdict"] = cell(row, "verdict")
                    content["defect_type"] = cell(row, "defect_type")
                    content["measured_value"] = cell(row, "measured_value") or cell(row, "param_value")
                    content["standard_value"] = cell(row, "standard_value")
                    content["action_plan"] = cell(row, "action_plan") or cell(row, "mitigation")
                    content["summary"] = cell(row, "summary") or cell(row, "note")
                else:
                    summary = cell(row, "summary") or cell(row, "note") or "；".join(
                        f"{headers[ci]}:{row[ci]}" for ci in range(min(len(headers), len(row))) if str(row[ci] if row[ci] is not None else "").strip()
                    )
                    content["summary"] = summary[:400]
                    if cell(row, "explanation"):
                        content["explanation"] = cell(row, "explanation")

                if record_kind != "property":
                    for key in ("param_name", "param_value", "param_unit", "condition"):
                        if cell(row, key):
                            content[key] = cell(row, key)
                if not any(content.values()):
                    skipped += 1
                    continue
                trimmed_idx = h_row + 1 + ri
                orig_idx = raw_indices[trimmed_idx] if trimmed_idx < len(raw_indices) else trimmed_idx
                line_preview = "；".join(
                    f"{headers[ci]}:{row[ci]}" for ci in range(min(len(headers), len(row))) if str(row[ci] if row[ci] is not None else "").strip()
                )[:300]
                loc = {
                    "sheet_id": actual_sid,
                    "sheet_name": sheet.get("name", ""),
                    "raw_row_index": orig_idx,
                    "header_row_index": raw_indices[h_row] if h_row < len(raw_indices) else h_row,
                    "columns": headers,
                    "column_map": col_map,
                }
                # A repeated submission must not recreate a previously decided proposal.
                source_key = [aid, actual_sid, orig_idx, h_row, record_kind, col_map, auto_create_obj]
                cid = hashlib.sha256(json.dumps(source_key, sort_keys=True).encode()).hexdigest()[:32]
                if db.execute("SELECT 1 FROM supply_candidates WHERE id=?", (cid,)).fetchone():
                    skipped += 1
                    continue
                obj_name = cell(row, "object_name")
                oid = ""
                if obj_name:
                    key_name = obj_name.lower()
                    if key_name in existing_objs:
                        oid = existing_objs[key_name]
                    elif auto_create_obj and len(obj_name) <= 120:
                        oid = uid()
                        db.execute(
                            "INSERT INTO supply_objects(id,package_id,name,type_key,parent_id,revision,archived,created,updated) VALUES(?,?,?,?,?,1,0,?,?)",
                            (oid, pid, obj_name[:120], "component", "", stamp, stamp),
                        )
                        existing_objs[key_name] = oid
                        created_objects.append({"id": oid, "name": obj_name[:120]})
                eid = uid()
                db.execute(
                    "INSERT INTO supply_evidence(id,package_id,asset_id,object_id,locator_kind,locator_json,quote,extraction_method,revision,archived,created,updated) VALUES(?,?,?,?,?,?,?,?,1,0,?,?)",
                    (eid, pid, aid, oid, "table_row", json.dumps(loc, ensure_ascii=False), f"{sheet.get('name', '')} 原第{orig_idx + 1}行：{line_preview}", "table_batch_map", stamp, stamp),
                )
                db.execute(
                    "INSERT INTO supply_candidates(id,package_id,asset_id,object_id,proposed_kind,proposed_content_json,evidence_ids_json,state,accepted_record_id,request_id,revision,created,updated) VALUES(?,?,?,?,?,?,?,'pending','','',1,?,?)",
                    (cid, pid, aid, oid, record_kind, json.dumps(content, ensure_ascii=False), json.dumps([eid]), stamp, stamp),
                )
                created.append(self._row_to_candidate(db.execute("SELECT * FROM supply_candidates WHERE id=?", (cid,)).fetchone()))
        return {"created": created, "created_count": len(created), "created_objects": created_objects, "skipped_count": skipped}

    def batch_resolve_candidates(self, pid: str, payload: dict) -> dict[str, Any]:
        """Resolve multiple pending candidates in one request (accepted / rejected / deferred)."""
        self.store.package(pid)
        ids = payload.get("candidate_ids") or []
        decision = str(payload.get("decision", "") or "").strip()
        if not isinstance(ids, list) or not ids:
            raise ValueError("请先勾选至少一条候选记录")
        if decision not in {"accepted", "rejected", "deferred"}:
            raise ValueError("批量处置动作仅支持 accepted、rejected 或 deferred")
        review_state = str(payload.get("review_state", "unreviewed") or "unreviewed").strip()
        author = str(payload.get("author", "本机工程师") or "本机工程师").strip()[:80]
        results = []
        errors = []
        with self._conn() as db:
            rev_map = {
                r["id"]: r["revision"]
                for r in db.execute("SELECT id, revision FROM supply_candidates WHERE package_id=?", (pid,)).fetchall()
            }
        revisions = payload.get("revisions", rev_map)
        if not isinstance(revisions, dict):
            raise ValueError("候选版本无效")
        for cid in dict.fromkeys(str(x).strip() for x in ids if str(x).strip()):
            try:
                if cid not in rev_map:
                    raise KeyError("候选不存在或不属于当前资料包")
                res = self.resolve_candidate(
                    cid,
                    {
                        "revision": revisions.get(cid),
                        "decision": decision,
                        "request_id": uid(),
                        "reason": payload.get("reason", ""),
                        "record_patch": {"review_state": review_state, "author": author},
                    },
                )
                results.append(res)
            except Exception as exc:
                errors.append({"candidate_id": cid, "error": str(exc)})
        return {"resolved_count": len(results), "error_count": len(errors), "results": results, "errors": errors}

    def create_llm_candidates(self, aid: str, items: list[dict[str, Any]], model_label: str = "local-llm") -> list[dict]:
        """Insert validated LLM-extracted proposals strictly as pending candidates (never mutating human records)."""
        asset = self.store.asset(aid)
        pid = asset["package_id"]
        created: list[dict] = []
        stamp = now()
        with self._conn() as db:
            db.execute("BEGIN IMMEDIATE")
            existing_objs = {
                r["name"].strip().lower(): r["id"]
                for r in db.execute("SELECT id,name FROM supply_objects WHERE package_id=? AND archived=0", (pid,)).fetchall()
            }
            for item in items:
                kind = str(item.get("record_kind", "property") or "property").strip()
                if kind not in RECORD_KINDS or kind == "legacy":
                    kind = "property"
                content = item.get("content") if isinstance(item.get("content"), dict) else {}
                if not content:
                    continue
                obj_name = str(item.get("object_name", "") or "").strip()
                oid = ""
                if obj_name:
                    key_name = obj_name.lower()
                    if key_name in existing_objs:
                        oid = existing_objs[key_name]
                    elif len(obj_name) <= 120:
                        oid = uid()
                        db.execute(
                            "INSERT INTO supply_objects(id,package_id,name,type_key,parent_id,revision,archived,created,updated) VALUES(?,?,?,?,?,1,0,?,?)",
                            (oid, pid, obj_name[:120], "component", "", stamp, stamp),
                        )
                        existing_objs[key_name] = oid
                quote = str(item.get("quote", "") or "").strip()[:300]
                eid = uid()
                db.execute(
                    "INSERT INTO supply_evidence(id,package_id,asset_id,object_id,locator_kind,locator_json,quote,extraction_method,revision,archived,created,updated) VALUES(?,?,?,?,?,?,?,?,1,0,?,?)",
                    (eid, pid, aid, oid, "text" if quote else "file", json.dumps({"model": model_label}, ensure_ascii=False), quote or asset["filename"], f"llm:{model_label[:40]}", stamp, stamp),
                )
                cid = uid()
                db.execute(
                    "INSERT INTO supply_candidates(id,package_id,asset_id,object_id,proposed_kind,proposed_content_json,evidence_ids_json,state,accepted_record_id,request_id,revision,created,updated) VALUES(?,?,?,?,?,?,?,'pending','','',1,?,?)",
                    (cid, pid, aid, oid, kind, json.dumps(content, ensure_ascii=False), json.dumps([eid]), stamp, stamp),
                )
                created.append(self._row_to_candidate(db.execute("SELECT * FROM supply_candidates WHERE id=?", (cid,)).fetchone()))
        return created

    @staticmethod
    def _row_to_object_relation(row: sqlite3.Row) -> dict:
        result = dict(row)
        result["evidence_ids"] = _json_loads(result.pop("evidence_ids_json", "[]"), [])
        return result

    def object_relations(self, pid: str, include_archived: bool = False) -> list[dict]:
        self.store.package(pid)
        with self._conn() as db:
            where = "" if include_archived else " AND archived=0"
            rows = db.execute("SELECT * FROM supply_object_relations WHERE package_id=?" + where + " ORDER BY created,id", (pid,)).fetchall()
            return [self._row_to_object_relation(r) for r in rows]

    def create_object_relation(self, pid: str, payload: dict) -> dict:
        self.store.package(pid)
        src_id = str(payload.get("source_object_id", "") or "").strip()
        dst_id = str(payload.get("target_object_id", "") or "").strip()
        rel_type = str(payload.get("relation_type", "") or "").strip()
        if not src_id or not dst_id or src_id == dst_id:
            raise ValueError("请选择两个不同的包级对象")
        if rel_type not in OBJECT_RELATION_KINDS:
            raise ValueError("对象语义关系类型无效")
        evidence_ids = payload.get("evidence_ids") or []
        if not isinstance(evidence_ids, list):
            raise ValueError("evidence_ids 必须为数组")
        note = str(payload.get("note", "") or "").strip()[:1000]
        author = str(payload.get("author", "本机工程师") or "本机工程师").strip()[:80]
        rid, stamp = uid(), now()
        with self._conn() as db:
            db.execute("BEGIN IMMEDIATE")
            for oid in (src_id, dst_id):
                obj = db.execute("SELECT package_id,archived FROM supply_objects WHERE id=?", (oid,)).fetchone()
                if not obj or obj["package_id"] != pid or obj["archived"]:
                    raise ValueError("对象不存在、已归档或不属于当前资料包")
            validate_record_evidence(db, pid, evidence_ids, False)
            db.execute(
                "INSERT INTO supply_object_relations(id,package_id,source_object_id,relation_type,target_object_id,evidence_ids_json,note,review_state,author,revision,archived,created,updated) VALUES(?,?,?,?,?,?,?,'unreviewed',?,1,0,?,?)",
                (rid, pid, src_id, rel_type, dst_id, json.dumps(list(dict.fromkeys(evidence_ids)), ensure_ascii=False), note, author, stamp, stamp),
            )
            self._history(db, pid, "object_relation", rid, "新建对象语义关系", 0, payload, author)
            row = db.execute("SELECT * FROM supply_object_relations WHERE id=?", (rid,)).fetchone()
        return self._row_to_object_relation(row)

    def patch_object_relation(self, rid: str, payload: dict) -> dict:
        rev = payload.get("revision")
        if type(rev) is not int:
            raise ValueError("缺少有效对象关系修订号")
        with self._conn() as db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute("SELECT * FROM supply_object_relations WHERE id=?", (rid,)).fetchone()
            if not old:
                raise KeyError("对象语义关系不存在")
            if old["revision"] != rev:
                raise Conflict("对象语义关系已被修改，请刷新后重试")
            rel_type = str(payload.get("relation_type", old["relation_type"]) or "").strip()
            if rel_type not in OBJECT_RELATION_KINDS:
                raise ValueError("对象语义关系类型无效")
            note = str(payload.get("note", old["note"]) or "").strip()[:1000]
            review_state = str(payload.get("review_state", old["review_state"]) or "unreviewed").strip()
            if review_state not in {"unreviewed", "confirmed"}:
                raise ValueError("复核状态无效")
            archived = int(bool(payload["archived"])) if "archived" in payload else old["archived"]
            author = str(payload.get("author", old["author"]) or "本机工程师").strip()[:80]
            self._history(db, old["package_id"], "object_relation", rid, "更新对象语义关系", rev, dict(old), author)
            db.execute(
                "UPDATE supply_object_relations SET relation_type=?,note=?,review_state=?,archived=?,revision=revision+1,updated=? WHERE id=?",
                (rel_type, note, review_state, archived, now(), rid),
            )
            row = db.execute("SELECT * FROM supply_object_relations WHERE id=?", (rid,)).fetchone()
        return self._row_to_object_relation(row)

    def get_setting(self, key: str, default: Any = None) -> Any:
        with self._conn() as db:
            row = db.execute("SELECT value_json FROM supply_settings WHERE key=?", (key,)).fetchone()
            return _json_loads(row["value_json"], default) if row else default

    def set_setting(self, key: str, value: Any) -> Any:
        stamp = now()
        with self._conn() as db:
            db.execute(
                "INSERT INTO supply_settings(key,value_json,updated) VALUES(?,?,?) ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json, updated=excluded.updated",
                (key, json.dumps(value, ensure_ascii=False), stamp),
            )
        return value
