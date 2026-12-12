"""V0.6 tests: multi-param & full edit, DFM/verification kinds, table batch map, local LLM, object relations, and research IAA/merge."""
from __future__ import annotations

import io
import json
import zipfile

import pytest

from app import create_app
from supply_iaa import compare_delivery_zips, merge_delivery_zips
from supply_llm import extract_candidates_via_llm, merge_llm_config, parse_llm_items, test_llm_connection as probe_llm_connection


@pytest.fixture()
def v06_client(tmp_path):
    app = create_app({"TESTING": True, "DATA_DIR": str(tmp_path / "data"), "SYNC_PROCESSING": True, "ENABLE_SUPPLY_V04": True})
    client = app.test_client()
    token = client.get("/api/state").get_json()["csrf_token"]
    headers = {"X-Workspace-Token": token}
    pkg = client.post("/api/packages", json={"name": "V0.6工艺标注测试包", "category": "冰箱"}, headers=headers).get_json()["package"]
    yield client, headers, pkg["id"], app
    app.extensions["processor"].shutdown(wait=True)


def _make_delivery_zip(objects: list[dict], records: list[dict], obj_relations: list[dict] | None = None) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("manifest.json", json.dumps({"schema_version": "0.4", "platform_version": "0.6.0"}))
        zf.writestr("objects.jsonl", "\n".join(json.dumps(x, ensure_ascii=False) for x in objects))
        zf.writestr("records.jsonl", "\n".join(json.dumps(x, ensure_ascii=False) for x in records))
        zf.writestr("object_relations.jsonl", "\n".join(json.dumps(x, ensure_ascii=False) for x in (obj_relations or [])))
    return buf.getvalue()


def test_multi_param_cmf_and_full_field_edit(v06_client):
    client, headers, pid, _ = v06_client
    obj = client.post(f"/api/v04/packages/{pid}/objects", json={"name": "门板组件"}, headers=headers).get_json()["object"]
    created = client.post(
        f"/api/v04/packages/{pid}/records",
        json={
            "object_id": obj["id"],
            "record_kind": "property",
            "content": {
                "materials": ["预涂钢板"],
                "processes": ["拉丝", "覆膜"],
                "color_name": "星云灰",
                "color_code": "#2E343B",
                "finish_effect": "哑光拉丝",
                "params": [
                    {"name": "壁厚", "value": "1.6", "unit": "mm", "condition": "主平面"},
                    {"name": "拔模斜度", "value": "≥1.5", "unit": "°", "condition": "外侧翻边"},
                ],
                "note": "门板主材",
            },
            "certainty": "建议",
            "review_state": "confirmed",
        },
        headers=headers,
    )
    assert created.status_code == 201
    rec = created.get_json()["record"]
    assert len(rec["content"]["params"]) == 2
    assert rec["content"]["color_code"] == "#2E343B"

    patched = client.patch(
        f"/api/v04/records/{rec['id']}",
        json={
            "revision": rec["revision"],
            "content": {
                **rec["content"],
                "materials": ["不锈钢"],
                "params": [
                    {"name": "壁厚", "value": "1.8", "unit": "mm", "condition": "量产加厚"},
                ],
            },
            "certainty": "实测",
            "correction_reason": "试模后壁厚调整为1.8mm",
        },
        headers=headers,
    )
    assert patched.status_code == 200
    updated = patched.get_json()["record"]
    assert updated["content"]["materials"] == ["不锈钢"]
    assert updated["content"]["params"][0]["value"] == "1.8"
    assert updated["review_state"] == "unreviewed"
    hist = client.get(f"/api/v04/records/{rec['id']}/history").get_json()["history"]
    assert any(h["reason"] == "试模后壁厚调整为1.8mm" for h in hist)


