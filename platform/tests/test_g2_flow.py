"""Two isolated Windows identities, signed files, no shared application objects."""
import sys
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from g2_admin import demo
from g2_api import create_app
from g2_domain import TASK, DELIVERY, RECEIPT

BASE = "http://127.0.0.1:8123"
TOKEN = "local-test-only"
HEAD = {"origin": BASE, "x-yanji-token": TOKEN}


class Side:
    def __init__(self, root, initial=None):
        self.root = root
        self.client = TestClient(create_app(root, TOKEN, initial), base_url=BASE, headers=HEAD)
        self.pid = None

    def post(self, route, status=200, **data):
        result = self.client.post("/api/v07/" + route, json={"request_id": str(uuid.uuid4()), **data})
        assert result.status_code == status, (route, result.text[:350])
        return result.json()

    @property
    def path(self):
        return f"projects/{self.pid}/"

    def read(self):
        response = self.client.get("/api/v07/" + self.path + "snapshot")
        assert response.status_code == 200, response.text
        return response.json()

    def change(self, op, status=200, **body):
        return self.post(self.path + op, status, **{"snapshot_revision": self.read()["snapshot_revision"], **body})

    def create(self, mode="open", questions=None):
        self.pid = self.post("projects", 201, label="测试批次", nature="synthetic", mode=mode,
                             category="测试", background="背景甲", instruction="观察", questions=questions or [])["project_id"]

    def upload(self, name="sample.csv", data=b"part,value\nA,123\n"):
        response = self.client.post("/api/v07/" + self.path + "assets",
            data={"request_id":str(uuid.uuid4()), "snapshot_revision": str(self.read()["snapshot_revision"])},
            files={"file": (name, data)})
        assert response.status_code == 201, response.text
        return response.json()["asset_id"]

    def issue(self, contract, **options):
        d = self.read()
        selections = {t+"_ids": [r[t+"_id"] for r in d[t+"s"]] for t in ("task","record","annotation","asset")}
        preview = self.change("exports/preview", contract=contract, **{**selections, **options})
        out = self.change("exports", 201, preview_id=preview["preview_id"], approved=True)
        return Path(out["path"])

    def receive(self, file):
        with file.open("rb") as f:
            res = self.client.post("/api/v07/imports/preview", files={"file": ("x.yanji", f)})
        assert res.status_code == 200, res.text
        result = self.post("imports", 201, preview_id=res.json()["preview_id"])
        self.pid = result["project_id"]
        return result


@pytest.fixture
def pair(tmp_path):
    demo(tmp_path)
    return Side(tmp_path / "studio"), Side(tmp_path / "enterprise")


def test_signed_workflow_and_return_receipt(pair):
    a, b = pair
    a.create("review", ["尺寸", "原因", "不随包的其他问题"])
    aid = a.upload()
    t, u, _ = [r["task_id"] for r in a.read()["tasks"]]
    pos = dict(asset_id=aid, locator=dict(type="sheet", sheet="CSV", range="B2"))
    spec = dict(**pos, field="宽度", unit="mm", raw="123", task_id=t)
    candidate = a.change("candidates", 201, suggestion="123", **spec)
    package = a.issue(TASK, task_ids=[t,u])
    assert not b.receive(package)["duplicate"]
    assert b.receive(package)["duplicate"]
    assert len(b.read()["tasks"]) == 2
    b.change("drafts", content=dict(text="未完成"))
    b = Side(b.root)
    b.pid = a.pid
    assert b.read()["draft"]["text"] == "未完成"
    record = b.change("records", 201, text="甲𠮷乙", object_label="部件", task_ids=[t,u],
                      locations=[pos], department="工艺", kind="judgment")
    assert b.read()["draft"] == {}
    assert [r["end"] for r in b.read()["answer_spans"]] == [3, 3]
    assert len(b.read()["followups"]) == 1
    b.change("decisions", 201, kind="confirm", value="confirmed", target_id=record["record_id"])
    b.change("decisions", 422, kind="check", value="checked", basis="未核实", target_id=record["record_id"])
    row = dict(**spec, action="accepted", value="123", candidate_id=candidate["candidate_id"])
    preview = b.change("annotations/preview", rows=[row])
    b.change("annotations", 201, group_no=1, preview_id=preview["preview_id"])
    assert len(b.read()["decisions"]) == 1
    delivery = b.issue(DELIVERY, asset_ids=[])
    staged = a.receive(delivery)
    assert a.receive(delivery)["duplicate"]
    inbox = a.read()["inbox"]
    assert len(inbox) == 1 and inbox[0]["status"] == "received"
    assert inbox[0]["data"]["assets"][0]["form"] == "reference"
    assert len(inbox[0]["data"]["answer_spans"]) == 2
    a.change("receipts", 201, receipt_id=staged["receipt_id"])
    response = a.issue(RECEIPT, receipt_id=staged["receipt_id"])
    b.receive(response)
    assert b.read()["history"][0]["status"] == "accepted"


