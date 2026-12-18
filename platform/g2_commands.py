"""Transactional single-writer commands and bounded batch plans."""
from contextlib import closing

import json

import g2_domain as domain
import g3_media
from g2_admin import utc
from g2_domain import ID, find, require, uid
from g2_exchange import digest, canonical
from g2_store import Workspace, encode, handle, file_hash


class Service(Workspace):
    def history(self, pid, target):
        self.auth()
        require(self.user.role == "enterprise", "SCOPE")
        history = []
        with closing(self.connect()) as db:
            require(self.get(db, pid), "SCOPE")
            rows = db.execute("SELECT body FROM revisions WHERE id=? ORDER BY rev", (pid,))
            for (body,) in rows:
                doc = json.loads(body)
                entry = next((r for r in doc["records"] + doc["annotations"]
                              if target in (r.get("record_id"), r.get("annotation_id"))), None)
                if not entry:
                    continue
                values = [d["value"] for d in doc["decisions"]
                          if target in (d["record_id"], d["annotation_id"])]
                item = dict(revision=entry["revision"], text=entry.get("text") or
                            entry.get("value") or entry.get("raw"), values=values)
                if not history or item != history[-1]:
                    history.append(item)
        return history

    def replay(self, db, result, pid):
        project = pid or result.get("project_id")
        if project:
            require(self.get(db, project), "SCOPE")
        if "preview_id" in result:
            self.expire()
            lease = self.previews.get(result["preview_id"])
            require(lease, "STALE")
            if "m" in lease:
                require(lease["m"]["grant"]["expires_at"] > utc(), "SCOPE")
        if "path" in result:
            self.output(project, result["package_id"])
        return result

    def original(self, pid, rid):
        self.auth()
        with closing(self.connect()) as db:
            row = db.execute("SELECT result FROM commands WHERE project=? AND request=?", (pid, rid)).fetchone()
            require(row, "MISSING", "操作未登记")
            return self.replay(db, json.loads(row[0]), pid)

    def command(self, pid, op, body, upload=None):
        self.auth()
        rid = body["request_id"]
        require(isinstance(rid, str) and ID.fullmatch(rid))
        payload = {k: v for k, v in body.items() if k != "request_id"}
        if upload:
            path, filename = upload
            payload["file"] = dict(bytes=path.stat().st_size, sha256=file_hash(path))
            payload["label"] = filename
        url = "/api/v07/" + ("projects/" + pid + "/" if pid else "") + op
        fingerprint = digest(canonical(dict(method="POST", path=url, body=payload)))
        transient = op.endswith("/preview")
        with self.lock, closing(self.connect()) as db:
            self.auth()
            doc = self.get(db, pid) if pid else None
            if pid:
                require(doc, "SCOPE")
            previous = db.execute("SELECT hash,result FROM commands WHERE project=? AND request=?",
                                  (pid, rid)).fetchone()
            if previous:
                require(fingerprint == previous[0], "CONFLICT", "请求编号已用于其他操作")
                return self.replay(db, json.loads(previous[1]), pid)
            if getattr(self, "desktop_backup", False) and not transient:
                from g3_recovery import daily
                daily(self)
            revision = doc and doc["snapshot_revision"]
            if pid:
                require(type(body["snapshot_revision"]) is int and revision == body["snapshot_revision"],
                        "STALE", "已发生其他修改，请刷新后重试")
            if op == "projects":
                doc = domain.new_project(body)
                if body.get("followup_of") is not None:
                    self.link_question(db, doc, body["followup_of"])
                require(self.user.policy["allow_real"] or doc["project"]["nature"] == "synthetic", "SCOPE",
                        "演示空间只能处理合成资料")
                result = handle(doc)
            elif op == "imports":
                doc, result = self.receive(db, body)
            else:
                require(pid and doc)
                result = self.apply(db, doc, op, body, upload, payload)
                if op not in ("drafts", "exports") and not transient:
                    doc["snapshot_revision"] += 1
            if doc:
                result["snapshot_revision"] = doc["snapshot_revision"]
            result["request_id"] = rid
            self.auth()
            with db:
                if doc and not transient:
                    key = doc["project_id"]
                    content = encode(doc)
                    current = doc["snapshot_revision"]
                    if pid:
                        changed = db.execute("UPDATE projects SET rev=?,body=? WHERE id=? AND rev=?",
                                             (current, content, key, revision))
                        require(changed.rowcount == 1, "STALE")
                    else:
                        db.execute("INSERT INTO projects VALUES (?,?,?,?) ON CONFLICT(id) "
                                   "DO UPDATE SET rev=excluded.rev,body=excluded.body",
                                   (key, current, doc["project"]["name"], content))
                    if op not in ("imports", "exports", "drafts"):
                        db.execute("INSERT INTO revisions VALUES(?,?,?)", (key, current, content))
                db.execute("INSERT INTO commands VALUES (?,?,?,?)", (pid, rid, fingerprint, encode(result)))
            if op == "exports":
                self.output(pid, result["package_id"])
            if op == "annotations":
                v = self.previews[body["preview_id"]]
                v["rev"] = doc["snapshot_revision"]
                v["next"] += 1
                if v["next"] > len(v["groups"]):
                    self.discard(body["preview_id"])
            if op in ("imports", "exports"):
                self.discard(body["preview_id"])
            return result

    def apply(self, db, doc, op, b, upload, payload):
        studio = self.user.role == "studio"
        if op == "exports/preview":
            return self.prepare(doc, b)
        if op == "exports":
            return self.issue(db, doc, b)
        if op == "classify":
            require(not doc["received"] and not doc["history"] and doc["project"]["nature"] == "unknown"
                    and self.user.policy["allow_real"] and b.get("reviewed") is True, "SCOPE")
            require(b["nature"] in ("synthetic", "real"))
            doc["project"]["nature"] = b["nature"]
            doc["classification"] = dict(at=utc(), actor=self.user.actor, nature=b["nature"])
            return doc["classification"].copy()
        if op == "coverage":
            from g3_ledger import mark
            require(studio, "SCOPE")
            if b.get("copy_id"):
                self.asset(doc["project_id"], b["copy_id"])
            return mark(doc, self.user, b)
        if op == "assets":
            supplemental = studio and bool(doc["history"])
            require(not studio or not doc["received"] and (not supplemental or b.get("approved_copy") == "yes"), "SCOPE")
            path, name = upload
            if name.lower().endswith(".glb"):
                g3_media.glb_nodes(path)
            self.save_blob(path, payload["file"]["sha256"])
            result = domain.add_file(doc, name, payload["file"]["sha256"], b.get("source", "other"))
            if b.get("approved_copy") == "yes":
                item = doc["assets"][-1]
                require(not any(a["sha256"] == item["sha256"] and a["form"] != "copy"
                                for a in doc["assets"][:-1]), "SCOPE", "与已有原件相同，请另选核准副本")
                item["form"] = "copy"
                if supplemental:
                    doc.setdefault("local_copies", []).append(item["asset_id"])
                    for task in doc["tasks"]:
                        task["asset_ids"].remove(item["asset_id"])
            return result
        if op == "receipts":
            require(studio, "SCOPE")
            return self.accept(doc, b)
        if op == "candidates":
            require(studio, "SCOPE")
            g3_media.validate(self, doc, [b])
            return domain.candidate(doc, b)
        require(not studio, "SCOPE")
        if op == "drafts":
            require(isinstance(b["content"], dict))
            current = doc.get("draft_revision", 0)
            require(b.get("base_revision", current) == current, "STALE")
            doc.update(draft=b["content"], draft_revision=current+1)
            return dict(draft_revision=current+1)
        if op == "records":
            g3_media.validate(self, doc, b.get("locations", []))
            return domain.save_record(doc, b, self.user)
        if op == "decisions":
            return domain.decide(doc, b, self.user.actor)
        if op == "source-checks":
            return domain.check_source(doc, b, self.user.actor)
        if op == "rename":
            require(not doc["received"] and not doc["history"], "SCOPE")
            doc["project"]["name"] = domain.word(b["label"])
            db.execute("UPDATE projects SET name=? WHERE id=?", (b["label"], doc["project_id"]))
            return dict(label=b["label"])
        if op == "annotations/preview":
            return self.plan(doc, b["rows"])
        if op == "annotations":
            v = self.take(b, "annotations", doc)
            require(type(b["group_no"]) is int and v["next"] == b["group_no"], "STALE")
            return domain.annotate(doc, v["groups"][v["next"]-1], self.user)
        raise domain.Problem("INVALID", "未知操作")

    def plan(self, doc, rows):
        require(isinstance(rows, list) and rows)
        g3_media.validate(self, doc, rows)
        seen, groups, keys = set(), [], []
        for row in rows:
            domain.validate_row(doc, row)
            k = (row["asset_id"], canonical(row["locator"]), row["field"], row.get("candidate_id"))
            require(k not in seen, "INVALID", "重复选择同一位置和属性")
            seen.add(k)
            group = tuple(row.get(k) for k in ("asset_id", "field", "unit", "condition", "action"))
            if not groups or group != keys[-1] or len(groups[-1]) == 500:
                keys.append(group)
                groups.append([])
            groups[-1].append(row)
        return dict(self.lease("annotations", doc, groups=groups, next=1),
                    groups=[len(g) for g in groups], conditions=keys)

    def accept(self, doc, b):
        item = find(doc["inbox"], "receipt_id", b["receipt_id"])
        self.user.for_peer(item.get("sender", self.user.recipient))
        require(item["expires_at"] > utc() and item["status"] == "received", "STALE")
        items = item["data"]["items"]
        other = {(x["target_type"], x["target_id"], x["revision"]): x["payload_sha256"]
                     for old in doc["inbox"] if old["assignment"] == item["assignment"]
                     and old.get("mode", "original") == item.get("mode", "original") and old["expires_at"] > utc()
                     for x in old["data"]["items"][:old.get("accepted_count", 0)]}
        start = item.get("accepted_count", 0)
        end = min(len(items), start + 500)
        from g3_increment import check_prefix
        check_prefix(doc, item, start, end)
        for x in items[start:end]:
            previous = other.get((x["target_type"], x["target_id"], x["revision"]))
            require(not previous or previous == x["payload_sha256"], "CONFLICT", "同版不同内容，保留双方待核对")
            item.setdefault("outcomes", {})[x["item_id"]] = "duplicate" if previous else "new"
        item.update(accepted_count=end)
        if end == len(items):
            item.update(status="accepted", accepted_at=utc(), accept_id=uid())
        return dict(receipt_id=item["receipt_id"], status=item["status"], accepted_count=end, total=len(items))
