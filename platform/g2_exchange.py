"""Signed, offline G2 exchange. Caller supplies an approved projection and a
purpose/sender-scoped trust store. No application database or private key storage.
"""
from __future__ import annotations

import base64
import copy
import hashlib
import json
import math
import re
import stat
import struct
import uuid
from collections import defaultdict
from contextlib import contextmanager
from datetime import datetime, timezone
from graphlib import TopologicalSorter
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED, ZIP_STORED

import rfc8785
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from defusedxml import ElementTree
from openpyxl import Workbook, load_workbook
from openpyxl.utils.cell import range_boundaries

TASK, DELIVERY, RECEIPT = "yanji.task/2", "yanji.delivery/3", "yanji.receipt/1"
DOMAIN = b"yanji-manifest-v1\0"
MAX_MEMBER, MAX_TOTAL, MAX_COUNT = 512 << 20, 2 << 30, 10000
MEMORY_LIMIT = 64 << 20
SHEETS = "项目 贡献者 批次 任务 资料 记录 对象 知识点 证据 关系 标注 跟进 决定 答复片段 来源行 位置绑定 比较 数值说明 原文核对 交付项".split()
# '?' indicates a required but nullable field, not an optional column.
FIELDS = {
    "project": "name category custom background nature",
    "actors": "actor_id alias identity",
    "batches": "batch_id round instruction mode codebook?",
    "tasks": "task_id revision batch_id question completion? asset_ids theme?",
    "assets": "asset_id version label source library_id? source_key form sha256? previous_id? included",
    "records": "record_id revision actor_id operator_id editor_id? at sequence text task_id? reference_ids",
    "objects": "object_id label code?",
    "claims": "claim_id revision record_id kind text condition? exception? span?",
    "evidence": "evidence_id revision asset_id locator checked",
    "links": "link_id revision from_type from_id predicate to_type to_id note?",
    "annotations": "annotation_id revision task_id? record_id? object_id? evidence_id actor_id at field raw unit? condition? exception? action value? candidate_id? note? operator_id editor_id? row_id? candidate_revision? answer_task_ids",
    "followups": "followup_id record_id? annotation_id? task_id? question? department? requested reason? status owner_id? result?",
    "decisions": "decision_id record_id? annotation_id? revision actor_id at kind value basis? method? target_version? result?",
    "answer_spans": "record_id revision start end task_id task_revision",
    "rows": "row_id asset_id field source_key sheet range source_sha256",
    "bindings": "binding_id revision target_type target_id target_revision evidence_id evidence_revision object_id? role ordinal",
    "comparisons": "claim_id revision dimension direction condition?",
    "quantities": "annotation_id revision nature operator lower? upper? lower_inclusive? upper_inclusive? nominal? minus? plus?",
    "source_checks": "check_id target_type target_id target_revision evidence_id evidence_revision actor_id at result",
    "items": "item_id target_type target_id revision? payload_sha256 base_revision? base_sha256? depends_on requirement_ids members",
    "requirements": "requirement_id task_id? task_revision? instruction asset_ids must_review",
    "positions": "position_id revision asset_id locator",
    "candidates": "candidate_id revision task_id position_id position_revision row_id? field raw unit? condition? suggestion nature origin rule_version",
    "events": "receipt_id package_id sha256 batch_id round at status previous_receipt_id?",
    "results": "receipt_id item_id target_type target_id revision? payload_sha256 outcome acceptance reason_code?",
    "notices": "notice_id receipt_id item_id revision? payload_sha256 action replacement_id? prior_notice_id?",
}
TABLES = {
    TASK: "batches tasks assets requirements positions rows candidates".split(),
    DELIVERY: list(FIELDS)[1:20],
    RECEIPT: ["events", "results", "notices"],
}
COLUMNS = {t: fields.replace("?", "").split() for t, fields in FIELDS.items()}
KEY_WIDTH = dict(batches=2, answer_spans=5, rows=3, bindings=2, comparisons=2,
                 quantities=2, results=2)
ROOTS = ("asset", "task", "record", "annotation")
BOOL = set("custom checked requested included lower_inclusive upper_inclusive must_review can_delegate".split())
NUM = set("revision round sequence ordinal generation snapshot_revision start end bytes".split())
NATURE = "measured nominal target limit estimate unknown"


class ExchangeError(ValueError):
    def __init__(self, code="INVALID", field="package"):
        self.code, self.field = code, field
        super().__init__(f"{code}: {field}")


def _require(ok, field="package", code="INVALID"):
    if not ok:
        raise ExchangeError(code, field)


@contextmanager
def _boundary():
    try:
        yield
    except (ExchangeError, OSError):
        raise
    except Exception as exc:
        # Never return untrusted text or paths as a diagnostic.
        raise ExchangeError() from exc


def canonical(obj):
    with _boundary():
        return rfc8785.dumps(obj)


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def key_id(public_key):
    return digest(public_key.public_bytes(Encoding.Raw, PublicFormat.Raw))


def _unique(pairs):
    out = dict(pairs)
    _require(len(out) == len(pairs))
    return out


