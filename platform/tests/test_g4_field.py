import sys
from pathlib import Path

import pytest
from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from g4_field import template, inspect_book

BUILD = "a"*40


def test_blank_and_duplicate(tmp_path):
    path = tmp_path/"observations.xlsx"
    template(path)
    with pytest.raises(FileExistsError):
        template(path)
    assert len(inspect_book(path, BUILD)) == 7+5+56+7+8
    b = load_workbook(path)
    b["现场"]["A2"] = "小家电"
    b.save(path)
    with pytest.raises(ValueError):
        inspect_book(path, BUILD)


def test_completeness_is_build_and_evidence_scoped(tmp_path):
    path = tmp_path/"observations.xlsx"
    template(path)
    b = load_workbook(path)
    for sheet in b:
        for n, row in enumerate(sheet.iter_rows(min_row=2)):
            for c in row:
                name = sheet.cell(1, c.column).value
                if name in ("类别", "场景"):
                    continue
                c.value = {"批次代号": f"lot-{n}", "来源": "授权实样", "保留至": "2099-01-01",
                           "构建": BUILD, "适用": "是", "实样结果": "通过", "试用结果": "通过",
                           "对照结果": "正确", "第二人": "B"}.get(name, 1 if name.endswith(("数", "秒")) else "A")
    b.save(path)
    assert not inspect_book(path, BUILD)
    assert len(inspect_book(path, "b"*40)) == 56
    b["资料"]["C2"] = "演练"
    b["资料"]["I3"] = "2000-01-01"
    b["现场"]["M5"] = "A"
    b["现场"]["Y6"] = "误解"
    b["现场"]["C7"] = "否"
    b["现场"]["O8"] = -1
    b["现场"]["AC9"] = None
    for cell in b["资料"]["S"][1:]:
        cell.value = "否"
    b["现场"]["AA10"] = "未签认"
    b.save(path)
    gaps = "\n".join(inspect_book(path, BUILD))
    assert "模型 缺覆盖" in gaps and "洗衣机 完整预备 现场" in gaps
    for marker in ("冰箱 资料", "洗衣机 资料", "独立双人", "排除依据", "非负整数", "企业补件 现场", "受限现场 现场"):
        assert marker in gaps
    b["现场"]["A2"] = "=1"
    b.save(path)
    with pytest.raises(ValueError):
        inspect_book(path, BUILD)
