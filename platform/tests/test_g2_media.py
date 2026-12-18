"""Synthetic and bounded CSV/XLSX previews; no workstation data."""
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import pytest
from openpyxl import Workbook

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import g2_media as media
from g2_domain import Problem


def test_csv_bytes_and_coordinates(tmp_path):
    src = tmp_path / "opaque"
    src.write_bytes('\ufeff编号,说明\r\n001,"内,外"\r\n\r\n0,"上\n下"\r\n'.encode())
    assert media.sheet(src, "材料.CSV") == {
        "sheet": "CSV", "rows": [["编号", "说明"], ["001", "内,外"], [], ["0", "上\n下"]]
    }


def test_csv_boundary(tmp_path):
    src = tmp_path / "opaque"
    src.write_bytes(b"X\n" * 10001)
    assert len(media.sheet(src, "a.csv")["rows"]) == 10001
    src.write_bytes(b"X\n" * 10002)
    with pytest.raises(Problem) as ex:
        media.sheet(src, "a.csv")
    assert ex.value.code == "LIMIT"


@pytest.mark.parametrize("payload", [b"", b'"unterminated', b"x\0y", b"\xff", b"," * 256, b"a" * 32001])
def test_csv_invalid(tmp_path, payload):
    src = tmp_path / "opaque"
    src.write_bytes(payload)
    with pytest.raises(Problem):
        media.sheet(src, "a.csv")


def make(path, edit=None):
    book = Workbook()
    ws = book.active
    ws.title = "原始"
    ws["A1"], ws["B3"], ws["C3"], ws["D3"] = "001", 0, False, "中文"
    book.create_sheet("第二张")["A1"] = "其他"
    if edit:
        edit(ws)
    book.save(path)
    book.close()


def test_xlsx_first_sheet(tmp_path):
    src = tmp_path / "opaque"
    make(src)
    assert media.sheet(src, "b.xlsx") == {
        "sheet": "原始", "rows": [["001"], [], ["", "0", "FALSE", "中文"]]
    }


@pytest.mark.parametrize("edit", [
    lambda ws: ws.__setitem__("A4", "=A1"),
    lambda ws: ws.__setitem__("A10002", "overflow"),
    lambda ws: ws.__setitem__("IW1", "overflow"),
    lambda ws: ws.merge_cells("A1:C1"),
    lambda ws: setattr(ws.row_dimensions[3], "hidden", True),
    lambda ws: setattr(ws.column_dimensions["C"], "hidden", True),
    lambda ws: setattr(ws, "sheet_state", "hidden"),
    lambda ws: setattr(ws["B3"], "hyperlink", "https://example.org/"),
])
def test_xlsx_restricted(tmp_path, edit):
    src = tmp_path / "opaque"
    make(src, edit)
    with pytest.raises(Problem):
        media.sheet(src, "b.xlsx")


def test_bad_container_and_expansion(tmp_path, monkeypatch):
    src = tmp_path / "opaque"
    for label in ("b.xlsx", "b.xls"):
        src.write_bytes(b"not a workbook")
        with pytest.raises(Problem):
            media.sheet(src, label)
    make(src)
    with ZipFile(src, "a", ZIP_DEFLATED) as arc:
        arc.writestr("xl/extra.xml", b"x" * 200000)
    monkeypatch.setattr(media, "MAX_XML", 100000)
    with pytest.raises(Problem) as ex:
        media.sheet(src, "data.xlsx")
    assert ex.value.code == "LIMIT"


def test_shared_and_sparse_limit(tmp_path, monkeypatch):
    original, src = tmp_path / "initial", tmp_path / "opaque"
    make(original)
    with ZipFile(original) as before, ZipFile(src, "w", ZIP_DEFLATED) as out:
        for name in before.namelist():
            value = before.read(name)
            if name == "xl/worksheets/sheet1.xml":
                value = value.replace(b't="inlineStr"><is><t>001</t></is>', b't="s"><v>0</v>')
            out.writestr(name, value)
        out.writestr("xl/sharedStrings.xml",
                     b'<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                     b'<si><t>shared</t></si></sst>')
    assert media.sheet(src, "a.xlsx")["rows"][0] == ["shared"]
    monkeypatch.setattr(media, "MAX_CELLS", 11)
    with pytest.raises(Problem) as ex:
        media.sheet(src, "a.xlsx")
    assert ex.value.code == "LIMIT"