def _json(blob):
    obj = json.loads(blob.decode("utf-8"), object_pairs_hook=_unique)
    _require(type(obj) is dict and canonical(obj) == blob)
    return obj


def _id(value):
    _require(type(value) is str and re.fullmatch("[a-zA-Z0-9_-]{1,64}", value), "id")


def _instant(value):
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def _one(value, choices):
    _require(value in choices.split(), "enum")


def _fields(row, spec):
    names = spec.split()
    _require(type(row) is dict and row.keys() == {n.rstrip("?") for n in names}, "fields")
    for field in names:
        k = field.rstrip("?")
        v = row[k]
        if v is None and k != field:
            continue
        if k in BOOL:
            _require(type(v) is bool, k)
        elif k in NUM or k.endswith("_revision"):
            _require(type(v) is int and int(k not in {"start", "bytes"}) <= v < 2**53, k)
        elif k.endswith("_ids") or k in {"members", "depends_on"}:
            _require(type(v) is list and sorted(set(map(canonical, v))) == list(map(canonical, v)), k)
            if k.endswith("_ids"):
                for i in v:
                    _id(i)
        elif k in ("span", "locator", "key"):
            _require(type(v) is (dict if k == "locator" else list), k)
        elif k.endswith("sha256"):
            _require(re.fullmatch("[0-9a-f]{64}", v), k)
        elif k.endswith("_id") or k in {"sender", "recipient"}:
            _id(v)
        elif k in {"at", "created_at", "expires_at"}:
            _require(_instant(v).strftime("%Y-%m-%dT%H:%M:%SZ") == v, k)
        else:
            _require(type(v) is str and v.strip(), k)


def _key(table, row):
    return tuple(row[k] for k in COLUMNS[table][:KEY_WIDTH.get(table, 1)])


def _span(pair, length):
    _require(len(pair) == 2 and all(type(x) is int for x in pair)
             and 0 <= pair[0] < pair[1] <= length, "span")


def _range(value):
    _require(re.fullmatch(r"[A-Z]{1,3}[1-9]\d{0,6}(:[A-Z]{1,3}[1-9]\d{0,6})?", value), "range")
    a, b, c, d = range_boundaries(value)
    _require(a <= c <= 16384 and b <= d <= 1048576, "range")


def _locator(loc):
    kind = loc["type"]
    fields = {"page": "page rect", "image": "rect", "text": "start end rendition",
              "sheet": "sheet range", "model": "node camera", "file": ""}
    if kind == "model" and "rendition" in loc:
        _require(re.fullmatch(r"glb-sha256:[a-f0-9]{64}", loc["rendition"]))
        fields[kind] += " rendition"
    if kind == "page" and "rendition" in loc:
        _require(re.fullmatch(r"pdf-sha256:[a-f0-9]{64}", loc["rendition"]))
        fields[kind] += " rendition"
    _require(loc.keys() == {"type", *fields[kind].split()}, "locator")
    if kind == "page":
        _require(type(loc["page"]) is int and loc["page"] > 0)
    if kind == "text":
        _fields(loc, "type start end rendition")
        _span([loc["start"], loc["end"]], 2**53 - 1)
    if kind == "sheet":
        _fields(loc, "type sheet range")
        _range(loc["range"])
    if kind == "model":
        _require(type(loc["node"]) is str and loc["node"].strip())
    if kind == "model" or kind == "image" or loc.get("rect") is not None:
        coords = loc["camera" if kind == "model" else "rect"]
        _require(type(coords) is list and all(type(n) in (int, float) and math.isfinite(n) for n in coords))
        if kind == "model":
            _require(len(coords) == 16)
        else:
            x, y, w, h = coords
            _require(min(x, y) >= 0 and min(w, h) > 0 and x+w <= 1 and y+h <= 1)


def _grant(m):
    g = m["grant"]
    _fields(g, "grant_id recipient purpose expires_at? mode revision can_delegate")
    _require(g["mode"] in {"original", "copy", "knowledge"}, "grant.mode", "SCOPE")
    if g["expires_at"]:
        _require(_instant(g["expires_at"]) > max(_instant(m["created_at"]), datetime.now(timezone.utc)),
                 "grant.expires_at", "SCOPE")
    if m["assignment"] is not None:
        _fields(m["assignment"], "assignment_id generation batch_id round")


