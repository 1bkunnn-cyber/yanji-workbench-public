"""M3 T09 tests: per-row candidate grouping, idempotent accept/edit, independent expert/kansei records, and root threads."""
from __future__ import annotations

import io
import json

import pytest

from app import create_app


@pytest.fixture
def v04_client(tmp_path):
    app = create_app({"TESTING": True, "DATA_DIR": str(tmp_path / "data"), "SYNC_PROCESSING": True, "ENABLE_SUPPLY_V04": True})
    c = app.test_client()
    c.environ_base["HTTP_X_WORKSPACE_TOKEN"] = c.get("/api/state").get_json()["csrf_token"]
    yield c
    app.extensions["processor"].shutdown(wait=True)


def _upload(c, pid, name, data):
    r = c.post(f"/api/packages/{pid}/files", data={"files": (io.BytesIO(data), name), "paths": json.dumps([name])}, content_type="multipart/form-data")
    assert r.status_code == 201
    return r.get_json()["assets"][0]["id"]


def test_candidate_keeps_same_row_tuple_accept_once_and_edit_preserves_raw(v04_client):
    c = v04_client
    pid = c.post("/api/packages", json={"name": "候选审校包", "category": "冰箱"}).get_json()["package"]["id"]
    csv_data = "部件,材料,工艺\n内胆风道盖,ABS,注塑成型\n冰箱门板,预涂钢板,竖向拉丝\n".encode("utf-8")
    aid = _upload(c, pid, "parts.csv", csv_data)

    # Candidates stay separate per row (no ABS+竖向拉丝 cross-row mixing!)
    ext = c.post(f"/api/v04/assets/{aid}/extract-candidates", json={})
    assert ext.status_code == 200
    cands = ext.get_json()["created"]
    assert len(cands) == 2
    assert cands[0]["proposed_content"]["materials"] == ["ABS"]
    assert cands[0]["proposed_content"]["processes"] == ["注塑成型"]
    assert cands[1]["proposed_content"]["materials"] == ["预涂钢板"]
    assert cands[1]["proposed_content"]["processes"] == ["竖向拉丝"]
    # Unaccepted candidates do NOT appear in SupplyRecords yet
    assert c.get(f"/api/v04/packages/{pid}/records").get_json()["records"] == []

    # Idempotent accept with edit preserving raw_proposed
    oid = c.post(f"/api/v04/packages/{pid}/objects", json={"name": "内胆风道盖"}).get_json()["object"]["id"]
    req_id = "idem-accept-001"
    payload = {"revision": cands[0]["revision"], "decision": "accepted", "request_id": req_id, "record_patch": {"object_id": oid, "content": {"materials": ["高光ABS"]}}}
    first = c.post(f"/api/v04/candidates/{cands[0]['id']}/resolve", json=payload)
    assert first.status_code == 200
    second = c.post(f"/api/v04/candidates/{cands[0]['id']}/resolve", json=payload)
    assert second.status_code == 200
    assert first.get_json()["record"]["id"] == second.get_json()["record"]["id"]
    recs = c.get(f"/api/v04/packages/{pid}/records").get_json()["records"]
    assert len(recs) == 1
    assert recs[0]["content"]["materials"] == ["高光ABS"]
    assert recs[0]["content"]["raw_proposed"]["materials"] == ["ABS"]
    repeated = c.post(f"/api/v04/candidates/{cands[0]['id']}/resolve", json={**payload, "revision": first.get_json()["candidate"]["revision"], "request_id": "new-request"})
    assert repeated.status_code == 409
    assert len(c.get(f"/api/v04/packages/{pid}/records").get_json()["records"]) == 1


