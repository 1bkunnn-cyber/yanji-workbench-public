"""Business invariants exercised against disposable workspaces, never the running app."""
import pytest

from app import create_app
from conftest import create_pkg, png, upload_bytes


@pytest.fixture
def c(tmp_path):
    app = create_app({"TESTING": True, "DATA_DIR": str(tmp_path / "data"),
                      "SYNC_PROCESSING": True, "ENABLE_SUPPLY_V04": True})
    client = app.test_client()
    client.environ_base["HTTP_X_WORKSPACE_TOKEN"] = client.get("/api/state").json["csrf_token"]
    yield client
    app.extensions["processor"].shutdown(wait=True)


@pytest.mark.parametrize("patch", [
    {"source_kind": "invalid"}, {"review_state": "invalid"},
    {"record_kind": "invalid"}, {"record_kind": []}, {"record_kind": ["property"]}, {"content": ["invalid"]},
])
def test_candidate_and_manual_record_share_validation_and_rollback(c, patch):
    pid = create_pkg(c)
    aid = upload_bytes(c, pid, "parts.csv", b"object,material\npart,ABS\n")["id"]
    candidate = c.post(f"/api/v04/assets/{aid}/extract-candidates", json={}).json["created"][0]
    manual = {"record_kind": "property", "content": {"note": "synthetic"}, **patch}
    assert c.post(f"/api/v04/packages/{pid}/records", json=manual).status_code == 400
    response = c.post(f'/api/v04/candidates/{candidate["id"]}/resolve', json={
        "revision": candidate["revision"], "decision": "accepted", "record_patch": patch})
    assert response.status_code == 400
    assert c.get(f"/api/v04/packages/{pid}/records").json["records"] == []
    assert c.get(f"/api/v04/packages/{pid}/candidates").json["candidates"][0]["state"] == "pending"


def test_candidate_acceptance_is_pending_and_idempotent(c):
    pid = create_pkg(c)
    aid = upload_bytes(c, pid, "parts.csv", b"object,material\npart,ABS\n")["id"]
    candidate = c.post(f"/api/v04/assets/{aid}/extract-candidates", json={}).json["created"][0]
    body = {"revision": 1, "decision": "accepted", "request_id": "retry-one"}
    first = c.post(f'/api/v04/candidates/{candidate["id"]}/resolve', json=body)
    assert first.status_code == 200
    assert first.json["record"]["review_state"] == "unreviewed"
    assert c.post(f'/api/v04/candidates/{candidate["id"]}/resolve', json=body).json["record"]["id"] == first.json["record"]["id"]


def test_inline_evidence_and_record_commit_or_rollback_together(c):
    pid = create_pkg(c)
    aid = upload_bytes(c, pid)["id"]
    body = {"record_kind": "property", "content": {"note": "synthetic"},
            "evidence": {"asset_id": aid, "locator_kind": "file", "quote": "synthetic"}}
    response = c.post(f"/api/v04/packages/{pid}/records", json={**body, "object_id": "missing"})
    assert response.status_code == 400
    assert c.get(f"/api/v04/packages/{pid}/evidence").json["evidence"] == []
    saved = c.post(f"/api/v04/packages/{pid}/records", json=body)
    assert saved.status_code == 201
    assert len(saved.json["record"]["evidence_ids"]) == 1
    assert len(c.get(f"/api/v04/packages/{pid}/evidence").json["evidence"]) == 1
    experience = c.post(f"/api/v04/packages/{pid}/records", json={
        "record_kind": "expert_judgement", "source_kind": "engineer", "content": {"note": "experience"}})
    assert experience.status_code == 201
    assert experience.json["record"]["evidence_ids"] == []


def anchored_record(c):
    pid = create_pkg(c)
    aid = upload_bytes(c, pid, "part.png", png())["id"]
    page = c.get(f"/api/assets/{aid}").json["pages"][0]["id"]
    region = {"id": "r1", "page_id": page, "type": "rect", "x": .1, "y": .2, "width": .3, "height": .4}
    ann = c.put(f"/api/v04/assets/{aid}/annotation", json={"revision": 0, "regions": [region]}).json["annotation"]
    ev = c.post(f"/api/v04/packages/{pid}/evidence", json={"asset_id": aid,
        "locator_kind": "region", "locator": {"page_id": page, "region_id": "r1"}}).json["evidence"]
    rec = c.post(f"/api/v04/packages/{pid}/records", json={"record_kind": "property",
        "content": {"note": "synthetic"}, "evidence_ids": [ev["id"]], "review_state": "confirmed"}).json["record"]
    c.patch(f"/api/v04/assets/{aid}/progress", json={"revision": 0, "professional": "confirmed"})
    return pid, aid, region, ann, ev, rec


