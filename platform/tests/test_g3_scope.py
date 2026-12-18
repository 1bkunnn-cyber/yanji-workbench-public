"""Scope tiers, key review and user-visible recovery boundaries."""
from datetime import timedelta
import hashlib
from pathlib import Path
import sqlite3
import threading
import uuid
from zipfile import ZipFile

import pytest
from test_g2_flow import Side, pair, TASK, DELIVERY, RECEIPT
import g2_admin as admin
import g3_recovery as recovery


def preview(side, mode="original", **opts):
    return dict(contract=TASK if side.root.name == "studio" else DELIVERY, task_ids=[],
                record_ids=[], annotation_ids=[], asset_ids=[], mode=mode) | opts


def test_knowledge_only_round_trip_and_internal_only(pair):
    a, b = pair
    a.create(questions=["确认方向", "OTHER_QUESTION"])
    tid = a.read()["tasks"][0]["task_id"]
    a.upload("DO_NOT_SEND.txt", b"SECRET_BYTES")
    a.change("exports/preview", 403, **preview(a, "internal"))
    pkg = a.issue(TASK, task_ids=[tid], mode="knowledge", asset_ids=[])
    b.receive(pkg)
    assert b.read()["assets"] == []
    rid = b.change("records", 201, text="朝右", task_ids=[tid])["record_id"]
    b.change("exports/preview", 403, **preview(b, record_ids=[rid], task_ids=[tid]))
    returned = b.issue(DELIVERY, mode="knowledge")
    received = a.receive(returned)
    a.change("receipts", 201, receipt_id=received["receipt_id"])
    receipt = a.issue(RECEIPT, receipt_id=received["receipt_id"])
    b.receive(receipt)
    for package in (pkg, returned, receipt):
        with ZipFile(package) as z:
            raw = b"".join(z.read(i) for i in z.namelist())
            assert all(text not in raw for text in (b"OTHER_QUESTION", b"SECRET_BYTES", b"DO_NOT_SEND"))


def test_unclassified_material_stays_local(tmp_path):
    local, peer = tmp_path/"studio", tmp_path/"company"
    admin.provision(local, "studio", "准备员")
    fp = admin.provision(peer, "enterprise", "接收方")
    admin.authorize(local, peer/"public.json", fp, allow_real=True)
    side = Side(local)
    side.pid = side.post("projects", 201, label="合成待辨材料", instruction="核对", background="测试",
                         nature="unknown", mode="open", questions=["位置"])["project_id"]
    side.change("exports/preview", 403, **preview(side))
    side.change("classify", 403, nature="synthetic", reviewed=False)
    side.change("classify", nature="synthetic", reviewed=True)
    assert side.issue(TASK).is_file()
    side.change("classify", 403, nature="real", reviewed=True)


def test_copy_needs_independently_approved_file(pair):
    a, b = pair
    a.create()
    original = a.upload("secret.txt", b"DO_NOT_COPY")
    a.change("exports/preview", 403, **preview(a, "copy", asset_ids=[original]))
    def upload(data):
        return a.client.post("/api/v07/"+a.path+"assets", files={"file": ("copy.txt", data)},
                   data={"request_id":str(uuid.uuid4()), "approved_copy":"yes",
                         "snapshot_revision":str(a.read()["snapshot_revision"])})
    assert upload(b"DO_NOT_COPY").status_code == 403
    copy = upload(b"public").json()["asset_id"]
    package = a.issue(TASK, mode="copy", asset_ids=[copy])
    b.receive(package)
    assert len(b.read()["assets"]) == 1 and b.read()["assets"][0]["form"] == "copy"
    assert b"DO_NOT_COPY" not in package.read_bytes()
    b.change("records", 201, text="位置", locations=[dict(asset_id=copy, locator=dict(type="file"))])
    b.change("exports/preview", 403, **preview(b, "knowledge", record_ids=[b.read()["records"][0]["record_id"]]))
    a.receive(b.issue(DELIVERY, mode="copy"))


def test_revoked_after_preview_and_expired_review(tmp_path, monkeypatch):
    admin.demo_multi(tmp_path)
    a = Side(tmp_path / "studio")
    a.create(questions=["问题"])
    user = admin.load_identity(a.root)
    second = user.peers[1]
    fp = hashlib.sha256(bytes.fromhex(second["public"])).hexdigest()
    package = a.issue(TASK, recipient_id=second["actor_id"])
    plan = a.change("exports/preview", **preview(a, recipient_id=user.recipient))
    admin.review_trust(a.root, fp, 1, revoke=True)
    a.post(a.path+"exports", 403, snapshot_revision=1, approved=True, preview_id=plan["preview_id"])
    with pytest.raises(PermissionError):
        admin.review_trust(a.root, fp, 2)
    other = Side(a.root)
    other.pid = a.pid
    with pytest.raises(PermissionError):
        other.client.app.state.service.output(a.pid, package.stem)
    key = hashlib.sha256(bytes.fromhex(user.peer["public"])).hexdigest()
    admin.review_trust(a.root, key, 1)
    moment = admin.now()
    fresh = admin.load_identity(a.root)
    with monkeypatch.context() as ctx:
        ctx.setattr(admin, "now", lambda: moment-timedelta(hours=1))
        with pytest.raises(PermissionError):
            fresh.check(a.root)
    monkeypatch.setattr(admin, "now", lambda: moment+timedelta(days=2))
    with pytest.raises(PermissionError):
        admin.load_identity(a.root)
    admin.review_trust(a.root, key, 3)
    assert admin.load_identity(a.root).peers == [user.peer]


