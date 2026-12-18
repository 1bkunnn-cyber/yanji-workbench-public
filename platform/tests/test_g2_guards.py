"""Boundary checks for single-operator edits and frozen dispatches."""
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
import sqlite3
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import g2_domain as domain
from g2_projection import project
from g2_store import Workspace, encode


@pytest.fixture
def context():
    user = SimpleNamespace(actor="engineer", role="enterprise", me={"alias": "E"},
                           recipient="studio", policy={"end": "2099-01-01T00:00:00Z", "grant_id": "g"})
    doc = domain.new_project(dict(label="Project", background="test", instruction="test",
                                  mode="review", nature="synthetic", questions=["Q"]))
    aid = domain.add_file(doc, "source", "0"*64)["asset_id"]
    pos = dict(asset_id=aid, locator=dict(type="sheet", sheet="S", range="A1"))
    tid = doc["tasks"][0]["task_id"]
    return user, doc, pos, tid


def test_patch_text_preserves_context_without_verification(context):
    user, doc, pos, tid = context
    rid = domain.save_record(doc, dict(text="before", locations=[pos], task_ids=[tid],
                             kind="judgment", object_label="part", question="why?", department="team"), user)["record_id"]
    domain.decide(doc, dict(target_id=rid, kind="check", value="checked", basis="sample"), user.actor)
    original_followups, original_evidence = deepcopy(doc["followups"]), deepcopy(doc["evidence"])
    domain.save_record(doc, dict(record_id=rid, text="after"), user)
    assert original_followups == doc["followups"] and original_evidence == doc["evidence"]
    assert doc["bindings"][0]["target_revision"] == 2
    assert not doc["decisions"] and doc["records"][0]["revision"] == 2
    assert doc["followups"][0]["question"] == "why?" and doc["followups"][0]["department"] == "team"
    assert doc["claims"][0]["kind"] == "judgment" and doc["claims"][0]["text"] == "after"
    assert doc["bindings"][0]["object_id"] == doc["objects"][0]["object_id"]
    assert doc["answer_spans"][0]["task_id"] == tid and doc["answer_spans"][0]["end"] == 5


@pytest.mark.parametrize("action", ["corrected", "rejected", "deferred"])
def test_reason_required(context, action):
    user, doc, pos, tid = context
    row = dict(pos, task_id=tid, field="length", raw="12", suggestion="12")
    cid = domain.candidate(doc, row)["candidate_id"]
    entry = dict(row, candidate_id=cid, action=action, value="13" if action == "corrected" else None)
    with pytest.raises(domain.Problem):
        domain.validate_row(doc, entry)
    domain.validate_row(doc, dict(entry, note="reason"))


def test_projection_and_frozen_candidate(context):
    user, doc, pos, tid = context
    row = dict(pos, task_id=tid, field="length", raw="12", suggestion="12", unit="mm")
    cid = domain.candidate(doc, row)["candidate_id"]
    stored = deepcopy(doc)
    sent = dict(contract=domain.TASK, project_id=doc["project_id"], snapshot_revision=1, selection=dict(task_ids=[tid],
                asset_ids=[pos["asset_id"]]), grant=dict(mode="original", recipient=user.actor, expires_at="2098-01-01T00:00:00Z"),
                assignment=dict(batch_id=doc["batches"][0]["batch_id"], assignment_id="a", generation=1, round=1))
    doc["invitation"] = dict(sent["assignment"], package_id="pkg", snapshot_revision=1, sha256="1"*64)
    doc["invite_end"] = sent["grant"]["expires_at"]
    result = domain.annotate(doc, [dict(row, action="accepted", candidate_id=cid, value="12")], user)
    doc["rows"].append(dict(doc["rows"][0], field="unrelated"))
    m, d = project(doc, dict(result, contract=domain.DELIVERY, record_ids=[], asset_ids=[], task_ids=[tid]), user)
    assert m["grant"]["expires_at"] == doc["invite_end"]
    assert len(d["rows"]) == 1 and d["rows"][0]["field"] == "length"
    store = Workspace.__new__(Workspace)
    with sqlite3.connect(":memory:") as db:
        db.executescript("CREATE TABLE projects(id,body); CREATE TABLE imports(package,hash,result);"
                         "CREATE TABLE outputs(project,package,hash,manifest,items);")
        db.execute("INSERT INTO projects VALUES (?,?)", (doc["project_id"], encode(stored)))
        frozen = {k: stored[k] for k in ("candidates", "positions", "rows")}
        db.execute("INSERT INTO outputs VALUES (?,?,?,?,?)", (doc["project_id"], "pkg", "1"*64,
                                                              encode(sent), encode(frozen)))
        assert store.match(db, m, d, "2"*64) is None
        d["annotations"][0]["unit"] = "cm"
        with pytest.raises(domain.Problem):
            store.match(db, m, d, "2"*64)
        d["annotations"][0]["unit"] = "mm"
        d["evidence"][0]["locator"]["range"] = "A2"
        with pytest.raises(domain.Problem):
            store.match(db, m, d, "2"*64)