def test_manufacturing_constraint_and_engineering_verification_kinds(v06_client):
    client, headers, pid, _ = v06_client
    obj = client.post(f"/api/v04/packages/{pid}/objects", json={"name": "门体把手"}, headers=headers).get_json()["object"]
    c_res = client.post(
        f"/api/v04/packages/{pid}/records",
        json={
            "object_id": obj["id"],
            "record_kind": "manufacturing_constraint",
            "content": {
                "constraint_category": "注塑",
                "limit_spec": "加强筋厚度 ≤ 0.6 倍主壁厚",
                "condition": "高光 ABS 外观面",
                "consequence": "正面易出现缩痕",
                "mitigation": "减薄筋厚并增设火山口过渡",
                "bom_impact": "+1.2元/台",
            },
            "certainty": "量产确认",
        },
        headers=headers,
    )
    assert c_res.status_code == 201
    v_res = client.post(
        f"/api/v04/packages/{pid}/records",
        json={
            "object_id": obj["id"],
            "record_kind": "engineering_verification",
            "content": {
                "stage": "工程初审",
                "verdict": "驳回",
                "defect_type": "尺寸公差",
                "measured_value": "装配间隙 2.6mm",
                "standard_value": "≤ 2.0±0.3mm",
                "action_plan": "调整卡扣限位筋 0.5mm",
            },
            "certainty": "实测",
        },
        headers=headers,
    )
    assert v_res.status_code == 201
    recs = client.get(f"/api/v04/packages/{pid}/records").get_json()["records"]
    kinds = {r["record_kind"] for r in recs}
    assert {"manufacturing_constraint", "engineering_verification"}.issubset(kinds)


def test_table_batch_candidates_and_batch_resolve(v06_client):
    client, headers, pid, _ = v06_client
    csv_bytes = "部件,材料,工艺,色号,壁厚,备注\n门板,预涂钢板,拉丝,#2A2F35,1.5,高光防指纹\n瓶座,透光PC,注塑成型,#FFFFFF,2.2,食品级\n".encode("utf-8")
    up = client.post(
        f"/api/packages/{pid}/files",
        data={"files": (io.BytesIO(csv_bytes), "cmf_spec.csv"), "paths": json.dumps(["cmf_spec.csv"])},
        headers=headers,
    )
    assert up.status_code == 201
    aid = client.get(f"/api/packages/{pid}").get_json()["assets"][0]["id"]

    batch = client.post(
        f"/api/v04/assets/{aid}/table-batch-candidates",
        json={
            "record_kind": "property",
            "column_map": {"object_name": 0, "material": 1, "process": 2, "color_code": 3, "param_value": 4, "summary": 5},
            "auto_create_objects": True,
        },
        headers=headers,
    )
    assert batch.status_code == 201
    bdata = batch.get_json()
    assert bdata["created_count"] == 2
    assert len(bdata["created_objects"]) == 2
    cids = [c["id"] for c in bdata["created"]]

    resolved = client.post(
        f"/api/v04/packages/{pid}/candidates/batch-resolve",
        json={"candidate_ids": cids, "decision": "accepted"},
        headers=headers,
    )
    assert resolved.status_code == 200
    assert resolved.get_json()["resolved_count"] == 2
    recs = client.get(f"/api/v04/packages/{pid}/records").get_json()["records"]
    assert len(recs) == 2


def test_batch_mapping_rejects_unknown_sheet_and_preserves_zero(v06_client):
    import openpyxl

    client, headers, pid, _ = v06_client
    workbook = openpyxl.Workbook()
    workbook.active.title = "参数"
    workbook.active.append(["数值"])
    workbook.active.append([0])
    data = io.BytesIO()
    workbook.save(data)
    data.seek(0)
    upload = client.post(f"/api/packages/{pid}/files", data={"files": (data, "zero.xlsx"), "paths": '["zero.xlsx"]'}, headers=headers)
    assert upload.status_code == 201
    aid = upload.get_json()["assets"][0]["id"]
    url = f"/api/v04/assets/{aid}/table-batch-candidates"
    payload = {"record_kind": "property", "column_map": {"param_value": 0}}
    invalid = client.post(url, json={**payload, "sheet_id": "missing"}, headers=headers)
    assert invalid.status_code == 400
    result = client.post(url, json=payload, headers=headers)
    assert result.status_code == 201
    candidate = result.get_json()["created"][0]
    assert candidate["proposed_content"]["param_value"] == "0"


def test_table_formula_and_units_survive_parse_and_candidate_mapping(v06_client):
    import openpyxl
    client, headers, pid, _ = v06_client
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["数值", "单位", "条件"])
    ws.append(["=1+1", "mm", "20℃"])
    data = io.BytesIO(); wb.save(data); data.seek(0)
    result = client.post(f"/api/packages/{pid}/files", data={"files": (data, "formula.xlsx"), "paths": '["formula.xlsx"]'}, headers=headers)
    aid = result.get_json()["assets"][0]["id"]
    detail = client.get(f"/api/assets/{aid}").get_json()
    assert detail["table_data"][0]["rows"][0][0] == "=1+1"
    assert detail["table_data"][0]["cell_formulas"]["1:0"] == "=1+1"
    candidate = client.post(f"/api/v04/assets/{aid}/table-batch-candidates", json={"column_map": {"param_value": 0, "param_unit": 1, "condition": 2}}, headers=headers).get_json()["created"][0]
    assert candidate["proposed_content"]["params"] == [{"name": "参数", "value": "=1+1", "unit": "mm", "condition": "20℃"}]


