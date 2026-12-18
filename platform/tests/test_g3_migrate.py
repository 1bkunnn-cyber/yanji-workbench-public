"""Real legacy DDL, isolated synthetic old and new working directories."""
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from storage import Store, now
from migrations.supply_v04 import ensure_supply_schema
from g2_admin import demo
from g2_domain import Problem
from g2_store import file_hash, Workspace
from g3_migrate import scan, apply, rollback
from test_g2_flow import Side, TASK


@pytest.fixture
def old(tmp_path):
    store = Store(tmp_path / "legacy")
    pid = store.create_package({"name": "synthetic"})["id"]
    for n in range(2):
        path = store.root / "originals" / str(n)
        path.write_text(f"part,{n}", encoding="utf8")
        item, _ = store.add_asset(pid, "part.csv", path)
    with store.connection() as db:
        ensure_supply_schema(db)
        db.execute("INSERT INTO schema_migrations(version,applied_at) VALUES('0.4.0',?)", (now(),))
        db.execute("INSERT INTO supply_objects(id,package_id,name,created,updated) VALUES('o',?,'panel',?,?)",
                   (pid, now(), now()))
        db.execute("""INSERT INTO supply_records(id,package_id,object_id,record_kind,review_state,created,updated)
                      VALUES('r',?,'o','fact','reviewed',?,?)""", (pid, now(), now()))
        db.execute("""INSERT INTO supply_evidence(id,package_id,asset_id,object_id,locator_kind,created,updated)
                      VALUES('e',?,?,'o','table_cell',?,?)""", (pid, item["id"], now(), now()))
        db.execute("INSERT INTO supply_record_evidence VALUES('r','e')")
        db.execute("""INSERT INTO supply_history(package_id,entity_kind,entity_id,action,created)
                      VALUES(?,'record','r','edit',?)""", (pid, now()))
        db.execute("""INSERT INTO supply_candidates(id,package_id,asset_id,proposed_kind,created,updated)
                      VALUES('c',?,?,'fact',?,?)""", (pid, item["id"], now(), now()))
        db.execute("UPDATE assets SET storage_path='unused-external-location'")
    demo(tmp_path)
    return store, tmp_path / "studio"


def test_migrate_and_rollback(old, tmp_path):
    source, target = old
    before = file_hash(source.db)
    report = scan(source.root)
    assert report["digest"] == before and report["issues"] == []
    for row in report["counts"].values():
        assert row["mapped"] + row["isolated"] == row["source"]
    assert not apply(source.root, target, before, True, True)["duplicate"]
    assert apply(source.root, target, before, True, True)["duplicate"]
    user = Side(target)
    user.pid = next(iter(report["projects"].values()))
    doc = user.read()
    assets = sorted(doc["assets"], key=lambda r: r["version"])
    assert len(assets) == 2 and assets[1]["previous_id"] == assets[0]["asset_id"]
    assert not doc["decisions"] and not doc["candidates"] and not doc["records"]
    by_table = {r["table"]: r for r in doc["legacy"]["entities"]}
    assert by_table["supply_records"]["refs"]["object_id"] == by_table["supply_objects"]["id"]
    assert by_table["supply_history"]["refs"]["entity_id"] == by_table["supply_records"]["id"]
    assert by_table["supply_record_evidence"]["refs"]["evidence_id"] == by_table["supply_evidence"]["id"]
    assert not by_table["supply_candidates"]["verified"]
    user.upload("new.txt", b"more")
    package = user.issue(TASK)
    assert package.is_file()
    user.client.close()
    archive = tmp_path / "archive"
    result = rollback(target, archive, True)
    assert result["reconcile"][0]["current"] == 2 and result["reconcile"][0]["packages"] == [package.stem]
    assert (archive / "inventory.dpapi").is_file() and (tmp_path / "archive.reconcile.json").is_file()
    with pytest.raises(PermissionError):
        Workspace(target)
    assert file_hash(source.db) == before and len(source.assets(next(iter(report["projects"])))) == 2


def test_guard(old):
    source, target = old
    digest = scan(source.root)["digest"]
    with pytest.raises(Problem):
        apply(source.root, target, digest, False, True)
    with pytest.raises(Problem):
        apply(source.root, target, digest, True, False)
    with pytest.raises(Problem):
        apply(source.root, target, "0"*64, True, True)
    (source.root / "originals" / "0").write_bytes(b"changed")
    assert scan(source.root)["counts"]["assets"]["isolated"] == 1
    with pytest.raises(Problem):
        apply(source.root, target, digest, True, True)
    assert not (target / "g2.sqlite").exists()


def test_unknown_or_orphan(old):
    source, target = old
    with source.connection() as db:
        db.execute("UPDATE supply_records SET object_id='absent'")
    assert scan(source.root)["counts"]["supply_records"]["isolated"] == 1
    with source.connection() as db:
        db.execute("UPDATE schema_migrations SET version='9'")
    with pytest.raises(Problem, match="未知"):
        scan(source.root)
    assert not (target / "g2.sqlite").exists()
