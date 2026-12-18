"""G2 project revisions, immutable media, command journal and offline hand-off."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
import threading
import time
from contextlib import closing
from copy import deepcopy
from datetime import timedelta
from pathlib import Path

import g2_domain as domain
import g2_exchange as exchange
from g2_admin import load_identity, now, utc
from g2_domain import DELIVERY, RECEIPT, TASK, ID, find, require, uid
from g2_projection import project, receipt


def encode(data):
    return json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def file_hash(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def handle(doc):
    return dict(project_id=doc["project_id"], label=doc["project"]["name"],
                snapshot_revision=doc["snapshot_revision"])


class Workspace:
    def __init__(self, root):
        self.root = Path(root)
        self.user = load_identity(self.root)
        self.temp = self.root / "stage"
        self.objects = self.root / "objects"
        self.exports = self.root / "exports"
        for directory in (self.temp, self.objects, self.exports):
            directory.mkdir(exist_ok=True)
        self.db_path = self.root / "g2.sqlite"
        self.lock = threading.RLock()
        self.previews = {}
        self.renditions = {}
        self.trusted = self.user.trusted_keys()
        with closing(self.connect()) as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS owner (singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                    actor TEXT, peer TEXT);
                CREATE TABLE IF NOT EXISTS projects (id TEXT PRIMARY KEY, rev INTEGER, name TEXT, body TEXT);
                CREATE TABLE IF NOT EXISTS revisions (id TEXT, rev INTEGER, body TEXT, PRIMARY KEY (id,rev));
                CREATE TABLE IF NOT EXISTS commands (project TEXT, request TEXT, hash TEXT, result TEXT,
                    PRIMARY KEY(project, request));
                CREATE TABLE IF NOT EXISTS imports (package TEXT PRIMARY KEY, hash TEXT, result TEXT);
                CREATE TABLE IF NOT EXISTS outputs (package TEXT PRIMARY KEY, project TEXT,
                    hash TEXT, manifest TEXT, items TEXT);
            """)
            db.execute("INSERT OR IGNORE INTO owner VALUES(1,?,?)", (self.user.actor, self.user.recipient))
            require(db.execute("SELECT actor,peer FROM owner").fetchone() ==
                    (self.user.actor, self.user.recipient), "SCOPE")

    def connect(self):
        conn = sqlite3.connect(self.db_path, timeout=5)
        conn.execute("PRAGMA synchronous=FULL")
        return conn

    def auth(self):
        self.user.check(self.root)

    def listing(self):
        self.auth()
        with closing(self.connect()) as db:
            projects = [dict(project_id=p, label=name, snapshot_revision=r)
                        for p, name, r in db.execute(
                            "SELECT id,name,rev FROM projects WHERE json_extract(body,'$.invite_end') IS NULL "
                            "OR json_extract(body,'$.invite_end') > ? ORDER BY rowid DESC", (utc(),))]
        return dict(projects=projects, peers=[dict(actor_id=p["actor_id"], alias=p["alias"]) for p in self.user.peers],
                    role=self.user.role, alias=self.user.me["alias"],
                    peer=self.user.peer["alias"], mode="approved" if self.user.policy["allow_real"] else "synthetic")

    @staticmethod
    def get(db, pid):
        row = db.execute("SELECT body FROM projects WHERE id=?", (pid,)).fetchone()
        if not row:
            return None
        doc = json.loads(row[0])
        require("invite_end" not in doc or doc["invite_end"] > utc(), "SCOPE")
        return doc

    def snapshot(self, pid):
        self.auth()
        with closing(self.connect()) as db:
            doc = self.get(db, pid)
        require(doc, "SCOPE")
        doc["inbox"] = [e for e in doc["inbox"] if e["expires_at"] > utc()]
        from g3_review import comparison
        doc["comparison"] = comparison(doc, self.user.peer)
        return doc

    def output(self, pid, package):
        self.auth()
        with closing(self.connect()) as db:
            row = db.execute("SELECT hash,manifest FROM outputs WHERE project=? AND package=?",
                             (pid, package)).fetchone()
        require(row and utc() < json.loads(row[1])["grant"]["expires_at"], "SCOPE")
        self.user.for_peer(json.loads(row[1])["grant"]["recipient"])
        path = self.exports / (package + ".yanji")
        require(path.is_file() and row[0] == file_hash(path), "CONFLICT")
        return path

    def save_blob(self, source, sha):
        require(len(sha) == 64 and all(c in "0123456789abcdef" for c in sha))
        target = self.objects / sha
        if target.exists():
            require(file_hash(target) == sha, "CONFLICT")
        else:
            # The preview remains retryable if a later file or the transaction fails.
            with tempfile.TemporaryDirectory(dir=self.temp) as temp:
                copy = Path(temp) / "object"
                with source.open("rb") as src, copy.open("xb") as out:
                    shutil.copyfileobj(src, out)
                    out.flush()
                    os.fsync(out.fileno())
                require(file_hash(copy) == sha, "INVALID", "文件摘要不一致")
                copy.replace(target)

    def asset(self, pid, aid):
        doc = self.snapshot(pid)
        row = find(doc["assets"], "asset_id", aid)
        require(row["included"], "SCOPE")
        path = self.objects / row["sha256"]
        require(path.is_file() and file_hash(path) == row["sha256"], "CONFLICT", "原件缺失或已改变")
        return path, row["label"]

    def lease(self, kind, doc=None, **data):
        self.expire()
        require(len(self.previews) < 64, "LIMIT", "未完成的预览过多，请稍后重试")
        pid = uid()
        self.previews[pid] = dict(kind=kind, project=doc and doc["project_id"],
                                  rev=doc and doc["snapshot_revision"], ttl=time.monotonic()+900, **data)
        return dict(preview_id=pid, expires_at=utc(now() + timedelta(minutes=15)))

    def expire(self):
        for key, item in list(self.previews.items()):
            if time.monotonic() >= item["ttl"]:
                self.discard(key)

    def discard(self, key):
        entry = self.previews.pop(key, {})
        if "folder" in entry:
            entry["folder"].cleanup()

    def take(self, b, kind, doc=None):
        self.expire()
        v = self.previews.get(b["preview_id"])
        require(v and v["kind"] == kind and (not doc or
                (v["project"], v["rev"]) == (doc["project_id"], doc["snapshot_revision"])),
                "STALE", "预览已失效，请重新核对")
        return v

    def check_inbound(self, m, data):
        self.auth()
        user = self.user.for_sender(m)
        g = m["grant"]
        require(m["sender"] == user.recipient and g["recipient"] == self.user.actor and
                g["purpose"] == "g2" and g["expires_at"] and g["expires_at"] > utc() and
                not g["can_delegate"] and g["mode"] == "original", "SCOPE")
        require(m["contract"] in ((TASK, RECEIPT) if self.user.role == "enterprise" else (DELIVERY,)), "SCOPE")
        if m["contract"] != RECEIPT:
            require(data["project"]["nature"] == "synthetic" or user.policy["allow_real"], "SCOPE")
        if m["contract"] == DELIVERY:
            speakers = {r["actor_id"] for r in data["records"] if r["operator_id"] == user.recipient}
            require(all(r["actor_id"] in speakers | {user.recipient} and r["identity"] == "declared"
                        for r in data["actors"]), "SCOPE")
            require(all(r["operator_id"] == user.recipient for r in data["records"] + data["annotations"])
                    and all(r["actor_id"] == user.recipient for r in
                            data["annotations"] + data["decisions"] + data["source_checks"]), "SCOPE")
            require(not any(r["depends_on"] or r["base_revision"] for r in data["items"]), "UNSUPPORTED")

    def preview_import(self, source):
        self.auth()
        require(source.stat().st_size <= 2**31, "LIMIT")
        folder = tempfile.TemporaryDirectory(dir=self.temp)
        try:
            sha = file_hash(source)
            m, d, files = exchange.read_package(source, self.trusted, attachment_dir=Path(folder.name))
            require(file_hash(source) == sha, "CONFLICT")
            self.check_inbound(m, d)
            with self.lock, closing(self.connect()) as db:
                duplicate = self.match(db, m, d, sha)
                result = self.lease("import", folder=folder, m=m, d=d, files=files, sha=sha)
                return dict(result, contract=m["contract"], sender=self.user.for_sender(m).peer["alias"],
                            counts=m["counts"], data=d, duplicate=bool(duplicate))
        except Exception:
            folder.cleanup()
            raise

    def match(self, db, m, d, sha):
        old = self.get(db, d["project_id"])
        row = db.execute("SELECT hash,result FROM imports WHERE package=?", (m["package_id"],)).fetchone()
        if row:
            require(row[0] == sha, "CONFLICT", "同一包号对应不同文件")
            return json.loads(row[1])
        if m["contract"] == TASK:
            require(old is None, "CONFLICT", "已有同标识项目，不覆盖本地工作")
        elif m["contract"] == DELIVERY:
            reply = m["reply_to"]
            if not reply:
                require(old is None, "CONFLICT", "自主来件不能覆盖已有项目")
                require(not any(a["candidate_id"] for a in d["annotations"]), "SCOPE")
            else:
                out = db.execute("SELECT hash,manifest,items FROM outputs WHERE project=? AND package=?",
                                 (d["project_id"], reply["package_id"])).fetchone()
                require(old and out and out[0] == reply["sha256"], "SCOPE")
                sent = json.loads(out[1])
                require(sent["grant"]["recipient"] == m["sender"], "SCOPE")
                require(sent["contract"] == TASK and sent["assignment"] == m["assignment"]
                        and sent["snapshot_revision"] == reply["snapshot_revision"]
                        and sent["grant"]["expires_at"] >= m["grant"]["expires_at"] > utc(), "STALE")
                require(old["project"] == d["project"] and old["batches"] == d["batches"], "CONFLICT")
                for t in d["tasks"]:
                    orig = find(old["tasks"], "task_id", t["task_id"])
                    require(t["task_id"] in sent["selection"]["task_ids"] and
                            dict(t, asset_ids=orig["asset_ids"]) == orig and
                            set(t["asset_ids"]) <= set(orig["asset_ids"]), "SCOPE")
                for a in d["assets"]:
                    for orig in old["assets"]:
                        if a["asset_id"] == orig["asset_id"]:
                            require(dict(a, form=orig["form"], included=orig["included"]) == orig and
                                    a["asset_id"] in sent["selection"]["asset_ids"], "CONFLICT")
                issued = json.loads(out[2])
                for a in d["annotations"]:
                    if a["candidate_id"]:
                        require(isinstance(issued, dict), "STALE")
                        c = find(issued["candidates"], "candidate_id", a["candidate_id"])
                        position = find(issued["positions"], "position_id", c["position_id"])
                        ev = find(d["evidence"], "evidence_id", a["evidence_id"])
                        require(a["candidate_revision"] == c["revision"]
                                and all(c[k] == a[k] for k in ("field", "raw", "unit", "condition", "task_id", "row_id"))
                                and all(position[k] == ev[k] for k in ("asset_id", "locator"))
                                and (a["action"] != "accepted" or a["value"] == c["suggestion"]), "CONFLICT")
                        if a["row_id"]:
                            key = (a["row_id"], ev["asset_id"], a["field"])
                            rows = [r for r in d["rows"] if (r["row_id"], r["asset_id"], r["field"]) == key]
                            require(len(rows) == 1 and rows[0] in issued.get("rows", []), "CONFLICT")
        else:
            require(old and not d["notices"] and len(d["events"]) == 2, "UNSUPPORTED")
            event = find(d["events"], "status", "accepted")
            first = find(d["events"], "status", "received")
            out = db.execute("SELECT hash,manifest,items FROM outputs WHERE project=? AND package=?",
                             (d["project_id"], event["package_id"])).fetchone()
            require(out and out[0] == event["sha256"] and first["previous_receipt_id"] is None
                    and event["previous_receipt_id"] == first["receipt_id"]
                    and all(event[k] == old["batches"][0][k] for k in ("batch_id", "round")), "CONFLICT")
            original = json.loads(out[1])
            require(original["contract"] == DELIVERY and original["assignment"] == m["assignment"]
                    and original["grant"]["expires_at"] >= m["grant"]["expires_at"] > utc(), "SCOPE")
            prior = find(old["history"], "package_id", event["package_id"]).get("receipt")
            if prior:
                require(all(prior[k] == d[k] for k in ("events", "results", "notices")), "CONFLICT")
                return dict(handle(old), receipt_id=event["receipt_id"], duplicate=True)
            items = {r["item_id"]: r for r in json.loads(out[2])}
            require(len(items) == len(d["results"]), "CONFLICT")
            for r in d["results"]:
                require(r["item_id"] in items, "CONFLICT")
                item = items.pop(r["item_id"])
                require(r["receipt_id"] == event["receipt_id"] and r["acceptance"] == "accepted"
                        and all(r[k] == item[k] for k in ("target_id", "target_type", "revision", "payload_sha256")),
                        "CONFLICT")
        return None

    def receive(self, db, b):
        v = self.take(b, "import")
        m, data, sha = v["m"], v["d"], v["sha"]
        self.check_inbound(m, data)
        duplicate = self.match(db, m, data, sha)
        if duplicate:
            return None, dict(duplicate, duplicate=True)
        pid, rid = data["project_id"], uid()
        doc = self.get(db, pid)
        if m["contract"] == TASK:
            doc = domain.state(deepcopy(data))
            doc["received"] = True
            doc["invitation"] = dict(m["assignment"], package_id=m["package_id"], sha256=sha,
                                     snapshot_revision=m["snapshot_revision"])
            doc["invite_end"] = m["grant"]["expires_at"]
            doc["snapshot_revision"] = 1
        elif m["contract"] == DELIVERY:
            deadline = min(m["grant"]["expires_at"], self.user.for_sender(m).policy["end"])
            if not doc:
                doc = domain.state({k: data[k] for k in ("project_id", "project", "batches")})
                doc.update(snapshot_revision=1, received=True, invite_end=deadline)
            doc["inbox"].append(dict(receipt_id=rid, package_id=m["package_id"], status="received",
                                     sender=m["sender"], sender_alias=self.user.for_sender(m).peer["alias"],
                                     assignment=m["assignment"], sha256=sha, at=utc(), data=data,
                                     expires_at=deadline))
        else:
            event = find(data["events"], "status", "accepted")
            row = find(doc["history"], "package_id", event["package_id"])
            require(row["contract"] == DELIVERY, "CONFLICT")
            row["status"] = "accepted"
            row["receipt"] = data
            rid = event["receipt_id"]
            doc["snapshot_revision"] += 1
        for asset in data.get("assets", []):
            if asset["included"]:
                self.save_blob(v["files"][asset["asset_id"]], asset["sha256"])
        result = dict(handle(doc), receipt_id=rid, duplicate=False)
        db.execute("INSERT INTO imports VALUES (?,?,?)", (m["package_id"], sha, encode(result)))
        return doc, result

    def prepare(self, doc, b):
        self.auth()
        user = self.user
        if b["contract"] == RECEIPT:
            require(user.role == "studio", "SCOPE")
            entry = find(doc["inbox"], "receipt_id", b["receipt_id"])
            require(entry["expires_at"] > utc(), "SCOPE")
            user = user.for_peer(entry.get("sender", user.recipient))
            manifest, data = receipt(doc, entry, user)
        else:
            require(not (doc["received"] and user.role == "studio"), "SCOPE")
            if user.role == "studio":
                require(len(user.peers) == 1 or b.get("recipient_id"), "SCOPE", "请选择接收工程师")
                user = user.for_peer(b.get("recipient_id") or user.recipient)
            require(doc["project"]["nature"] == "synthetic" or user.policy["allow_real"], "SCOPE")
            manifest, data = project(doc, b, user, primary=self.user.recipient)
        folder = tempfile.TemporaryDirectory(dir=self.temp)
        try:
            path = Path(folder.name) / "preview.part"
            files = {a["asset_id"]: self.objects / a["sha256"] for a in data.get("assets", []) if a["included"]}
            exchange.build_package(manifest, data, files, user.key, output=path)
            pub = user.key.public_key()
            with tempfile.TemporaryDirectory(dir=self.temp) as check:
                signed, payload, _ = exchange.read_package(path, {exchange.key_id(pub): pub}, attachment_dir=Path(check))
            frozen = ({k: payload[k] for k in ("candidates", "positions", "rows")} if signed["contract"] == TASK
                      else payload.get("items", []))
            result = self.lease("export", doc, folder=folder, path=path, sha=file_hash(path),
                               m=signed, items=frozen)
            return dict(result, contract=signed["contract"], counts=signed["counts"],
                        recipient=user.peer["alias"], recipient_id=user.recipient, data=payload)
        except Exception:
            folder.cleanup()
            raise

    def issue(self, db, doc, b):
        v = self.take(b, "export", doc)
        require(b["approved"] is True and v["m"]["grant"]["expires_at"] > utc(), "SCOPE")
        require(file_hash(v["path"]) == v["sha"], "CONFLICT")
        m = v["m"]
        peer = self.user.for_peer(m["grant"]["recipient"])
        if m["contract"] == TASK:
            require(not any(h["contract"] == TASK and h.get("recipient", self.user.recipient) == peer.recipient
                            for h in doc["history"]), "CONFLICT", "该工程师已收到本轮分派，请使用原包")
        require("invite_end" not in doc or doc["invite_end"] > utc(), "SCOPE")
        package = m["package_id"]
        path = self.exports / (package + ".yanji")
        require(not path.exists(), "CONFLICT")
        self.auth()
        with v["path"].open("r+b") as f:
            os.fsync(f.fileno())
        os.replace(v["path"], path)
        db.execute("INSERT INTO outputs VALUES (?,?,?,?,?)", (package, doc["project_id"], v["sha"],
                                                            encode(m), encode(v["items"])))
        doc["history"].append(dict(package_id=package, contract=m["contract"], at=utc(), status="generated",
                                   recipient=peer.recipient, recipient_alias=peer.peer["alias"]))
        return dict(package_id=package, sha256=v["sha"], path=str(path))