def test_daily_failure_and_publication_recovery(pair, monkeypatch):
    a, _ = pair
    service = a.client.app.state.service
    service.desktop_backup = True
    import g2_backup
    with monkeypatch.context() as ctx:
        ctx.setattr(g2_backup, "_locked_backup", lambda *args: (_ for _ in ()).throw(OSError("disk full")))
        a.post("projects", 507, label="项目")
    a.create()
    assert len(list((a.root.parent/"studio-daily").iterdir())) == 1
    plan = a.change("exports/preview", **preview(a))
    data = dict(preview_id=plan["preview_id"], approved=True, request_id=str(uuid.uuid4()))
    with monkeypatch.context() as ctx:
        ctx.setattr(recovery, "publish", lambda *args: (_ for _ in ()).throw(OSError("power loss")))
        a.change("exports", 507, **data)
    assert not list(service.exports.glob("*.yanji"))
    stray = service.exports/"other.pending"
    stray.write_bytes(b"unregistered")
    recovery.reconcile(service)
    assert not stray.exists() and len(list((a.root/"quarantine").iterdir())) == 1
    assert Path(a.change("exports", 201, **data)["path"]).exists()
    assert len(a.read()["history"]) == 1


def test_busy_and_release(pair):
    _, b = pair
    b.create()
    lock = sqlite3.connect(b.root/"g2.sqlite", check_same_thread=False)
    body = dict(text="仅一次", request_id=str(uuid.uuid4()), snapshot_revision=1)
    try:
        lock.execute("BEGIN IMMEDIATE")
        b.post(b.path+"records", 503, **body)
        assert not b.read()["records"]
        release = threading.Timer(.15, lock.rollback)
        release.start()
        b.post(b.path+"records", 201, **body)
        release.join()
        b.post(b.path+"records", 201, **body)
        assert len(b.read()["records"]) == 1
    finally:
        lock.close()


def test_eighty_rows_lost_response_and_frozen_request(pair):
    _, b = pair
    b.create()
    aid = b.upload(data=b"A,B\n"*100)
    rows = [dict(asset_id=aid, locator=dict(type="sheet", sheet="CSV", range=f"B{i+1}"),
                 field="规格", raw="B", value="B", action="entered") for i in range(100) if i % 5]
    plan = b.change("annotations/preview", rows=rows)
    rid = str(uuid.uuid4())
    payload = dict(snapshot_revision=b.read()["snapshot_revision"], preview_id=plan["preview_id"],
                   request_id=rid, group_no=1)
    url = "/api/v07/"+b.path+"requests/"+rid
    assert b.client.get(url).status_code == 404 and not b.read()["annotations"]
    b.post(b.path+"annotations", 201, **payload)
    result = b.client.get(url).json()
    assert len(result["annotation_ids"]) == 80
    assert b.post(b.path+"annotations", 201, **payload) == result
    b.post(b.path+"annotations", 409, **dict(payload, group_no=2))
    assert len(b.read()["annotations"]) == 80 and not b.read()["decisions"]


def test_quarantine_and_daily_revalidation(tmp_path):
    admin.demo_multi(tmp_path)
    a = Side(tmp_path/"studio")
    a.create()
    second = admin.load_identity(a.root).peers[1]
    output = a.issue(TASK, recipient_id=second["actor_id"])
    admin.review_trust(a.root, hashlib.sha256(bytes.fromhex(second["public"])).hexdigest(), 1, True)
    fresh = Side(a.root).client.app.state.service
    recovery.reconcile(fresh)
    assert not output.exists() and len(list((a.root/"quarantine").iterdir())) == 1
    recovery.daily(fresh)
    backup = next((tmp_path/"studio-daily").iterdir())
    (backup/"0").write_bytes(b"not valid")
    restarted = Side(a.root).client.app.state.service
    from g2_domain import Problem
    with pytest.raises(Problem, match="每日写前"):
        recovery.daily(restarted)


def test_internal_policy_and_blind_independence(tmp_path):
    admin.demo_multi(tmp_path)
    studio, first, second = (Side(tmp_path/name) for name in ("studio", "enterprise", "enterprise2"))
    studio.create("blind", ["独立判断"])
    people = admin.load_identity(studio.root).peers
    first.receive(studio.issue(TASK, recipient_id=people[0]["actor_id"]))
    first.change("records", 201, text="SENSITIVE_OPINION", task_ids=[first.read()["tasks"][0]["task_id"]])
    receipt = studio.receive(first.issue(DELIVERY))
    studio.change("receipts", 201, receipt_id=receipt["receipt_id"])
    package = studio.issue(TASK, recipient_id=people[1]["actor_id"])
    second.receive(package)
    assert not second.read()["records"] and not second.read()["history"]
    assert b"SENSITIVE_OPINION" not in package.read_bytes()
    assert people[0]["actor_id"].encode() not in package.read_bytes()
    local, peer = tmp_path/"local", tmp_path/"peer"
    admin.provision(local, "enterprise", "操作员")
    fingerprint = admin.provision(peer, "studio", "接收员")
    admin.authorize(local, peer/"public.json", fingerprint, mode="internal")
    side = Side(local)
    side.create()
    rid = side.change("records", 201, text="仅内部")["record_id"]
    for tier in ("original", "copy", "knowledge"):
        side.change("exports/preview", 403, **preview(side, tier, record_ids=[rid]))
    assert not list((local/"exports").iterdir())
