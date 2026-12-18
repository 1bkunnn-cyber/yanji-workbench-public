"""Local task coverage. No research labels or automatic consensus."""
from g2_domain import TASK, find, require, utc, word

STATES = {"check", "missing", "conflict", "restricted", "irrelevant", "different", "accepted"}


def coverage(doc, user):
    active = {p["actor_id"] for p in user.peers}
    tasks = {t["task_id"]: t["question"] for t in doc["tasks"]}
    rows = {}
    for h in doc["history"]:
        peer = h.get("recipient", user.recipient)
        if h["contract"] != TASK or peer not in active:
            continue
        for tid in h.get("task_ids", []):
            rows[peer, h.get("wire_project", doc["project_id"]), tid] = dict(
                task_id=tid, question=tasks[tid], package=h["package_id"],
                operator=h.get("recipient_alias", user.peer["alias"]), sender=peer,
                state="unreturned", receipts=[], note="")
    for entry in doc["inbox"]:
        sender = entry.get("sender", user.recipient)
        if sender not in active or entry["expires_at"] <= utc():
            continue
        d = entry["data"]
        accepted = {i["target_id"] for i in d["items"][:entry.get("accepted_count", 0)]}
        pairs = [(a["record_id"], a["task_id"]) for a in d["answer_spans"]]
        for a in d["annotations"]:
            pairs.extend((a["annotation_id"], t) for t in set(a["answer_task_ids"] + [a["task_id"]]) if t)
        for target, tid in pairs:
            row = rows.get((sender, d["project_id"], tid))
            if not row:
                continue
            rid = entry["receipt_id"]
            if rid not in row["receipts"]:
                row["receipts"].append(rid)
            if target in accepted:
                row["state"] = "accepted"
            elif row["state"] == "unreturned":
                row["state"] = "check"
    by_key = {(r["package"], r["task_id"]): r for r in rows.values()}
    for event in doc.get("coverage_events", []):
        row = by_key.get((event["package"], event["task_id"]))
        if row and event["receipt"] in row["receipts"]:
            row.update(state=event["state"], note=event["note"])
    return list(rows.values())


def mark(doc, user, body):
    row = next((row for row in coverage(doc, user) if row["package"] == body["package"]
                and row["task_id"] == body["task_id"]), None)
    require(row and row["receipts"] and body["state"] in STATES, "SCOPE")
    receipt = body["receipt"]
    require(receipt in row["receipts"], "SCOPE")
    entry = find(doc["inbox"], "receipt_id", receipt)
    if body["state"] == "accepted":
        require(entry["status"] == "accepted", "SCOPE")
        if row["state"] == "missing":
            asset = find(doc["assets"], "asset_id", body["copy_id"])
            require(asset["form"] == "copy" and asset["included"], "SCOPE")
    event = dict(package=row["package"], task_id=row["task_id"], state=body["state"],
                 note=word(body["note"]), receipt=receipt, at=utc(), actor=user.actor,
                 copy_id=body.get("copy_id"))
    doc.setdefault("coverage_events", []).append(event)
    return event
