"""Synthetic D01–D05 fixtures. These tests never access a real trust store."""
import base64
import json
import stat
import sys
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile, ZipInfo

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import g2_exchange as x

NOW = "2026-01-01T00:00:00Z"


@pytest.fixture
def case():
    sk = Ed25519PrivateKey.generate()
    pk = sk.public_key()
    m = dict(contract=x.DELIVERY, package_id="p", created_at=NOW, scope="partial",
             sender="sender", assignment=None, reply_to=None,
             grant=dict(grant_id="g", recipient="receiver", purpose="test",
                        mode="original", revision=1, can_delegate=False, expires_at=None))
    d = dict(project_id="project", snapshot_revision=9,
             project=dict(name="Project", category="Custom", custom=True,
                          background="Context", nature="synthetic"),
             batches=[dict(batch_id="b", round=1, mode="open", instruction="Test", codebook=None)],
             actors=[dict(actor_id="u", alias="User", identity="declared")],
             records=[dict(record_id="r", revision=1, actor_id="u", operator_id="u",
                           editor_id=None, at=NOW, sequence=1, text="=1+2", task_id=None, reference_ids=[])],
             followups=[dict(followup_id="q", record_id="r", annotation_id=None, task_id=None,
                             department="team", question=None, requested=False, reason=None,
                             status="open", owner_id=None, result=None)])
    return m, d, sk, {x.key_id(pk): pk}


def asset(blob):
    return dict(asset_id="a", version="01", label="Source", source="case", library_id=None,
                source_key="key", form="original", sha256=x.digest(blob), previous_id=None, included=True)


def entries(blob):
    with ZipFile(BytesIO(blob)) as z:
        return {name: z.read(name) for name in z.namelist()}


def packed(files):
    b = BytesIO()
    with ZipFile(b, "w") as z:
        for k, v in files.items():
            z.writestr(k, v)
    return b.getvalue()


def test_vectors():
    data = dict(id="r1", value="1.20", type="record", contract=x.DELIVERY)
    assert x.digest(x.canonical(data)) == "e0add506a618ab034cd0018acb8a3035eb85e8654a2e9eb8c3795681e773dfeb"
    key = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(
        "9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60"))
    assert key.sign(b"").hex() == (
        "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e06522490155"
        "5fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b")


def test_signed_text_and_followup(case):
    m, d, sk, trust = case
    blob = x.build_package(m, d, {}, sk)
    manifest, data, attachments = x.read_package(blob, trust)
    assert not attachments and "items" not in d and "signature" not in m
    assert manifest["counts"]["followups"] == len(data["items"]) == 1
    assert data["items"][0]["target_type"] == "record"
    wb = load_workbook(BytesIO(entries(blob)["review.xlsx"]))
    assert wb.sheetnames == x.SHEETS and len(wb.sheetnames) == 20
    assert wb["记录"]["H2"].data_type == "s" and wb["记录"]["H2"].value == "=1+2"
    assert wb["跟进"]["F2"].value == "team"
    sig = manifest.pop("signature")
    sk.public_key().verify(base64.b64decode(sig["value"]), b"yanji-manifest-v1\0" + x.canonical(manifest))


def test_independent_asset_and_stream(case, tmp_path):
    m, d, sk, trust = case
    raw = b"example" * 200000
    d.update(actors=[], records=[], followups=[], assets=[asset(raw)])
    source = tmp_path / "source"
    source.write_bytes(raw)
    target = tmp_path / "out"
    assert x.build_package(m, d, {"a": source}, sk, output=target) is None
    _, data, files = x.read_package(target, trust, attachment_dir=tmp_path)
    assert files["a"].read_bytes() == raw and not data["records"]
    with pytest.raises(FileExistsError):
        x.build_package(m, d, {"a": source}, sk, output=target)
    files_ = entries(target.read_bytes())
    files_["files/a"] = b"bad"
    before = set(tmp_path.iterdir())
    with pytest.raises(x.ExchangeError):
        x.read_package(packed(files_), trust, attachment_dir=tmp_path)
    assert before == set(tmp_path.iterdir())


