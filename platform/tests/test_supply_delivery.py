"""M4 T10 tests: version diff migration, snapshot revision conflicts, finite dependency closure, and 24h export TTL."""
from __future__ import annotations

import io
import json
import time
import zipfile

import pytest

from app import create_app


@pytest.fixture
def v04_client(tmp_path):
    app = create_app({"TESTING": True, "DATA_DIR": str(tmp_path / "data"), "SYNC_PROCESSING": True, "ENABLE_SUPPLY_V04": True})
    c = app.test_client()
    c.environ_base["HTTP_X_WORKSPACE_TOKEN"] = c.get("/api/state").get_json()["csrf_token"]
    yield c, tmp_path / "data"
    app.extensions["processor"].shutdown(wait=True)


def _upload(c, pid, name, data):
    r = c.post(f"/api/packages/{pid}/files", data={"files": (io.BytesIO(data), name), "paths": json.dumps([name])}, content_type="multipart/form-data")
    assert r.status_code == 201
    return r.get_json()["assets"][0]["id"]


def test_export_includes_record_correction_history(v04_client):
    c, _ = v04_client
    pid = c.post('/api/packages', json={'name': '更正交付'}).get_json()['package']['id']
    rec = c.post(f'/api/v04/packages/{pid}/records', json={'record_kind': 'requirement', 'content': {'summary': '旧值'}}).get_json()['record']
    c.patch(f'/api/v04/records/{rec["id"]}', json={'revision': rec['revision'], 'content': {'summary': '新值'}, 'correction_reason': '复核'})
    preview = c.post(f'/api/v04/packages/{pid}/export-preview', json={'scope': 'all', 'originals': False}).get_json()
    assert preview['records_without_evidence'] == 1
    built = c.post(f'/api/v04/packages/{pid}/export', json={'preview_id': preview['preview_id'], 'snapshot_revision': preview['snapshot_revision']}).get_json()
    with zipfile.ZipFile(io.BytesIO(c.get(built['download_url']).data)) as z:
        records = [json.loads(x) for x in z.read('records.jsonl').decode().splitlines()]
        history = [json.loads(x) for x in z.read('record_history.jsonl').decode().splitlines()]
    assert records[0]['content']['summary'] == '新值'
    assert json.loads(history[0]['snapshot']['content_json'])['summary'] == '旧值'
    assert history[0]['reason'] == '复核'


def test_subset_warns_when_historical_evidence_is_outside_scope(v04_client):
    c, _ = v04_client
    pid = c.post('/api/packages', json={'name': '历史来源'}).get_json()['package']['id']
    a = _upload(c, pid, 'old.txt', b'old')
    b = _upload(c, pid, 'new.txt', b'new')
    old_ev = c.post(f'/api/v04/packages/{pid}/evidence', json={'asset_id': a, 'locator_kind': 'file', 'locator': {}}).get_json()['evidence']['id']
    new_ev = c.post(f'/api/v04/packages/{pid}/evidence', json={'asset_id': b, 'locator_kind': 'file', 'locator': {}}).get_json()['evidence']['id']
    rec = c.post(f'/api/v04/packages/{pid}/records', json={'record_kind': 'requirement', 'content': {'summary': '旧'}, 'evidence_ids': [old_ev]}).get_json()['record']
    c.patch(f'/api/v04/records/{rec["id"]}', json={'revision': 1, 'content': {'summary': '新'}, 'evidence_ids': [new_ev], 'correction_reason': '更新依据'})
    pv = c.post(f'/api/v04/packages/{pid}/export-preview', json={'scope': 'selected', 'asset_ids': [b], 'originals': False}).get_json()
    assert old_ev in pv['historical_evidence_outside_scope']