def _envelope(m, d):
    contract = m["contract"]
    _require(contract in TABLES, "contract", "UNSUPPORTED")
    header = "contract package_id project_id snapshot_revision created_at sender"
    _require(m.keys() == set(header.split()) | {"grant", "assignment", "files", "signature", "counts"}
             | (set() if contract == RECEIPT else {"selection", "scope", "reply_to"}), "manifest")
    _fields({k: m[k] for k in header.split()}, header)
    _grant(m)
    _require(d.keys() == set(TABLES[contract]) | {"project_id", "snapshot_revision"}
             | (set() if contract == RECEIPT else {"project"}), "data")
    _require(d["project_id"] == m["project_id"] and type(d["snapshot_revision"]) is int
             and d["snapshot_revision"] == m["snapshot_revision"], "project")
    _require(canonical(m["counts"]) == canonical({k: len(d[k]) for k in TABLES[contract]}), "counts")
    index = {}
    for table in TABLES[contract]:
        _require(type(d[table]) is list, table)
        index[table] = {}
        prev = b""
        for row in d[table]:
            _fields(row, FIELDS[table])
            key = _key(table, row)
            order = canonical(key)
            _require(order > prev, table)
            prev = order
            index[table][key] = row
    if contract == RECEIPT:
        _receipts(m, d, index)
        return
    _fields(d["project"], FIELDS["project"])
    _one(d["project"]["nature"], "real synthetic unknown")
    _require(len(d["batches"]) == 1, "batches")
    batch = d["batches"][0]
    _one(batch["mode"], "supply open review blind")
    _require(m["selection"] == _selection(d), "selection")
    _one(m["scope"], "full partial")
    a = m["assignment"]
    if a:
        _require(all(a[k] == batch[k] for k in ("batch_id", "round")))
    if contract == TASK:
        _require(a and m["scope"] == "partial" and m["reply_to"] is None)
    else:
        _require(bool(d["items"]), "items")
        reply = m["reply_to"]
        _require((reply is None) == (a is None))
        if a:
            _fields(reply, "package_id snapshot_revision sha256 batch_id round assignment_id generation")
            _require(m["scope"] == "partial" and all(reply[k] == v for k, v in a.items()))
    for asset in d["assets"]:
        _one(asset["source"], "case cmf feedback other")
        _one(asset["form"], "original copy reference")
        _require(asset["included"] == (asset["form"] != "reference"))
        if asset["included"]:
            _require(asset["sha256"] and m["grant"]["mode"] in {"original", asset["form"]}, "assets", "SCOPE")
    for task in d["tasks"]:
        _require(task["batch_id"] == batch["batch_id"])
        for asset_id in task["asset_ids"]:
            _require((asset_id,) in index["assets"])
    for row in d["rows"]:
        _require((row["asset_id"],) in index["assets"])
        _range(row["range"])
    for row in d["positions" if contract == TASK else "evidence"]:
        _require((row["asset_id"],) in index["assets"])
        _locator(row["locator"])
        if m["grant"]["mode"] == "knowledge":
            _require(row["locator"]["type"] == "file", "locator", "SCOPE")
    if contract == TASK:
        _require(not d["candidates"] or batch["mode"] == "review")
        for req in d["requirements"]:
            _require(all((i,) in index["assets"] for i in req["asset_ids"]))
            _require((req["task_id"] is None) == (req["task_revision"] is None))
            if req["task_id"]:
                _require(index["tasks"][(req["task_id"],)]["revision"] == req["task_revision"])
        for row in d["candidates"]:
            _one(row["nature"], NATURE)
            pos = index["positions"][(row["position_id"],)]
            _require(row["position_revision"] == pos["revision"] and (row["task_id"],) in index["tasks"])
            if row["row_id"]:
                _source(row, pos["asset_id"], index)
    else:
        _validate_delivery(d, index)
        _validate_items(d, index)


def _source(row, asset_id, index):
    src = index["rows"][(row["row_id"], asset_id, row["field"])]
    _require(src["source_sha256"] == digest(canonical({k: row[k] for k in ("raw", "unit", "condition", "field")})))


def _selection(d):
    return {t+"_ids": sorted((r[t+"_id"] for r in d.get(t+"s", [])), key=canonical) for t in ROOTS}


def _receipts(m, d, idx):
    _require(d["events"] and len({(e["package_id"], e["sha256"], e["batch_id"], e["round"])
                                 for e in d["events"]}) == 1)
    chain = {}
    for e in d["events"]:
        _one(e["status"], "received quarantined accepted rejected withdrawn disposed")
        if m["assignment"]:
            _require(all(e[k] == m["assignment"][k] for k in ("batch_id", "round")))
        if e["previous_receipt_id"]:
            chain[e["receipt_id"]] = [e["previous_receipt_id"]]
    _require(len({e["previous_receipt_id"] for e in d["events"]}) == len(d["events"]))
    TopologicalSorter(chain).prepare()
    for r in d["results"]:
        status = idx["events"][(r["receipt_id"],)]["status"]
        _one(r["outcome"], "new duplicate conflict excluded")
        _one(r["acceptance"], "pending needs_dependency accepted rejected")
        _require(r["target_type"] in ROOTS and (r["revision"] is None) == (r["target_type"] == "asset"))
        _require(status != "accepted" or r["acceptance"] in {"accepted", "rejected"})
        if r["acceptance"] == "accepted":
            _require(r["outcome"] in {"new", "duplicate"} and status in {"received", "accepted"})
        if r["reason_code"]:
            _one(r["reason_code"], "scope missing stale conflict withdrawn invalid other")
    for r in d["notices"]:
        _require((r["receipt_id"],) in idx["events"])
        _one(r["action"], "correct suspend withdraw disposed")
        _require(r["action"] != "disposed" or r["prior_notice_id"])

