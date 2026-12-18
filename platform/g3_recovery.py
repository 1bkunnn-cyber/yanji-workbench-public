"""Publish only committed packages and make a verified pre-write daily copy."""
from contextlib import closing
from datetime import date, datetime
import json
import os
from pathlib import Path
from uuid import uuid4

from g2_domain import Problem, require, utc


def publish(path, digest):
    from g2_store import file_hash
    pending = path.with_suffix(".pending")
    if not path.exists() and pending.is_file():
        require(not pending.is_symlink() and file_hash(pending) == digest, "CONFLICT")
        os.replace(pending, path)


def reconcile(service):
    """Called under the workspace instance lock, before exposing the UI."""
    service.auth()
    with closing(service.connect()) as db:
        for path in service.exports.iterdir():
            if path.suffix not in (".pending", ".yanji") or path.is_symlink() or not path.is_file():
                continue
            row = db.execute("SELECT hash,manifest FROM outputs WHERE package=?", (path.stem,)).fetchone()
            if row:
                grant = json.loads(row[1])["grant"]
                if grant["expires_at"] > utc():
                    try:
                        service.user.for_peer(grant["recipient"])
                    except PermissionError:
                        pass
                    else:
                        if path.suffix == ".yanji":
                            continue
                        if not path.with_suffix(".yanji").exists():
                            publish(path.with_suffix(".yanji"), row[0])
                            continue
            quarantine = service.root / "quarantine"
            quarantine.mkdir(exist_ok=True)
            require(not quarantine.is_symlink() and quarantine.resolve().parent == service.root.resolve(), "SCOPE")
            os.replace(path, quarantine / (uuid4().hex + ".isolated"))


def daily(service):
    """The desktop holds the single-instance lock, command() holds the writer lock."""
    from g2_backup import _locked_backup, _local, _identity, _read_seal, _separate, _sealed_transfer, _file, MANIFEST
    today = date.today().isoformat()
    if getattr(service, "backed_up", None) == today:
        return
    root = service.root.resolve()
    user = service.user
    try:
        folder = root.parent / (root.name + "-daily")
        folder.mkdir(exist_ok=True)
        require(folder.resolve().parent == root.parent and not folder.is_symlink(), "SCOPE")
        dest = _local(folder / (today + "-" + _identity(user)[:16]))
        _separate(root, dest)
        if dest.exists():
            seal = _read_seal(dest)
            require(seal["policy"] == _identity(user) and seal["at"] <= utc(), "CONFLICT")
            require(datetime.fromisoformat(seal["at"]).astimezone().date().isoformat() == today, "CONFLICT")
            require({p.name for p in dest.iterdir()} == {MANIFEST, *map(str, range(len(seal["files"])))})
            for index, expected in enumerate(seal["files"].values()):
                actual = _sealed_transfer(seal, index, _file(dest, str(index)), None, decrypt=True)
                require(actual == expected, "CONFLICT")
        else:
            _locked_backup(root, dest, user)
        require(date.today().isoformat() == today, "CONFLICT")
        service.backed_up = today
    except Exception as error:
        raise Problem("STORAGE", "每日写前备份未完成。请检查可用空间和备份目录后重试。") from error