def test_delivery_snapshot_diff_shows_added_and_changed_records(v04_client):
    c, _ = v04_client
    pid = c.post('/api/packages', json={'name': '批次比较'}).get_json()['package']['id']
    rec = c.post(f'/api/v04/packages/{pid}/records', json={'record_kind': 'requirement', 'content': {'summary': '旧'}}).get_json()['record']
    def export():
        pv = c.post(f'/api/v04/packages/{pid}/export-preview', json={'scope': 'all', 'originals': False}).get_json()
        return c.post(f'/api/v04/packages/{pid}/export', json={'preview_id': pv['preview_id'], 'snapshot_revision': pv['snapshot_revision']}).get_json()['export_id']
    first = export()
    c.patch(f'/api/v04/records/{rec["id"]}', json={'revision': 1, 'content': {'summary': '新'}, 'correction_reason': '校正'})
    new = c.post(f'/api/v04/packages/{pid}/records', json={'record_kind': 'requirement', 'content': {'summary': '新增'}}).get_json()['record']
    second = export()
    diff = c.get(f'/api/v04/packages/{pid}/export-diff?before={first}&after={second}').get_json()
    assert rec['id'] in diff['records']['changed']
    assert new['id'] in diff['records']['added']


def test_included_relation_evidence_is_exported_with_dependency_asset(v04_client):
    c, _ = v04_client
    pid = c.post('/api/packages', json={'name': '关系依据闭包'}).get_json()['package']['id']
    a, b = _upload(c, pid, 'a.txt', b'a'), _upload(c, pid, 'b.txt', b'b')
    def evidence(aid, quote):
        return c.post(f'/api/v04/packages/{pid}/evidence', json={'asset_id': aid, 'locator_kind': 'text', 'locator': {}, 'quote': quote}).get_json()['evidence']['id']
    ea, eb, relation_ev = evidence(a, 'a'), evidence(b, 'b'), evidence(b, 'relation')
    c.post(f'/api/v04/packages/{pid}/records', json={'record_kind': 'requirement', 'content': {'summary': '依据'}, 'evidence_ids': [ea, eb]})
    c.post(f'/api/v04/packages/{pid}/relations', json={'from_asset_id': a, 'to_asset_id': b, 'relation_kind': 'related', 'evidence_ids': [relation_ev]})
    pv = c.post(f'/api/v04/packages/{pid}/export-preview', json={'scope': 'selected', 'asset_ids': [a], 'originals': False}).get_json()
    assert pv['evidence_count'] == 3
    built = c.post(f'/api/v04/packages/{pid}/export', json={'preview_id': pv['preview_id'], 'snapshot_revision': pv['snapshot_revision']}).get_json()
    with zipfile.ZipFile(io.BytesIO(c.get(built['download_url']).data)) as z:
        assert relation_ev in {x['id'] for x in map(json.loads, z.read('evidence.jsonl').decode().splitlines())}


def test_export_includes_relations_and_stale_preview_rejected(v04_client):
    c, _ = v04_client
    pid = c.post('/api/packages', json={'name': '对应交付'}).get_json()['package']['id']
    a = _upload(c, pid, 'a.txt', b'a')
    b = _upload(c, pid, 'b.txt', b'b')
    obj = c.post(f'/api/v04/packages/{pid}/objects', json={'name': '部件'}).get_json()['object']['id']
    ev = c.post(f'/api/v04/packages/{pid}/evidence', json={'asset_id': a, 'locator_kind': 'file', 'locator': {}}).get_json()['evidence']['id']
    old = c.post(f'/api/v04/packages/{pid}/export-preview', json={'scope': 'all', 'originals': False}).get_json()
    c.patch(f'/api/v04/assets/{a}/progress', json={'revision': 0, 'readability': 'readable'})
    assert c.post(f'/api/v04/packages/{pid}/export', json={'preview_id': old['preview_id'], 'snapshot_revision': old['snapshot_revision']}).status_code == 409
    old = c.post(f'/api/v04/packages/{pid}/export-preview', json={'scope': 'all', 'originals': False}).get_json()
    c.post(f'/api/v04/packages/{pid}/relations', json={'from_asset_id': a, 'to_asset_id': b, 'relation_kind': 'related', 'object_id': obj, 'evidence_ids': [ev]})
    assert c.post(f'/api/v04/packages/{pid}/export', json={'preview_id': old['preview_id'], 'snapshot_revision': old['snapshot_revision']}).status_code == 409
    preview = c.post(f'/api/v04/packages/{pid}/export-preview', json={'scope': 'all', 'originals': False}).get_json()
    assert preview['relation_count'] == 1
    built = c.post(f'/api/v04/packages/{pid}/export', json={'preview_id': preview['preview_id'], 'snapshot_revision': preview['snapshot_revision']}).get_json()
    with zipfile.ZipFile(io.BytesIO(c.get(built['download_url']).data)) as z:
        assert json.loads(z.read('relations.jsonl').decode())['review_state'] == 'unreviewed'
        asset = next(x for x in map(json.loads, z.read('assets.jsonl').decode().splitlines()) if x['id'] == a)
        assert asset['supply_progress']['readability'] == 'readable'
    partial = c.post(f'/api/v04/packages/{pid}/export-preview', json={'scope': 'selected', 'asset_ids': [a, b], 'originals': False}).get_json()
    built = c.post(f'/api/v04/packages/{pid}/export', json={'preview_id': partial['preview_id'], 'snapshot_revision': partial['snapshot_revision']}).get_json()
    with zipfile.ZipFile(io.BytesIO(c.get(built['download_url']).data)) as z:
        assert obj in {x['id'] for x in map(json.loads, z.read('objects.jsonl').decode().splitlines())}
        assert ev in {x['id'] for x in map(json.loads, z.read('evidence.jsonl').decode().splitlines())}