def test_task_isolation(case):
    m, d, sk, trust = case
    m.update(contract=x.TASK, assignment=dict(assignment_id="a", generation=1, batch_id="b", round=1))
    with pytest.raises(x.ExchangeError):
        x.build_package(m, d, {}, sk)
    for name in ["actors", "records", "followups"]:
        del d[name]
    d["batches"][0]["mode"] = "blind"
    blob = x.build_package(m, d, {}, sk)
    assert set(entries(blob)) == {"data.json", "manifest.json"}
    assert not x.read_package(blob, trust)[1]["candidates"]
    d["candidates"] = [{"candidate_id": "c"}]
    with pytest.raises(x.ExchangeError):
        x.build_package(m, d, {}, sk)


def test_receipt(case):
    m, d, sk, trust = case
    m["contract"] = x.RECEIPT
    del m["scope"], m["reply_to"]
    body = dict(project_id="project", snapshot_revision=1, events=[
        dict(receipt_id="rc", package_id="p1", sha256="0"*64, batch_id="b",
             round=1, at=NOW, status="received", previous_receipt_id=None)],
        results=[dict(receipt_id="rc", item_id="i", target_type="record",
                      target_id="r", revision=1, payload_sha256="f"*64, outcome="new",
                      acceptance="needs_dependency", reason_code="missing")])
    assert x.read_package(x.build_package(m, body, {}, sk), trust)[1]["results"] == body["results"]
    body["events"][0]["status"] = "accepted"
    with pytest.raises(x.ExchangeError):
        x.build_package(m, body, {}, sk)


@pytest.mark.parametrize("mutation", ["path", "case", "link", "missing", "extra", "digest", "signature", "dup_key"])
def test_tampering(case, mutation):
    m, d, sk, trust = case
    files = entries(x.build_package(m, d, {}, sk))
    if mutation == "path":
        files["../other"] = b""
    if mutation == "case":
        files["DATA.JSON"] = files["data.json"]
    if mutation == "link":
        info = ZipInfo("data.json")
        info.external_attr = stat.S_IFLNK << 16
        files[info] = files.pop("data.json")
    if mutation == "missing":
        del files["review.xlsx"]
    if mutation == "extra":
        files["other"] = b""
    if mutation == "digest":
        files["data.json"] += b" "
    if mutation == "signature":
        files["manifest.json"] = files["manifest.json"].replace(b"sender\"", b"forged\"", 1)
    if mutation == "dup_key":
        files["manifest.json"] = b'{"package_id":"p",' + files["manifest.json"][1:]
    with pytest.raises(x.ExchangeError):
        x.read_package(packed(files), trust)


@pytest.mark.parametrize("change", ["formula", "hidden", "altered", "extra"])
def test_signed_bad_workbook(case, change):
    m, d, sk, trust = case
    files = entries(x.build_package(m, d, {}, sk))
    wb = load_workbook(BytesIO(files["review.xlsx"]))
    if change == "formula":
        wb["记录"]["H2"] = "=1+2"
    if change == "hidden":
        wb["记录"].row_dimensions[2].hidden = True
    if change == "altered":
        wb["记录"]["H2"] = "something else"
    if change == "extra":
        wb.create_sheet("other")
    out = BytesIO()
    wb.save(out)
    files["review.xlsx"] = out.getvalue()
    manifest = json.loads(files["manifest.json"])
    sig = manifest.pop("signature")
    for f in manifest["files"]:
        if f["path"] == "review.xlsx":
            f.update(sha256=x.digest(out.getvalue()), bytes=len(out.getvalue()))
    manifest["files"].sort(key=x.canonical)
    sig["value"] = base64.b64encode(sk.sign(x.DOMAIN + x.canonical(manifest))).decode()
    files["manifest.json"] = x.canonical(dict(manifest, signature=sig))
    with pytest.raises(x.ExchangeError):
        x.read_package(packed(files), trust)


def test_trust_and_grant(case):
    m, d, sk, trust = case
    with pytest.raises(x.ExchangeError, match="SCOPE"):
        x.read_package(x.build_package(m, d, {}, sk), {})
    d["assets"] = [asset(b"abc")]
    for mode in ["knowledge", "copy", "internal"]:
        m["grant"]["mode"] = mode
        with pytest.raises(x.ExchangeError, match="SCOPE"):
            x.build_package(m, d, {"a": b"abc"}, sk)
    m["grant"].update(mode="original", expires_at=NOW)
    with pytest.raises(x.ExchangeError, match="SCOPE"):
        x.build_package(m, d, {"a": b"abc"}, sk)


