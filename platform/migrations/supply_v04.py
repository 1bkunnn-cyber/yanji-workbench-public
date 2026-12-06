"""Idempotent, traceable V0.3 -> V0.4 supply schema setup and isolated migration."""
from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
from pathlib import Path
from typing import Any

from storage import Store, now, uid

V04_SCHEMA_VERSION = "0.4.0"

SUPPLY_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS schema_migrations (
  version TEXT PRIMARY KEY,
  applied_at TEXT NOT NULL,
  details_json TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS supply_objects (
  id TEXT PRIMARY KEY,
  package_id TEXT NOT NULL REFERENCES packages(id),
  name TEXT NOT NULL,
  type_key TEXT NOT NULL DEFAULT 'component',
  parent_id TEXT NOT NULL DEFAULT '',
  revision INTEGER NOT NULL DEFAULT 1,
  archived INTEGER NOT NULL DEFAULT 0,
  created TEXT NOT NULL,
  updated TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS supply_evidence (
  id TEXT PRIMARY KEY,
  package_id TEXT NOT NULL REFERENCES packages(id),
  asset_id TEXT NOT NULL REFERENCES assets(id),
  object_id TEXT NOT NULL DEFAULT '',
  locator_kind TEXT NOT NULL,
  locator_json TEXT NOT NULL DEFAULT '{}',
  quote TEXT NOT NULL DEFAULT '',
  extraction_method TEXT NOT NULL DEFAULT 'manual',
  revision INTEGER NOT NULL DEFAULT 1,
  archived INTEGER NOT NULL DEFAULT 0,
  created TEXT NOT NULL,
  updated TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS supply_records (
  id TEXT PRIMARY KEY,
  package_id TEXT NOT NULL REFERENCES packages(id),
  object_id TEXT NOT NULL DEFAULT '',
  record_kind TEXT NOT NULL,
  content_json TEXT NOT NULL DEFAULT '{}',
  source_kind TEXT NOT NULL DEFAULT 'engineer',
  applicability_json TEXT NOT NULL DEFAULT '{}',
  certainty TEXT NOT NULL DEFAULT '未知',
  review_state TEXT NOT NULL DEFAULT 'unreviewed',
  author TEXT NOT NULL DEFAULT '本机工程师',
  revision INTEGER NOT NULL DEFAULT 1,
  archived INTEGER NOT NULL DEFAULT 0,
  created TEXT NOT NULL,
  updated TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS supply_record_evidence (
  record_id TEXT NOT NULL REFERENCES supply_records(id),
  evidence_id TEXT NOT NULL REFERENCES supply_evidence(id),
  PRIMARY KEY(record_id, evidence_id)
);
CREATE TABLE IF NOT EXISTS supply_relations (
  id TEXT PRIMARY KEY,
  package_id TEXT NOT NULL REFERENCES packages(id),
  from_asset_id TEXT NOT NULL REFERENCES assets(id),
  to_asset_id TEXT NOT NULL REFERENCES assets(id),
  relation_kind TEXT NOT NULL,
  object_id TEXT NOT NULL DEFAULT '',
  evidence_ids_json TEXT NOT NULL DEFAULT '[]',
  note TEXT NOT NULL DEFAULT '',
  review_state TEXT NOT NULL DEFAULT 'unreviewed',
  author TEXT NOT NULL DEFAULT '本机工程师',
  revision INTEGER NOT NULL DEFAULT 1,
  archived INTEGER NOT NULL DEFAULT 0,
  created TEXT NOT NULL,
  updated TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS supply_asset_progress (
  asset_id TEXT PRIMARY KEY REFERENCES assets(id),
  package_id TEXT NOT NULL REFERENCES packages(id),
  inventory TEXT NOT NULL DEFAULT 'pending',
  readability TEXT NOT NULL DEFAULT 'unknown',
  professional TEXT NOT NULL DEFAULT 'unreviewed',
  note TEXT NOT NULL DEFAULT '',
  revision INTEGER NOT NULL DEFAULT 1,
  updated TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS supply_candidates (
  id TEXT PRIMARY KEY,
  package_id TEXT NOT NULL REFERENCES packages(id),
  asset_id TEXT NOT NULL REFERENCES assets(id),
  object_id TEXT NOT NULL DEFAULT '',
  proposed_kind TEXT NOT NULL,
  proposed_content_json TEXT NOT NULL DEFAULT '{}',
  evidence_ids_json TEXT NOT NULL DEFAULT '[]',
  state TEXT NOT NULL DEFAULT 'pending',
  accepted_record_id TEXT NOT NULL DEFAULT '',
  request_id TEXT NOT NULL DEFAULT '',
  revision INTEGER NOT NULL DEFAULT 1,
  created TEXT NOT NULL,
  updated TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS supply_history (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  package_id TEXT NOT NULL,
  entity_kind TEXT NOT NULL,
  entity_id TEXT NOT NULL,
  action TEXT NOT NULL,
  previous_revision INTEGER NOT NULL DEFAULT 0,
  snapshot_json TEXT NOT NULL DEFAULT '{}',
  author TEXT NOT NULL DEFAULT '本机工程师',
  created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS supply_field_definitions (
  id TEXT PRIMARY KEY,
  key TEXT NOT NULL,
  scope TEXT NOT NULL DEFAULT 'package',
  package_id TEXT NOT NULL DEFAULT '',
  label TEXT NOT NULL,
  value_type TEXT NOT NULL DEFAULT 'text',
  options_json TEXT NOT NULL DEFAULT '[]',
  unit_options_json TEXT NOT NULL DEFAULT '[]',
  group_name TEXT NOT NULL DEFAULT 'general',
  revision INTEGER NOT NULL DEFAULT 1,
  archived INTEGER NOT NULL DEFAULT 0,
  created TEXT NOT NULL,
  updated TEXT NOT NULL,
  UNIQUE(scope, package_id, key)
);
CREATE TABLE IF NOT EXISTS supply_profiles (
  id TEXT PRIMARY KEY,
  package_id TEXT NOT NULL REFERENCES packages(id),
  profile_key TEXT NOT NULL DEFAULT '',
  overrides_json TEXT NOT NULL DEFAULT '{}',
  revision INTEGER NOT NULL DEFAULT 1,
  updated TEXT NOT NULL,
  UNIQUE(package_id, profile_key)
);
CREATE TABLE IF NOT EXISTS supply_migration_map (
  map_key TEXT PRIMARY KEY,
  package_id TEXT NOT NULL,
  asset_id TEXT NOT NULL,
  legacy_kind TEXT NOT NULL,
  legacy_id TEXT NOT NULL,
  target_table TEXT NOT NULL,
  target_id TEXT NOT NULL,
  legacy_snapshot_json TEXT NOT NULL DEFAULT '{}',
  target_revision_at_migration INTEGER NOT NULL DEFAULT 1,
  updated TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS supply_exports (
  id TEXT PRIMARY KEY,
  package_id TEXT NOT NULL REFERENCES packages(id),
  preview_id TEXT NOT NULL DEFAULT '',
  file_path TEXT NOT NULL,
  manifest_summary_json TEXT NOT NULL DEFAULT '{}',
  created TEXT NOT NULL,
  expires_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS supply_object_relations (
  id TEXT PRIMARY KEY,
  package_id TEXT NOT NULL REFERENCES packages(id),
  source_object_id TEXT NOT NULL REFERENCES supply_objects(id),
  relation_type TEXT NOT NULL,
  target_object_id TEXT NOT NULL REFERENCES supply_objects(id),
  evidence_ids_json TEXT NOT NULL DEFAULT '[]',
  note TEXT NOT NULL DEFAULT '',
  review_state TEXT NOT NULL DEFAULT 'unreviewed',
  author TEXT NOT NULL DEFAULT '本机工程师',
  revision INTEGER NOT NULL DEFAULT 1,
  archived INTEGER NOT NULL DEFAULT 0,
  created TEXT NOT NULL,
  updated TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS supply_settings (
  key TEXT PRIMARY KEY,
  value_json TEXT NOT NULL DEFAULT '{}',
  updated TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS supply_obj_pkg ON supply_objects(package_id);
CREATE INDEX IF NOT EXISTS supply_ev_pkg_asset ON supply_evidence(package_id, asset_id);
CREATE INDEX IF NOT EXISTS supply_ev_obj ON supply_evidence(object_id);
CREATE INDEX IF NOT EXISTS supply_rec_pkg_obj ON supply_records(package_id, object_id);
CREATE INDEX IF NOT EXISTS supply_cand_pkg ON supply_candidates(package_id, state);
CREATE INDEX IF NOT EXISTS supply_obj_rel_pkg ON supply_object_relations(package_id);
"""


def ensure_supply_schema(db: sqlite3.Connection) -> None:
    db.executescript(SUPPLY_SCHEMA_SQL)
    relation_cols = {r[1] for r in db.execute("PRAGMA table_info(supply_relations)").fetchall()}
    if "object_id" not in relation_cols:
        db.execute("ALTER TABLE supply_relations ADD COLUMN object_id TEXT NOT NULL DEFAULT ''")
    if "evidence_ids_json" not in relation_cols:
        db.execute("ALTER TABLE supply_relations ADD COLUMN evidence_ids_json TEXT NOT NULL DEFAULT '[]'")
    if "archived" not in relation_cols:
        db.execute("ALTER TABLE supply_relations ADD COLUMN archived INTEGER NOT NULL DEFAULT 0")
    asset_cols = {r[1] for r in db.execute("PRAGMA table_info(assets)").fetchall()}
    if "document_role" not in asset_cols:
        db.execute("ALTER TABLE assets ADD COLUMN document_role TEXT NOT NULL DEFAULT ''")
    if "context_revision" not in asset_cols:
        db.execute("ALTER TABLE assets ADD COLUMN context_revision INTEGER NOT NULL DEFAULT 0")
    comment_cols = {r[1] for r in db.execute("PRAGMA table_info(comments)").fetchall()}
    for col in ("object_id", "record_id", "evidence_id"):
        if col not in comment_cols:
            db.execute(f"ALTER TABLE comments ADD COLUMN {col} TEXT NOT NULL DEFAULT ''")


def is_v04_migrated(db: sqlite3.Connection) -> bool:
    has_tbl = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='schema_migrations'").fetchone()
    if not has_tbl:
        return False
    return bool(db.execute("SELECT 1 FROM schema_migrations WHERE version=?", (V04_SCHEMA_VERSION,)).fetchone())


def has_legacy_annotations(db: sqlite3.Connection) -> bool:
    return bool(db.execute("SELECT 1 FROM assets WHERE revision > 0 LIMIT 1").fetchone())


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _deterministic_id(seed: str) -> str:
    return hashlib.sha256(seed.encode("utf-8")).hexdigest()[:32]


def _rewrite_path(path_str: str, src_root: Path, dst_root: Path, external_refs: list[str]) -> str:
    if not path_str:
        return ""
    p = Path(path_str)
    try:
        rel = p.resolve().relative_to(src_root.resolve())
        return str((dst_root / rel).resolve())
    except ValueError:
        external_refs.append(path_str)
        return path_str


def _copy_runtime_tree(src_root: Path, dst_root: Path) -> None:
    dst_root.mkdir(parents=True, exist_ok=True)
    for sub in ("originals", "previews", "exports"):
        s = src_root / sub
        d = dst_root / sub
        if s.is_dir():
            shutil.copytree(s, d, dirs_exist_ok=True)
    shutil.copy2(src_root / "workspace.sqlite", dst_root / "workspace.sqlite")


def _validate_target_db(db_path: Path) -> None:
    conn = sqlite3.connect(db_path)
    try:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        if not {"packages", "assets", "pages"}.issubset(tables):
            raise ValueError("目标目录存在未识别的数据库，已拒绝执行迁移")
    finally:
        conn.close()


def _migrate_db(db: sqlite3.Connection, src_root: Path, dst_root: Path, rewrite_paths: bool) -> dict[str, Any]:
    ensure_supply_schema(db)
    stamp = now()
    counts: dict[str, int] = {
        "packages": 0,
        "assets": 0,
        "objects_created": 0,
        "evidence_created": 0,
        "records_created": 0,
        "skipped_modified": 0,
        "pages_verified": 0,
        "originals_verified": 0,
    }
    hash_mismatches: list[dict] = []
    unmapped: list[dict] = []
    legacy_map: list[dict] = []
    external_refs: list[str] = []
    names_by_pkg: dict[str, dict[str, list[dict]]] = {}

    if rewrite_paths and src_root.resolve() != dst_root.resolve():
        for row in db.execute("SELECT id, storage_path FROM assets").fetchall():
            new_p = _rewrite_path(row["storage_path"], src_root, dst_root, external_refs)
            if new_p != row["storage_path"]:
                db.execute("UPDATE assets SET storage_path=? WHERE id=?", (new_p, row["id"]))
        for row in db.execute("SELECT id, preview_path FROM pages").fetchall():
            new_p = _rewrite_path(row["preview_path"], src_root, dst_root, external_refs)
            if new_p != row["preview_path"]:
                db.execute("UPDATE pages SET preview_path=? WHERE id=?", (new_p, row["id"]))

    counts["packages"] = db.execute("SELECT count(*) FROM packages").fetchone()[0]
    assets = [dict(r) for r in db.execute("SELECT * FROM assets ORDER BY package_id, created, id").fetchall()]
    counts["assets"] = len(assets)

    for a in assets:
        aid = a["id"]
        pid = a["package_id"]
        src_path = Path(a["storage_path"])
        if src_path.is_file():
            actual_hash = _sha256(src_path)
            counts["originals_verified"] += 1
            if actual_hash != a["sha256"]:
                hash_mismatches.append({"asset_id": aid, "filename": a["filename"], "expected": a["sha256"], "actual": actual_hash})
        else:
            unmapped.append({"kind": "missing_original", "asset_id": aid, "filename": a["filename"], "path": a["storage_path"]})

        pages = [dict(r) for r in db.execute("SELECT * FROM pages WHERE asset_id=? ORDER BY position", (aid,)).fetchall()]
        page_by_id = {p["id"]: p for p in pages}
        for p in pages:
            pp = Path(p["preview_path"])
            if pp.is_file():
                counts["pages_verified"] += 1
            else:
                unmapped.append({"kind": "missing_page_preview", "asset_id": aid, "page_id": p["id"], "path": p["preview_path"]})

        ann = json.loads(a["annotation_json"] or "{}")
        fields = ann.get("fields") or {}
        objects = ann.get("objects") or []
        regions = ann.get("regions") or []
        relations = ann.get("relations") or []
        checked = bool(a["checked"])
        author = ann.get("author") or "本机工程师"
        file_ev_id = _deterministic_id(f"ev-file:{pid}:{aid}")

        def mapped_row(map_key: str) -> sqlite3.Row | None:
            return db.execute("SELECT * FROM supply_migration_map WHERE map_key=?", (map_key,)).fetchone()

        def record_map(map_key: str, lkind: str, lid: str, tbl: str, tid: str, snap: Any, trev: int = 1) -> None:
            db.execute(
                "INSERT INTO supply_migration_map(map_key,package_id,asset_id,legacy_kind,legacy_id,target_table,target_id,legacy_snapshot_json,target_revision_at_migration,updated) VALUES(?,?,?,?,?,?,?,?,?,?) "
                "ON CONFLICT(map_key) DO UPDATE SET updated=excluded.updated",
                (map_key, pid, aid, lkind, lid, tbl, tid, json.dumps(snap, ensure_ascii=False), trev, stamp),
            )
            legacy_map.append({"map_key": map_key, "asset_id": aid, "legacy_kind": lkind, "target_table": tbl, "target_id": tid})

        has_any_human = bool(objects or regions or relations or any(v for v in fields.values() if v) or checked or a["revision"] > 0)
        if not has_any_human:
            continue

        # Ensure file-level fallback evidence exists for legacy records
        if not db.execute("SELECT 1 FROM supply_evidence WHERE id=?", (file_ev_id,)).fetchone():
            db.execute(
                "INSERT INTO supply_evidence(id,package_id,asset_id,object_id,locator_kind,locator_json,quote,extraction_method,revision,archived,created,updated) VALUES(?,?,?,?,?,?,?,?,1,0,?,?)",
                (file_ev_id, pid, aid, "", "file", json.dumps({"asset_id": aid, "relative_path": a["relative_path"]}, ensure_ascii=False), "", "legacy_migration", stamp, stamp),
            )
            counts["evidence_created"] += 1

        # 1. Migrate explicit legacy objects (never merging across assets/names)
        local_obj_id_to_supply: dict[str, str] = {}
        for idx, obj in enumerate(objects):
            if not isinstance(obj, dict):
                continue
            legacy_oid = str(obj.get("id") or f"slot-{idx}")
            okey = f"{pid}:{aid}:object:{legacy_oid}"
            existing_map = mapped_row(okey)
            supply_oid = existing_map["target_id"] if existing_map else _deterministic_id(okey)
            local_obj_id_to_supply[legacy_oid] = supply_oid

            obj_name = str(obj.get("name") or f"未命名对象-{idx + 1}").strip()
            names_by_pkg.setdefault(pid, {}).setdefault(obj_name, []).append({
                "supply_object_id": supply_oid,
                "asset_id": aid,
                "filename": a["filename"],
                "legacy_id": legacy_oid,
                "version_group_id": a.get("version_group_id", aid),
            })

            if existing_map:
                cur_obj = db.execute("SELECT revision FROM supply_objects WHERE id=?", (supply_oid,)).fetchone()
                if cur_obj and cur_obj["revision"] > existing_map["target_revision_at_migration"]:
                    counts["skipped_modified"] += 1
                    continue
            else:
                db.execute(
                    "INSERT INTO supply_objects(id,package_id,name,type_key,parent_id,revision,archived,created,updated) VALUES(?,?,?,?,?,1,0,?,?) "
                    "ON CONFLICT(id) DO NOTHING",
                    (supply_oid, pid, obj_name, obj.get("category") or "component", "", stamp, stamp),
                )
                counts["objects_created"] += 1
                record_map(okey, "object", legacy_oid, "supply_objects", supply_oid, obj, 1)

            # Create provenance evidences from object.evidence_refs or file fallback
            ev_ids_for_obj: list[str] = []
            for eidx, ref in enumerate(obj.get("evidence_refs") or []):
                ref_aid = ref.get("asset_id") or aid
                if not db.execute("SELECT 1 FROM assets WHERE id=? AND package_id=?", (ref_aid, pid)).fetchone():
                    unmapped.append({"kind": "cross_package_or_missing_evidence_asset", "asset_id": aid, "object_id": legacy_oid, "ref": ref})
                    continue
                ekey = f"{pid}:{aid}:obj_ev:{legacy_oid}:{eidx}"
                ev_id = _deterministic_id(ekey)
                if not db.execute("SELECT 1 FROM supply_evidence WHERE id=?", (ev_id,)).fetchone():
                    lkind = "table_row" if ref.get("row_index") is not None else ("text" if ref.get("quote") else "file")
                    db.execute(
                        "INSERT INTO supply_evidence(id,package_id,asset_id,object_id,locator_kind,locator_json,quote,extraction_method,revision,archived,created,updated) VALUES(?,?,?,?,?,?,?,?,1,0,?,?)",
                        (ev_id, pid, ref_aid, supply_oid, lkind, json.dumps({"locator": ref.get("locator", ""), "row_index": ref.get("row_index")}, ensure_ascii=False), str(ref.get("quote", ""))[:1000], "legacy_migration", stamp, stamp),
                    )
                    counts["evidence_created"] += 1
                ev_ids_for_obj.append(ev_id)
            if not ev_ids_for_obj:
                ev_ids_for_obj.append(file_ev_id)

            rkey = f"{pid}:{aid}:object_rec:{legacy_oid}"
            existing_rmap = mapped_row(rkey)
            if existing_rmap:
                cur_rec = db.execute("SELECT revision FROM supply_records WHERE id=?", (existing_rmap["target_id"],)).fetchone()
                if cur_rec and cur_rec["revision"] > existing_rmap["target_revision_at_migration"]:
                    counts["skipped_modified"] += 1
                    continue
            else:
                rec_id = _deterministic_id(rkey)
                content = {
                    "materials": obj.get("materials", []),
                    "processes": obj.get("processes", []),
                    "params": obj.get("params", []),
                    "note": obj.get("note", ""),
                    "source_row": obj.get("source_row", ""),
                    "legacy_checked": checked,
                }
                db.execute(
                    "INSERT INTO supply_records(id,package_id,object_id,record_kind,content_json,source_kind,applicability_json,certainty,review_state,author,revision,archived,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?,1,0,?,?) "
                    "ON CONFLICT(id) DO NOTHING",
                    (rec_id, pid, supply_oid, "legacy", json.dumps(content, ensure_ascii=False), "legacy_unknown", json.dumps({"legacy_checked": checked}, ensure_ascii=False), obj.get("certainty") or "未知", "legacy", author, stamp, stamp),
                )
                for eid in ev_ids_for_obj:
                    db.execute("INSERT OR IGNORE INTO supply_record_evidence(record_id,evidence_id) VALUES(?,?)", (rec_id, eid))
                counts["records_created"] += 1
                record_map(rkey, "object_record", legacy_oid, "supply_records", rec_id, obj, 1)

        # Resolve legacy parent_id references within the same asset
        for idx, obj in enumerate(objects):
            if not isinstance(obj, dict) or not obj.get("parent_id"):
                continue
            legacy_oid = str(obj.get("id") or f"slot-{idx}")
            child_sid = local_obj_id_to_supply.get(legacy_oid)
            parent_sid = local_obj_id_to_supply.get(str(obj["parent_id"]))
            if child_sid and parent_sid and child_sid != parent_sid:
                db.execute("UPDATE supply_objects SET parent_id=? WHERE id=? AND parent_id=''", (parent_sid, child_sid))
            elif child_sid:
                unmapped.append({"kind": "missing_parent_object", "asset_id": aid, "object_id": legacy_oid, "parent_id": obj["parent_id"]})

        # 2. Migrate regions as region Evidence + preserve region metadata/kansei in legacy SupplyRecord
        for idx, reg in enumerate(regions):
            if not isinstance(reg, dict):
                continue
            reg_id = str(reg.get("id") or f"reg-{idx}")
            pid_page = reg.get("page_id", "")
            if pid_page and pid_page not in page_by_id:
                unmapped.append({"kind": "dangling_region_page", "asset_id": aid, "region_id": reg_id, "page_id": pid_page})
            bound_obj = local_obj_id_to_supply.get(str(reg.get("object_id") or ""), "")
            if reg.get("object_id") and not bound_obj:
                unmapped.append({"kind": "dangling_region_object", "asset_id": aid, "region_id": reg_id, "object_id": reg.get("object_id")})

            ev_key = f"{pid}:{aid}:region_ev:{reg_id}"
            ev_id = _deterministic_id(ev_key)
            if not mapped_row(ev_key):
                loc = {"page_id": pid_page, "region_id": reg_id, "type": reg.get("type"), "label": reg.get("label", ""), "geometry": {k: reg[k] for k in ("x", "y", "width", "height", "points") if k in reg}}
                db.execute(
                    "INSERT INTO supply_evidence(id,package_id,asset_id,object_id,locator_kind,locator_json,quote,extraction_method,revision,archived,created,updated) VALUES(?,?,?,?,?,?,?,?,1,0,?,?) "
                    "ON CONFLICT(id) DO NOTHING",
                    (ev_id, pid, aid, bound_obj, "region", json.dumps(loc, ensure_ascii=False), str(reg.get("label", ""))[:200], "legacy_migration", stamp, stamp),
                )
                counts["evidence_created"] += 1
                record_map(ev_key, "region_evidence", reg_id, "supply_evidence", ev_id, reg, 1)

            reg_has_knowledge = bool(reg.get("kansei_eval") or reg.get("fields") or reg.get("params") or reg.get("materials") or reg.get("processes"))
            if reg_has_knowledge:
                rrkey = f"{pid}:{aid}:region_rec:{reg_id}"
                existing_rrm = mapped_row(rrkey)
                if not existing_rrm:
                    rrec_id = _deterministic_id(rrkey)
                    r_kind = "design_intent" if reg.get("kansei_eval") else "legacy"
                    content = {
                        "label": reg.get("label", ""),
                        "fields": reg.get("fields", {}),
                        "materials": reg.get("materials", []),
                        "processes": reg.get("processes", []),
                        "params": reg.get("params", []),
                        "kansei_eval": reg.get("kansei_eval", {}),
                        "legacy_checked": checked,
                    }
                    db.execute(
                        "INSERT INTO supply_records(id,package_id,object_id,record_kind,content_json,source_kind,applicability_json,certainty,review_state,author,revision,archived,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?,1,0,?,?) "
                        "ON CONFLICT(id) DO NOTHING",
                        (rrec_id, pid, bound_obj, r_kind, json.dumps(content, ensure_ascii=False), "legacy_unknown", json.dumps({"legacy_checked": checked}, ensure_ascii=False), reg.get("certainty") or "未知", "legacy", author, stamp, stamp),
                    )
                    db.execute("INSERT OR IGNORE INTO supply_record_evidence(record_id,evidence_id) VALUES(?,?)", (rrec_id, ev_id))
                    counts["records_created"] += 1
                    record_map(rrkey, "region_record", reg_id, "supply_records", rrec_id, reg, 1)

        # 3. Migrate file-level legacy fields & intent snapshot into review_state='legacy' record
        if any(v for v in fields.values() if v):
            fkey = f"{pid}:{aid}:file_fields"
            if not mapped_row(fkey):
                frec_id = _deterministic_id(fkey)
                fcontent = {"fields": fields, "relations": relations, "legacy_checked": checked, "asset_revision": a["revision"]}
                db.execute(
                    "INSERT INTO supply_records(id,package_id,object_id,record_kind,content_json,source_kind,applicability_json,certainty,review_state,author,revision,archived,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?,1,0,?,?) "
                    "ON CONFLICT(id) DO NOTHING",
                    (frec_id, pid, "", "legacy", json.dumps(fcontent, ensure_ascii=False), "legacy_unknown", json.dumps({"legacy_checked": checked}, ensure_ascii=False), fields.get("nature") or "未知", "legacy", author, stamp, stamp),
                )
                db.execute("INSERT OR IGNORE INTO supply_record_evidence(record_id,evidence_id) VALUES(?,?)", (frec_id, file_ev_id))
                counts["records_created"] += 1
                record_map(fkey, "file_fields", aid, "supply_records", frec_id, ann, 1)

    duplicate_names = [
        {"package_id": pid, "name": name, "occurrences": items}
        for pid, by_name in names_by_pkg.items()
        for name, items in by_name.items()
        if len(items) > 1
    ]
    summary = {
        "schema_version": V04_SCHEMA_VERSION,
        "counts": counts,
        "hash_mismatches": hash_mismatches,
        "unmapped": unmapped,
        "conflicts": {"duplicate_names": duplicate_names},
        "legacy_map": legacy_map,
        "external_readonly_paths": sorted(set(external_refs)),
    }
    db.execute(
        "INSERT INTO schema_migrations(version,applied_at,details_json) VALUES(?,?,?) "
        "ON CONFLICT(version) DO UPDATE SET applied_at=excluded.applied_at,details_json=excluded.details_json",
        (V04_SCHEMA_VERSION, stamp, json.dumps({"counts": counts, "duplicate_names": len(duplicate_names), "unmapped": len(unmapped)}, ensure_ascii=False)),
    )
    return summary


def migrate_workspace(source_root: Path, target_root: Path, dry_run: bool = True) -> dict[str, Any]:
    """Traceably migrate a V0.3 workspace directory to V0.4 in an isolated target directory."""
    src_root = Path(source_root)
    dst_root = Path(target_root)
    src_db = src_root / "workspace.sqlite"
    if not src_db.is_file():
        raise ValueError(f"源目录缺少 workspace.sqlite：{src_root}")
    if src_root.resolve() == dst_root.resolve():
        raise ValueError("源数据目录与目标隔离目录不能相同，请指定独立目标目录或先备份")
    dst_db = dst_root / "workspace.sqlite"
    is_repeat_apply = False
    if dst_db.is_file():
        _validate_target_db(dst_db)
        is_repeat_apply = True

    if dry_run:
        # Read-only copy in memory via backup into temporary connection so source_root is untouched
        src_conn = sqlite3.connect(f"file:{src_db}?mode=ro", uri=True)
        mem_conn = sqlite3.connect(":memory:")
        mem_conn.row_factory = sqlite3.Row
        try:
            src_conn.backup(mem_conn)
        finally:
            src_conn.close()
        try:
            Store(src_root)  # ensure schema helpers match only if initialized? No, avoid mutating src_root!
        except Exception:
            pass
        # Ensure legacy tables are readable; apply schema migration only on mem_conn
        try:
            report = _migrate_db(mem_conn, src_root, dst_root, rewrite_paths=False)
            report["dry_run"] = True
            return report
        finally:
            mem_conn.close()

    if not is_repeat_apply:
        _copy_runtime_tree(src_root, dst_root)
    # Initialize any missing base columns on the copied target DB safely, then run supply schema & migration
    Store(dst_root)
    conn = sqlite3.connect(dst_db)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        with conn:
            report = _migrate_db(conn, src_root, dst_root, rewrite_paths=not is_repeat_apply)
        report["dry_run"] = False
        return report
    finally:
        conn.close()
