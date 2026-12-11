"""Region evidence must reference saved geometry, including the correct source page."""
from conftest import create_pkg, png, upload_bytes
import pytest
from app import create_app


@pytest.fixture
def client(tmp_path):
    app = create_app({"TESTING": True, "DATA_DIR": str(tmp_path / "data"), "SYNC_PROCESSING": True, "ENABLE_SUPPLY_V04": True})
    c = app.test_client()
    c.environ_base["HTTP_X_WORKSPACE_TOKEN"] = c.get("/api/state").get_json()["csrf_token"]
    yield c
    app.extensions["processor"].shutdown(wait=True)


def test_region_evidence_rejects_missing_or_wrong_page_without_writing(client):
    pid = create_pkg(client)
    aid = upload_bytes(client, pid, "part.png", png())["id"]
    page = client.get(f"/api/assets/{aid}").get_json()["pages"][0]["id"]
    endpoint = f"/api/v04/packages/{pid}/evidence"
    payload = {"asset_id": aid, "locator_kind": "region", "locator": {"region_id": "gone", "page_id": page}}
    assert client.post(endpoint, json=payload).status_code == 400
    ann = client.put(f"/api/v04/assets/{aid}/annotation", json={"revision": 0, "regions": [
        {"id": "r1", "page_id": page, "type": "rect", "x": .1, "y": .2, "width": .3, "height": .4}
    ]}).get_json()["annotation"]
    payload["locator"] = {"region_id": "r1", "page_id": "wrong-page"}
    assert client.post(endpoint, json=payload).status_code == 400
    assert client.get(endpoint).get_json()["evidence"] == []
    payload["locator"] = {"region_id": "r1", "page_id": page, "geometry": {"x": .9}}
    saved = client.post(endpoint, json=payload)
    assert saved.status_code == 201
    loc = saved.get_json()["evidence"]["locator"]
    assert loc["geometry"]["x"] == .1
    assert loc["geometry"]["height"] == .4
    client.put(f"/api/v04/assets/{aid}/annotation", json={"revision": ann["revision"], "regions": []})
    assert client.post(endpoint, json=payload).status_code == 400
    # Previously delivered evidence is retained as history, rather than erased.
    assert len(client.get(endpoint).get_json()["evidence"]) == 1


def test_stale_text_anchor_cannot_be_professionally_confirmed(client):
    pid = create_pkg(client)
    asset = upload_bytes(client, pid, 'source.txt', '厚度0mm'.encode())
    aid = asset['id']
    locator = {'text_anchor': {'sha256': asset['sha256'], 'exact': '厚度1mm', 'start': 0}}
    evidence = client.post(f'/api/v04/packages/{pid}/evidence', json={'asset_id': aid, 'locator_kind': 'text', 'locator': locator, 'quote': '厚度1mm', 'extraction_method': 'plain_text'}).get_json()['evidence']
    record = client.post(f'/api/v04/packages/{pid}/records', json={'record_kind': 'requirement', 'content': {'summary': '技术测试'}, 'evidence_ids': [evidence['id']]}).get_json()['record']
    response = client.patch(f'/api/v04/records/{record["id"]}', json={'revision': record['revision'], 'review_state': 'confirmed'})
    assert response.status_code == 400
    assert client.get(f'/api/v04/packages/{pid}/records').get_json()['records'][0]['review_state'] == 'unreviewed'