def _cell(v):
    if type(v) in (dict, list):
        v = canonical(v).decode("utf-8")
    if type(v) is int and v >= 10**15:
        v = str(v)
    if isinstance(v, str):
        _require(len(v.encode("utf-16-le")) <= 65534, "cell", "LIMIT")
    return v


def _sheet_data(d, t):
    if t == "project":
        cols = ["project_id", "snapshot_revision"] + COLUMNS[t]
        rows = [dict(d[t], project_id=d["project_id"], snapshot_revision=d["snapshot_revision"])]
    else:
        cols, rows = COLUMNS[t], d[t]
    _require(len(rows) < 1048576, "sheet", "LIMIT")
    yield tuple(cols)
    for row in rows:
        yield tuple(_cell(row[c]) for c in cols)


def _workbook(d):
    wb = Workbook()
    wb.remove(wb.active)
    for name, t in zip(SHEETS, FIELDS):
        sheet = wb.create_sheet(name)
        for i, row in enumerate(_sheet_data(d, t), 1):
            for j, value in enumerate(row, 1):
                if value is not None:
                    cell = sheet.cell(i, j, value)
                    if type(value) is str:
                        cell.data_type = "s"
    out = BytesIO()
    wb.save(out)
    return out.getvalue()


def _zip_prefix(f, *, outer=False):
    # Bound the central directory before ZipFile allocates its per-entry objects.
    # G2 limits fit classic single-disk ZIP. ZIP64 and comments are not needed.
    size = f.seek(0, 2)
    _require(22 <= size <= MAX_TOTAL, "archive", "LIMIT")
    f.seek(size - 22)
    signature, disk, first, n, total, length, offset, comment = struct.unpack(
        "<4s4H2LH", f.read(22))
    _require(signature == b"PK\x05\x06" and disk == first == comment == 0 and
             n == total and offset + length == size - 22, "archive")
    _require(total <= MAX_COUNT and length <= 16 << 20, "directory", "LIMIT")
    f.seek(offset)
    directory = f.read(length)
    pos = 0
    for _ in range(total):
        _require(directory[pos:pos+4] == b"PK\x01\x02", "directory")
        name, extra, note = struct.unpack_from("<3H", directory, pos + 28)
        _require(name <= 1024 and not note and not (outer and extra), "directory")
        pos += 46 + name + extra + note
    _require(pos == len(directory), "directory")
    f.seek(0)


def _archive(z):
    _require(len(z.infolist()) <= MAX_COUNT and z.comment == b"", "archive", "LIMIT")
    names, total = set(), 0
    for info in z.infolist():
        name = info.filename
        _require(name == info.orig_filename and name.casefold() not in names and
                 "\\" not in name and ":" not in name and
                 all(seg not in {"", ".", ".."} for seg in name.split("/")), "path")
        _require(stat.S_IFMT(info.external_attr >> 16) in (0, stat.S_IFREG)
                 and info.compress_type in (ZIP_STORED, ZIP_DEFLATED)
                 and not info.flag_bits & 1 and not info.comment, "member")
        total += info.file_size
        _require(info.file_size <= MAX_MEMBER and total <= MAX_TOTAL, "member", "LIMIT")
        names.add(name.casefold())


def _review(blob, d):
    allowed = {"docProps/app.xml", "docProps/core.xml", "xl/theme/theme1.xml",
               "xl/styles.xml", "_rels/.rels", "xl/workbook.xml",
               "xl/_rels/workbook.xml.rels", "[Content_Types].xml"}
    allowed.update(f"xl/worksheets/sheet{i}.xml" for i in range(1, 21))
    _zip_prefix(BytesIO(blob))
    with ZipFile(BytesIO(blob)) as archive:
        _archive(archive)
        _require(set(archive.namelist()) == allowed, "review.members")
        for file in archive.infolist():
            _require(file.file_size <= MEMORY_LIMIT, "review.xml", "LIMIT")
            with archive.open(file) as stream:
                for _, el in ElementTree.iterparse(stream, forbid_dtd=True):
                    tag = el.tag.rsplit("}", 1)[-1]
                    _require(tag not in {"f", "formula", "hyperlink", "externalReference",
                                         "oleObject", "drawing", "definedName", "mergeCell"}
                             and el.get("TargetMode") != "External"
                             and el.get("hidden", "0") in {"0", "false"}
                             and el.get("state", "visible") == "visible", "review.xml")
                    el.clear()
    wb = load_workbook(BytesIO(blob), read_only=True, data_only=False, keep_links=False)
    try:
        _require(wb.sheetnames == SHEETS, "review.sheets")
        for name, t in zip(SHEETS, FIELDS):
            sheet = wb[name]
            expected = _sheet_data(d, t)
            header = next(expected)
            _require(sheet.max_column == len(header) and
                     sheet.max_row == (2 if t == "project" else len(d[t])+1), "review.size")
            rows = sheet.values
            _require(next(rows) == header, "review.headers")
            width = KEY_WIDTH.get(t, 1)
            wanted = {canonical(row[:width]): canonical(row) for row in expected}
            for row in rows:
                _require(wanted.pop(canonical(row[:width]), None) == canonical(row), "review.row")
            _require(not wanted, "review.missing")
    finally:
        wb.close()


