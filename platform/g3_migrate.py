"""M01: import a frozen 0.6.3 backup without invoking the old write-on-open store."""
import argparse
from contextlib import closing
from collections import defaultdict
import json
from pathlib import Path
import sqlite3
import stat
from uuid import uuid5, NAMESPACE_URL

from g2_backup import _local, _separate, _stopped, _locked_backup, _write
from g2_domain import new_project, add_file, require, Problem
from g2_store import Workspace, encode, file_hash

TABLES = ("packages", "assets", "pages", "comments", "tag_definitions",
          "supply_objects", "supply_evidence", "supply_records", "supply_record_evidence",
          "supply_relations", "supply_object_relations", "supply_candidates",
          "supply_asset_progress", "supply_history", "supply_profiles",
          "supply_field_definitions", "supply_migration_map", "supply_exports")
LINKS = {"object_id": "supply_objects", "source_object_id": "supply_objects",
         "target_object_id": "supply_objects", "asset_id": "assets", "from_asset_id": "assets",
         "to_asset_id": "assets", "supersedes_asset_id": "assets", "record_id": "supply_records",
         "accepted_record_id": "supply_records", "evidence_id": "supply_evidence", "page_id": "pages"}


def plain(path):
    require(not (getattr(path.lstat(), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)
            and not path.is_symlink(), "SCOPE", "旧备份不能包含链接")
    return path


def frozen(source):
    db = plain(source / "workspace.sqlite")
    require(db.is_file() and plain(source / "originals").is_dir())
    require(not any((source / ("workspace.sqlite" + suffix)).exists()
                    for suffix in ("-wal", "-journal", "-shm")), "BUSY", "请先停写并生成完整旧库备份")
    return db


def read_tables(path):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        require(db.execute("PRAGMA integrity_check").fetchall() == [("ok",)])
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        require(set(TABLES).union({"schema_migrations"}) <= tables and
                db.execute("SELECT version FROM schema_migrations").fetchall() == [("0.4.0",)]
                and {"version_group_id", "version_number", "supersedes_asset_id", "is_current_version",
                     "review_note"} <= {r[1] for r in db.execute("PRAGMA table_info(assets)")},
                "UNSUPPORTED", "旧版结构或迁移标记未知")
        archive = {name: db.execute(f"SELECT count(*) FROM {name}").fetchone()[0]
                   for name in ("schema_migrations", "category_templates", "events", "supply_settings")}
        db.row_factory = sqlite3.Row
        return {name: [dict(row) for row in db.execute(f"SELECT * FROM {name} ORDER BY rowid")]
                for name in TABLES}, archive


def version_errors(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[row["package_id"], row["version_group_id"]].append(row)
    bad = set()
    for (_, group), versions in groups.items():
        versions.sort(key=lambda r: r["version_number"])
        if not group or sum(r["is_current_version"] for r in versions) != 1:
            bad.update(r["id"] for r in versions)
        for i, row in enumerate(versions):
            if (row["version_number"] != i + 1 or
                    row["supersedes_asset_id"] != (versions[i-1]["id"] if i else "")):
                bad.add(row["id"])
    return bad


def _plan(source, synthetic):
    db = frozen(source)
    digest = file_hash(db)
    tables, archive = read_tables(db)
    ambiguous = version_errors(tables["assets"])
    files = {}
    for path in (source / "originals").rglob("*"):
        if plain(path).is_file():
            files[file_hash(path)] = path
    counts = {name: dict(source=len(rows), mapped=0, isolated=0) for name, rows in tables.items()}
    report = dict(digest=digest, schema="0.4.0", counts=counts, issues=[], projects={},
                  retained_in_source=archive, pending_background=[], splits=[])
    docs, index, entries = {}, {}, []
    for table, rows in tables.items():
        for row in rows:
            key = row.get("id", row.get("map_key", row.get("asset_id")))
            if table == "supply_record_evidence":
                key = [row["record_id"], row["evidence_id"]]
            if table == "packages":
                pid = key
            elif table == "pages":
                pid = index.get(("assets", row["asset_id"]), (None,))[0]
            elif table == "supply_record_evidence":
                pid = index.get(("supply_records", row["record_id"]), (None,))[0]
            else:
                pid = row["package_id"]
            ident = str(uuid5(NAMESPACE_URL, encode([digest, table, pid, key])))
            index[table, encode(key) if isinstance(key, list) else key] = (pid, ident)
            entries.append((table, row, key, pid, ident))
            if table == "packages":
                doc = new_project(dict(label=row["name"], category=row["category"],
                                       nature="synthetic" if synthetic else "unknown",
                                       background="旧版资料，背景待核对", instruction="请重新核对旧版依据"))
                doc.update(project_id=ident, legacy=dict(digest=digest, entities=[]))
                report["projects"][pid] = ident
                if not row["notes"].strip():
                    report["pending_background"].append(pid)
                docs[pid] = doc

    for table, row, key, pid, ident in entries:
        refs, errors = {}, []
        if pid not in docs:
            errors.append("未归属项目")
        links = dict(LINKS)
        if table in ("comments", "supply_objects"):
            links["parent_id"] = table
        if table == "supply_history":
            dest = {"object": "supply_objects", "record": "supply_records", "relation": "supply_relations",
                    "object_relation": "supply_object_relations", "evidence": "supply_evidence",
                    "candidate": "supply_candidates", "asset_progress": "assets", "migration": "assets"}
            if row["entity_kind"] in dest:
                links["entity_id"] = dest[row["entity_kind"]]
        for field, target in links.items():
            if row.get(field):
                owner, target_id = index.get((target, row[field]), (None, None))
                if owner != pid or not target_id:
                    errors.append(field)
                else:
                    refs[field] = target_id
        for field in row:
            if field.endswith("_json"):
                try:
                    value = json.loads(row[field])
                    if field == "evidence_ids_json":
                        if not isinstance(value, list):
                            raise ValueError()
                        refs[field] = []
                        for eid in value:
                            owner, target_id = index["supply_evidence", eid]
                            if owner != pid:
                                raise ValueError()
                            refs[field].append(target_id)
                except (ValueError, TypeError, KeyError):
                    errors.append(field)
        if table == "assets":
            if key in ambiguous:
                errors.append("资料版本链不唯一")
            path = files.get(row["sha256"])
            if not path or path.stat().st_size != row["size"]:
                errors.append("原件缺失或摘要不符")
        if errors:
            report["issues"].append(dict(table=table, source=key, fields=errors))
            counts[table]["isolated"] += 1
            continue
        doc = docs[pid]
        # Keep old author, judgements and unconverted locators in a private annex only.
        data = {k: v for k, v in row.items() if k not in ("storage_path", "preview_path", "file_path")}
        doc["legacy"]["entities"].append(dict(table=table, source=key, id=ident, refs=refs,
                                                data=data, verified=False))
        if table == "assets":
            add_file(doc, row["filename"], row["sha256"])
            doc["assets"][-1].update(asset_id=ident, version=str(row["version_number"]),
                                     previous_id=refs.get("supersedes_asset_id"))
        counts[table]["mapped"] += 1
    require(file_hash(frozen(source)) == digest, "STALE")
    return report, docs, files


def scan(source):
    return _plan(_local(source), False)[0]


def apply(source, studio, digest, approve=False, synthetic=False):
    source, studio = _local(source), _local(studio)
    _separate(source, studio)
    require(approve is True, "SCOPE")
    report, docs, files = _plan(source, synthetic)
    require(digest == report["digest"] and docs and not report["issues"], "CONFLICT",
            "源摘要不一致、空库或存在隔离项，请检查试迁清单")
    with _stopped(studio) as user:
        require(user.role == "studio" and (synthetic or user.policy["allow_real"]), "SCOPE")
        service = Workspace(studio)
        with closing(service.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("SELECT id, body FROM projects").fetchall()
            if existing:
                migrated = {pid for pid, body in existing
                            if json.loads(body).get("legacy", {}).get("digest") == digest}
                require(migrated == set(report["projects"].values()), "CONFLICT")
                return dict(report, duplicate=True)
            for doc in docs.values():
                for asset in doc["assets"]:
                    sha = asset["sha256"]
                    service.save_blob(files[sha], sha)
                data = encode(doc)
                pid = doc["project_id"]
                db.execute("INSERT INTO projects VALUES (?,?,?,?)", (pid, 1, doc["project"]["name"], data))
                db.execute("INSERT INTO revisions VALUES (?,?,?)", (pid, 1, data))
            require(file_hash(frozen(source)) == digest, "STALE")
            user.check(studio)
    return dict(report, duplicate=False)


def rollback(studio, backup, approve=False):
    studio, backup = _local(studio), _local(backup)
    _separate(studio, backup)
    require(approve is True, "SCOPE")
    with _stopped(studio) as user:
        require(user.role == "studio", "SCOPE")
        with closing(sqlite3.connect((studio / "g2.sqlite").as_uri() + "?mode=ro", uri=True)) as db:
            docs = [json.loads(row[0]) for row in db.execute("SELECT body FROM projects")]
        require(any("legacy" in doc for doc in docs), "SCOPE")
        changes = [dict(project_id=d["project_id"], base=int("legacy" in d),
                        current=d["snapshot_revision"], packages=[h["package_id"] for h in d["history"]],
                        receipts=[r["receipt_id"] for r in d["inbox"]]) for d in docs]
        result = _locked_backup(studio, backup, user)
        _write(backup.with_name(backup.name + ".reconcile.json"), encode(changes).encode())
        user.check(studio)
        _write(studio / "revoked", b"migration-rollback")
    return dict(backup=result, reconcile=changes)


def main():
    parser = argparse.ArgumentParser(description="只读试迁冻结的 v0.6.3 工作区备份")
    actions = parser.add_subparsers(dest="action", required=True)
    for name in ("scan", "apply", "rollback"):
        cmd = actions.add_parser(name)
        if name != "rollback":
            cmd.add_argument("source", type=Path)
        if name != "scan":
            cmd.add_argument("studio", type=Path)
            cmd.add_argument("--approve", action="store_true")
        if name == "apply":
            cmd.add_argument("--digest", required=True)
            cmd.add_argument("--synthetic", action="store_true")
        if name == "rollback":
            cmd.add_argument("backup", type=Path)
    args = vars(parser.parse_args())
    action = args.pop("action")
    try:
        print(encode(globals()[action](**args)))
    except Problem as exc:
        parser.exit(1, exc.message + "\n")
    except Exception:
        parser.exit(1, "无法验证工作区，请检查版本、快照、权限及存储。\n")


if __name__ == "__main__":
    main()
