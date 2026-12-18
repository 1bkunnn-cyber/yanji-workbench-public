"""Stopped-workspace backup for G2 on Windows.

Use backup ROOT DEST, restore ROOT BACKUP DEST, then activate ROOT DEST
only after review. A backup contains no signing key. A staged restore cannot
run until the authorized operator explicitly retires the original workspace.
"""
from __future__ import annotations

import argparse
from contextlib import closing, contextmanager, nullcontext
from contextvars import ContextVar
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import tempfile
from datetime import timedelta
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from g2_admin import load_identity, now, protect, utc
from g2_desktop import Instance
from g2_store import encode, file_hash

LEGACY = "yanji.g2.backup/1"
VERSION = "yanji.g2.backup/2"
_envelope = ContextVar("backup_envelope", default=None)
DB = "g2.sqlite"
BLOCK = 1 << 20
MANIFEST = "inventory.dpapi"
TABLES = ("owner", "projects", "revisions", "commands", "imports", "outputs")


class BackupError(ValueError):
    pass


def _check(ok, message="备份或引用校验失败"):
    if not ok:
        raise BackupError(message)


def _local(value):
    path = Path(value)
    _check(not str(path).startswith(("\\\\", "//")), "请使用本地受控目录")
    path = path.resolve()
    _check(not str(path).startswith("\\\\") and ":" not in path.name)
    return path


def _separate(*paths):
    for i, left in enumerate(paths):
        for right in paths[i+1:]:
            _check(not left.is_relative_to(right) and not right.is_relative_to(left),
                   "原库、副本和恢复目录必须彼此独立")


def _file(root, name):
    path = root / name
    _check(path.resolve() == path and path.is_file() and not path.is_symlink())
    _check(path.stat().st_nlink == 1)
    return path


def _write(path, data):
    with path.open("xb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())


def _read_seal(root):
    path = _file(root, MANIFEST)
    _check(path.stat().st_size <= 64 << 20)
    try:
        seal = json.loads(protect(path.read_bytes(), True))
    except Exception as exc:
        raise BackupError("当前用户无法校验备份清单") from exc
    _check(seal["format"] in (LEGACY, VERSION), "不支持的备份版本")
    return seal


def _identity(user):
    return hashlib.sha256(encode(user.policy).encode()).hexdigest()


@contextmanager
def _stopped(root, *, identity_only=False):
    for name in ("identity.dpapi", "trust.dpapi", "public.json"):
        _file(root, name)
    identity = load_identity(root)
    _check(json.loads((root / "public.json").read_text(encoding="utf8")) == identity.me)
    with Instance(root, identity.actor) as instance:
        _check(instance.primary, "工作区运行中，请先退出")
        if identity_only:
            _check({p.name for p in root.iterdir()} == {
                "public.json", "identity.dpapi", "trust.dpapi",
                ".g2-lock", ".g2-owner", instance.inbox.name},
                "灾备切换仅允许独立保管的身份目录")
        identity.check(root)
        yield identity


@contextmanager
def _new_folder(dest):
    _check(not dest.exists() and not dest.is_symlink(), "目标已存在，未覆盖任何目录")
    # Same-volume rename. Windows refuses to replace an existing directory.
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".g2-backup-") as tmp:
        path = Path(tmp)
        yield path
        path.rename(dest)