def _office(src):
    # Only OOXML document containers are admitted as zip-like attachments.
    _zip_prefix(src)
    with ZipFile(src) as office:
        _archive(office)
        contents = set(office.namelist())
        _require("[Content_Types].xml" in contents and "_rels/.rels" in contents and
                 len(contents & {"word/document.xml", "ppt/presentation.xml", "xl/workbook.xml"}) == 1,
                 "attachment")
        for name in contents:
            _require(not name.lower().endswith((".zip", ".bin", ".exe", ".js", ".vbs"))
                     and "/embeddings/" not in name, "attachment")
            with office.open(name) as f:
                _require(not f.read(4).startswith(b"PK"), "attachment")
                while f.read(1 << 20):
                    pass


@contextmanager
def _source_file(value):
    if isinstance(value, bytes):
        with BytesIO(value) as f:
            yield f
    else:
        with Path(value).open("rb") as f:
            yield f


def _check_attachment(f):
    magic = f.read(8)
    f.seek(0)
    if magic.startswith(b"PK"):
        _office(f)
    else:
        _require(not magic.startswith((b"7z\xbc\xaf", b"Rar!", b"\x1f\x8b", b"MZ", b"\x7fELF")),
                 "attachment")
    f.seek(0)


def _pump(source, dest=None):
    h = hashlib.sha256()
    size = 0
    while block := source.read(1 << 20):
        size += len(block)
        _require(size <= MAX_MEMBER, "member", "LIMIT")
        h.update(block)
        if dest is not None:
            dest.write(block)
    return size, h.hexdigest()


def _verify_manifest(m, trusted_keys):
    sig = m["signature"]
    _require(sig.keys() == {"alg", "value", "key_id"} and sig["alg"] == "Ed25519", "signature")
    public_key = trusted_keys.get(sig["key_id"])
    _require(public_key is not None and key_id(public_key) == sig["key_id"], "signature", "SCOPE")
    message = {k: v for k, v in m.items() if k != "signature"}
    binary = base64.b64decode(sig["value"], validate=True)
    _require(base64.b64encode(binary).decode() == sig["value"])
    public_key.verify(binary, DOMAIN + canonical(message))
    _require(m["contract"] in TABLES, "contract", "UNSUPPORTED")
    _grant(m)
    _require(type(m["files"]) is list and m["files"] == sorted(m["files"], key=canonical))
    members = {}
    for item in m["files"]:
        _fields(item, "path bytes sha256")
        path = item["path"]
        _require(path not in members and path != "manifest.json")
        members[path] = item
    return members


def _metadata(z, name, entries=None):
    _require(z.getinfo(name).file_size <= MEMORY_LIMIT, name, "LIMIT")
    blob = z.read(name)
    if entries is not None:
        _require(entries[name]["sha256"] == digest(blob) and entries[name]["bytes"] == len(blob), name)
    return blob


def _read(blob, trusted_keys, attachment_dir, discard, created):
    with _source_file(blob) as f:
        _zip_prefix(f, outer=True)
        _require(f.read(4) == b"PK\x03\x04")
        with ZipFile(f) as z:
            _archive(z)
            m = _json(_metadata(z, "manifest.json"))
            entries = _verify_manifest(m, trusted_keys)
            _require(set(z.namelist()) == set(entries) | {"manifest.json"}, "files")
            d = _json(_metadata(z, "data.json", entries))
            _envelope(m, d)
            files = {a["asset_id"]: a for a in d.get("assets", []) if a["included"]}
            expected = {"data.json"} | {"files/"+k for k in files}
            if m["contract"] == DELIVERY:
                expected.add("review.xlsx")
            _require(expected == set(entries), "files")
            if "review.xlsx" in entries:
                _review(_metadata(z, "review.xlsx", entries), d)
            if not discard and attachment_dir is None:
                _require(sum(z.getinfo("files/"+k).file_size for k in files) <= MEMORY_LIMIT,
                         "attachments", "LIMIT")
            out = {}
            for ident, asset in files.items():
                path = "files/"+ident
                with z.open(path) as src:
                    _check_attachment(src)
                    if discard:
                        length, sha = _pump(src)
                    elif attachment_dir is not None:
                        dest = Path(attachment_dir) / (str(uuid.uuid4()) + ".asset")
                        with dest.open("xb") as stream:
                            created.append(dest)
                            length, sha = _pump(src, stream)
                        out[ident] = dest
                    else:
                        stream = BytesIO()
                        length, sha = _pump(src, stream)
                        out[ident] = stream.getvalue()
                    _require(sha == asset["sha256"] == entries[path]["sha256"]
                             and entries[path]["bytes"] == length, "attachment")
            return m, d, out


def verify_only(blob, trusted_keys):
    """Check all members without materializing attachments on disk or in memory."""
    with _boundary():
        return _read(blob, trusted_keys, None, True, [])[0]


