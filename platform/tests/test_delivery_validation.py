"""Validate real generated archives and deliberately damaged copies without extraction."""
import hashlib
import json
import zipfile

import pytest

from app import create_app
from conftest import create_pkg, upload_bytes


@pytest.fixture
def delivery(tmp_path):
    app = create_app({"TESTING": True, "DATA_DIR": str(tmp_path / "data"),
                      "SYNC_PROCESSING": True, "ENABLE_SUPPLY_V04": True})
    c = app.test_client()
    c.environ_base["HTTP_X_WORKSPACE_TOKEN"] = c.get("/api/state").json["csrf_token"]
    try:
        pid = create_pkg(c)
        aid = upload_bytes(c, pid)["id"]
        ev = c.post(f"/api/v04/packages/{pid}/evidence", json={"asset_id": aid, "locator_kind": "file"}).json["evidence"]
        c.post(f"/api/v04/packages/{pid}/records", json={"record_kind": "property", "content": {"note": "synthetic"}, "evidence_ids": [ev["id"]]})
        rec = c.get(f"/api/v04/packages/{pid}/records").json["records"][0]
        c.patch(f'/api/v04/records/{rec["id"]}', json={"revision": rec["revision"], "content": {"note": "corrected"}, "correction_reason": "synthetic correction"})
        pv = c.post(f"/api/v04/packages/{pid}/export-preview", json={}).json
        built = c.post(f"/api/v04/packages/{pid}/export", json={k: pv[k] for k in ("preview_id", "snapshot_revision")}).json
        path = tmp_path / "delivery.zip"
        path.write_bytes(c.get(built["download_url"]).data)
        yield path, tmp_path
    finally:
        app.extensions["processor"].shutdown(wait=True)


def test_generated_delivery_has_complete_resource_inventory(delivery):
    path, _ = delivery
    with zipfile.ZipFile(path) as z:
        manifest = json.loads(z.read("manifest.json"))
        assert {r["path"] for r in manifest["resources"]} == set(z.namelist()) - {"manifest.json"}
        for r in manifest["resources"]:
            assert hashlib.sha256(z.read(r["path"])).hexdigest() == r["sha256"]
            assert len(z.read(r["path"])) == r["bytes"]
    from delivery_validation import validate_delivery
    result = validate_delivery(path)
    assert result["valid"], result
    assert result["export_id"] == manifest["export_id"]


@pytest.mark.parametrize("damage", ["tamper", "missing", "extra", "unsafe", "duplicate", "dangling", "version", "shape", "wrong_original", "missing_original", "wrong_history"])
def test_invalid_delivery_rejected(delivery, damage):
    from delivery_validation import validate_delivery
    path, folder = delivery
    with zipfile.ZipFile(path) as z:
        entries = {name: z.read(name) for name in z.namelist()}
    manifest = json.loads(entries["manifest.json"])
    if damage == "tamper":
        entries["records.jsonl"] += b" "
    elif damage == "missing":
        del entries["evidence.jsonl"]
    elif damage == "extra":
        entries["unexpected.txt"] = b"extra"
    elif damage == "unsafe":
        entries["../escape"] = b"unsafe"
    elif damage in {"dangling", "shape"}:
        record = json.loads(entries["records.jsonl"])
        record["evidence_ids"] = ["nonexistent"] if damage == "dangling" else {"bad": "type"}
        entries["records.jsonl"] = json.dumps(record).encode()
        resource = next(r for r in manifest["resources"] if r["path"] == "records.jsonl")
        resource.update(bytes=len(entries["records.jsonl"]), sha256=hashlib.sha256(entries["records.jsonl"]).hexdigest())
    elif damage == "version":
        manifest["schema_version"] = "future-unsupported"
    elif damage in {"wrong_original", "missing_original", "wrong_history"}:
        table = "record_history.jsonl" if damage == "wrong_history" else "assets.jsonl"
        row = json.loads(entries[table])
        if damage == "wrong_original":
            row["original_in_archive"] = "records.jsonl"
        elif damage == "missing_original":
            original = row["original_in_archive"]
            del entries[original]
            manifest["resources"] = [r for r in manifest["resources"] if r["path"] != original]
            row["original_in_archive"] = None
        else:
            row["entity_id"] = "nonexistent"
            row["package_id"] = "other-package"
        entries[table] = json.dumps(row).encode()
        resource = next(r for r in manifest["resources"] if r["path"] == table)
        resource.update(bytes=len(entries[table]), sha256=hashlib.sha256(entries[table]).hexdigest())
    entries["manifest.json"] = json.dumps(manifest).encode()
    broken = folder / f"{damage}.zip"
    with zipfile.ZipFile(broken, "w") as z:
        for name, data in entries.items():
            z.writestr(name, data)
        if damage == "duplicate":
            with pytest.warns(UserWarning):
                z.writestr("records.jsonl", entries["records.jsonl"])
    result = validate_delivery(broken)
    assert not result["valid"]
    assert result["errors"]
    assert not (folder / "escape").exists()


