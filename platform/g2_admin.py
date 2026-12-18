"""Offline G2 workspace provisioning. Private keys never leave the Windows account."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey


def now():
    return datetime.now(timezone.utc).replace(microsecond=0)


def utc(t=None):
    return (t or now()).isoformat().replace("+00:00", "Z")


def default_base():
    return Path(os.environ["LOCALAPPDATA"]) / "YanjiG2"


def protect(data, decrypt=False):
    import win32crypt
    if decrypt:
        return win32crypt.CryptUnprotectData(data, None, None, None, 1)[1]
    return win32crypt.CryptProtectData(data, None, None, None, None, 1)


def provision(root: Path, role: str, alias: str):
    if role not in ("studio", "enterprise") or not alias.strip():
        raise ValueError("工作空间或署名无效")
    root.mkdir(parents=True, exist_ok=True)
    if any(root.iterdir()):
        raise ValueError("请使用空目录，不能覆盖已有身份或工作库")
    key = Ed25519PrivateKey.generate()
    public = key.public_key().public_bytes_raw()
    card = dict(role=role, actor_id=str(uuid.uuid4()), alias=alias.strip(),
                public=public.hex())
    (root / "identity.dpapi").write_bytes(protect(key.private_bytes_raw()))
    (root / "public.json").write_text(json.dumps(card, ensure_ascii=False), encoding="utf8")
    return hashlib.sha256(public).hexdigest()


def read_card(path):
    card = json.loads(path.read_text(encoding="utf8"))
    if set(card) != {"role", "actor_id", "alias", "public"} or card["role"] not in ("studio", "enterprise"):
        raise ValueError("身份卡无效")
    uuid.UUID(card["actor_id"])
    Ed25519PublicKey.from_public_bytes(bytes.fromhex(card["public"]))
    return card


def authorize(root, card_path, fingerprint, days=30, allow_real=False):
    peer = read_card(card_path)
    me = read_card(root / "public.json")
    if (peer["role"] == me["role"] or peer["actor_id"] == me["actor_id"]
            or peer["public"] == me["public"] or not 1 <= days <= 365):
        raise ValueError("请核对双方身份和授权期限")
    if hashlib.sha256(bytes.fromhex(peer["public"])).hexdigest() != fingerprint:
        raise ValueError("对端指纹不符")
    policy = dict(me=me, peer=peer, start=utc(), end=utc(now() + timedelta(days=days)),
                  allow_real=allow_real, grant_id=str(uuid.uuid4()))
    # Re-pairing populated workspaces would disclose old projects to a new peer.
    with (root / "trust.dpapi").open("xb") as f:
        f.write(protect(json.dumps(policy).encode()))


@dataclass(frozen=True)
class Identity:
    me: dict
    peer: dict
    key: Ed25519PrivateKey
    policy: dict

    @property
    def role(self):
        return self.me["role"]

    @property
    def actor(self):
        return self.me["actor_id"]

    @property
    def recipient(self):
        return self.peer["actor_id"]

    def check(self, root):
        if not self.policy["start"] <= utc() < self.policy["end"] or (root / "revoked").exists():
            raise PermissionError("授权已暂停")
        if json.loads(protect((root / "trust.dpapi").read_bytes(), True)) != self.policy:
            raise PermissionError("授权有变，请重新打开")


def load_identity(root):
    policy = json.loads(protect((root / "trust.dpapi").read_bytes(), True))
    key = Ed25519PrivateKey.from_private_bytes(protect((root / "identity.dpapi").read_bytes(), True))
    if policy["me"]["public"] != key.public_key().public_bytes_raw().hex():
        raise PermissionError("工作区密钥不匹配")
    identity = Identity(policy["me"], policy["peer"], key, policy)
    identity.check(root)
    return identity


def demo(base):
    studio, enterprise = base / "studio", base / "enterprise"
    if any(p.exists() and any(p.iterdir()) for p in (studio, enterprise)):
        raise ValueError("演示目录非空，未覆盖任何已有资料")
    a = provision(studio, "studio", "准备员")
    b = provision(enterprise, "enterprise", "工程师")
    authorize(studio, enterprise / "public.json", b)
    authorize(enterprise, studio / "public.json", a)


def main():
    parser = argparse.ArgumentParser(description="研集 G2 隔离工作区")
    parser.add_argument("action", choices=["demo", "init", "trust", "revoke"])
    parser.add_argument("--root", type=Path)
    parser.add_argument("--role", choices=["studio", "enterprise"])
    parser.add_argument("--alias")
    parser.add_argument("--card", type=Path)
    parser.add_argument("--fingerprint")
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--allow-real", action="store_true")
    args = parser.parse_args()
    if args.action == "demo":
        demo(args.root or default_base())
        print("已建立两端合成演示空间")
    elif not args.root:
        parser.error("请指定 --root")
    elif args.action == "init" and args.role and args.alias:
        print(provision(args.root, args.role, args.alias))
    elif args.action == "trust" and args.card and args.fingerprint:
        authorize(args.root, args.card, args.fingerprint, args.days, args.allow_real)
    elif args.action == "revoke":
        (args.root / "revoked").touch(exist_ok=True)
    else:
        parser.error("初始化需要 --role --alias，授权需要 --card --fingerprint")


if __name__ == "__main__":
    main()
