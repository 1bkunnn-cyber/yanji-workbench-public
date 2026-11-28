"""M1 T06 domain API tests: cross-file objects, atomic region binding, cycle & legacy-overwrite guards."""
from __future__ import annotations

import io
import json

import pytest

from app import create_app
from migrations.supply_v04 import migrate_workspace


@pytest.fixture
def v04_client(tmp_path):
    app = create_app({"TESTING": True, "DATA_DIR": str(tmp_path / "data"), "SYNC_PROCESSING": True, "ENABLE_SUPPLY_V04": True})
    c = app.test_client()
    token = c.get("/api/state").get_json()["csrf_token"]
    c.environ_base["HTTP_X_WORKSPACE_TOKEN"] = token
    yield c, tmp_path / "data", app
    app.extensions["processor"].shutdown(wait=True)


def _upload(c, pid, name, data=b"hello"):
    r = c.post(f"/api/packages/{pid}/files", data={"files": (io.BytesIO(data), name), "paths": json.dumps([name])}, content_type="multipart/form-data")
    assert r.status_code == 201
    return r.get_json()["assets"][0]["id"]


def test_one_object_links_image_text_and_table(v04_client):
    c, _, _ = v04_client
    pid = c.post("/api/packages", json={"name": "对象关联包", "brand": "示例品牌", "category": "冰箱"}).get_json()["package"]["id"]
    from conftest import png

    img_aid = _upload(c, pid, "part.png", png())
    txt_aid = _upload(c, pid, "spec.txt", b"ABS")
    csv_aid = _upload(c, pid, "bom.csv", b"part,mat\nduct,ABS\n")
    page_id = c.get(f"/api/assets/{img_aid}").get_json()["pages"][0]["id"]

    # Create one package-level object
    obj = c.post(f"/api/v04/packages/{pid}/objects", json={"name": "内胆风道盖", "type_key": "component"}).get_json()["object"]
    oid = obj["id"]

    # Link text & table_row evidence to the SAME object
    ev_txt = c.post(f"/api/v04/packages/{pid}/evidence", json={"asset_id": txt_aid, "object_id": oid, "locator_kind": "text", "locator": {"page": 1}, "quote": "ABS材质"}).get_json()["evidence"]
    ev_tbl = c.post(f"/api/v04/packages/{pid}/evidence", json={"asset_id": csv_aid, "object_id": oid, "locator_kind": "table_row", "locator": {"sheet_id": "sheet-0", "raw_row_index": 1}}).get_json()["evidence"]

    # Draw region and atomically bind to same object
    ann = c.put(f"/api/v04/assets/{img_aid}/annotation", json={"revision": 0, "regions": [{"id": "r1", "page_id": page_id, "type": "rect", "x": 0.1, "y": 0.1, "width": 0.3, "height": 0.3, "label": "框"}]}).get_json()["annotation"]
    bound = c.post(f"/api/v04/assets/{img_aid}/bind-region", json={"object_id": oid, "region_id": "r1", "annotation_revision": ann["revision"]})
    assert bound.status_code == 200
    ev_img = bound.get_json()["evidence"]

    # Create a professional record citing all three evidences
    rec = c.post(
        f"/api/v04/packages/{pid}/records",
        json={"object_id": oid, "record_kind": "property", "content": {"material": "ABS", "thickness_mm": 1.4}, "certainty": "实测", "evidence_ids": [ev_txt["id"], ev_tbl["id"], ev_img["id"]]},
    )
    assert rec.status_code == 201
    evidences = c.get(f"/api/v04/packages/{pid}/evidence?object_id={oid}").get_json()["evidence"]
    assert {e["locator_kind"] for e in evidences} == {"text", "table_row", "region"}
    assert len(rec.get_json()["record"]["evidence_ids"]) == 3


def test_record_correction_keeps_history_and_rejects_stale_revision(v04_client):
    c, _, _ = v04_client
    pid = c.post('/api/packages', json={'name': '修订包'}).get_json()['package']['id']
    record = c.post(f'/api/v04/packages/{pid}/records', json={
        'record_kind': 'requirement', 'content': {'summary': '底部抽屉'},
        'source_kind': 'document', 'review_state': 'confirmed',
    }).get_json()['record']
    rid = record['id']
    changed = c.patch(f'/api/v04/records/{rid}', json={
        'revision': record['revision'], 'content': {'summary': '底部通宽'},
        'correction_reason': '核对原文',
    })
    assert changed.status_code == 200
    assert changed.get_json()['record']['review_state'] == 'unreviewed'
    history = c.get(f'/api/v04/records/{rid}/history').get_json()['history']
    assert json.loads(history[-1]['snapshot']['content_json'])['summary'] == '底部抽屉'
    assert history[-1]['reason'] == '核对原文'
    assert c.patch(f'/api/v04/records/{rid}', json={'revision': record['revision'], 'content': {'summary': '过期修改'}}).status_code == 409
    assert c.get(f'/api/v04/packages/{pid}/records').get_json()['records'][0]['content']['summary'] == '底部通宽'


