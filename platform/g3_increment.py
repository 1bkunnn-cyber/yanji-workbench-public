"""Scope-limited handoffs, receipt-backed deltas and private follow-up links."""
from copy import deepcopy

import g2_exchange as exchange
from g2_domain import TASK, DELIVERY, find, require, utc


def complementary(doc, recipient, primary, selected):
    previous = [h for h in doc["history"] if h["contract"] == TASK
                and h.get("recipient", primary) == recipient]
    if previous:
        require(selected and all(h.get("task_ids") and selected.isdisjoint(h["task_ids"])
                                 for h in previous), "CONFLICT", "该工程师已获分派，请仅选择未分派事项")
    return bool(previous)


def link_question(doc, source, ref):
    """Only the local workspace knows which contribution prompted the new question."""
    require(source and len(doc["tasks"]) == 1 and doc["batches"][0]["mode"] == "open"
            and doc["project"]["nature"] == source["project"]["nature"], "SCOPE")
    entry = find(source["inbox"], "receipt_id", ref["receipt_id"])
    require(entry["expires_at"] > utc() and entry["status"] == "accepted", "SCOPE")
    item = find(entry["data"]["items"], "item_id", ref["item_id"])
    require(item["target_type"] in ("record", "annotation") and ref.get("reviewed") is True, "SCOPE")
    batch = entry["data"]["batches"][0]
    doc["batches"][0].update(batch_id=batch["batch_id"], round=batch["round"]+1)
    doc["tasks"][0]["batch_id"] = batch["batch_id"]
    doc["followup_of"] = dict(project_id=source["project_id"], receipt_id=entry["receipt_id"],
                              item_id=item["item_id"], revision=item["revision"],
                              target_id=item["target_id"], payload_sha256=item["payload_sha256"])


def _key(row):
    return row["target_type"], row["target_id"]


def receipt_chain(doc, data):
    """Combine only authenticated fragments previously staged for the same output."""
    require(not data["notices"] and 1 <= len(data["events"]) <= 2, "UNSUPPORTED")
    package = data["events"][0]["package_id"]
    row = find(doc["history"], "package_id", package)
    require(row["contract"] == DELIVERY, "CONFLICT")
    events = {}
    results = None
    for other in doc["history"]:
        previous = other.get("receipt") or other.get("pending_receipt")
        if previous and other["package_id"] != package:
            require({e["receipt_id"] for e in data["events"]}.isdisjoint(
                e["receipt_id"] for e in previous["events"]), "CONFLICT")
    for fragment in (row.get("receipt") or row.get("pending_receipt"), data):
        if not fragment:
            continue
        for event in fragment["events"]:
            status = event["status"]
            require(status in ("received", "accepted"), "UNSUPPORTED")
            require(bool(event["previous_receipt_id"]) == (status == "accepted"), "CONFLICT")
            require(events.setdefault(status, event) == event, "CONFLICT")
        if any(e["status"] == "accepted" for e in fragment["events"]):
            require(results is None or results == fragment["results"], "CONFLICT")
            results = fragment["results"]
        else:
            require(not fragment["results"], "CONFLICT")
    data["events"] = sorted(events.values(), key=lambda e: e["receipt_id"])
    data["results"] = results or []
    if len(events) == 2:
        require(events["accepted"]["previous_receipt_id"] == events["received"]["receipt_id"], "CONFLICT")
    return events.get("accepted", events.get("received"))


def _baseline(doc, mode):
    baseline = {}
    for h in doc["history"]:
        if h["contract"] != DELIVERY or h.get("mode", "original") != mode or h["status"] != "accepted":
            continue
        for item in h["receipt"]["results"]:
            if item["target_type"] not in ("record", "annotation") or item["acceptance"] != "accepted":
                continue
            k = _key(item)
            if k not in baseline or baseline[k]["revision"] < item["revision"]:
                baseline[k] = item
    return baseline


def increment(doc, body, project_scope):
    require(body["contract"] == DELIVERY and doc.get("invitation"), "SCOPE", "增量交付须在原任务工作区办理")
    baseline = _baseline(doc, body["mode"])
    # Use the same member projection and digest that the package verifier checks.
    manifest, data = project_scope(body)
    selected = deepcopy(data)
    exchange._prepare(deepcopy(manifest), selected)
    keep = {"record": [], "annotation": []}
    for item in selected["items"]:
        kind = item["target_type"]
        if kind not in keep:
            continue
        prior = baseline.get(_key(item))
        if prior:
            if prior["payload_sha256"] == item["payload_sha256"]:
                continue
            require(prior["revision"] < item["revision"], "CONFLICT", "同版内容变化，请核对范围或修订后再交付")
        keep[kind].append(item["target_id"])
    require(any(keep.values()), "CONFLICT", "没有新增或修订的贡献，附件可用普通交付")
    manifest, data = project_scope(dict(body, record_ids=keep["record"], annotation_ids=keep["annotation"]))
    exchange._prepare(deepcopy(manifest), data)
    for item in data["items"]:
        prior = baseline.get(_key(item))
        if prior:
            item.update(base_revision=prior["revision"], base_sha256=prior["payload_sha256"])
    return manifest, data


def check_prefix(doc, entry, start, end):
    accepted = {}
    for old in doc["inbox"]:
        if (old["assignment"] != entry["assignment"] or old["expires_at"] <= utc()
                or old.get("mode", "original") != entry.get("mode", "original")):
            continue
        for item in old["data"]["items"][:old.get("accepted_count", 0)]:
            accepted.setdefault(_key(item), {})[item["revision"]] = item["payload_sha256"]
    for item in entry["data"]["items"][start:end]:
        if item["base_revision"] is None:
            continue
        require(item["target_type"] in ("record", "annotation"), "UNSUPPORTED")
        versions = accepted.get(_key(item), {})
        require(versions.get(item["base_revision"]) == item["base_sha256"], "STALE",
                "增量缺少匹配的已接纳基版，请先核收原件")
        if versions.get(item["revision"]) == item["payload_sha256"]:
            continue
        require(max(versions) == item["base_revision"], "CONFLICT", "同一基版已有其他修订，请保留双方并核对")
