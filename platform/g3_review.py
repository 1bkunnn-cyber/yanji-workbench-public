"""Read-only contribution comparison over authorized, explicitly accepted prefixes."""


def comparison(doc, default_peer):
    rows = []
    for entry in doc["inbox"]:
        data = entry["data"]
        sender = entry.get("sender", default_peer["actor_id"])
        alias = entry.get("sender_alias", default_peer["alias"])
        actors = {a["actor_id"]: a["alias"] for a in data["actors"]}
        tasks = {t["task_id"]: t["question"] for t in data["tasks"]}
        records = {r["record_id"]: r for r in data["records"]}
        annotations = {a["annotation_id"]: a for a in data["annotations"]}
        answers, issues, decisions = {}, {}, {}
        for span in data["answer_spans"]:
            answers.setdefault(span["record_id"], set()).add(span["task_id"])
        for item in data["followups"]:
            target = item["record_id"] or item["annotation_id"]
            issues.setdefault(target, []).append(" · ".join(filter(None, (item["question"], item["department"]))) or "待跟进")
        for decision in data["decisions"]:
            target = decision["record_id"] or decision["annotation_id"]
            decisions.setdefault(target, set()).add(decision["value"])
        for item in data["items"][:entry.get("accepted_count", 0)]:
            kind = item["target_type"]
            if kind not in ("annotation", "record") or entry.get("outcomes", {}).get(item["item_id"]) == "duplicate":
                continue
            key = item["target_id"]
            source = (records if kind == "record" else annotations)[key]
            linked = set(answers.get(key, ()))
            if source.get("task_id"):
                linked.add(source["task_id"])
            if kind == "annotation":
                linked.update(source.get("answer_task_ids") or [])
                label = {"entered": "录入", "accepted": "采纳", "corrected": "更正",
                         "deferred": "待核", "rejected": "驳回"}[source["action"]]
                text = " · ".join(filter(None, (source["field"], label, source["value"], source["unit"],
                                              source["condition"], source["note"])))
            else:
                text = source["text"]
            values = decisions.get(key, set())
            rows.append(dict(receipt=entry["receipt_id"], sender=sender, operator=alias,
                             speaker=actors[source["actor_id"]], revision=item["revision"],
                             task=" / ".join(tasks[t] for t in tasks if t in linked) or "自由贡献",
                             text=text, status="已核实" if "checked" in values else "未核实",
                             followup=" / ".join(issues.get(key, []))))
    return rows