def test_business_relation_is_explicit_and_package_scoped(v04_client):
    c, _, _ = v04_client
    pid = c.post('/api/packages', json={'name': '业务对应'}).get_json()['package']['id']
    other = c.post('/api/packages', json={'name': '另一个包'}).get_json()['package']['id']
    a = _upload(c, pid, 'input.txt')
    b = _upload(c, pid, 'design.txt')
    foreign = _upload(c, other, 'foreign.txt')
    obj = c.post(f'/api/v04/packages/{pid}/objects', json={'name': '门体'}).get_json()['object']['id']
    evidence = c.post(f'/api/v04/packages/{pid}/evidence', json={'asset_id': a, 'object_id': obj, 'locator_kind': 'file', 'locator': {}}).get_json()['evidence']['id']
    body = {'from_asset_id': a, 'to_asset_id': b, 'relation_kind': 'responds_to', 'note': '需确认版本', 'object_id': obj, 'evidence_ids': [evidence]}
    made = c.post(f'/api/v04/packages/{pid}/relations', json=body)
    assert made.status_code == 201
    relation = made.get_json()['relation']
    assert relation['review_state'] == 'unreviewed'
    assert relation['object_id'] == obj and relation['evidence_ids'] == [evidence]
    assert c.post(f'/api/v04/packages/{pid}/relations', json={**body, 'to_asset_id': foreign}).status_code == 400
    assert c.post(f'/api/v04/packages/{pid}/relations', json={**body, 'to_asset_id': a}).status_code == 400
    assert len(c.get(f'/api/v04/packages/{pid}/relations').get_json()['relations']) == 1
    updated = c.patch(f'/api/v04/relations/{relation["id"]}', json={'revision': 1, 'review_state': 'confirmed'})
    assert updated.get_json()['relation']['review_state'] == 'confirmed'
    assert c.patch(f'/api/v04/relations/{relation["id"]}', json={'revision': 1, 'note': '旧修改'}).status_code == 409
    assert c.patch(f'/api/v04/relations/{relation["id"]}', json={'revision': 2, 'archived': True}).status_code == 200
    assert c.get(f'/api/v04/packages/{pid}/relations').get_json()['relations'] == []
    assert c.get(f'/api/v04/packages/{pid}/relations?include_archived=1').get_json()['relations'][0]['archived'] == 1


def test_asset_progress_tracks_distinct_states_and_revision(v04_client):
    c, _, _ = v04_client
    pid = c.post('/api/packages', json={'name': '清点'}).get_json()['package']['id']
    aid = _upload(c, pid, 'source.txt')
    initial = c.get(f'/api/v04/assets/{aid}/progress').get_json()['progress']
    assert initial['readability'] == 'unknown' and initial['professional'] == 'unreviewed'
    changed = c.patch(f'/api/v04/assets/{aid}/progress', json={'revision': 0, 'inventory': 'checked', 'readability': 'readable'}).get_json()['progress']
    assert changed['professional'] == 'unreviewed'
    assert c.patch(f'/api/v04/assets/{aid}/progress', json={'revision': 0, 'professional': 'confirmed'}).status_code == 409
    assert c.get(f'/api/v04/assets/{aid}/progress').get_json()['progress'] == changed
    summary = c.get(f'/api/v04/packages/{pid}/progress').get_json()
    assert summary['counts']['total'] == 1
    assert summary['counts']['inventory_checked'] == 1
    assert summary['counts']['professional_confirmed'] == 0


def test_record_change_invalidates_confirmed_file_progress(v04_client):
    c, _, _ = v04_client
    pid = c.post('/api/packages', json={'name': '状态重核'}).get_json()['package']['id']
    aid = _upload(c, pid, 'source.txt')
    ev = c.post(f'/api/v04/packages/{pid}/evidence', json={'asset_id': aid, 'locator_kind': 'file', 'locator': {}}).get_json()['evidence']['id']
    rec = c.post(f'/api/v04/packages/{pid}/records', json={'record_kind': 'requirement', 'content': {'summary': '原文'}, 'evidence_ids': [ev]}).get_json()['record']
    c.patch(f'/api/v04/assets/{aid}/progress', json={'revision': 0, 'professional': 'confirmed'})
    c.patch(f'/api/v04/records/{rec["id"]}', json={'revision': 1, 'content': {'summary': '更正'}, 'correction_reason': '核查'})
    assert c.get(f'/api/v04/assets/{aid}/progress').get_json()['progress']['professional'] == 'in_progress'


