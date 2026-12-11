"""Controlled interleaving probes verify the actual archive, not just a revision token."""
import io
import json
import zipfile

import pytest

from app import create_app
from conftest import create_pkg, upload_bytes
from supply_store import SupplyStore


@pytest.fixture
def setup(tmp_path):
    app = create_app({"TESTING": True, "DATA_DIR": str(tmp_path / "data"),
                      "SYNC_PROCESSING": True, "ENABLE_SUPPLY_V04": True})
    c = app.test_client()
    c.environ_base["HTTP_X_WORKSPACE_TOKEN"] = c.get("/api/state").json["csrf_token"]
    yield c, app.extensions["supply"]
    app.extensions["processor"].shutdown(wait=True)


def preview(c, pid):
    return c.post(f"/api/v04/packages/{pid}/export-preview", json={"originals": False}).json


def build(c, pid, pv):
    return c.post(f"/api/v04/packages/{pid}/export", json={k: pv[k] for k in ("preview_id", "snapshot_revision")})


def test_concurrent_correction_after_signature_cannot_mix_into_frozen_export(setup, monkeypatch):
    c, original_supply = setup
    pid = create_pkg(c)
    rec = original_supply.create_record(pid, {"record_kind": "property", "content": {"note": "before"}})
    pv = preview(c, pid)
    read_records = SupplyStore.records
    fired = []

    def interleaved(self, *args, **kwargs):
        if not fired:
            fired.append(True)
            original_supply.patch_record(rec["id"], {"revision": 1, "content": {"note": "after"}, "correction_reason": "synthetic concurrent write"})
        return read_records(self, *args, **kwargs)

    monkeypatch.setattr(SupplyStore, "records", interleaved)
    built = build(c, pid, pv)
    assert built.status_code == 200
    with zipfile.ZipFile(io.BytesIO(c.get(built.json["download_url"]).data)) as archive:
        record = json.loads(archive.read("records.jsonl"))
        assert record["content"]["note"] == "before"
        assert json.loads(archive.read("manifest.json"))["snapshot_revision"] == pv["snapshot_revision"]
    assert original_supply.records(pid)[0]["content"]["note"] == "after"


@pytest.mark.parametrize("change", ["comment", "candidate"])
def test_all_exported_data_participates_in_preview_signature(setup, change):
    c, supply = setup
    pid = create_pkg(c)
    aid = upload_bytes(c, pid, "parts.csv", b"object,material\npart,ABS\n")["id"]
    pv = preview(c, pid)
    if change == "comment":
        c.post(f"/api/assets/{aid}/comments", json={"content": "synthetic", "comment_kind": "疑问留话"})
    else:
        supply.extract_candidates_for_asset(aid)
        # Evidence was already in the old signature; isolate the candidate-only mutation.
        pv = preview(c, pid)
        cid = supply.candidates(pid)[0]["id"]
        supply.resolve_candidate(cid, {"revision": 1, "decision": "deferred"})
    assert build(c, pid, pv).status_code == 409