def test_object_relations_crud_and_export(v06_client):
    client, headers, pid, _ = v06_client
    o1 = client.post(f"/api/v04/packages/{pid}/objects", json={"name": "门体V2"}, headers=headers).get_json()["object"]
    o2 = client.post(f"/api/v04/packages/{pid}/objects", json={"name": "门体V1"}, headers=headers).get_json()["object"]
    created = client.post(
        f"/api/v04/packages/{pid}/object-relations",
        json={"source_object_id": o1["id"], "relation_type": "replaces", "target_object_id": o2["id"], "note": "优化防刮手圆角"},
        headers=headers,
    )
    assert created.status_code == 201
    rel = created.get_json()["object_relation"]
    assert rel["review_state"] == "unreviewed"

    confirmed = client.patch(
        f"/api/v04/object-relations/{rel['id']}",
        json={"revision": rel["revision"], "review_state": "confirmed"},
        headers=headers,
    )
    assert confirmed.status_code == 200
    assert confirmed.get_json()["object_relation"]["review_state"] == "confirmed"

    # Verify object_relations.jsonl is exported in V0.4/V0.6 delivery snapshot
    pv = client.post(f"/api/v04/packages/{pid}/export-preview", json={"scope": "all", "originals": False}, headers=headers).get_json()
    built = client.post(f"/api/v04/packages/{pid}/export", json={"preview_id": pv["preview_id"], "snapshot_revision": pv["snapshot_revision"]}, headers=headers).get_json()
    dl = client.get(built["download_url"])
    assert dl.status_code == 200
    with zipfile.ZipFile(io.BytesIO(dl.data), "r") as zf:
        assert "object_relations.jsonl" in zf.namelist()
        rows = [json.loads(l) for l in zf.read("object_relations.jsonl").decode("utf-8").splitlines() if l.strip()]
        assert len(rows) == 1
        assert rows[0]["relation_type"] == "replaces"


def test_local_llm_opt_in_and_mock_extraction(v06_client):
    client, headers, pid, _ = v06_client
    cfg = client.get("/api/v04/llm/config").get_json()["config"]
    assert cfg["enabled"] is False

    # Disabled by default -> extract must fail cleanly without network call
    with pytest.raises(ValueError, match="关闭状态"):
        extract_candidates_via_llm({"filename": "spec.txt", "text": "门板采用ABS材料，壁厚1.8mm"}, merge_llm_config(None))

    # Save config with API key -> key must be masked in GET response
    saved = client.patch(
        "/api/v04/llm/config",
        json={"enabled": True, "provider": "openai_compatible", "endpoint": "http://127.0.0.1:11434/v1/chat/completions", "model": "qwen2.5:7b", "api_key": "local-secret-123"},
        headers=headers,
    ).get_json()["config"]
    assert saved["enabled"] is True
    assert saved["api_key_configured"] is True
    assert "api_key" not in saved

    # Mock transport for OpenAI-compatible response
    def fake_transport(url, hdrs, body, timeout):
        return {
            "choices": [{
                "message": {
                    "content": '```json\n[{"object_name":"内胆","record_kind":"manufacturing_constraint","quote":"内胆壁厚不小于1.6mm","content":{"constraint_category":"注塑","limit_spec":"壁厚≥1.6mm","summary":"内胆最小壁厚要求"}}]\n```'
                }
            }]
        }

    items = extract_candidates_via_llm(
        {"filename": "spec.txt", "relative_path": "spec.txt", "text": "内胆采用HIPS材料，壁厚不小于1.6mm。"},
        merge_llm_config({"enabled": True, "endpoint": "http://127.0.0.1:11434/v1/chat/completions", "model": "qwen2.5:7b"}),
        transport=fake_transport,
    )
    assert len(items) == 1
    assert items[0]["record_kind"] == "manufacturing_constraint"
    assert probe_llm_connection(merge_llm_config({"enabled": True}), transport=fake_transport)["ok"] is True
    assert len(parse_llm_items("[]")) == 0