def _inventory(conn, user):
    _check(conn.execute("PRAGMA integrity_check").fetchall() == [("ok",)])
    _check(not conn.execute("PRAGMA foreign_key_check").fetchall())
    _check(conn.execute("SELECT actor,peer FROM owner").fetchall() == [(user.actor, user.recipient)])
    _check({row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
           == set(TABLES), "库结构不匹配")
    refs, revisions, archives = {}, {}, {}
    for pid, rev, body in conn.execute("SELECT id,rev,body FROM projects"):
        doc = json.loads(body)
        _check(doc["project_id"] == pid and doc["snapshot_revision"] == rev)
        revisions[pid] = rev
        for entry in doc["history"]:
            archives[entry["package_id"]] = (pid, entry.get("wire_project", pid))
            if entry.get("receipt"):
                events = entry["receipt"]["events"]
                _check(any(e["package_id"] == entry["package_id"] and e["status"] == "accepted"
                           for e in events))
        for entry in doc["inbox"]:
            rec = conn.execute("SELECT hash,result FROM imports WHERE package=?", (entry["package_id"],)).fetchone()
            _check(rec and rec[0] == entry["sha256"])
            result = json.loads(rec[1])
            _check(result["project_id"] == pid and result["receipt_id"] == entry["receipt_id"])
            if entry["status"] == "accepted":
                _check(entry.get("accept_id") and entry["accepted_count"] == len(entry["data"]["items"]))
        if doc.get("invitation"):
            invitation = doc["invitation"]
            rec = conn.execute("SELECT hash FROM imports WHERE package=?", (invitation["package_id"],)).fetchone()
            _check(rec == (invitation["sha256"],))
    for pid, rev, body in conn.execute("SELECT id,rev,body FROM projects UNION ALL SELECT id,rev,body FROM revisions"):
        doc = json.loads(body)
        _check(pid in revisions and rev <= revisions[pid] and doc["project_id"] == pid
               and rev == doc["snapshot_revision"])
        for source in [doc] + [x["data"] for x in doc["inbox"]]:
            for a in source["assets"]:
                if a["included"]:
                    sha = a["sha256"]
                    _check(re.fullmatch("[0-9a-f]{64}", sha))
                    refs["objects/" + sha] = sha
    for pkg, pid, sha, manifest in conn.execute("SELECT package,project,hash,manifest FROM outputs"):
        m = json.loads(manifest)
        _check(archives.pop(pkg, None) == (pid, m["project_id"]) and m["package_id"] == pkg
               and re.fullmatch("[0-9a-zA-Z_-]{1,64}", pkg))
        if m["grant"]["expires_at"] > utc() and m["grant"]["recipient"] in {p["actor_id"] for p in user.peers}:
            refs["exports/" + pkg + ".yanji"] = sha
    _check(not archives)
    counts = {table: conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0] for table in TABLES}
    return refs, revisions, counts


def _scrub(conn):
    conn.execute("PRAGMA secure_delete=ON")
    with conn:
        for rid, result in conn.execute("SELECT rowid,result FROM commands"):
            value = json.loads(result)
            if "preview_id" in value:
                # Keep the idempotence tombstone, never the preview payload.
                value = {"preview_id": value["preview_id"], "request_id": value["request_id"]}
            elif "path" in value:
                value["path"] = ""
            else:
                continue
            conn.execute("UPDATE commands SET result=? WHERE rowid=?", (encode(value), rid))
    conn.execute("VACUUM")


def _fingerprint(conn):
    # Logical rows detect same-revision drafts, imports, issued packages and receipts.
    h = hashlib.sha256()
    for table in TABLES:
        h.update(table.encode())
        for row in conn.execute(f"SELECT * FROM {table} ORDER BY rowid"):
            h.update(encode(row).encode() + b"\n")
    return h.hexdigest()


@contextmanager
def _snapshot(root, user):
    db = _file(root, DB)
    with tempfile.TemporaryDirectory(dir=root) as tmp, closing(
            sqlite3.connect(db.as_uri()+"?mode=rw", uri=True, timeout=1)) as guard:
        guard.execute("BEGIN IMMEDIATE")
        copy = Path(tmp) / DB
        with closing(sqlite3.connect(db.as_uri()+"?mode=ro", uri=True)) as src, closing(
                sqlite3.connect(copy)) as dst:
            src.backup(dst)
            dst.execute("PRAGMA trusted_schema=OFF")
            _scrub(dst)
            refs, revisions, counts = _inventory(dst, user)
            stamp = _fingerprint(dst)
        yield copy, refs, revisions, counts, stamp


def _sealed_transfer(seal, index, source, dest, *, decrypt):
    # One random key per archive, stored only inside its DPAPI inventory.
    # Prefix and block index form a unique 96-bit nonce for each encryption.
    if seal["format"] == LEGACY:
        _check(decrypt)
        return _transfer(source, dest, decrypt=True)
    token = _envelope.set((AESGCM(bytes.fromhex(seal["key"])), index.to_bytes(4, "big")))
    try:
        return _transfer(source, dest, decrypt=decrypt)
    finally:
        _envelope.reset(token)


