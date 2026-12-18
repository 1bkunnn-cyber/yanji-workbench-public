"""Project only explicitly selected roots. Never serialize the working document."""
from copy import deepcopy

from g2_domain import DELIVERY, RECEIPT, TASK, TASK_TABLES, find, ids, require, uid, utc


def project(doc, b, identity, primary=None):
    task = b["contract"] == TASK
    require(b["contract"] == (TASK if identity.role == "studio" else DELIVERY), "SCOPE")
    selections = {t: set(ids(b[t + "_ids"])) for t in ("record", "annotation", "asset", "task")}
    for t, selection in selections.items():
        require(selection <= {r[t + "_id"] for r in doc[t + "s"]})
    assets, tasks = selections["asset"], selections["task"]
    require(not assets.intersection(doc.get("local_copies", ())), "SCOPE", "核收补件仅本机留存")
    rec, ann = selections["record"], selections["annotation"]
    batch = doc["batches"][0]
    d = {k: deepcopy(doc[k]) for k in ("project_id", "snapshot_revision", "project", "batches")}
    d["tasks"] = [dict(t, asset_ids=[a for a in t["asset_ids"] if a in assets])
                  for t in doc["tasks"] if t["task_id"] in tasks]
    if task:
        require(not rec and not ann)
        from g3_increment import complementary
        if complementary(doc, identity.recipient, primary or identity.recipient, tasks):
            d["project_id"] = uid()
        d["candidates"] = [c for c in doc["candidates"] if c["task_id"] in tasks and
                           find(doc["positions"], "position_id", c["position_id"])["asset_id"] in assets]
        positions = {c["position_id"] for c in d["candidates"]}
        d["positions"] = [p for p in doc["positions"] if p["position_id"] in positions]
        d["requirements"] = [dict(requirement_id=t["task_id"], task_id=t["task_id"],
                              task_revision=t["revision"], instruction=t["question"],
                              asset_ids=t["asset_ids"], must_review=False) for t in d["tasks"]]
        source = d["candidates"]
    else:
        require(assets or rec or ann, "INVALID", "至少选择一份资料或一项贡献")
        d["records"] = [v for v in doc["records"] if v["record_id"] in rec]
        d["annotations"] = [v for v in doc["annotations"] if v["annotation_id"] in ann]
        d["answer_spans"] = [v for v in doc["answer_spans"] if v["record_id"] in rec]
        related = {v["task_id"] for v in d["answer_spans"]}
        related.update(t for v in d["annotations"] for t in v["answer_task_ids"])
        require(related <= tasks, "SCOPE", "所选内容直接回答了未选事项，请核对任务范围")
        d["records"] = [dict(v, reference_ids=[t for t in v["reference_ids"] if t in tasks])
                        for v in d["records"]]
        people = {r[k] for r in d["records"] + d["annotations"]
                  for k in ("actor_id", "operator_id", "editor_id")}
        d["actors"] = [a for a in doc["actors"] if a["actor_id"] in people]
        d["claims"] = [v for v in doc["claims"] if v["record_id"] in rec]
        points = {v["claim_id"] for v in d["claims"]}
        d["links"] = [v for v in doc["links"] if v["from_id"] in points and v["to_id"] in points]
        included = rec | ann | points
        d["bindings"] = [v for v in doc["bindings"] if v["target_id"] in included]
        ev = {v["evidence_id"] for v in d["bindings"]}
        ob = {v["object_id"] for v in d["bindings"]}
        d["evidence"] = [v for v in doc["evidence"] if v["evidence_id"] in ev]
        d["source_checks"] = [v for v in doc["source_checks"] if v["target_id"] in included]
        d["objects"] = [v for v in doc["objects"] if v["object_id"] in ob]
        for table in ("followups", "decisions"):
            d[table] = [v for v in doc[table] if v["record_id"] in rec or v["annotation_id"] in ann]
        source = d["annotations"]
    position_key = "position_id" if task else "evidence_id"
    locations = {v[position_key]: v["asset_id"] for v in d["positions" if task else "evidence"]}
    selected_rows = {(c["row_id"], locations[c[position_key]], c["field"])
                     for c in source if c["row_id"]}
    d["rows"] = [v for v in doc["rows"]
                 if (v["row_id"], v["asset_id"], v["field"]) in selected_rows]
    refs = {v["asset_id"] for v in d.get("evidence", [])}
    d["assets"] = []
    for asset in doc["assets"]:
        aid = asset["asset_id"]
        if aid in assets:
            require(asset["included"], "SCOPE")
            d["assets"].append(asset)
        elif aid in refs:
            d["assets"].append(dict(asset, form="reference", included=False))
    reply = doc["invitation"]
    assignment = None
    if task:
        assignment = dict(assignment_id=uid(), generation=1, batch_id=batch["batch_id"], round=batch["round"])
    elif reply:
        assignment = {k: reply[k] for k in ("assignment_id", "generation", "batch_id", "round")}
    m = envelope(identity, b["contract"], assignment)
    if reply:
        require(doc["invite_end"] > utc(), "SCOPE")
        m["grant"]["expires_at"] = min(m["grant"]["expires_at"], doc["invite_end"])
    m.update(reply_to=reply, scope="partial")
    return m, d


def envelope(identity, contract, assignment):
    return dict(contract=contract, package_id=uid(), sender=identity.actor, created_at=utc(),
                assignment=assignment, grant=dict(grant_id=identity.policy["grant_id"], recipient=identity.recipient,
                purpose="g2", expires_at=identity.policy["end"], mode="original", revision=1, can_delegate=False))


def receipt(doc, entry, identity):
    require(entry["status"] == "accepted")
    m = envelope(identity, RECEIPT, entry["assignment"])
    m["grant"]["mode"] = entry.get("mode", "original")
    require(entry["expires_at"] > utc(), "SCOPE")
    m["grant"]["expires_at"] = min(m["grant"]["expires_at"], entry["expires_at"])
    batch = entry["data"]["batches"][0]
    first = dict(receipt_id=entry["receipt_id"], package_id=entry["package_id"], sha256=entry["sha256"],
                 batch_id=batch["batch_id"], round=batch["round"], at=entry["at"],
                 status="received", previous_receipt_id=None)
    last = dict(first, receipt_id=entry["accept_id"], previous_receipt_id=entry["receipt_id"],
                status="accepted", at=entry["accepted_at"])
    results = [dict({k: item[k] for k in ("item_id", "target_type", "target_id", "revision", "payload_sha256")},
                    receipt_id=last["receipt_id"], outcome=entry.get("outcomes", {}).get(item["item_id"], "new"),
                    acceptance="accepted", reason_code=None)
               for item in entry["data"]["items"]]
    return m, dict(project_id=entry["data"]["project_id"], snapshot_revision=doc["snapshot_revision"],
                   events=[first, last], results=results, notices=[])