def test_version_diff_migration_size_change_and_409_conflict(v04_client):
    c, _ = v04_client
    from conftest import png

    pid = c.post("/api/packages", json={"name": "版本差异包", "category": "冰箱"}).get_json()["package"]["id"]
    a1 = _upload(c, pid, "spec.png", png((10, 20, 30), size=(240, 180)))
    p1 = c.get(f"/api/assets/{a1}").get_json()["pages"][0]["id"]
    oid = c.post(f"/api/v04/packages/{pid}/objects", json={"name": "门板"}).get_json()["object"]["id"]

    # Draw region on V1 and bind atomically
    ann = c.put(f"/api/v04/assets/{a1}/annotation", json={"revision": 0, "regions": [{"id": "r1", "page_id": p1, "type": "rect", "x": 0.1, "y": 0.1, "width": 0.3, "height": 0.3, "label": "门板"}]}).get_json()["annotation"]
    c.post(f"/api/v04/assets/{a1}/bind-region", json={"object_id": oid, "region_id": "r1", "annotation_revision": ann["revision"]})

    # Upload V2 with changed dimensions -> size_changed=True, auto_checked=False
    a2 = _upload(c, pid, "spec.png", png((15, 25, 35), size=(400, 300)))
    pv = c.post(f"/api/v04/assets/{a2}/migration-preview", json={"source_asset_id": a1}).get_json()
    assert pv["page_size_changed"] is True
    assert pv["items"][0]["needs_recheck"] is True
    assert pv["items"][0]["auto_checked"] is False

    # Modify V2 after preview -> apply must return 409 Conflict
    c.post(f"/api/v04/packages/{pid}/evidence", json={"asset_id": a2, "object_id": oid, "locator_kind": "file", "locator": {}, "quote": "V2新增"})
    stale = c.post(f"/api/v04/assets/{a2}/migration-apply", json={"preview_id": pv["preview_id"], "target_revision": 0, "selected_item_ids": [pv["items"][0]["item_id"]], "request_id": "req-1"})
    assert stale.status_code == 409

    # Re-preview & apply keeps existing V2 evidence intact and NEVER mutates V1 evidence
    pv2 = c.post(f"/api/v04/assets/{a2}/migration-preview", json={"source_asset_id": a1}).get_json()
    applied = c.post(f"/api/v04/assets/{a2}/migration-apply", json={"preview_id": pv2["preview_id"], "target_revision": 0, "selected_item_ids": [pv2["items"][0]["item_id"]], "request_id": "req-2"})
    assert applied.status_code == 200
    assert applied.get_json()["migrated_count"] == 1
    assert len(c.get(f"/api/v04/packages/{pid}/evidence?asset_id={a2}").get_json()["evidence"]) == 2
    assert len(c.get(f"/api/v04/packages/{pid}/evidence?asset_id={a1}").get_json()["evidence"]) == 1