def _transfer(source, dest, *, decrypt):
    envelope = _envelope.get()
    number = 0
    h = hashlib.sha256()
    _check(dest is not None or decrypt)
    with source.open("rb") as src, (dest.open("xb") if dest is not None else nullcontext()) as out:
        while True:
            if envelope:
                cipher, prefix = envelope
                nonce = prefix + number.to_bytes(8, "big")
                number += 1
            if decrypt:
                size = src.read(4)
                if not size:
                    break
                length = int.from_bytes(size, "big")
                _check(len(size) == 4 and 0 < length <= BLOCK + 65536)
                block = src.read(length)
                _check(len(block) == length)
                try:
                    raw = cipher.decrypt(nonce, block, None) if envelope else protect(block, True)
                except Exception as exc:
                    raise BackupError("副本损坏或用户不符") from exc
                if out is not None:
                    out.write(raw)
            else:
                raw = src.read(BLOCK)
                if not raw:
                    break
                _check(envelope is not None)
                block = cipher.encrypt(nonce, raw, None)
                out.write(len(block).to_bytes(4, "big"))
                out.write(block)
            h.update(raw)
        if out is not None:
            out.flush()
            os.fsync(out.fileno())
    return h.hexdigest()


def backup(root, destination):
    root, dest = _local(root), _local(destination)
    _separate(root, dest)
    with _stopped(root) as user:
        return _locked_backup(root, dest, user)


def _locked_backup(root, dest, user):
    with _snapshot(root, user) as (copy, refs, revs, counts, stamp):
        seal = dict(format=VERSION, at=utc(), policy=_identity(user), revisions=revs, counts=counts,
                    key=AESGCM.generate_key(bit_length=256).hex(),
                    stamp=stamp, files={DB: file_hash(copy), **refs})
        with _new_folder(dest) as tmp:
            for i, (name, sha) in enumerate(seal["files"].items()):
                src = copy if name == DB else _file(root, name)
                chunk = tmp / str(i)
                _check(_sealed_transfer(seal, i, src, chunk, decrypt=False) == sha)
                # Verify actual stored bytes without publishing decrypted content.
                _check(_sealed_transfer(seal, i, chunk, None, decrypt=True) == sha)
            _write(tmp/MANIFEST, protect(encode(seal).encode()))
            _check(_read_seal(tmp) == seal)
            user.check(root)
    return dict(at=seal["at"], counts=counts, files=len(seal["files"]))


def _verify(root, seal, user):
    _check(seal["policy"] == _identity(user), "身份或授权不匹配")
    for name, sha in seal["files"].items():
        _check(file_hash(_file(root, name)) == sha)
    with closing(sqlite3.connect((root/DB).as_uri()+"?mode=ro&immutable=1", uri=True)) as conn:
        conn.execute("PRAGMA trusted_schema=OFF")
        refs, revs, counts = _inventory(conn, user)
        _check(revs == seal["revisions"] and counts == seal["counts"] and _fingerprint(conn) == seal["stamp"])
        _check(all(seal["files"].get(k) == v for k, v in refs.items()))


def restore(root, backup_dir, destination):
    root, src, dest = map(_local, (root, backup_dir, destination))
    _separate(root, src, dest)
    with _stopped(root) as user:
        seal = _read_seal(src)
        _check(seal["policy"] == _identity(user), "身份或授权不匹配")
        _check({p.name for p in src.iterdir()} == {MANIFEST, *map(str, range(len(seal["files"])))})
        with _new_folder(dest) as tmp:
            _write(tmp/"revoked", b"pending-review")
            for folder in ("objects", "exports", "stage"):
                (tmp/folder).mkdir()
            for i, (name, sha) in enumerate(seal["files"].items()):
                _check(name == DB or re.fullmatch(r"objects/[0-9a-f]{64}|exports/[a-zA-Z0-9_-]{1,64}\.yanji", name))
                _check(_sealed_transfer(seal, i, _file(src, str(i)), tmp/name, decrypt=True) == sha)
            _verify(tmp, seal, user)
            seal.pop("key", None)
            _write(tmp/MANIFEST, protect(encode(seal).encode()))
            user.check(root)
        result = dict(at=seal["at"], locked=True, reconciliation_required=True,
                      older_than_day=seal["at"] < utc(now()-timedelta(days=1)))
        try:
            with _snapshot(root, user) as (_, _, current, _, stamp):
                result["reconciliation_required"] = stamp != seal["stamp"]
                result["changed_revisions"] = {
                    key: [seal["revisions"].get(key), current.get(key)]
                    for key in set(current) | set(seal["revisions"])
                    if current.get(key) != seal["revisions"].get(key)}
        except (BackupError, sqlite3.DatabaseError, OSError):
            result["source_unavailable"] = True
        return result