def test_validator_enforces_resource_limits_and_handles_bad_zip(delivery):
    from delivery_validation import validate_delivery
    path, folder = delivery
    assert not validate_delivery(path, max_total_bytes=20)["valid"]
    bad = folder / "bad.zip"
    bad.write_bytes(b"not a zip")
    assert not validate_delivery(bad)["valid"]


def test_corrupt_deflate_returns_error_report(tmp_path):
    import io
    import struct
    from delivery_validation import validate_delivery
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json", b'{"synthetic":"data"}')
    raw = bytearray(stream.getvalue())
    name_len, extra_len = struct.unpack_from("<HH", raw, 26)
    start = 30 + name_len + extra_len
    raw[start:start + 2] = b"\xff\xff"
    path = tmp_path / "broken-deflate.zip"
    path.write_bytes(raw)
    assert not validate_delivery(path)["valid"]


@pytest.mark.parametrize("dependency_mode", ["include", "declare"])
def test_subset_with_dependency_candidates_passes_own_validator(delivery, dependency_mode):
    from delivery_validation import validate_delivery
    path, folder = delivery
    app = create_app({"TESTING": True, "DATA_DIR": str(folder / "subset-data"), "SYNC_PROCESSING": True, "ENABLE_SUPPLY_V04": True})
    c = app.test_client()
    c.environ_base["HTTP_X_WORKSPACE_TOKEN"] = c.get("/api/state").json["csrf_token"]
    try:
        pid = create_pkg(c)
        a = upload_bytes(c, pid, "a.txt", b"synthetic")["id"]
        b = upload_bytes(c, pid, "b.csv", b"object,material\npart,ABS\n")["id"]
        evidence = [c.post(f"/api/v04/packages/{pid}/evidence", json={"asset_id": aid, "locator_kind": "file"}).json["evidence"]["id"] for aid in (a, b)]
        c.post(f"/api/v04/packages/{pid}/records", json={"record_kind": "property", "content": {"note": "synthetic"}, "evidence_ids": evidence})
        c.post(f"/api/v04/assets/{b}/extract-candidates", json={})
        pv = c.post(f"/api/v04/packages/{pid}/export-preview", json={"scope": "selected", "asset_ids": [a], "dependency_mode": dependency_mode}).json
        built = c.post(f"/api/v04/packages/{pid}/export", json={k: pv[k] for k in ("preview_id", "snapshot_revision")}).json
        target = folder / "subset.zip"
        target.write_bytes(c.get(built["download_url"]).data)
        result = validate_delivery(target)
        assert result["valid"], result
        with zipfile.ZipFile(target) as z:
            assert json.loads(z.read("manifest.json"))["counts"]["evidence"] == pv["evidence_count"]
        if dependency_mode == "declare":
            assert any("依赖" in warning for warning in result["warnings"])
    finally:
        app.extensions["processor"].shutdown(wait=True)
