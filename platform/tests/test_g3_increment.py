"""Complementary assignments, item-level baselines and locally linked questions."""
import json
from copy import deepcopy

import pytest

from test_g2_flow import TASK, DELIVERY, RECEIPT, Side
import g2_admin as admin
import g2_exchange as exchange
from g2_domain import uid
from g2_domain import Problem
from g3_increment import check_prefix


@pytest.fixture
def pair(tmp_path):
    admin.demo(tmp_path)
    return Side(tmp_path/"studio"), Side(tmp_path/"enterprise")


def accept(s, e, packet):
    rid = s.receive(packet)["receipt_id"]
    s.change("receipts", 201, receipt_id=rid)
    e.receive(s.issue(RECEIPT, receipt_id=rid))


@pytest.mark.parametrize("first", ["accepted", "received"])
def test_fragmented_receipt_requires_review(pair, tmp_path, first):
    studio, engineer = pair
    studio.create(questions=["规格"])
    engineer.receive(studio.issue(TASK))
    engineer.change("records", 201, text="试验")
    rid = studio.receive(engineer.issue(DELIVERY))["receipt_id"]
    studio.change("receipts", 201, receipt_id=rid)
    full = studio.issue(RECEIPT, receipt_id=rid)
    key = admin.load_identity(studio.root).key
    manifest, data, _ = exchange.read_package(full, admin.load_identity(engineer.root).trusted_keys())

    def fragment(status, mutation=None):
        header = dict(manifest, package_id=uid())
        part = deepcopy(data)
        part["events"] = [e for e in part["events"] if e["status"] == status]
        if status == "received":
            part["results"] = []
        if mutation:
            part["events"][0].update(mutation)
        path = tmp_path / (uid() + ".yanji")
        path.write_bytes(exchange.build_package(header, part, {}, key))
        return path

    def preview(path):
        return engineer.client.post("/api/v07/imports/preview", files={"file": ("receipt.yanji", path.read_bytes())})

    first_path = fragment(first)
    engineer.receive(first_path)
    assert engineer.receive(first_path)["duplicate"]
    assert engineer.read()["history"][0]["status"] == "generated"
    assert preview(fragment(first, {"sha256": "0"*64})).status_code == 409
    second = fragment("received" if first == "accepted" else "accepted")
    plan = preview(second).json()
    assert len(plan["data"]["events"]) == 2
    assert engineer.read()["history"][0]["status"] == "generated"
    engineer.post("imports", 201, preview_id=plan["preview_id"])
    assert engineer.read()["history"][0]["status"] == "accepted"
    assert engineer.receive(full)["duplicate"]


def test_complementary_and_reopen(pair):
    s, e = pair
    s.create(questions=["第一项", "第二项"])
    parent = s.pid
    left, right = [q["task_id"] for q in s.read()["tasks"]]
    first = s.issue(TASK, task_ids=[left])
    response = e.client.post("/api/v07/imports/preview", files={"file": ("task.yanji", first.read_bytes())})
    assert response.status_code == 200
    assert e.client.get("/api/v07/projects").json()["projects"] == []
    e.receive(first)
    e.change("records", 201, text="保留首包")
    assert e.receive(first)["duplicate"]
    second = s.issue(TASK, task_ids=[right])
    e.receive(second)
    assert e.pid != parent and e.read()["tasks"][0]["task_id"] == right
    e.change("records", 201, text="次包意见", task_ids=[right])
    accept(s, e, e.issue(DELIVERY))
    assert e.read()["history"][0]["status"] == "accepted"
    assert s.pid == parent and s.read()["comparison"][0]["text"] == "次包意见"
    assert e.receive(first)["duplicate"]
    assert e.read()["records"][0]["text"] == "保留首包"
    (e.root/"revoked").touch()
    assert e.client.get("/api/v07/"+e.path+"snapshot").status_code == 403


def test_increment_and_competing_branches(pair):
    s, e = pair
    s.create(questions=["规格"])
    e.receive(s.issue(TASK))
    target = e.change("records", 201, text="原版")["record_id"]
    e.change("records", 201, text="不重复带出")
    accept(s, e, e.issue(DELIVERY))
    e.change("records", 200, record_id=target, text="修订")
    packet = e.issue(DELIVERY, incremental=True)
    e.change("records", 200, record_id=target, text="同基版的另一个判断")
    competing = e.issue(DELIVERY, incremental=True)
    accept(s, e, packet)
    entry = s.read()["inbox"][-1]
    assert [r["text"] for r in entry["data"]["records"]] == ["修订"]
    change = next(i for i in entry["data"]["items"] if i["target_type"] == "record")
    assert change["base_revision"] == 1 and len(change["base_sha256"]) == 64
    with pytest.raises(Problem) as exc:
        check_prefix({"inbox": []}, deepcopy(entry), 0, len(entry["data"]["items"]))
    assert exc.value.code == "STALE"
    rid = s.receive(competing)["receipt_id"]
    s.change("receipts", 409, receipt_id=rid)
    assert {r["text"] for r in s.read()["comparison"]} == {"原版", "不重复带出", "修订"}


def test_followup_is_local_and_does_not_copy_history(pair):
    s, e = pair
    s.create(questions=["其他私密问题"])
    e.receive(s.issue(TASK))
    e.change("records", 201, text="私密意见", question="私密跟进")
    accept(s, e, e.issue(DELIVERY))
    old = s.read()
    entry = old["inbox"][0]
    item = next(i for i in entry["data"]["items"] if i["target_type"] == "record")
    link = dict(project_id=s.pid, receipt_id=entry["receipt_id"], item_id=item["item_id"], reviewed=False)
    body = dict(label="补问", mode="open", nature="synthetic", background="核对",
                instruction="补充说明", questions=["是否有实测值"], followup_of=link)
    s.post("projects", 403, **body)
    link["reviewed"] = True
    s.pid = s.post("projects", 201, **body)["project_id"]
    assert s.read()["followup_of"]["target_id"] == item["target_id"]
    e.receive(s.issue(TASK))
    new = e.read()
    assert new["batches"][0]["batch_id"] == old["batches"][0]["batch_id"]
    assert new["batches"][0]["round"] == 2
    assert new["tasks"][0]["question"] == "是否有实测值"
    wire = json.dumps(new, ensure_ascii=False)
    assert "私密" not in wire and item["target_id"] not in wire and "followup_of" not in wire
    e.change("records", 201, text="暂无实测值")
    accept(s, e, e.issue(DELIVERY))
    assert s.read()["comparison"][0]["text"] == "暂无实测值"