def read_package(blob, trusted_keys, attachment_dir=None):
    """Read bytes or a path. Pass a caller-owned private staging directory for large files."""
    created = []
    try:
        with _boundary():
            return _read(blob, trusted_keys, attachment_dir, False, created)
    except BaseException:
        for path in created:
            path.unlink(missing_ok=True)
        raise


def _prepare(m, d):
    contract = m["contract"]
    _require(contract in TABLES, "contract", "UNSUPPORTED")
    for t in TABLES[contract]:
        d.setdefault(t, [])
        for r in d[t]:
            if t in ("positions", "evidence") and r["locator"]["type"] == "page":
                r["locator"].setdefault("rect", None)
            for k, v in r.items():
                if k.endswith("_ids") or k in {"members", "depends_on"}:
                    v.sort(key=canonical)
        d[t].sort(key=lambda row: canonical(_key(t, row)))
    if contract == DELIVERY and not d["items"]:
        _auto_items(d)
        d["items"].sort(key=lambda row: canonical(_key("items", row)))
    if contract != RECEIPT:
        selection = _selection(d)
        _require(m.setdefault("selection", selection) == selection)
    m.update(project_id=d["project_id"], snapshot_revision=d["snapshot_revision"],
             counts={t: len(d[t]) for t in TABLES[contract]}, files=[], signature=None)
    _envelope(m, d)
    del m["signature"]


def _write(stream, m, d, attachments, private_key, limit):
    _prepare(m, d)
    assets = {row["asset_id"]: row for row in d.get("assets", []) if row["included"]}
    _require(set(assets) == set(attachments), "attachments")
    _require(len(assets) + 2 + int(m["contract"] == DELIVERY) <= MAX_COUNT, "files", "LIMIT")
    meta = {"data.json": canonical(d)}
    if m["contract"] == DELIVERY:
        meta["review.xlsx"] = _workbook(d)
    total = 0
    with ZipFile(stream, "w", ZIP_STORED) as z:
        for name, value in meta.items():
            total += len(value)
            _require(len(value) <= MEMORY_LIMIT and total <= limit, "metadata", "LIMIT")
            z.writestr(name, value)
            m["files"].append(dict(path=name, bytes=len(value), sha256=digest(value)))
        for ident, value in attachments.items():
            path = "files/"+ident
            with _source_file(value) as src:
                _check_attachment(src)
                _require(src.seek(0, 2) <= min(limit-total, MAX_MEMBER), "attachment", "LIMIT")
                src.seek(0)
                with z.open(path, "w") as dest:
                    size, sha = _pump(src, dest)
            total += size
            _require(sha == assets[ident]["sha256"], "sha256")
            m["files"].append(dict(path=path, bytes=size, sha256=sha))
        m["files"].sort(key=canonical)
        sig = private_key.sign(DOMAIN + canonical(m))
        m["signature"] = dict(alg="Ed25519", key_id=key_id(private_key.public_key()),
                              value=base64.b64encode(sig).decode("ascii"))
        z.writestr("manifest.json", canonical(m))
    _require(stream.tell() <= limit, "package", "LIMIT")


def build_package(manifest, data, attachments, private_key, output=None):
    """Sign an already authorized projection. Never overwrite a prior package.

    When output is supplied it must be a new, private staging path. The caller
    publishes it atomically only after this function returns and grants are rechecked.
    """
    public = private_key.public_key()
    trust = {key_id(public): public}
    m, d = copy.deepcopy(manifest), copy.deepcopy(data)
    with _boundary():
        if output is None:
            buf = BytesIO()
            _write(buf, m, d, attachments, private_key, MEMORY_LIMIT)
            result = buf.getvalue()
            _read(result, trust, None, True, [])
            return result
        dest = Path(output)
        stream = dest.open("xb")
        try:
            with stream:
                _write(stream, m, d, attachments, private_key, MAX_TOTAL)
            _read(dest, trust, None, True, [])
        except BaseException:
            dest.unlink(missing_ok=True)
            raise