def activate(root, restored, *, confirm_loss=False):
    """Explicit hand-off only. A stale database is never promoted over newer work."""
    root, dest = map(_local, (root, restored))
    _separate(root, dest)
    with _stopped(root, identity_only=confirm_loss) as user, Instance(dest, user.actor) as other:
        _check(other.primary, "恢复库正在使用")
        _check(_file(dest, "revoked").read_bytes() == b"pending-review")
        seal = _read_seal(dest)
        _check(utc(now()-timedelta(days=1)) <= seal["at"] <= utc(), "恢复点超期，需人工对账")
        _check({p.name for p in dest.iterdir()} == {
            DB, MANIFEST, "revoked", "stage", "objects", "exports",
            ".g2-lock", ".g2-owner", other.inbox.name})
        for folder in ("stage", "objects", "exports"):
            directory = dest / folder
            _check(directory.resolve() == directory and directory.is_dir())
            _check({folder+"/"+p.name for p in directory.iterdir()} ==
                   {name for name in seal["files"] if name.startswith(folder+"/")})
        _verify(dest, seal, user)
        with (nullcontext() if confirm_loss else _snapshot(root, user)) as current:
            if not confirm_loss:
                _check(current[-1] == seal["stamp"], "现场已有变更，须对账后另做新备份")
            user.check(root)
            for name in ("public.json", "identity.dpapi", "trust.dpapi"):
                _write(dest/name, _file(root, name).read_bytes())
            _check((dest/"revoked").read_bytes() == b"pending-review")
            with closing(sqlite3.connect(dest/DB)) as db, db:
                for rid, body in db.execute("SELECT rowid,result FROM commands"):
                    value = json.loads(body)
                    if "path" in value:
                        pkg = value["package_id"]
                        _check(re.fullmatch("[a-zA-Z0-9_-]{1,64}", pkg))
                        value["path"] = str(dest/"exports"/(pkg+".yanji"))
                        db.execute("UPDATE commands SET result=? WHERE rowid=?", (encode(value), rid))
            user.check(root)
            _write(root/"revoked", b"retired")
            try:
                _check((dest/"revoked").read_bytes() == b"pending-review")
                (dest/"revoked").unlink()
                _check(load_identity(dest).policy == user.policy)
            except BaseException:
                (dest/"revoked").touch(exist_ok=True)
                if (root/"revoked").read_bytes() == b"retired":
                    (root/"revoked").unlink()
                raise
    return dict(activated=True, at=seal["at"], volume_loss=confirm_loss)


def main():
    parser = argparse.ArgumentParser(description="G2 停写备份与隔离恢复")
    commands = parser.add_subparsers(dest="action", required=True)
    for name in ("backup", "restore", "activate"):
        command = commands.add_parser(name)
        command.add_argument("root", type=Path)
        if name == "restore":
            command.add_argument("backup_dir", type=Path)
        command.add_argument("destination", type=Path)
        if name == "activate":
            command.add_argument("--confirm-loss", action="store_true",
                                 help="仅限原数据卷已丢失、身份独立保管且已人工核对撤权与恢复点")
    args = vars(parser.parse_args())
    action = args.pop("action")
    try:
        if action == "activate":
            result = activate(args["root"], args["destination"], confirm_loss=args["confirm_loss"])
        else:
            result = {"backup": backup, "restore": restore}[action](*args.values())
    except BackupError as error:
        parser.exit(1, str(error)+"\n")
    except Exception:
        parser.exit(1, "操作失败，请检查授权、目录、介质和库状态。\n")
    print(encode(result))


if __name__ == "__main__":
    main()
