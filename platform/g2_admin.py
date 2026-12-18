"""Offline workspace provisioning. Private keys never leave the Windows account."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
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
    if not isinstance(card["alias"], str) or not card["alias"].strip():
        raise ValueError("身份卡署名无效")
    if str(uuid.UUID(card["actor_id"])) != card["actor_id"]:
        raise ValueError("身份卡编号无效")
    raw = bytes.fromhex(card["public"])
    if raw.hex() != card["public"]:
        raise ValueError("请使用原始公钥格式")
    Ed25519PublicKey.from_public_bytes(raw)
    return card


def _grant(root, card_path, fingerprint, days, allow_real):
    peer = read_card(card_path)
    me = read_card(root / "public.json")
    if (peer["role"] == me["role"] or peer["actor_id"] == me["actor_id"]
            or peer["public"] == me["public"] or type(days) is not int or not 1 <= days <= 365
            or type(allow_real) is not bool):
        raise ValueError("请核对双方身份和授权期限")
    if hashlib.sha256(bytes.fromhex(peer["public"])).hexdigest() != fingerprint:
        raise ValueError("对端指纹不符")
    return dict(me=me, peer=peer, start=utc(), end=utc(now() + timedelta(days=days)),
                allow_real=allow_real, grant_id=str(uuid.uuid4()))


def authorize(root, card_path, fingerprint, days=30, allow_real=False):
    policy = _grant(root, card_path, fingerprint, days, allow_real)
    # Re-pairing populated workspaces would disclose old projects to a new peer.
    with (root / "trust.dpapi").open("xb") as f:
        f.write(protect(json.dumps(policy).encode()))


def add_peer(root, card_path, fingerprint, days=30, allow_real=False):
    """Add a scoped company to a stopped studio, retaining the G2 owner pair."""
    from g2_desktop import Instance

    user = load_identity(root)
    if user.role != "studio" or (allow_real and not user.policy["allow_real"]):
        raise PermissionError("仅准备端可在现有授权范围内添加企业工作区")
    with Instance(root, user.actor) as instance:
        if not instance.primary:
            raise PermissionError("请先退出准备工作区")
        user.check(root)
        grant = _grant(root, card_path, fingerprint, days, allow_real)
        if grant["me"] != user.me or grant["peer"]["role"] != "enterprise":
            raise PermissionError("本机身份或对端角色不匹配")
        grant["end"] = min(grant["end"], user.policy["end"])
        for old in [user.policy, *user.policy.get("additional", [])]:
            if any(old["peer"][key] == grant["peer"][key] for key in ("actor_id", "public")):
                raise ValueError("身份或公钥已登记，不能覆盖既有授权")
        updated = dict(user.policy, additional=[*user.policy.get("additional", []), grant])
        with tempfile.TemporaryDirectory(dir=root) as temp:
            candidate = Path(temp) / "policy"
            with candidate.open("xb") as out:
                out.write(protect(json.dumps(updated).encode()))
                out.flush()
                os.fsync(out.fileno())
            if json.loads(protect(candidate.read_bytes(), True)) != updated:
                raise PermissionError("新授权保存校验失败")
            user.check(root)
            candidate.replace(root / "trust.dpapi")
        return grant["peer"]["actor_id"]


@dataclass(frozen=True)
class Identity:
    me: dict
    peer: dict
    key: Ed25519PrivateKey
    policy: dict
    _workspace: dict | None = None

    @property
    def role(self):
        return self.me["role"]

    @property
    def actor(self):
        return self.me["actor_id"]

    @property
    def recipient(self):
        return self.peer["actor_id"]

    def _active(self):
        instant = utc()
        if not self.policy["start"] <= instant < self.policy["end"]:
            raise PermissionError("授权已暂停")
        yield self.policy
        for grant in self.policy.get("additional", ()):
            if grant["start"] <= instant < grant["end"]:
                yield grant

    @property
    def peers(self):
        return [dict(grant["peer"]) for grant in self._active()]

    def for_peer(self, actor_id):
        for grant in self._active():
            if grant["peer"]["actor_id"] == actor_id:
                bound = {k: v for k, v in grant.items() if k != "additional"}
                return Identity(self.me, bound["peer"], self.key, bound, self._workspace or self.policy)
        raise PermissionError("对端未获授权或授权已过期")

    def trusted_keys(self):
        result = {}
        for peer in self.peers:
            raw = bytes.fromhex(peer["public"])
            result[hashlib.sha256(raw).hexdigest()] = Ed25519PublicKey.from_public_bytes(raw)
        return result

    def for_sender(self, manifest):
        """After cryptographic verification, bind signer, claimed sender and recipient."""
        try:
            partner = self.for_peer(manifest["sender"])
            if (manifest["signature"]["key_id"] in partner.trusted_keys()
                    and manifest["grant"]["recipient"] == self.actor):
                return partner
        except (KeyError, TypeError):
            pass
        raise PermissionError("签发人、公钥或接收方与授权不匹配")

    def check(self, root):
        if not self.policy["start"] <= utc() < self.policy["end"] or (root / "revoked").exists():
            raise PermissionError("授权已暂停")
        if json.loads(protect((root / "trust.dpapi").read_bytes(), True)) != (self._workspace or self.policy):
            raise PermissionError("授权有变，请重新打开")


def load_identity(root):
    policy = json.loads(protect((root / "trust.dpapi").read_bytes(), True))
    key = Ed25519PrivateKey.from_private_bytes(protect((root / "identity.dpapi").read_bytes(), True))
    if policy["me"]["public"] != key.public_key().public_bytes_raw().hex():
        raise PermissionError("工作区密钥不匹配")
    if policy.get("additional") and policy["me"]["role"] != "studio":
        raise PermissionError("企业工作区只允许一个准备端")
    actors, keys = {policy["me"]["actor_id"]}, {policy["me"]["public"]}
    for grant in [policy, *policy.get("additional", [])]:
        peer = grant["peer"]
        if (grant["me"] != policy["me"] or peer["role"] == policy["me"]["role"]
                or peer["actor_id"] in actors or peer["public"] in keys
                or (grant["allow_real"] and not policy["allow_real"])
                or grant["end"] > policy["end"]):
            raise PermissionError("对端授权记录冲突")
        actors.add(peer["actor_id"])
        keys.add(peer["public"])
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


def demo_multi(base):
    extra = base / "enterprise2"
    if extra.exists() and any(extra.iterdir()):
        raise ValueError("演示工作区非空")
    demo(base)
    studio = base / "studio"
    fingerprint = provision(extra, "enterprise", "工程师乙")
    studio_key = bytes.fromhex(read_card(studio / "public.json")["public"])
    authorize(extra, studio / "public.json", hashlib.sha256(studio_key).hexdigest())
    add_peer(studio, extra / "public.json", fingerprint)


def main():
    parser = argparse.ArgumentParser(description="研集离线工作区")
    parser.add_argument("action", choices=["demo", "demo-multi", "init", "trust", "add-peer", "revoke"])
    parser.add_argument("--root", type=Path)
    parser.add_argument("--role", choices=["studio", "enterprise"])
    parser.add_argument("--alias")
    parser.add_argument("--card", type=Path)
    parser.add_argument("--fingerprint")
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--allow-real", action="store_true")
    args = parser.parse_args()
    if args.action == "demo-multi":
        demo_multi(args.root or default_base())
        print("已建立准备端与两个独立企业演示空间")
    elif args.action == "demo":
        demo(args.root or default_base())
        print("已建立两端合成演示空间")
    elif not args.root:
        parser.error("请指定 --root")
    elif args.action == "init" and args.role and args.alias:
        print(provision(args.root, args.role, args.alias))
    elif args.action == "trust" and args.card and args.fingerprint:
        authorize(args.root, args.card, args.fingerprint, args.days, args.allow_real)
    elif args.action == "add-peer" and args.card and args.fingerprint:
        print(add_peer(args.root, args.card, args.fingerprint, args.days, args.allow_real))
    elif args.action == "revoke":
        (args.root / "revoked").touch(exist_ok=True)
    else:
        parser.error("初始化需要 --role --alias，授权需要 --card --fingerprint")


if __name__ == "__main__":
    main()