def test_finite_dependency_export_include_vs_declare_409_and_410(v04_client):
    c, _ = v04_client
    from conftest import png

    pid = c.post("/api/packages", json={"name": "依赖导出包", "category": "冰箱"}).get_json()["package"]["id"]
    img_id = _upload(c, pid, "view.png", png())
    dep_doc_id = _upload(c, pid, "basis.txt", b"ABS standard reference")
    unrelated_id = _upload(c, pid, "other.txt", b"unrelated")

    oid = c.post(f"/api/v04/packages/{pid}/objects", json={"name": "风道盖"}).get_json()["object"]["id"]
    ev_img = c.post(f"/api/v04/packages/{pid}/evidence", json={"asset_id": img_id, "object_id": oid, "locator_kind": "file", "locator": {}}).get_json()["evidence"]
    ev_dep = c.post(f"/api/v04/packages/{pid}/evidence", json={"asset_id": dep_doc_id, "object_id": oid, "locator_kind": "text", "locator": {"line": 1}, "quote": "ABS"}).get_json()["evidence"]
    # Another record on dep_doc_id referencing unrelated_id must NOT trigger transitive closure onto unrelated_id
    ev_unrel = c.post(f"/api/v04/packages/{pid}/evidence", json={"asset_id": unrelated_id, "object_id": oid, "locator_kind": "file", "locator": {}}).get_json()["evidence"]
    c.post(f"/api/v04/packages/{pid}/records", json={"object_id": oid, "record_kind": "property", "content": {"note": "核心记录"}, "evidence_ids": [ev_img["id"], ev_dep["id"]]})
    c.post(f"/api/v04/packages/{pid}/records", json={"object_id": oid, "record_kind": "requirement", "content": {"summary": "无关记录"}, "evidence_ids": [ev_unrel["id"]]})

    # Include mode on selected [img_id]: adds dep_doc_id (1 hop), stops before unrelated_id!
    pv_inc = c.post(f"/api/v04/packages/{pid}/export-preview", json={"scope": "selected", "asset_ids": [img_id], "dependency_mode": "include"}).get_json()
    assert sorted(pv_inc["final_asset_ids"]) == sorted([img_id, dep_doc_id])
    assert pv_inc["excluded_related_record_count"] == 1

    # Declare mode on selected [img_id]: keeps only img_id in ZIP and declares dep_doc_id
    pv_dec = c.post(f"/api/v04/packages/{pid}/export-preview", json={"scope": "selected", "asset_ids": [img_id], "dependency_mode": "declare"}).get_json()
    assert pv_dec["final_asset_ids"] == [img_id]
    assert pv_dec["declared_dependencies"][0]["asset_id"] == dep_doc_id

    built = c.post(f"/api/v04/packages/{pid}/export", json={"preview_id": pv_inc["preview_id"], "snapshot_revision": pv_inc["snapshot_revision"]})
    assert built.status_code == 200
    dl_url = built.get_json()["download_url"]
    dl1 = c.get(dl_url)
    dl2 = c.get(dl_url)  # Reusable snapshot download
    assert dl1.status_code == 200 and dl2.status_code == 200
    with zipfile.ZipFile(io.BytesIO(dl1.data)) as z:
        man = json.loads(z.read("manifest.json"))
        assert man["schema_version"] == "0.4"
        assert man["counts"]["assets"] == 2
        assert man["counts"]["records"] == 1

    # Mutate package after preview -> build returns 409 Conflict
    c.post(f"/api/v04/packages/{pid}/objects", json={"name": "新变动对象"})
    stale_export = c.post(f"/api/v04/packages/{pid}/export", json={"preview_id": pv_dec["preview_id"], "snapshot_revision": pv_dec["snapshot_revision"]})
    assert stale_export.status_code == 409

    # Expired snapshot returns 410
    from app import create_app as _ca
    store = c.application.extensions["store"]
    eid = built.get_json()["export_id"]
    with store.connection() as db:
        db.execute("UPDATE supply_exports SET expires_at=? WHERE id=?", (time.time() - 10, eid))
    assert c.get(dl_url).status_code == 410
