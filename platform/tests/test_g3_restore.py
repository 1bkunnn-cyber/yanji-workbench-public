"""E05-09. Temporary Windows user identities and simulated media faults."""
from datetime import timedelta
import errno
import shutil
import time

import pytest

from test_g2_flow import Side, TASK, DELIVERY, RECEIPT
from test_g3_flow import actor, denied
from g2_admin import demo_multi, load_identity
import g2_backup as recovery
from g2_commands import Service


@pytest.fixture
def collected(tmp_path):
    demo_multi(tmp_path)
    studio, a, b = (Side(tmp_path / name) for name in ("studio", "enterprise", "enterprise2"))
    studio.create(questions=["说明设计"])
    aid = studio.upload("part.txt", b"part")
    task = studio.read()["tasks"][0]["task_id"]
    for worker, note in ((a, "方案甲"), (b, "方案乙")):
        worker.receive(studio.issue(TASK, recipient_id=actor(worker)))
        worker.change("records", 201, text=note, task_ids=[task],
                      locations=[dict(asset_id=aid, locator=dict(type="file"))])
        receipt = studio.receive(worker.issue(DELIVERY))["receipt_id"]
        studio.change("receipts", 201, receipt_id=receipt)
    return studio, a, b, aid


def test_independent_backup_and_two_recipient_recovery(collected, tmp_path, monkeypatch):
    studio, a, b, aid = collected
    root = studio.root
    stale, archive, bad = tmp_path/"early", tmp_path/"safe", tmp_path/"broken"
    recovery.backup(root, stale)
    sent = []
    for worker in (a, b):
        entry = next(x for x in studio.read()["inbox"] if x["sender"] == actor(worker))
        packet = studio.issue(RECEIPT, receipt_id=entry["receipt_id"])
        sent.append((packet.stem, packet.read_bytes()))
    expected = studio.read()
    early = tmp_path/"reconcile"
    assert recovery.restore(root, stale, early)["reconciliation_required"]
    with pytest.raises(recovery.BackupError):
        recovery.activate(root, early)
    assert studio.read() == expected
    seal = recovery.backup(root, archive)
    shutil.copytree(archive, bad)
    (bad/"0").write_bytes(b"interrupted")
    destination = tmp_path/"recovered"
    with pytest.raises(recovery.BackupError):
        recovery.restore(root, bad, destination)
    assert not destination.exists() and studio.read() == expected
    restore_time = time.monotonic()
    result = recovery.restore(root, archive, destination)
    assert result["at"] == seal["at"] and not result["reconciliation_required"]
    with monkeypatch.context() as patch:
        # Fault after the original is retired but before the new library opens.
        def fail_switch(path):
            if path == destination:
                raise OSError(errno.EIO, "injected")
            return load_identity(path)
        patch.setattr(recovery, "load_identity", fail_switch)
        with pytest.raises(OSError):
            recovery.activate(root, destination)
    assert studio.read() == expected and (destination/"revoked").exists()
    retry = tmp_path/"retry"
    recovery.restore(root, archive, retry)
    recovery.activate(root, retry)
    print("recovery point", result["at"], "elapsed incl. failed switch", round(time.monotonic()-restore_time, 3))
    with pytest.raises(PermissionError):
        load_identity(root)
    restored = Service(retry)
    assert restored.snapshot(studio.pid) == expected
    assert restored.asset(studio.pid, aid)[0].read_bytes() == b"part"
    assert {p["actor_id"] for p in restored.user.peers} == {actor(a), actor(b)}
    for (pkg, original), worker, other in zip(sent, (a, b), (b, a)):
        packet = restored.output(studio.pid, pkg)
        assert packet.read_bytes() == original
        denied(other, packet)
        assert not worker.receive(packet)["duplicate"]
        assert worker.receive(packet)["duplicate"]


def test_transfer_failure_and_expired_point(collected, tmp_path, monkeypatch):
    studio, _, _, _ = collected
    root, archive, dest = studio.root, tmp_path/"archive", tmp_path/"new"
    expected = studio.read()
    recovery.backup(root, archive)
    with monkeypatch.context() as patch:
        original = recovery._transfer
        def disk_full(src, dst, decrypt):
            original(src, dst, decrypt=decrypt)
            raise OSError(errno.ENOSPC, "injected")
        patch.setattr(recovery, "_transfer", disk_full)
        with pytest.raises(OSError):
            recovery.restore(root, archive, dest)
        with pytest.raises(OSError):
            recovery.backup(root, dest)
    assert not dest.exists() and not list(tmp_path.glob(".g2-backup-*"))
    later = recovery.now()+timedelta(hours=25)
    monkeypatch.setattr(recovery, "now", lambda: later)
    assert recovery.restore(root, archive, dest)["older_than_day"]
    with pytest.raises(recovery.BackupError):
        recovery.activate(root, dest)
    assert studio.read() == expected and (dest/"revoked").exists()