def test_resolved_root_does_not_leave_reply_issue_and_expert_opinions_survive(v04_client):
    c = v04_client
    pid = c.post("/api/packages", json={"name": "线程与观点包", "category": "冰箱"}).get_json()["package"]["id"]
    aid = _upload(c, pid, "v.txt", b"ABS")
    oid = c.post(f"/api/v04/packages/{pid}/objects", json={"name": "门把手"}).get_json()["object"]["id"]

    # Multiple differing viewpoints (intent vs expert vs user feedback) stay distinct
    c.post(f"/api/v04/packages/{pid}/records", json={"object_id": oid, "record_kind": "design_intent", "source_kind": "document", "content": {"semantics": ["极简"], "explanation": "原方案追求无实体感"}})
    c.post(f"/api/v04/packages/{pid}/records", json={"object_id": oid, "record_kind": "expert_judgement", "source_kind": "engineer", "content": {"explanation": "长期使用握持力偏弱"}})
    c.post(f"/api/v04/packages/{pid}/records", json={"object_id": oid, "record_kind": "user_feedback", "source_kind": "user_feedback", "content": {"explanation": "门店盲测显档次"}})
    recs = c.get(f"/api/v04/packages/{pid}/records?object_id={oid}").get_json()["records"]
    assert {r["record_kind"] for r in recs} == {"design_intent", "expert_judgement", "user_feedback"}

    # Resolving root comment does not leave its reply counted as an open thread
    root_cid = c.post(f"/api/assets/{aid}/comments", json={"content": "把手材质待确认", "comment_kind": "待补备忘", "object_id": oid}).get_json()["comment"]["id"]
    c.post(f"/api/assets/{aid}/comments", json={"content": "已邮件向模具厂确认", "comment_kind": "评审回复", "parent_id": root_cid})
    before = c.get(f"/api/v04/packages/{pid}/issues").get_json()
    assert before["open_thread_count"] == 1
    assert before["threads"][0]["reply_count"] == 1

    c.patch(f"/api/comments/{root_cid}", json={"status": "resolved"})
    after = c.get(f"/api/v04/packages/{pid}/issues").get_json()
    assert after["open_thread_count"] == 0

    # New V2 version makes V1 hidden from default issues unless include_history=1
    root_v1_open = c.post(f"/api/assets/{aid}/comments", json={"content": "V1旧问题", "comment_kind": "疑问留话"}).get_json()["comment"]["id"]
    _upload(c, pid, "v.txt", b"ABS updated v2")
    assert c.get(f"/api/v04/packages/{pid}/issues").get_json()["open_thread_count"] == 0
    assert c.get(f"/api/v04/packages/{pid}/issues?include_history=1").get_json()["open_thread_count"] == 1


def test_four_review_outcomes_keep_raw_source_and_pending_professional_state(v04_client):
    c = v04_client
    pid = c.post('/api/packages', json={'name': '构造四种决策技术验收'}).get_json()['package']['id']
    aid = _upload(c, pid, 'synthetic.csv', '部件,材料\nA,ABS\nB,ABS\nC,ABS\nD,ABS\n'.encode())
    candidates = c.post(f'/api/v04/assets/{aid}/extract-candidates', json={}).get_json()['created']
    assert len(candidates) == 4
    for index, (candidate, decision) in enumerate(zip(candidates, ['accepted', 'accepted', 'rejected', 'deferred'])):
        payload = {'revision': candidate['revision'], 'decision': decision, 'request_id': f'four-decisions-{index}'}
        if index == 1: payload['record_patch'] = {'content': {'materials': ['人工修正ABS']}}
        result = c.post(f'/api/v04/candidates/{candidate["id"]}/resolve', json=payload)
        assert result.status_code == 200
        replay = c.post(f'/api/v04/candidates/{candidate["id"]}/resolve', json=payload)
        assert replay.get_json()['candidate'] == result.get_json()['candidate']
    records = c.get(f'/api/v04/packages/{pid}/records').get_json()['records']
    assert len(records) == 2
    assert all(record['review_state'] == 'unreviewed' for record in records)
    modified = next(record for record in records if record['content']['materials'] == ['人工修正ABS'])
    assert modified['content']['raw_proposed']['materials'] == ['ABS']
    assert modified['evidence_ids']