def test_research_multi_zip_compare_and_merge(v06_client):
    client, headers, _, _ = v06_client
    objs = [{"id": "o1", "name": "门板", "type_key": "component"}]
    rec_a = [{"id": "r1", "object_id": "o1", "record_kind": "property", "content": {"materials": ["ABS"], "params": [{"name": "壁厚", "value": "1.6", "unit": "mm"}]}, "review_state": "confirmed"}]
    rec_b_same = [{"id": "r2", "object_id": "o1", "record_kind": "property", "content": {"materials": ["ABS"], "params": [{"name": "壁厚", "value": "1.6", "unit": "mm"}]}, "review_state": "confirmed"}]
    rec_b_diff = [{"id": "r3", "object_id": "o1", "record_kind": "property", "content": {"materials": ["不锈钢"], "params": [{"name": "壁厚", "value": "2.0", "unit": "mm"}]}, "review_state": "confirmed"}]

    z_a = _make_delivery_zip(objs, rec_a)
    z_b_same = _make_delivery_zip(objs, rec_b_same)
    z_b_diff = _make_delivery_zip(objs, rec_b_diff)

    rep_ok = compare_delivery_zips([("工程师A.zip", z_a), ("工程师B.zip", z_b_same)])
    assert rep_ok["exact_agreement_rate"] == 100.0
    assert rep_ok["meets_target_95"] is True
    assert rep_ok["discrepancies"] == []

    rep_diff = compare_delivery_zips([("工程师A.zip", z_a), ("工程师C.zip", z_b_diff)])
    assert rep_diff["meets_target_95"] is False
    assert len(rep_diff["discrepancies"]) == 1

    # Test HTTP endpoints for compare-zips and merge-zips
    cmp_resp = client.post(
        "/api/v04/research/compare-zips",
        data={"files": [(io.BytesIO(z_a), "a.zip"), (io.BytesIO(z_b_same), "b.zip")]},
        headers=headers,
    )
    assert cmp_resp.status_code == 200
    assert cmp_resp.get_json()["meets_target_95"] is True

    mrg_resp = client.post(
        "/api/v04/research/merge-zips",
        data={"files": [(io.BytesIO(z_a), "a.zip"), (io.BytesIO(z_b_diff), "c.zip")]},
        headers=headers,
    )
    assert mrg_resp.status_code == 200
    with zipfile.ZipFile(io.BytesIO(mrg_resp.data), "r") as zf:
        manifest = json.loads(zf.read("merge_manifest.json").decode("utf-8"))
        assert manifest["merged_object_count"] == 1
        assert manifest["merged_record_count"] == 2
        assert manifest["conflict_group_count"] == 1


def test_filtered_mapping_and_decision_history(v06_client):
    client, headers, pid, _ = v06_client
    source = "部件,材料,值,单位,条件\n甲,ABS,1,mm,测试\n乙,PC/ABS,0,,A|B\n".encode()
    upload = client.post(f"/api/packages/{pid}/files", headers=headers,
                         data={"files": (io.BytesIO(source), "test.csv"), "paths": '["test.csv"]'})
    aid = upload.get_json()["assets"][0]["id"]
    url = f"/api/v04/assets/{aid}/table-batch-candidates"
    request = {"row_indices": [1], "column_map": {"object_name": 0, "material": 1,
               "param_value": 2, "param_unit": 3, "condition": 4}}
    for indices in [[], [-1], [True], [0, 2]]:
        assert client.post(url, headers=headers, json={**request, "row_indices": indices}).status_code == 400
    assert client.post(url, headers=headers, json={**request, "header_row": 1}).status_code == 409
    result = client.post(url, headers=headers, json=request).get_json()
    candidate, = result["created"]
    assert candidate["proposed_content"]["materials"] == ["PC/ABS"]
    assert candidate["proposed_content"]["params"] == [
        {"name": "参数", "value": "0", "unit": "", "condition": "A|B"}]
    cid = candidate["id"]
    package = f"/api/v04/packages/{pid}"
    batch = package + "/candidates/batch-resolve"
    decision = {"decision": "deferred", "reason": "待复核", "revisions": {cid: 1}, "candidate_ids": [cid]}
    assert client.post(batch, headers=headers, json=decision).get_json()["resolved_count"] == 1
    assert client.post(batch, headers=headers, json={**decision, "decision": "accepted"}).get_json()["error_count"] == 1
    assert client.post(url, headers=headers, json=request).get_json()["skipped_count"] == 1
    assert client.get(package + "/records").get_json()["records"] == []
    saved, = client.get(package + "/candidates").get_json()["candidates"]
    assert saved["state"] == "deferred" and saved["decisions"][0]["reason"] == "待复核"
