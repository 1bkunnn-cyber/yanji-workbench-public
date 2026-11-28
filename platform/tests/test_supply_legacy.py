"""M0 reliability regression tests: T01 per-sheet table headers & raw rows, T03 migration target protection."""
from __future__ import annotations

import io
import openpyxl

from conftest import create_pkg, png, upload_bytes


def _two_sheet_workbook() -> bytes:
    wb = openpyxl.Workbook()
    ws1 = wb.active
    ws1.title = "主材料清单"
    ws1.append(["实操测试声明：以下数据非甲方量产参数"])
    ws1.append(["", "", ""])  # blank line in original file (row index 1)
    ws1.append(["部件", "材料", "工艺"])  # row index 2 (trimmed index 1)
    ws1.append(["内胆风道盖", "ABS", "注塑成型"])  # row index 3 (trimmed index 2)

    ws2 = wb.create_sheet("供应商待补")
    ws2.append(["对象", "缺项说明"])
    ws2.append(["门体密封条", "缺少材料牌号与阻燃等级"])
    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


def test_header_change_only_affects_selected_sheet(client):
    pid = create_pkg(client)
    aid = upload_bytes(client, pid, "multi.xlsx", _two_sheet_workbook())["id"]
    before = client.get(f"/api/assets/{aid}").get_json()["table_data"]
    assert len(before) == 2
    assert before[1]["headers"] == ["对象", "缺项说明"]
    assert before[1]["rows"] == [["门体密封条", "缺少材料牌号与阻燃等级"]]

    # Multi-sheet file without explicit sheet_id must return 400 rather than mutating all sheets
    bad = client.patch(f"/api/assets/{aid}/table-header", json={"header_row": 1})
    assert bad.status_code == 400

    res = client.patch(f"/api/assets/{aid}/table-header", json={"header_row": 1, "sheet_id": "sheet-0"})
    assert res.status_code == 200
    sheets = res.get_json()["table_data"]
    assert sheets[0]["headers"] == ["部件", "材料", "工艺"]
    assert sheets[0]["rows"] == [["内胆风道盖", "ABS", "注塑成型"]]
    # Sheet 2 must stay completely untouched
    assert sheets[1]["header_row"] == 0
    assert sheets[1]["headers"] == ["对象", "缺项说明"]
    assert sheets[1]["rows"] == [["门体密封条", "缺少材料牌号与阻燃等级"]]


def test_mapped_row_keeps_raw_coordinates(client):
    pid = create_pkg(client)
    aid = upload_bytes(client, pid, "multi.xlsx", _two_sheet_workbook())["id"]
    sheets = client.patch(f"/api/assets/{aid}/table-header", json={"header_row": 1, "sheet_id": "sheet-0"}).get_json()["table_data"]
    # Original workbook row 0=disclaimer, 1=empty(skipped), 2=header, 3=data row 0
    assert sheets[0]["raw_row_indices"] == [0, 2, 3]
    trimmed_data_idx = sheets[0]["header_row"] + 1 + 0
    assert sheets[0]["raw_row_indices"][trimmed_data_idx] == 3


def test_migration_refuses_edited_target(client):
    pid = create_pkg(client)
    v1_id = upload_bytes(client, pid, "spec.png", png())["id"]
    p1 = client.get(f"/api/assets/{v1_id}").get_json()["pages"][0]["id"]
    client.put(
        f"/api/assets/{v1_id}/annotation",
        json={
            "revision": 0,
            "fields": {"part": "门板", "description": "V1旧说明"},
            "objects": [{"id": "o1", "name": "内胆风道盖", "params": [{"name": "壁厚", "value": "1.2", "unit": "mm"}]}],
            "regions": [{"id": "r1", "page_id": p1, "type": "rect", "x": 0.1, "y": 0.1, "width": 0.2, "height": 0.2, "label": "旧区"}],
        },
    )

    v2_bytes = bytearray(png()) + b"\x00v2"
    v2_id = upload_bytes(client, pid, "spec.png", bytes(v2_bytes))["id"]
    # Edit V2 first
    client.put(
        f"/api/assets/{v2_id}/annotation",
        json={
            "revision": 0,
            "fields": {"part": "门板", "description": "V2本版补充：壁厚改为1.4mm"},
            "objects": [{"id": "o2", "name": "内胆风道盖", "params": [{"name": "壁厚", "value": "1.4", "unit": "mm"}]}],
            "regions": [],
        },
    )
    # Re-migrating V1 onto edited V2 without overwrite must return 409 and preserve V2 content
    blocked = client.post(f"/api/assets/{v2_id}/migrate-annotation", json={"source_asset_id": v1_id})
    assert blocked.status_code == 409
    v2_after = client.get(f"/api/assets/{v2_id}").get_json()["annotation"]
    assert v2_after["revision"] == 1
    assert "V2本版补充" in v2_after["fields"]["description"]
    assert v2_after["objects"][0]["params"][0]["value"] == "1.4"


def test_migration_rejects_other_version_family(client):
    pid = create_pkg(client)
    a_id = upload_bytes(client, pid, "a.png", png((10, 20, 30)))["id"]
    b_id = upload_bytes(client, pid, "b.png", png((40, 50, 60)))["id"]
    res = client.post(f"/api/assets/{b_id}/migrate-annotation", json={"source_asset_id": a_id})
    assert res.status_code == 400
