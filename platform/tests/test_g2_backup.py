"""Windows-only G2 stopped-workspace recovery using temporary synthetic identities."""
from contextlib import closing
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows DPAPI and instance locks")
from g2_admin import demo, load_identity
from g2_backup import backup, restore, activate, BackupError
from g2_commands import Service
from g2_desktop import Instance
from g2_domain import TASK, DELIVERY, RECEIPT, uid


@pytest.fixture
def work(tmp_path):
    demo(tmp_path)
    root = tmp_path/"studio"
    app = Service(root)
    pid = app.command("", "projects", dict(request_id=uid(), label="P", nature="synthetic",
                                           instruction="test", background="case"))["project_id"]
    f = tmp_path/"raw"
    f.write_bytes(b"synthetic media")
    upload = app.command(pid, "assets", dict(request_id=uid(), snapshot_revision=1), (f, "input.txt"))
    sel = dict(request_id=uid(), snapshot_revision=2, contract=TASK, record_ids=[], annotation_ids=[],
               task_ids=[], asset_ids=[upload["asset_id"]])
    preview = app.command(pid, "exports/preview", sel)
    issued = app.command(pid, "exports", dict(request_id=uid(), snapshot_revision=2,
                                              approved=True, preview_id=preview["preview_id"]))
    (root/"stage"/"temporary").write_bytes(b"ignore")
    (root/"objects"/("0"*64)).write_bytes(b"ignore")
    return root, tmp_path/"archive", tmp_path/"restored", app, pid, upload, issued


def test_round_trip(work):
    root, archive, restored, app, pid, item, issued = work
    assert backup(root, archive)["files"] == 3
    assert not (archive/"identity.dpapi").exists()
    assert all(str(root).encode() not in f.read_bytes() for f in archive.iterdir())
    report = restore(root, archive, restored)
    assert report["locked"] and not report["reconciliation_required"]
    assert not (restored/"identity.dpapi").exists()
    assert not list((restored/"stage").iterdir())
    assert not (restored/"objects"/("0"*64)).exists()
    with closing(Service(root).connect()) as db:
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert str(root).encode() not in (restored/"g2.sqlite").read_bytes()
    activate(root, restored)
    with pytest.raises(PermissionError):
        load_identity(root)
    recovered = Service(restored)
    assert recovered.asset(pid, item["asset_id"])[0].read_bytes() == b"synthetic media"
    assert recovered.output(pid, issued["package_id"]).is_file()
    assert Path(recovered.original(pid, issued["request_id"])["path"]).parent == restored/"exports"


def test_changed_draft_blocks_switch(work):
    root, archive, restored, app, pid, _, _ = work
    backup(root, archive)
    with closing(app.connect()) as db, db:
        doc = app.get(db, pid)
        doc["draft"] = {"text": "later"}
        db.execute("UPDATE projects SET body=?", (json.dumps(doc),))
    result = restore(root, archive, restored)
    assert result["reconciliation_required"] and result["changed_revisions"] == {}
    with pytest.raises(BackupError):
        activate(root, restored)
    assert app.snapshot(pid)["draft"]["text"] == "later"
    assert (restored/"revoked").exists()


def test_lock_revocation_and_corruption(work):
    root, archive, restored, app, pid, _, _ = work
    with Instance(root, app.user.actor) as running:
        assert running.primary
        with pytest.raises(BackupError):
            backup(root, archive)
    backup(root, archive)
    with pytest.raises(BackupError):
        restore(root.parent/"enterprise", archive, restored)
    with pytest.raises(BackupError):
        backup(root, archive)
    (archive/"0").write_bytes(b"invalid")
    with pytest.raises(BackupError):
        restore(root, archive, restored)
    assert not restored.exists()
    (root/"revoked").touch()
    with pytest.raises(PermissionError):
        restore(root, archive, restored)


def test_missing_asset_keeps_existing_backup(work):
    root, archive, restored, app, pid, item, _ = work
    backup(root, archive)
    app.asset(pid, item["asset_id"])[0].unlink()
    with pytest.raises(BackupError):
        backup(root, root.parent/"another")
    restore(root, archive, restored)
    activate(root, restored)
    assert Service(restored).asset(pid, item["asset_id"])[0].read_bytes() == b"synthetic media"


def test_restore_accepted_cross_workspace_receipts(work):
    root, archive, restored, studio, pid, item, issued = work
    enterprise = Service(root.parent/"enterprise")

    def receive(service, path):
        preview = service.preview_import(Path(path))
        return service.command("", "imports", dict(request_id=uid(), preview_id=preview["preview_id"]))

    def issue(service, contract, **options):
        rev = service.snapshot(pid)["snapshot_revision"]
        pre = service.command(pid, "exports/preview", dict(
            request_id=uid(), snapshot_revision=rev, contract=contract, **options))
        return service.command(pid, "exports", dict(request_id=uid(), snapshot_revision=rev,
            approved=True, preview_id=pre["preview_id"]))["path"]

    receive(enterprise, issued["path"])
    returned = issue(enterprise, DELIVERY, task_ids=[], asset_ids=[item["asset_id"]],
                     record_ids=[], annotation_ids=[])
    rid = receive(studio, returned)["receipt_id"]
    studio.command(pid, "receipts", dict(request_id=uid(), receipt_id=rid,
                   snapshot_revision=studio.snapshot(pid)["snapshot_revision"]))
    receive(enterprise, issue(studio, RECEIPT, receipt_id=rid))
    backup(root, archive)
    restore(root, archive, restored)
    activate(root, restored)
    reopened = Service(restored)
    assert reopened.snapshot(pid)["inbox"][0]["status"] == "accepted"
    assert receive(reopened, returned)["duplicate"]
    backup(enterprise.root, root.parent/"second")


def test_staged_tamper_and_unavailable_source(work):
    root, archive, restored, app, pid, _, _ = work
    backup(root, archive)
    restore(root, archive, restored)
    (restored/"g2.sqlite").write_bytes(b"damaged")
    with pytest.raises(BackupError):
        activate(root, restored)
    assert app.snapshot(pid)["project_id"] == pid
    (root/"g2.sqlite").rename(root/"preserved-snapshot")
    destination = root.parent/"isolated"
    assert restore(root, archive, destination)["source_unavailable"]
    with pytest.raises(BackupError):
        activate(root, destination)
    assert (destination/"revoked").exists()