def test_binding_is_atomic_on_revision_conflict(v04_client):
    c, _, _ = v04_client
    pid = c.post("/api/packages", json={"name": "并发绑定包"}).get_json()["package"]["id"]
    from conftest import png

    img_aid = _upload(c, pid, "p.png", png())
    page_id = c.get(f"/api/assets/{img_aid}").get_json()["pages"][0]["id"]
    oid = c.post(f"/api/v04/packages/{pid}/objects", json={"name": "瓶座"}).get_json()["object"]["id"]
    c.put(f"/api/v04/assets/{img_aid}/annotation", json={"revision": 0, "regions": [{"id": "r1", "page_id": page_id, "type": "rect", "x": 0.1, "y": 0.1, "width": 0.2, "height": 0.2, "label": "瓶座"}]})

    conflict = c.post(f"/api/v04/assets/{img_aid}/bind-region", json={"object_id": oid, "region_id": "r1", "annotation_revision": 0})
    assert conflict.status_code == 409
    assert c.get(f"/api/v04/packages/{pid}/evidence?object_id={oid}").get_json()["evidence"] == []


def test_cross_package_link_rejected_and_parent_cycle_rejected(v04_client):
    c, _, _ = v04_client
    p1 = c.post("/api/packages", json={"name": "包1"}).get_json()["package"]["id"]
    p2 = c.post("/api/packages", json={"name": "包2"}).get_json()["package"]["id"]
    a1 = _upload(c, p1, "1.txt", b"a")
    o2 = c.post(f"/api/v04/packages/{p2}/objects", json={"name": "他包对象"}).get_json()["object"]

    bad_ev = c.post(f"/api/v04/packages/{p1}/evidence", json={"asset_id": a1, "object_id": o2["id"], "locator_kind": "file", "locator": {}})
    assert bad_ev.status_code == 400

    oa = c.post(f"/api/v04/packages/{p1}/objects", json={"name": "总成"}).get_json()["object"]
    ob = c.post(f"/api/v04/packages/{p1}/objects", json={"name": "子件", "parent_id": oa["id"]}).get_json()["object"]
    cycle = c.patch(f"/api/v04/objects/{oa['id']}", json={"revision": oa["revision"], "parent_id": ob["id"]})
    assert cycle.status_code == 400


def test_legacy_client_cannot_overwrite_v04(tmp_path):
    legacy_dir = tmp_path / "legacy"
    migrated_dir = tmp_path / "migrated"
    app_old = create_app({"TESTING": True, "DATA_DIR": str(legacy_dir), "SYNC_PROCESSING": True, "ENABLE_SUPPLY_V04": False})
    co = app_old.test_client()
    co.environ_base["HTTP_X_WORKSPACE_TOKEN"] = co.get("/api/state").get_json()["csrf_token"]
    pid = co.post("/api/packages", json={"name": "迁移保护包"}).get_json()["package"]["id"]
    aid = _upload(co, pid, "spec.txt", b"material: ABS")
    co.put(f"/api/assets/{aid}/annotation", json={"revision": 0, "fields": {"part": "门板"}})
    app_old.extensions["processor"].shutdown(wait=True)

    # Attempting V0.4 writes BEFORE migration on legacy DB must return 409
    app_unmigrated = create_app({"TESTING": True, "DATA_DIR": str(legacy_dir), "SYNC_PROCESSING": True, "ENABLE_SUPPLY_V04": True})
    cu = app_unmigrated.test_client()
    cu.environ_base["HTTP_X_WORKSPACE_TOKEN"] = cu.get("/api/state").get_json()["csrf_token"]
    assert cu.post(f"/api/v04/packages/{pid}/objects", json={"name": "新对象"}).status_code == 409
    app_unmigrated.extensions["processor"].shutdown(wait=True)

    # Migrate into isolated directory, then enable V0.4: legacy write endpoint must refuse overwriting migrated asset (409)
    migrate_workspace(legacy_dir, migrated_dir, dry_run=False)
    app_new = create_app({"TESTING": True, "DATA_DIR": str(migrated_dir), "SYNC_PROCESSING": True, "ENABLE_SUPPLY_V04": True})
    cn = app_new.test_client()
    cn.environ_base["HTTP_X_WORKSPACE_TOKEN"] = cn.get("/api/state").get_json()["csrf_token"]
    blocked_legacy = cn.put(f"/api/assets/{aid}/annotation", json={"revision": 1, "fields": {"part": "旧页面覆写"}})
    assert blocked_legacy.status_code == 409
    assert cn.post(f"/api/v04/packages/{pid}/objects", json={"name": "新对象"}).status_code == 201
    app_new.extensions["processor"].shutdown(wait=True)
