"""Detached, signed withdrawal request and operator attestation. Never deletes content."""
import argparse
import hashlib
import json
import re
import uuid
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from g2_admin import load_identity, utc
from g2_exchange import TASK, DELIVERY, canonical, key_id, verify_only
from g2_store import file_hash

DOMAIN = b"yanji.disposal/1\x00"


def check(condition):
    if not condition:
        raise ValueError("请核对原包、处置单、对端授权与现场证明")


def sign(user, body):
    return canonical(dict(body=body, signature=user.key.sign(DOMAIN+canonical(body)).hex()))


def read(path, key, fields):
    with path.open("rb") as src:
        raw = src.read(4097)
    check(len(raw) <= 4096)
    doc = json.loads(raw)
    check(raw == canonical(doc) and set(doc) == {"body", "signature"})
    body = doc["body"]
    check(set(body) == set(fields.split()) and all(type(v) is str for v in body.values()))
    key.verify(bytes.fromhex(doc["signature"]), DOMAIN+canonical(body))
    check(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", body["at"]) and body["at"] <= utc())
    datetime.strptime(body["at"], "%Y-%m-%dT%H:%M:%SZ")
    return body


def sha(data):
    return hashlib.sha256(canonical(data)).hexdigest()


def peer(user, actor):
    target = user.for_peer(actor)
    check(target.policy["mode"] != "internal")
    return Ed25519PublicKey.from_public_bytes(bytes.fromhex(target.peer["public"]))


def package(user, path):
    key = user.key.public_key()
    digest = file_hash(path)
    m = verify_only(path, {key_id(key): key})
    check(file_hash(path) == digest)
    check(m["contract"] in (TASK, DELIVERY) and m["sender"] == user.actor)
    recipient = m["grant"]["recipient"]
    peer(user, recipient)
    return dict(sender=user.actor, recipient=recipient, package=m["package_id"], archive=digest)


def issue(user, path):
    return sign(user, dict(**package(user, path), action="withdraw", nonce=str(uuid.uuid4()), at=utc()))


FIELDS = "sender recipient package archive action nonce at"


def attest(root, request, sender, package_id, proof):
    user = load_identity(root)
    body = read(request, peer(user, sender), FIELDS)
    check(body["sender"] == sender and body["recipient"] == user.actor
          and body["action"] == "withdraw" and body["package"] == str(uuid.UUID(package_id))
          and re.fullmatch("[0-9a-f]{64}", body["archive"]))
    check(str(uuid.UUID(body["nonce"])) == body["nonce"])
    db_path = (root / "g2.sqlite").resolve(strict=True)
    check(db_path.parent == root.resolve())
    with closing(sqlite3.connect(db_path.as_uri()+"?mode=ro", uri=True)) as db:
        check(db.execute("SELECT actor FROM owner").fetchone() == (user.actor,))
        check(db.execute("SELECT hash FROM imports WHERE package=?", (package_id,)).fetchone()
              == (body["archive"],))
    check(proof.is_file() and not proof.is_symlink() and proof.stat().st_size > 0
          and not str(proof.resolve()).startswith("\\\\"))
    with proof.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return sign(user, dict(action="reported-disposed", request=sha(body), proof=digest, at=utc()))


def verify(user, original, request, reply, proof_digest):
    body = read(request, user.key.public_key(), FIELDS)
    expected = package(user, original)
    check(body["action"] == "withdraw" and all(body[k] == v for k, v in expected.items()))
    result = read(reply, peer(user, body["recipient"]), "request proof action at")
    check(result["request"] == sha(body) and result["action"] == "reported-disposed"
          and result["at"] >= body["at"] and re.fullmatch("[0-9a-f]{64}", proof_digest)
          and result["proof"] == proof_digest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    sub = parser.add_subparsers(dest="op", required=True)
    send = sub.add_parser("withdraw")
    send.add_argument("original", type=Path)
    send.add_argument("request", type=Path)
    ack = sub.add_parser("attest")
    ack.add_argument("request", type=Path)
    ack.add_argument("sender")
    ack.add_argument("package_id")
    ack.add_argument("proof", type=Path)
    ack.add_argument("reply", type=Path)
    ack.add_argument("--confirm-disposed", required=True, action="store_true")
    review = sub.add_parser("verify")
    review.add_argument("original", type=Path)
    review.add_argument("request", type=Path)
    review.add_argument("reply", type=Path)
    review.add_argument("proof_digest")
    args = parser.parse_args()
    user = load_identity(args.root)
    if args.op == "verify":
        verify(user, args.original, args.request, args.reply, args.proof_digest)
        user.check(args.root)
        print("签名、原包与证明摘要一致。实际处置范围需人工复核。")
        return
    if args.op == "withdraw":
        data, dest = issue(user, args.original), args.request
    else:
        data = attest(args.root, args.request, args.sender, args.package_id, args.proof)
        dest = args.reply
    user.check(args.root)
    with dest.open("xb") as out:
        out.write(data)


if __name__ == "__main__":
    main()
