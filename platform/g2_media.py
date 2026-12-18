"""Bounded first-sheet previews. Preserve A1 coordinates and raw numeric lexemes."""
from __future__ import annotations

import csv
from pathlib import Path
import re
from zipfile import ZipFile

from defusedxml import ElementTree as ET
from openpyxl.utils.cell import coordinate_to_tuple

from g2_domain import Problem, require
from g2_exchange import ExchangeError, _archive, _zip_prefix

MAX_ROWS = 10_001
MAX_COLS = 256
MAX_CELLS = 250_000
MAX_TEXT = 8 << 20
MAX_XML = 32 << 20
MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
LIMIT_MESSAGE = "表格超出预览范围，请拆分为较小的可核副本"
UNSAFE = "表内有隐藏、合并、公式或外部引用，请提供已核准的纯值副本"


def _limit(ok):
    require(ok, "LIMIT", LIMIT_MESSAGE)


class _Grid:
    def __init__(self):
        self.rows = []
        self.width = self.size = 0

    def append(self, number, values):
        require(number > len(self.rows))
        self.width = max(self.width, len(values))
        _limit(number <= MAX_ROWS and self.width <= MAX_COLS and number * self.width <= MAX_CELLS)
        for value in values:
            require("\0" not in value)
            _limit(len(value) <= 32_000)
            self.size += len(value.encode("utf-8"))
            _limit(self.size <= MAX_TEXT)
        self.rows.extend([] for _ in range(number - len(self.rows) - 1))
        self.rows.append(values)

    def result(self, name):
        require(name.strip() and self.size, "INVALID", "首表没有可读取的内容")
        return {"sheet": name, "rows": self.rows}


def _csv(path):
    grid = _Grid()
    with path.open("rb") as src:
        record_bytes = 0

        def lines():
            nonlocal record_bytes
            while True:
                b = src.readline(131073)
                if not b:
                    return
                _limit(len(b) <= 131072)
                record_bytes += len(b)
                _limit(record_bytes <= 256 << 10)
                if src.tell() == len(b):
                    b = b.removeprefix(b"\xef\xbb\xbf")
                yield b.decode("utf-8")
        for i, values in enumerate(csv.reader(lines(), strict=True), 1):
            grid.append(i, values)
            record_bytes = 0
    return grid.result("CSV")


def _entries(archive, name, tag):
    """Yield one XML row/string at a time, discarding processed children."""
    with archive.open(name) as src:
        stack = []
        nodes = 0
        active = None
        for event, node in ET.iterparse(src, events=("start", "end"), forbid_dtd=True):
            if event == "start":
                stack.append(node)
                nodes += 1
                _limit(len(stack) <= 32 and nodes <= 800_000)
                if node.tag == tag:
                    require(active is None)
                    active = nodes
                if active is not None:
                    _limit(nodes - active <= 4096)
                require(node.tag not in {MAIN + "f", MAIN + "mergeCell", MAIN + "hyperlink"}
                        and node.get("hidden", "0") in {"0", "false"}, "INVALID", UNSAFE)
                continue
            stack.pop()
            if node.tag == tag:
                active = None
                yield node
                stack[-1].remove(node)
            elif not any(parent.tag == tag for parent in stack) and stack:
                stack[-1].remove(node)


def _text(node):
    return "".join(item.text or "" for item in node.iter(MAIN + "t"))


def _workbook(archive):
    _archive(archive)
    _limit(len(archive.infolist()) <= 512)
    _limit(sum(i.file_size for i in archive.infolist()) <= MAX_XML)
    names = set(archive.namelist())
    require({"xl/workbook.xml", "xl/_rels/workbook.xml.rels", "_rels/.rels",
             "[Content_Types].xml"} <= names)
    targets = {}
    for name in names:
        low = name.lower()
        require(not low.endswith((".bin", ".zip", ".exe", ".js", ".vbs"))
                and "/embeddings/" not in low and "/externallinks/" not in low, "INVALID", UNSAFE)
        if low.endswith(".rels"):
            _limit(archive.getinfo(name).file_size <= 256 << 10)
            for rel in ET.fromstring(archive.read(name), forbid_dtd=True):
                require(rel.get("TargetMode", "Internal") == "Internal", "INVALID", UNSAFE)
                if name == "xl/_rels/workbook.xml.rels":
                    key = rel.attrib["Id"]
                    require(key not in targets)
                    targets[key] = rel
    _limit(archive.getinfo("xl/workbook.xml").file_size <= 512 << 10)
    book = ET.fromstring(archive.read("xl/workbook.xml"), forbid_dtd=True)
    sheet_info = book.find(MAIN + "sheets/" + MAIN + "sheet")
    require(sheet_info is not None and sheet_info.get("state", "visible") == "visible",
            "INVALID", UNSAFE)
    rel = targets[sheet_info.attrib[REL]]
    require(rel.attrib["Type"].endswith("/worksheet"))
    target = rel.attrib["Target"]
    filename = target[1:] if target.startswith("/") else "xl/" + target
    require(re.fullmatch(r"xl/worksheets/[^/]+\.xml", filename))
    shared = []
    if "xl/sharedStrings.xml" in names:
        _limit(archive.getinfo("xl/sharedStrings.xml").file_size <= MAX_TEXT)
        for item in _entries(archive, "xl/sharedStrings.xml", MAIN + "si"):
            _limit(len(shared) < MAX_CELLS)
            shared.append(_text(item))

    grid = _Grid()
    for row in _entries(archive, filename, MAIN + "row"):
        number = int(row.attrib["r"])
        _limit(number <= MAX_ROWS)
        values = []
        for cell in row.findall(MAIN + "c"):
            ref = cell.attrib["r"]
            require(re.fullmatch(r"[A-Z]{1,3}[1-9][0-9]{0,6}", ref))
            row_index, col = coordinate_to_tuple(ref)
            require(row_index == number and col > len(values))
            _limit(col <= MAX_COLS)
            kind = cell.get("t", "n")
            value = cell.findtext(MAIN + "v", default="")
            if kind == "s":
                index = int(value)
                require(0 <= index < len(shared))
                value = shared[index]
            elif kind == "inlineStr":
                value = _text(cell)
            elif kind == "b":
                require(value in {"0", "1"})
                value = "TRUE" if value == "1" else "FALSE"
            elif kind == "n":
                require(not value or re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", value),
                        "INVALID", "表内数值无法核对")
            else:
                require(kind in {"str", "d"}, "INVALID", "表内存在无法核对的值")
            values.extend([""] * (col - len(values) - 1))
            values.append(value)
        grid.append(number, values)
    return grid.result(sheet_info.attrib["name"])


def sheet(path: Path, label: str) -> dict:
    """Preview the first worksheet only. Reject over-budget files without truncation."""
    try:
        ext = Path(label).suffix.casefold()
        if ext == ".csv":
            _limit(path.stat().st_size <= MAX_TEXT)
            return _csv(path)
        require(ext == ".xlsx", "INVALID", "仅支持 UTF-8 CSV 或 XLSX")
        _limit(path.stat().st_size <= MAX_XML)
        with path.open("rb") as src:
            _zip_prefix(src)
            with ZipFile(src) as archive:
                return _workbook(archive)
    except Problem:
        raise
    except ExchangeError as exc:
        raise Problem(exc.code, "表格容器无效或超出限制") from exc
    except Exception as exc:
        raise Problem("INVALID", "无法读取表格，请检查格式与编码") from exc
