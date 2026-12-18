"""Exercise three independent Windows workspaces through the same offline API."""
import hashlib
import json
import sqlite3
from contextlib import closing

import pytest

from test_g2_flow import Side, TASK, DELIVERY, RECEIPT
import g2_admin as admin
import g2_exchange as exchange


@pytest.fixture
def team(tmp_path):
    admin.demo_multi(tmp_path)
    return tuple(Side(tmp_path / name) for name in ("studio", "enterprise", "enterprise2"))


def actor(side):
    return admin.load_identity(side.root).actor


def denied(side, path):
    with path.open("rb") as stream:
        result = side.client.post("/api/v07/imports/preview", files={"file": ("x.yanji", stream)})
    assert result.status_code == 403 and result.json()["code"] == "SCOPE", result.text[:240]
    assert "data" not in result.json()


def test_two_engineers_one_source_independent_judgments(team):
    studio, design, process = team
    studio.create("review", ["核对尺寸", "设计依据", "工艺依据"])
    aid = studio.upload()
    common, left, right = [t["task_id"] for t in studio.read()["tasks"]]
    spec = dict(asset_id=aid, locator=dict(type="sheet", sheet="CSV", range="B2"),
                field="宽度", unit="mm", raw="123", task_id=common)
    candidate = studio.change("candidates", 201, suggestion="123", **spec)["candidate_id"]
    preview = dict(contract=TASK, task_ids=[common], asset_ids=[aid], annotation_ids=[], record_ids=[])
    studio.change("exports/preview", 403, **preview)
    studio.change("exports/preview", 403, **preview, recipient_id=actor(studio))
    packets = []
    for engineer, other, personal in ((design, process, left), (process, design, right)):
        package = studio.issue(TASK, recipient_id=actor(engineer), task_ids=[common, personal])
        denied(other, package)
        engineer.receive(package)
        # The signed tables use canonical UUID ordering, independent of selection order.
        assert sorted(r["task_id"] for r in engineer.read()["tasks"]) == sorted([common, personal])
        studio.change("exports/preview", 409, **preview, recipient_id=actor(engineer))
        row = dict(spec, candidate_id=candidate, action="accepted", value="123")
        if engineer is process:
            row.update(action="corrected", value="121", note="按实测")
        plan = engineer.change("annotations/preview", rows=[row])
        engineer.change("annotations", 201, group_no=1, preview_id=plan["preview_id"])
        packets.append(engineer.issue(DELIVERY, asset_ids=[]))
    for packet in reversed(packets):
        assert not studio.receive(packet)["duplicate"]
        assert studio.receive(packet)["duplicate"]
    inbox = studio.read()["inbox"]
    assert len(inbox) == 2 and len({i["assignment"]["assignment_id"] for i in inbox}) == 2
    assert studio.read()["comparison"] == []
    for engineer, other, value in ((design, process, "123"), (process, design, "121")):
        entry = next(i for i in inbox if i["sender"] == actor(engineer))
        data = entry["data"]
        assert len(data["annotations"]) == 1 and data["decisions"] == []
        row = data["annotations"][0]
        assert (row["candidate_id"], row["value"], row["actor_id"]) == (candidate, value, actor(engineer))
        rid = entry["receipt_id"]
        studio.change("receipts", 201, receipt_id=rid)
        rows = studio.read()["comparison"]
        assert len(rows) == (1 if engineer is design else 2)
        assert all(r["task"] == "核对尺寸" and r["status"] == "未核实" for r in rows)
        assert any(r["sender"] == actor(engineer) and value in r["text"] for r in rows)
        receipt = studio.issue(RECEIPT, receipt_id=rid, recipient_id=actor(other))
        denied(other, receipt)
        engineer.receive(receipt)
        assert engineer.read()["history"][0]["status"] == "accepted"
    assert all(i["status"] == "accepted" for i in studio.read()["inbox"])
    before = studio.read()["comparison"]
    repeat = studio.receive(design.issue(DELIVERY, asset_ids=[]))
    assert not repeat["duplicate"]
    studio.change("receipts", 201, receipt_id=repeat["receipt_id"])
    assert studio.read()["comparison"] == before


def test_other_authorized_signer_cannot_reply_to_assignment(team, tmp_path):
    studio, first, second = team
    studio.create(questions=["材料"])
    first.receive(studio.issue(TASK, recipient_id=actor(first)))
    first.change("records", 201, text="板材")
    package = first.issue(DELIVERY)
    user = admin.load_identity(studio.root)
    manifest, data, _ = exchange.read_package(package, user.trusted_keys())
    signer = admin.load_identity(second.root)
    # A valid signature from a different enrolled workstation must not suffice.
    for claimed in (actor(first), actor(second)):
        header = dict(manifest, sender=claimed)
        if claimed == actor(second):
            data["items"] = []
            header.pop("selection")
            data["actors"][0]["actor_id"] = claimed
            data["records"][0].update(operator_id=claimed, actor_id=claimed)
        path = tmp_path / (claimed + ".yanji")
        path.write_bytes(exchange.build_package(header, data, {}, signer.key))
        denied(studio, path)
    assert studio.read()["inbox"] == []
    assert not studio.receive(package)["duplicate"]


def test_pre_upgrade_history_and_inbox_keep_primary_recipient(tmp_path):
    admin.demo(tmp_path)
    studio, first = Side(tmp_path / "studio"), Side(tmp_path / "enterprise")
    studio.create(questions=["工艺"])
    first.receive(studio.issue(TASK))
    first.change("records", 201, text="冲压")
    rid = studio.receive(first.issue(DELIVERY))["receipt_id"]
    with closing(sqlite3.connect(studio.root / "g2.sqlite")) as db, db:
        doc = json.loads(db.execute("SELECT body FROM projects").fetchone()[0])
        for key in ("recipient", "recipient_alias"):
            doc["history"][0].pop(key)
        for key in ("sender", "sender_alias"):
            doc["inbox"][0].pop(key)
        db.execute("UPDATE projects SET body=?", (json.dumps(doc),))
    studio.client.close()
    extra = tmp_path / "extra"
    fingerprint = admin.provision(extra, "enterprise", "工程师乙")
    card = studio.root / "public.json"
    admin.authorize(extra, card, hashlib.sha256(bytes.fromhex(admin.read_card(card)["public"])).hexdigest())
    admin.add_peer(studio.root, extra / "public.json", fingerprint)
    studio, second = Side(studio.root), Side(extra)
    studio.pid = first.pid
    studio.change("exports/preview", 409, contract=TASK, task_ids=[], asset_ids=[], annotation_ids=[],
                  record_ids=[], recipient_id=actor(first))
    second.receive(studio.issue(TASK, recipient_id=actor(second)))
    studio.change("receipts", 201, receipt_id=rid)
    response = studio.issue(RECEIPT, receipt_id=rid)
    denied(second, response)
    first.receive(response)
    assert first.read()["history"][0]["status"] == "accepted"