def test_reject_nested_zip_and_oversize(case, monkeypatch):
    m, d, sk, trust = case
    raw = packed({"payload": b"unexpected"})
    d["assets"] = [asset(raw)]
    with pytest.raises(x.ExchangeError):
        x.build_package(m, d, {"a": raw}, sk)
    d["assets"] = []
    blob = x.build_package(m, d, {}, sk)
    monkeypatch.setattr(x, "MAX_MEMBER", 100)
    with pytest.raises(x.ExchangeError, match="LIMIT"):
        x.read_package(blob, trust)


def test_binding_and_decision(case):
    m, d, sk, trust = case
    d["assets"] = [asset(b"pic")]
    d["evidence"] = [dict(evidence_id="e", revision=1, asset_id="a", checked=False,
                          locator=dict(type="image", rect=[0.1, 0.2, 0.3, 0.4]))]
    d["bindings"] = [dict(binding_id="l", revision=1, target_type="record", target_id="r",
                          target_revision=1, evidence_id="e", evidence_revision=1,
                          object_id=None, role="basis", ordinal=1)]
    data = x.read_package(x.build_package(m, d, {"a": b"pic"}, sk), trust)[1]
    assert len(data["items"]) == 2
    d["decisions"] = [dict(decision_id="d", record_id="r", annotation_id=None, revision=1,
                           actor_id="u", at=NOW, kind="validation", value="passed", basis="未核实",
                           method="test", target_version="01", result="ok")]
    with pytest.raises(x.ExchangeError):
        x.build_package(m, d, {"a": b"pic"}, sk)


def test_candidate_to_annotation_and_source_hash(case):
    m, d, sk, trust = case
    src = dict(field="length", unit="mm", raw="1.20", condition=None)
    pos = dict(type="sheet", sheet="A", range="B3")
    d.update(assets=[asset(b"sheet")], rows=[dict(row_id="row", asset_id="a", field="length",
             source_key="k", sheet="A", range="B3", source_sha256=x.digest(x.canonical(src)))])
    d["tasks"] = [dict(task_id="t", batch_id="b", revision=1, question="Q", completion=None,
                       asset_ids=["a"], theme=None)]
    d["batches"][0]["mode"] = "review"
    assignment = dict(assignment_id="a1", generation=1, round=1, batch_id="b")
    task = {k: d[k] for k in ("project", "project_id", "snapshot_revision", "batches", "assets", "tasks", "rows")}
    task.update(positions=[dict(position_id="p1", revision=1, asset_id="a", locator=pos)],
                candidates=[dict(src, candidate_id="c", revision=1, task_id="t", position_id="p1",
                            position_revision=1, row_id="row", suggestion="1.20", origin="manual",
                            nature="nominal", rule_version="1")])
    invitation = x.build_package(dict(m, contract=x.TASK, assignment=assignment), task, {"a": b"sheet"}, sk)
    m.update(package_id="ret", assignment=assignment,
             reply_to=dict(assignment, package_id="p", snapshot_revision=9, sha256=x.digest(invitation)))
    d["annotations"] = [dict(src, annotation_id="an", revision=1, task_id="t", record_id=None,
                        object_id=None, evidence_id="ev", actor_id="u", at=NOW, exception=None,
                        action="accepted", value="1.20", candidate_id="c", note=None,
                        operator_id="u", editor_id=None, row_id="row", candidate_revision=1,
                        answer_task_ids=["t"])]
    d["evidence"] = [dict(evidence_id="ev", revision=1, asset_id="a", checked=False, locator=pos)]
    d["bindings"] = [dict(binding_id="b1", revision=1, target_type="annotation", target_id="an",
                          target_revision=1, evidence_id="ev", evidence_revision=1, role="source",
                          object_id=None, ordinal=1)]
    payload = x.build_package(m, d, {"a": b"sheet"}, sk)
    _, data, _ = x.read_package(payload, trust)
    assert len(data["items"]) == 4 and not data["decisions"]
    assert "candidates" not in data
    d["annotations"][0]["raw"] = "1.2"
    with pytest.raises(x.ExchangeError):
        x.build_package(m, d, {"a": b"sheet"}, sk)


def test_office_attachment_and_comment_rejection(case):
    m, d, sk, trust = case
    wb = x.Workbook()
    wb.active["A1"] = "Test"
    stream = BytesIO()
    wb.save(stream)
    raw = stream.getvalue()
    d["assets"] = [asset(raw)]
    blob = x.build_package(m, d, {"a": raw}, sk)
    assert x.read_package(blob, trust)[2]["a"] == raw
    with pytest.raises(x.ExchangeError):
        x.read_package(blob + b"trailer", trust)
