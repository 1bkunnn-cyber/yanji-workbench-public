"""G3 offline peer isolation. Generated DPAPI accounts and signed synthetic data only."""
from datetime import timedelta
import hashlib
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows account-bound DPAPI")
import g2_admin as admin
from g2_desktop import Instance
import g2_exchange as exchange
from g2_store import Workspace


def fingerprint(card):
    return hashlib.sha256(bytes.fromhex(card["public"])).hexdigest()


def test_legacy_owner_and_scoped_policy(tmp_path):
    admin.demo(tmp_path)
    root, extra = tmp_path/"studio", tmp_path/"third"
    before = Workspace(root)
    initial = before.user
    assert initial.peers == [initial.peer]
    key = admin.provision(extra, "enterprise", "B")
    new_id = admin.add_peer(root, extra/"public.json", key)
    with pytest.raises(PermissionError):
        before.auth()
    # Reopening the populated studio must not change its single owner pair.
    studio = Workspace(root).user
    assert studio.recipient == initial.recipient
    assert studio.policy["grant_id"] == initial.policy["grant_id"]
    second = studio.for_peer(new_id)
    second.check(root)
    assert second.recipient == new_id and second.policy["grant_id"] != initial.policy["grant_id"]
    assert second.policy["end"] <= studio.policy["end"]
    assert len(studio.trusted_keys()) == 2 and list(second.trusted_keys()) == [key]
    with pytest.raises(PermissionError):
        second.for_peer(initial.recipient)


def test_cannot_rebind_or_expand_authorization(tmp_path):
    admin.demo(tmp_path)
    root, extra = tmp_path/"studio", tmp_path/"third"
    me = admin.load_identity(root)
    key = admin.provision(extra, "enterprise", "B")
    card = extra/"public.json"
    original = (root/"trust.dpapi").read_bytes()
    with Instance(root, me.actor):
        with pytest.raises(PermissionError):
            admin.add_peer(root, card, key)
    with pytest.raises(PermissionError):
        admin.add_peer(root, card, key, allow_real=True)
    with pytest.raises(ValueError):
        admin.add_peer(root, card, "0"*64)
    with pytest.raises(PermissionError):
        admin.add_peer(tmp_path/"enterprise", card, key)
    for field in ("actor_id", "public"):
        substitute = dict(admin.read_card(card), **{field: me.peer[field]})
        alternate = extra/field
        alternate.write_text(json.dumps(substitute), encoding="utf8")
        with pytest.raises(ValueError):
            admin.add_peer(root, alternate, fingerprint(substitute))
    assert (root/"trust.dpapi").read_bytes() == original


def test_expiry_and_revocation(tmp_path, monkeypatch):
    admin.demo(tmp_path)
    root, extra = tmp_path/"studio", tmp_path/"third"
    key = admin.provision(extra, "enterprise", "B")
    actor = admin.add_peer(root, extra/"public.json", key, days=1)
    studio = admin.load_identity(root)
    bound = studio.for_peer(actor)
    moment = admin.now()
    monkeypatch.setattr(admin, "now", lambda: moment+timedelta(days=2))
    assert len(studio.peers) == 1 and key not in studio.trusted_keys()
    with pytest.raises(PermissionError):
        studio.for_peer(actor)
    with pytest.raises(PermissionError):
        bound.check(root)
    monkeypatch.setattr(admin, "now", lambda: moment+timedelta(days=31))
    with pytest.raises(PermissionError):
        studio.trusted_keys()
    monkeypatch.setattr(admin, "now", lambda: moment)
    (root/"revoked").touch()
    with pytest.raises(PermissionError):
        studio.check(root)


def test_signed_sender_and_recipient_binding(tmp_path):
    admin.demo_multi(tmp_path)
    studio, a, b = [admin.load_identity(tmp_path/k) for k in ("studio", "enterprise", "enterprise2")]
    assert len(a.peers) == len(b.peers) == 1 and a.recipient == b.recipient == studio.actor
    with pytest.raises(PermissionError):
        a.for_peer(b.actor)
    for actor, sender, recipient, expected in (
            (b, b.actor, studio.actor, True),
            (b, a.actor, studio.actor, False),
            (a, a.actor, b.actor, False),
            (a, a.actor, studio.actor, True)):
        header = dict(contract=exchange.DELIVERY, package_id="p", created_at=admin.utc(),
                      sender=sender, grant=dict(grant_id="g", recipient=recipient, purpose="g2",
                      expires_at=actor.policy["end"], mode="original", revision=1, can_delegate=False),
                      scope="partial", assignment=None, reply_to=None)
        data = dict(project_id="pj", snapshot_revision=1,
                    project=dict(name="P", category="test", custom=True, background="b", nature="synthetic"),
                    batches=[dict(batch_id="b", round=1, instruction="test", mode="supply", codebook=None)],
                    assets=[dict(asset_id="a", version="1", label="A", source="other", library_id=None,
                                 source_key="k", form="reference", sha256=None, previous_id=None, included=False)])
        package = exchange.build_package(header, data, {}, actor.key)
        verified, _, _ = exchange.read_package(package, studio.trusted_keys())
        if expected:
            assert studio.for_sender(verified).recipient == sender
        else:
            with pytest.raises(PermissionError):
                studio.for_sender(verified)
    for bad in ({}, None, {"sender": a.actor, "signature": {"key_id": []}}):
        with pytest.raises(PermissionError):
            studio.for_sender(bad)
