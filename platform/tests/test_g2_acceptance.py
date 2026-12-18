"""G0 single-person acceptance scenarios with independent selections and receipts."""
import pytest
from test_g2_flow import Side, DELIVERY, TASK, RECEIPT, pair


def test_attribution_references_points_and_partial_export(pair):
    a, b = pair
    b.create(questions=["参考", "未答", "主问题"])
    a1 = b.upload()
    t, _, u = [x["task_id"] for x in b.read()["tasks"]]
    r = b.change("records", 201, text="观察与取舍", task_ids=[u], reference_ids=[t],
                 locations=[dict(asset_id=a1, locator=dict(type="sheet", sheet="CSV",range="B2"))],
                 points=[dict(text="观察",kind="fact",location=0,supports=1),
                         dict(text="选择",kind="judgment")])
    other = b.change("records", 201, text="独立回忆", speaker_alias="另一位同事", department="内部咨询")
    b.change("decisions", 403, target_id=other["record_id"], kind="confirm", value="confirmed")
    doc = b.read()
    first, second = doc["claims"]
    assert doc["links"][0]["from_id"] == first["claim_id"]
    assert doc["links"][0]["to_id"] == second["claim_id"]
    assert not any(x["target_id"] == second["claim_id"] for x in doc["bindings"])
    assert doc["records"][0]["reference_ids"] == [t]
    assert doc["records"][1]["actor_id"] != doc["records"][1]["operator_id"]
    out = b.issue(DELIVERY, task_ids=[u], record_ids=[r["record_id"]])
    a.receive(out)
    data = a.read()["inbox"][0]["data"]
    assert len(data["actors"]) == len(data["tasks"]) == len(data["links"]) == 1
    assert data["records"][0]["reference_ids"] == [] and not data["followups"]
    assert "独立回忆" not in str(data)


def test_source_resolution_and_revision_history(pair):
    a, b = pair
    b.create(questions=["观察"])
    aid = b.upload()
    tid = b.read()["tasks"][0]["task_id"]
    r = b.change("records", 201, text="未通过", task_ids=[tid],
                 locations=[dict(asset_id=aid, locator=dict(type="file"))])
    rid = r["record_id"]
    ev = b.read()["evidence"][0]["evidence_id"]
    assert not b.read()["decisions"]
    validation = dict(target_id=rid, kind="validation",value="passed",method="复查",
                      basis="现场核实", result="符合",target_version="1")
    b.change("decisions", 422, **validation)
    b.change("decisions", 201, target_id=rid, kind="check", value="checked", basis="已核对")
    b.change("decisions", 422, **validation)
    b.change("source-checks", 201, target_id=rid, evidence_id=ev, result="matched")
    b.change("decisions", 201, **validation)
    b.change("decisions", 201, target_id=rid, kind="resolution",value="resolved",basis="复核")
    a.receive(b.issue(DELIVERY))
    assert len(a.read()["inbox"][0]["data"]["decisions"]) == 3
    b.change("records", record_id=rid, text="需要补充")
    assert not b.read()["decisions"] and not b.read()["source_checks"]
    result = b.client.get("/api/v07/"+b.path+"history/"+rid).json()
    assert result[-1]["values"] == [] and "resolved" in result[-2]["values"]


def test_five_followup_variants_and_scope(pair):
    a, b = pair
    b.create()
    for fields in [dict(requested=True),dict(question="待询问"),dict(department="咨询组"),
                   dict(question="补说明",department="第二组"),{}]:
        b.change("records", 201, text="好", **fields)
    assert len(b.read()["followups"]) == 4 and not b.read()["decisions"]
    a.receive(b.issue(DELIVERY))
    assert len(a.read()["inbox"][0]["data"]["followups"]) == 4


def test_custom_categories_and_same_file_isolation(pair):
    _, b = pair
    projects = []
    for cat in ["冰箱","洗衣机","空调","厨电","小家电","智能音箱","扫地机器人","自定义","自定义"]:
        out = b.post("projects", 201, nature="synthetic",label="同名",category=cat,background="背景",instruction="测试")
        b.pid = out["project_id"]
        projects.append((cat, b.pid))
    b.upload()
    b.pid = projects[-2][1]
    aid = b.upload()
    b.change("records", 201, text="项目一",locations=[dict(asset_id=aid,locator={"type":"file"})])
    b.change("rename", label="甲")
    b = Side(b.root)
    for cat, pid in projects:
        b.pid = pid
        assert b.read()["project"]["category"] == cat
    assert not b.read()["records"]
    b.change("records", 422, text="跨项目",locations=[dict(asset_id=aid,locator={"type":"file"})])
    b.pid = projects[-2][1]
    assert b.read()["project"]["name"] == "甲" and b.read()["records"][0]["text"] == "项目一"


def test_same_delivery_new_package_is_not_new_contribution(pair):
    a, b = pair
    a.create()
    b.receive(a.issue(TASK))
    b.change("records", 201, text="一次")
    for expected in ["new","duplicate"]:
        rid = a.receive(b.issue(DELIVERY))["receipt_id"]
        a.change("receipts", 201, receipt_id=rid)
        info = a.change("exports/preview", contract=RECEIPT, receipt_id=rid)
        assert [r["outcome"] for r in info["data"]["results"]] == [expected]
