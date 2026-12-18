"""Synthetic volume loss, retained Windows identity and versioned backup formats."""
import os
import shutil
import time
from datetime import timedelta

import pytest

from test_g2_backup import work, pytestmark
from g2_commands import Service
from g2_admin import protect
import g2_backup as b
import g3_recovery
from g2_domain import Problem


def test_previous_day_archive_cannot_substitute_for_today(work):
    root, *_ = work
    g3_recovery.daily(Service(root))
    archive = next((root.parent/"studio-daily").iterdir())
    seal = b._read_seal(archive)
    seal["at"] = b.utc(b.now()-timedelta(days=2))
    (archive/b.MANIFEST).write_bytes(protect(b.encode(seal).encode()))
    with pytest.raises(Problem, match="每日写前"):
        g3_recovery.daily(Service(root))


def test_volume_loss_requires_staged_review_and_separate_identity(work, tmp_path):
    root, archive, dest, app, pid, item, issued = work
    expected = app.snapshot(pid)
    b.backup(root, archive)
    vault = tmp_path / "separate-identity"
    vault.mkdir()
    for name in ("identity.dpapi", "trust.dpapi", "public.json"):
        shutil.copyfile(root/name, vault/name)
    # Original workspace can no longer be reached by its former path.
    root.rename(tmp_path/"unavailable")
    start = time.monotonic()
    report = b.restore(vault, archive, dest)
    assert report["source_unavailable"] and report["reconciliation_required"]
    assert report["locked"] and "key" not in b._read_seal(dest)
    with pytest.raises(b.BackupError):
        b.activate(vault, dest)
    assert b.activate(vault, dest, confirm_loss=True)["volume_loss"]
    recovered = Service(dest)
    assert recovered.snapshot(pid) == expected
    assert recovered.asset(pid, item["asset_id"])[0].read_bytes() == b"synthetic media"
    assert recovered.output(pid, issued["package_id"]).is_file()
    assert (vault/"revoked").exists()
    print("simulated recovery seconds", round(time.monotonic()-start, 3))


def test_disaster_override_rejects_live_workspace(work):
    root, archive, dest, *_ = work
    b.backup(root, archive)
    b.restore(root, archive, dest)
    with pytest.raises(b.BackupError):
        b.activate(root, dest, confirm_loss=True)
    assert (dest/"revoked").exists() and not (root/"revoked").exists()


def test_legacy_dpapi_read_and_new_cipher_order(work):
    root, archive, dest, *_ = work
    b.backup(root, archive)
    seal = b._read_seal(archive)
    assert seal["format"] == b.VERSION
    with pytest.raises(b.BackupError):
        b._sealed_transfer(seal, 1, archive/"0", None, decrypt=True)
    for index, digest in enumerate(seal["files"].values()):
        chunk = archive/str(index)
        plain = archive.parent/f"raw-{index}"
        assert b._sealed_transfer(seal, index, chunk, plain, decrypt=True) == digest
        blob = protect(plain.read_bytes())
        chunk.write_bytes(len(blob).to_bytes(4, "big") + blob)
    seal.pop("key")
    seal["format"] = b.LEGACY
    (archive/b.MANIFEST).write_bytes(protect(b.encode(seal).encode()))
    assert not b.restore(root, archive, dest)["reconciliation_required"]
    assert b.activate(root, dest)["activated"]


def test_multiblock_tampering(tmp_path):
    source, archive = tmp_path/"source", tmp_path/"encrypted"
    seal = dict(format=b.VERSION, key=os.urandom(32).hex())
    source.write_bytes(os.urandom(b.BLOCK + 42))
    digest = b._sealed_transfer(seal, 0, source, archive, decrypt=False)
    assert b._sealed_transfer(seal, 0, archive, None, decrypt=True) == digest
    data = archive.read_bytes()
    offset = 4 + int.from_bytes(data[:4], "big")
    archive.write_bytes(data[offset:] + data[:offset])
    with pytest.raises(b.BackupError):
        b._sealed_transfer(seal, 0, archive, None, decrypt=True)
