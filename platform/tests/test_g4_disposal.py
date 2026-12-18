import hashlib
import json

import pytest
from cryptography.exceptions import InvalidSignature

from test_g3_flow import team, actor, TASK
from g2_admin import load_identity
from g4_disposal import issue, attest, verify


def test_bound_disposal(team, tmp_path):
    a, b, c = team
    a.create("open", ["内部测试问题"])
    path = a.issue(TASK, recipient_id=actor(b))
    sender = load_identity(a.root)
    req, res, proof = (tmp_path / n for n in ("req", "res", "proof"))
    proof.write_bytes(b"local observation")
    digest = hashlib.sha256(proof.read_bytes()).hexdigest()
    req.write_bytes(issue(sender, path))
    package_id = json.loads(req.read_bytes())["body"]["package"]
    assert "内部测试问题" not in req.read_text(encoding="utf8")
    with pytest.raises(ValueError):
        attest(c.root, req, sender.actor, package_id, proof)
    with pytest.raises(ValueError):
        attest(b.root, req, sender.actor, sender.actor, proof)
    with pytest.raises(ValueError):
        attest(b.root, req, sender.actor, package_id, proof)
    b.receive(path)
    res.write_bytes(attest(b.root, req, sender.actor, package_id, proof))
    assert proof.read_bytes() not in res.read_bytes()
    verify(sender, path, req, res, digest)
    with pytest.raises(ValueError):
        verify(sender, path, req, res, "0"*64)
    old = req.read_bytes()
    req.write_bytes(issue(sender, path))
    with pytest.raises(ValueError):
        verify(sender, path, req, res, digest)
    req.write_bytes(old)
    res.write_bytes(res.read_bytes().replace(digest.encode(), b"0"*64))
    with pytest.raises(InvalidSignature):
        verify(sender, path, req, res, "0"*64)
    assert path.is_file()
    (b.root / "revoked").touch()
    with pytest.raises(PermissionError):
        attest(b.root, req, sender.actor, package_id, proof)
