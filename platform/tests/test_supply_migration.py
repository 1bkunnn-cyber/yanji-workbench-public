"""M1 T05 tests: idempotent, traceable V0.3 -> V0.4 migration invariants."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from app import create_app
from conftest import png, upload_bytes
from migrations.supply_v04 import migrate_workspace
from storage import Store


def test_v04_database_gains_additive_supply_tables_without_losing_records(tmp_path):
    root = tmp_path / 'v04'
    app = create_app({'TESTING': True, 'DATA_DIR': str(root), 'SYNC_PROCESSING': True, 'ENABLE_SUPPLY_V04': True})
    c = app.test_client()
    c.environ_base['HTTP_X_WORKSPACE_TOKEN'] = c.get('/api/state').get_json()['csrf_token']
    pid = c.post('/api/packages', json={'name': '旧数据'}).get_json()['package']['id']
    rec = c.post(f'/api/v04/packages/{pid}/records', json={'record_kind': 'requirement', 'content': {'summary': '原记录'}}).get_json()['record']
    app.extensions['processor'].shutdown(wait=True)
    with sqlite3.connect(root / 'workspace.sqlite') as db:
        db.execute('DROP TABLE supply_relations')
        db.execute('DROP TABLE supply_asset_progress')
    app2 = create_app({'TESTING': True, 'DATA_DIR': str(root), 'SYNC_PROCESSING': True, 'ENABLE_SUPPLY_V04': True})
    c2 = app2.test_client()
    assert c2.get(f'/api/v04/packages/{pid}/records').get_json()['records'][0]['id'] == rec['id']
    assert c2.get(f'/api/v04/packages/{pid}/relations').get_json()['relations'] == []
    assert c2.get(f'/api/v04/packages/{pid}/progress').get_json()['counts']['total'] == 0
    app2.extensions['processor'].shutdown(wait=True)


def _seed_legacy_workspace(data_dir: Path) -> tuple[str, str, str, str]:
    app = create_app({"TESTING": True, "DATA_DIR": str(data_dir), "SYNC_PROCESSING": True, "ENABLE_SUPPLY_V04": False})
    c = app.test_client()
    token = c.get("/api/state").get_json()["csrf_token"]
    c.environ_base["HTTP_X_WORKSPACE_TOKEN"] = token
    pid = c.post("/api/packages", json={"name": "旧版测试包", "brand": "示例品牌", "category": "冰箱"}).get_json()["package"]["id"]

    # Asset 1 (V1): has fields, 4 region shapes, kansei_eval, relations, manual page, and checked=True
    a1 = upload_bytes(c, pid, "front.png", png())["id"]
    p1 = c.get(f"/api/assets/{a1}").get_json()["pages"][0]["id"]
    regions = [
        {"id": "r-rect", "page_id": p1, "type": "rect", "x": 0.1, "y": 0.1, "width": 0.3, "height": 0.3, "label": "风道盖", "object_id": "local-1", "kansei_eval": {"polarity": "加分亮点", "tags": ["科技感"], "explanation": "藏线处理干净", "perspective": "工程师自评"}},
        {"id": "r-ell", "page_id": p1, "type": "ellipse", "x": 0.5, "y": 0.2, "width": 0.2, "height": 0.2, "label": "把手"},
        {"id": "r-poly", "page_id": p1, "type": "polygon", "points": [0.1, 0.5, 0.3, 0.5, 0.2, 0.8], "label": "底脚"},
        {"id": "r-pen", "page_id": p1, "type": "pen", "points": [0.6, 0.6, 0.7, 0.65, 0.75, 0.7], "label": "光泽曲线"},
    ]
    rels = [{"id": "rel1", "from_region_id": "r-rect", "to_region_id": "r-ell", "relation_type": "包含部件"}]
    c.put(
        f"/api/assets/{a1}/annotation",
        json={
            "revision": 0,
            "fields": {"part": "门体", "intent": "克制高端"},
            "objects": [
                {"id": "local-1", "name": "内胆风道盖", "materials": ["ABS"], "processes": ["注塑成型"], "params": [{"name": "壁厚", "value": "1.2", "unit": "mm"}]},
                {"id": "", "name": "缺失ID部件"},
            ],
            "regions": regions,
            "relations": rels,
            "checked": True,
        },
    )

    # Asset 2 (V2 of same relative path): copied local-1 id + same name + dangling ref
    v2_bytes = bytearray(png()) + b"\x00v2"
    a2 = upload_bytes(c, pid, "front.png", bytes(v2_bytes))["id"]
    p2 = c.get(f"/api/assets/{a2}").get_json()["pages"][0]["id"]
    c.put(
        f"/api/assets/{a2}/annotation",
        json={
            "revision": 0,
            "fields": {"part": "门体"},
            "objects": [{"id": "local-1", "name": "内胆风道盖", "parent_id": "missing-parent"}],
            "regions": [{"id": "r-orphan", "page_id": p2, "type": "rect", "x": 0.2, "y": 0.2, "width": 0.2, "height": 0.2, "label": "孤立绑定", "object_id": "missing-obj"}],
            "checked": False,
        },
    )
    app.extensions["processor"].shutdown(wait=True)
    return pid, a1, a2, p1


def test_dry_run_apply_idempotency_and_post_migration_protection(tmp_path):
    src = tmp_path / "src_data"
    dst = tmp_path / "dst_data"
    pid, a1, a2, _ = _seed_legacy_workspace(src)

    # Same directory must be rejected
    with pytest.raises(ValueError):
        migrate_workspace(src, src, dry_run=False)

    # Unrecognized SQLite target rejected
    bad_dst = tmp_path / "bad_dst"
    bad_dst.mkdir()
    sqlite3.connect(bad_dst / "workspace.sqlite").close()
    with pytest.raises(ValueError):
        migrate_workspace(src, bad_dst, dry_run=True)

    # Dry run does not mutate src or create dst
    dry = migrate_workspace(src, dst, dry_run=True)
    assert dry["dry_run"] is True
    assert not dst.exists()
    assert dry["hash_mismatches"] == []
    assert dry["counts"]["objects_created"] == 3  # local-1(a1), slot-1(a1), local-1(a2) — NOT merged by name or id!
    assert len(dry["conflicts"]["duplicate_names"]) == 1
    assert any(u["kind"] == "missing_parent_object" for u in dry["unmapped"])
    assert any(u["kind"] == "dangling_region_object" for u in dry["unmapped"])

    # Real apply into isolated target
    applied = migrate_workspace(src, dst, dry_run=False)
    assert applied["dry_run"] is False
    assert applied["hash_mismatches"] == []
    assert applied["counts"]["objects_created"] == 3

    conn = sqlite3.connect(dst / "workspace.sqlite")
    conn.row_factory = sqlite3.Row
    objs = conn.execute("SELECT * FROM supply_objects WHERE package_id=?", (pid,)).fetchall()
    assert len(objs) == 3
    recs = conn.execute("SELECT * FROM supply_records WHERE package_id=?", (pid,)).fetchall()
    # Legacy records must preserve review_state='legacy' rather than forging confirmed fields
    assert all(r["review_state"] == "legacy" for r in recs)
    # Paths copied inside dst root
    asset_row = conn.execute("SELECT storage_path FROM assets WHERE id=?", (a1,)).fetchone()
    assert str(dst.resolve()) in str(Path(asset_row["storage_path"]).resolve())

    # Simulate post-migration edit on first SupplyObject (revision -> 2)
    conn.execute("UPDATE supply_objects SET name='人工修正后风道盖', revision=2 WHERE id=?", (objs[0]["id"],))
    conn.commit()
    conn.close()

    # Re-running migration must be idempotent and MUST NOT overwrite edited object!
    repeat = migrate_workspace(src, dst, dry_run=False)
    assert repeat["counts"]["objects_created"] == 0
    assert repeat["counts"]["skipped_modified"] >= 1
    conn2 = sqlite3.connect(dst / "workspace.sqlite")
    assert conn2.execute("SELECT name FROM supply_objects WHERE id=?", (objs[0]["id"],)).fetchone()[0] == "人工修正后风道盖"
    conn2.close()