@pytest.mark.parametrize("delete", [False, True])
def test_anchor_change_invalidates_confirmation_but_preserves_snapshot(c, delete):
    pid, aid, region, ann, ev, rec = anchored_record(c)
    regions = [] if delete else [{**region, "x": .6}]
    assert c.put(f"/api/v04/assets/{aid}/annotation", json={"revision": ann["revision"], "regions": regions}).status_code == 200
    saved = c.get(f"/api/v04/packages/{pid}/records").json["records"][0]
    assert saved["review_state"] == "unreviewed"
    assert saved["revision"] == rec["revision"] + 1
    assert c.get(f"/api/v04/assets/{aid}/progress").json["progress"]["professional"] == "in_progress"
    assert c.get(f"/api/v04/packages/{pid}/evidence").json["evidence"][0]["locator"]["geometry"]["x"] == .1
    assert c.patch(f'/api/v04/records/{rec["id"]}', json={"revision": saved["revision"], "review_state": "confirmed"}).status_code == 400
    history = c.get(f'/api/v04/records/{rec["id"]}/history').json["history"]
    assert any(h["snapshot"].get("review_state") == "confirmed" for h in history)


def test_unrelated_region_and_noop_saves_preserve_confirmation(c):
    pid, aid, region, ann, ev, rec = anchored_record(c)
    other = {**region, "id": "unrelated", "x": .5}
    assert c.put(f"/api/v04/assets/{aid}/annotation", json={"revision": ann["revision"], "regions": [region, other]}).status_code == 200
    assert c.get(f"/api/v04/packages/{pid}/records").json["records"][0]["review_state"] == "confirmed"
    assert c.patch(f'/api/v04/evidence/{ev["id"]}', json={"revision": ev["revision"], "quote": ev["quote"]}).status_code == 200
    assert c.get(f"/api/v04/packages/{pid}/records").json["records"][0]["review_state"] == "confirmed"


def test_evidence_correction_invalidates_record_with_history(c):
    pid, aid, region, ann, ev, rec = anchored_record(c)
    assert c.patch(f'/api/v04/evidence/{ev["id"]}', json={"revision": 1, "quote": "corrected"}).status_code == 200
    current = c.get(f"/api/v04/packages/{pid}/records").json["records"][0]
    assert current["review_state"] == "unreviewed"
    assert current["revision"] == 2
    assert c.get(f'/api/v04/records/{rec["id"]}/history').json["history"]


def test_record_can_be_archived_after_its_evidence_is_archived(c):
    pid, aid, region, ann, ev, rec = anchored_record(c)
    assert c.patch(f'/api/v04/evidence/{ev["id"]}', json={"revision": 1, "archived": True}).status_code == 200
    current = c.get(f"/api/v04/packages/{pid}/records").json["records"][0]
    result = c.delete(f'/api/v04/records/{rec["id"]}', json={"revision": current["revision"]})
    assert result.status_code == 200
    assert result.json["record"]["archived"] == 1


def test_region_binding_change_requires_a_new_anchor(c):
    pid, aid, region, ann, ev, rec = anchored_record(c)
    oid = c.post(f"/api/v04/packages/{pid}/objects", json={"name": "synthetic object"}).json["object"]["id"]
    c.post(f"/api/v04/assets/{aid}/bind-region", json={"object_id": oid, "region_id": "r1", "annotation_revision": ann["revision"]})
    current = c.get(f"/api/v04/packages/{pid}/records").json["records"][0]
    assert current["review_state"] == "unreviewed"
    assert current["evidence_needs_review"]
    assert c.patch(f'/api/v04/records/{rec["id"]}', json={"revision": current["revision"], "review_state": "confirmed"}).status_code == 400


def test_replacing_stale_evidence_is_atomic_and_can_be_confirmed(c):
    pid, aid, region, ann, ev, rec = anchored_record(c)
    c.put(f"/api/v04/assets/{aid}/annotation", json={"revision": ann["revision"], "regions": [{**region, "x": .6}]})
    current = c.get(f"/api/v04/packages/{pid}/records").json["records"][0]
    payload = {"revision": current["revision"], "evidence_ids": [], "correction_reason": "replace stale basis", "evidence": {
        "asset_id": aid, "locator_kind": "region", "locator": {"page_id": region["page_id"], "region_id": "r1"}}}
    replaced = c.patch(f'/api/v04/records/{rec["id"]}', json=payload)
    assert replaced.status_code == 200
    new_record = replaced.json["record"]
    assert len(new_record["evidence_ids"]) == 1
    assert new_record["evidence_ids"] != [ev["id"]]
    assert not new_record["evidence_needs_review"]
    assert c.patch(f'/api/v04/records/{rec["id"]}', json={"revision": new_record["revision"], "review_state": "confirmed"}).status_code == 200
    history = c.get(f'/api/v04/records/{rec["id"]}/history').json["history"]
    assert any(h["snapshot"].get("_evidence_ids") == [ev["id"]] for h in history)
    count = len(c.get(f"/api/v04/packages/{pid}/evidence").json["evidence"])
    assert c.patch(f'/api/v04/records/{rec["id"]}', json={**payload, "revision": new_record["revision"] + 1, "evidence_ids": ["missing"]}).status_code == 400
    assert len(c.get(f"/api/v04/packages/{pid}/evidence").json["evidence"]) == count