def test_supply_only(pair):
    a, b = pair
    b.create("supply")
    b.upload()
    a.receive(b.issue(DELIVERY))
    entry = a.read()["inbox"][0]["data"]
    assert not entry["records"] and not entry["actors"] and len(entry["assets"]) == 1


def test_untitled_experience_revision_and_optimism(pair):
    a, b = pair
    b.create()
    data = dict(text="独立意见", task_ids=[], locations=[], request_id=str(uuid.uuid4()), snapshot_revision=1)
    r = b.change("records", 201, **data)
    assert b.change("records", 201, **data) == r
    b.change("records", 409, **dict(data, text="不同载荷"))
    b.change("records", 409, **dict(data, request_id=str(uuid.uuid4())))
    b.change("decisions", 201, target_id=r["record_id"], kind="check", value="checked", basis="现场复核")
    b.change("records", record_id=r["record_id"], text="修订意见")
    assert not b.read()["decisions"]
    a.receive(b.issue(DELIVERY))
    assert a.read()["inbox"][0]["data"]["records"][0]["revision"] == 2


def test_batches_and_preview_invalidation(pair):
    _, b = pair
    b.create()
    aid = b.upload(data=b"A,B\n" * 601)
    rows = [dict(asset_id=aid, locator=dict(type="sheet",sheet="CSV",range=f"B{i+1}"),
                 field="尺寸", raw="B", value="B", action="entered") for i in range(501)]
    plan = b.change("annotations/preview", rows=rows)
    assert plan["groups"] == [500, 1]
    b.change("annotations", 409, preview_id=plan["preview_id"], group_no=2)
    b.change("annotations", 201, preview_id=plan["preview_id"], group_no=1)
    b.change("records", 201, text="修改基版")
    b.change("annotations", 409, preview_id=plan["preview_id"], group_no=2)
    assert len(b.read()["annotations"]) == 500 and not b.read()["decisions"]


def test_filtered_ten_thousand_rows_stale_third_group(pair):
    _, b = pair
    b.create()
    aid = b.upload(data="".join(f"{i},{i % 25}\n" for i in range(10000)).encode())
    selected = [i for i in range(10000) if i % 25 < 6]
    assert len(selected) == 2400
    rows = [dict(asset_id=aid, locator=dict(type="sheet", sheet="CSV", range=f"A{i+1}"),
                 field="序号", raw=str(i), value=str(i), action="entered")
            for i in selected if i % 100 >= 3 or i >= 4000]
    plan = b.change("annotations/preview", rows=rows)
    assert plan["groups"] == [500, 500, 500, 500, 280]
    for group in (1, 2):
        b.change("annotations", 201, preview_id=plan["preview_id"], group_no=group)
    b.change("records", 201, text="基版已更新")
    b.change("annotations", 409, preview_id=plan["preview_id"], group_no=3)
    snapshot = b.read()
    assert len(snapshot["annotations"]) == 1000 and not snapshot["decisions"]
    positions = {ev["evidence_id"]: ev["locator"]["range"] for ev in snapshot["evidence"]}
    assert {(item["raw"], positions[item["evidence_id"]]) for item in snapshot["annotations"]} == {
        (row["raw"], row["locator"]["range"]) for row in rows[:1000]}


def test_revocation_and_wrong_scope(pair):
    a, b = pair
    a.create()
    a.change("records", 403, text="代签")
    p = a.issue(TASK)
    b.receive(p)
    (b.root / "revoked").touch()
    assert b.client.get("/api/v07/projects").status_code == 403
    assert b.client.get("/api/v07/"+b.path+"snapshot").status_code == 403