def _validate_delivery(d, idx):
    def get(t, i, rev=None):
        row = idx["evidence" if t == "evidence" else t+"s"][(i,)]
        _require(rev is None or row["revision"] == rev, t)
        return row

    for actor in d["actors"]:
        _one(actor["identity"], "declared checked")
    for t in ("records", "annotations", "decisions", "source_checks", "followups"):
        for r in d[t]:
            for field in ("actor", "operator", "editor", "owner"):
                if r.get(field+"_id"):
                    get("actor", r[field+"_id"])
            for k in ("record", "task", "object", "annotation"):
                if r.get(k+"_id") and (k+"s" != t):
                    get(k, r[k+"_id"])
    for r in d["records"]:
        _require(r["task_id"] not in r["reference_ids"])
        for t in r["reference_ids"]:
            get("task", t)
    for r in d["claims"]:
        _one(r["kind"], "fact judgment experience hypothesis")
        text = get("record", r["record_id"])["text"]
        if r["span"] is not None:
            _span(r["span"], len(text))
    for r in d["answer_spans"]:
        rec = get("record", r["record_id"], r["revision"])
        get("task", r["task_id"], r["task_revision"])
        _require(r["task_id"] not in rec["reference_ids"])
        _span([r["start"], r["end"]], len(rec["text"]))
    for r in d["followups"]:
        _one(r["status"], "open assigned closed")
        _require(sum(bool(r[k+"_id"]) for k in ("record", "annotation", "task")) == 1)
        _require(r["requested"] or r["question"] or r["department"] or r["reason"])
        _require(r["status"] == "open" or r["owner_id"])
        _require(r["status"] != "closed" or r["result"])
    pairs = {"supplements": ("record", "record"), "differs": ("record", "record"),
             "part_of": ("object", "object"), "supports": ("claim", "claim"),
             "challenges": ("claim", "claim")}
    links, chain = set(), defaultdict(list)
    refs, roles = defaultdict(list), defaultdict(list)
    for r in d["links"]:
        a, b, p = r["from_type"], r["to_type"], r["predicate"]
        x, y = r["from_id"], r["to_id"]
        pair = a, x, p, b, y
        _require(pair not in links and (a, x) != (b, y))
        links.add(pair)
        if p in ("concerns", "cites"):
            _require(a in {"record", "claim"} and b == ("object" if p == "concerns" else "evidence"))
        else:
            _require(pairs[p] == (a, b))
        get(a, x)
        get(b, y)
        if p in ("supplements", "part_of"):
            chain[(a, x)].append((b, y))
        if p == "cites":
            refs[(a, x)].append(y)
    TopologicalSorter(chain).prepare()
    ordinals = set()
    for t in ("source_checks", "bindings"):
        for r in d[t]:
            kind, target = r["target_type"], r["target_id"]
            get(kind, target, r["target_revision"])
            get("evidence", r["evidence_id"], r["evidence_revision"])
            if t == "source_checks":
                _one(kind, "record annotation")
                _one(r["result"], "matched different unclear")
                continue
            _one(kind, "record claim annotation")
            _one(r["role"], "source basis reference subject benchmark")
            if r["object_id"]:
                get("object", r["object_id"])
            key = kind, target, r["ordinal"]
            _require(key not in ordinals)
            ordinals.add(key)
            roles[(kind, target, r["role"])].append(r["evidence_id"])
            if r["role"] != "reference":
                refs[(kind, target)].append(r["evidence_id"])
    for r in d["comparisons"]:
        claim = get("claim", r["claim_id"], r["revision"])
        _require(claim["condition"] == r["condition"])
        _one(r["direction"], "higher lower equal preferred different unspecified")
        for role in ("subject", "benchmark"):
            _require(len(roles[("claim", r["claim_id"], role)]) == 1)
    for r in d["annotations"]:
        _one(r["action"], "entered accepted corrected rejected deferred")
        src = get("evidence", r["evidence_id"])
        _require(roles[("annotation", r["annotation_id"], "source")] == [r["evidence_id"]])
        _require(bool(r["value"]) == (r["action"] in {"entered", "accepted", "corrected"}))
        _require(r["note"] or r["action"] in {"entered", "accepted"})
        _require((r["candidate_id"] is None) == (r["candidate_revision"] is None))
        _require(r["action"] != "entered" or not r["candidate_id"])
        _require(r["action"] not in {"accepted", "corrected"} or r["candidate_id"])
        _require(not r["task_id"] or r["task_id"] in r["answer_task_ids"])
        for task in r["answer_task_ids"]:
            get("task", task)
        _require(src["locator"]["type"] != "sheet" or r["row_id"])
        if r["row_id"]:
            _source(r, src["asset_id"], idx)
    for r in d["quantities"]:
        a = get("annotation", r["annotation_id"], r["revision"])
        _one(r["nature"], NATURE)
        _one(r["operator"], "eq lt le gt ge range unknown")
        _require(a["unit"] or a["action"] in {"rejected", "deferred"})
        _require(all((r[k] is not None) == (r["operator"] == "range")
                     for k in ("lower", "upper", "lower_inclusive", "upper_inclusive")))
        _require(len({r[k] is None for k in ("nominal", "minus", "plus")}) == 1)
    effective = {}
    for r in d["decisions"]:
        _require(bool(r["record_id"]) != bool(r["annotation_id"]))
        t = "record" if r["record_id"] else "annotation"
        ident = r[t+"_id"]
        row = get(t, ident, r["revision"])
        k, v = r["kind"], r["value"]
        _one(v, {"contribution": "confirmed withdrawn", "check": "checked unchecked",
                 "resolution": "resolved unresolved", "validation": "passed failed pending"}[k])
        _require(k != "contribution" or r["actor_id"] == row["actor_id"])
        _require(k != "resolution" or row["task_id"])
        if v in {"checked", "resolved", "passed", "failed"}:
            _require(r["basis"] and r["basis"].strip() not in {"未核实", "待核实", "未知"})
        if v in {"passed", "failed"}:
            _require(r["method"] and r["target_version"] and r["result"])
            _require(r["result"].strip() not in {"未核实", "待核实", "未知"})
        _require((t, ident, k) not in effective)
        effective[t, ident, k] = v
    for r in d["decisions"]:
        if r["value"] not in {"passed", "resolved"}:
            continue
        t = "record" if r["record_id"] else "annotation"
        ident = r[t+"_id"]
        _require(effective.get((t, ident, "check")) == "checked")
        ev = [get("evidence", i) for i in refs[t, ident]]
        _require(all(x["checked"] for x in ev))
        if r["value"] == "passed":
            _require(any(get("asset", x["asset_id"])["version"] == r["target_version"] for x in ev))


def _member_digest(d, item, idx):
    content = []
    for member in item["members"]:
        _fields(member, "table key")
        t, key = member["table"], tuple(member["key"])
        _require(t != "items")
        row = idx[t][key]
        _require(canonical(key) == canonical(_key(t, row)))
        if t == "assets":
            row = {k: v for k, v in row.items() if k not in ("form", "included")}
        content.append(dict(member, row=row))
    header = {k: item[k] for k in ("target_type", "target_id", "revision")}
    return digest(canonical(dict(header, contract=DELIVERY, project_id=d["project_id"], content=content)))


def _auto_items(d):
    # Walk outward from a business root to *its* context, never back through
    # shared actors, references or materials to another contribution.
    idx = {t: {_key(t, r): r for r in d[t]} for t in TABLES[DELIVERY]}
    edges = defaultdict(set)
    for t, rows in idx.items():
        for k, r in rows.items():
            here = t, k
            for name in ("actor", "operator", "editor", "owner"):
                if name+"_id" in r and r[name+"_id"]:
                    edges[here].add(("actors", (r[name+"_id"],)))
            for name in ("record", "annotation", "claim", "task", "object", "evidence", "asset"):
                if r.get(name+"_id") and name+"s" != t and not (name == t == "evidence"):
                    ref = ("evidence" if name == "evidence" else name+"s", (r[name+"_id"],))
                    if t in ("claims", "comparisons", "quantities", "decisions", "followups") or (
                            t == "answer_spans" and name == "record"):
                        edges[ref].add(here)
                    else:
                        edges[here].add(ref)
            for name in ("reference_ids", "answer_task_ids", "asset_ids"):
                for ident in r.get(name, []):
                    edges[here].add(("assets" if name == "asset_ids" else "tasks", (ident,)))
            if t in ("bindings", "source_checks"):
                edges[r["target_type"]+"s", (r["target_id"],)].add(here)
            if t == "links":
                edges[r["from_type"]+"s", (r["from_id"],)].add(here)
                edges[here].add(("evidence" if r["to_type"] == "evidence" else r["to_type"]+"s", (r["to_id"],)))
            if t == "annotations" and r["row_id"]:
                aid = idx["evidence"][(r["evidence_id"],)]["asset_id"]
                edges[here].add(("rows", (r["row_id"], aid, r["field"])))
    for name in ROOTS:
        for key, root in idx[name+"s"].items():
            pending, seen = [(name+"s", key)], set()
            while pending:
                dest = pending.pop()
                if dest not in seen:
                    seen.add(dest)
                    pending.extend(edges[dest])
            members = sorted([dict(table=t, key=list(k)) for t, k in seen], key=canonical)
            item = dict(item_id=str(uuid.uuid4()), target_type=name, target_id=key[0],
                        revision=root.get("revision"), members=members, depends_on=[],
                        base_revision=None, base_sha256=None, requirement_ids=[])
            item["payload_sha256"] = _member_digest(d, item, idx)
            d["items"].append(item)


def _validate_items(d, idx):
    seen, covered, chain = {}, set(), defaultdict(set)
    for r in d["items"]:
        name, ident = r["target_type"], r["target_id"]
        _require(name in ROOTS and (name, ident) not in seen)
        _require(idx[name+"s"][(ident,)].get("revision") == r["revision"])
        _require((r["base_sha256"] is None) == (r["base_revision"] is None))
        _require(not r["base_revision"] or r["base_revision"] < r["revision"])
        seen[name, ident] = r
        _require(_member_digest(d, r, idx) == r["payload_sha256"])
        members = {(x["table"], tuple(x["key"])) for x in r["members"]}
        _require((name+"s", (ident,)) in members)
        covered.update(members)
    for r in d["items"]:
        for dep in r["depends_on"]:
            _fields(dep, "target_type target_id revision? payload_sha256")
            key = dep["target_type"], dep["target_id"]
            _require(key[0] in ROOTS and (dep["revision"] is None) == (key[0] == "asset"))
            other = seen.get(key)
            if other and other["revision"] == dep["revision"]:
                _require(dep["payload_sha256"] == other["payload_sha256"])
                chain[r["item_id"]].add(other["item_id"])
    TopologicalSorter(chain).prepare()
    _require(all((t, k) in covered for t, rows in idx.items() if t not in ("items", "batches") for k in rows))
