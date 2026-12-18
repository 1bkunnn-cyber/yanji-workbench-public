"""G2 single-operator commands. Only explicit decisions change confirmation state."""
from __future__ import annotations

import hashlib
import math
import re
import uuid

from g2_admin import utc
from g2_exchange import canonical

TABLES = ("actors batches tasks assets records objects claims evidence links annotations "
          "followups decisions answer_spans rows bindings comparisons quantities source_checks "
          "candidates requirements positions").split()
TASK_TABLES = "batches tasks assets requirements positions rows candidates".split()
TASK = "yanji.task/2"
DELIVERY = "yanji.delivery/3"
RECEIPT = "yanji.receipt/1"
ID = re.compile(r"[A-Za-z0-9_-]{1,64}")


class Problem(Exception):
    def __init__(self, code="INVALID", message="字段或资料位置无效"):
        self.code, self.message = code, message
        super().__init__(message)


def require(condition, code="INVALID", message="字段或资料位置无效"):
    if not condition:
        raise Problem(code, message)


def uid():
    return str(uuid.uuid4())


def word(value, optional=False):
    if optional and value in (None, ""):
        return None
    require(isinstance(value, str) and 0 < len(value) <= 32000 and value.strip())
    return value


def ids(values):
    require(isinstance(values, list) and all(isinstance(v, str) and ID.fullmatch(v) for v in values))
    require(len(set(values)) == len(values))
    return values


def find(rows, key, value):
    for row in rows:
        if row[key] == value:
            return row
    raise Problem("INVALID", "引用不存在或超出本项目范围")


def state(data):
    doc = {k: [] for k in TABLES}
    doc.update(data)
    doc.update(draft={}, history=[], inbox=[], received=False, invitation=None)
    return doc


def new_project(body):
    nature, mode = body.get("nature", "unknown"), body.get("mode", "open")
    require(nature in ("real", "unknown", "synthetic") and mode in ("open", "supply", "review", "blind"))
    batch = dict(batch_id=uid(), round=1, instruction=word(body["instruction"]), mode=mode, codebook=None)
    category = word(body.get("category") or "独立资料")
    project = dict(name=word(body["label"]), category=category, background=word(body["background"]),
                   custom=category not in ("冰箱", "洗衣机", "空调", "厨电", "小家电"), nature=nature)
    questions = body.get("questions", [])
    require(isinstance(questions, list))
    tasks = [dict(task_id=uid(), revision=1, batch_id=batch["batch_id"], question=word(q),
                  completion=None, asset_ids=[], theme=None) for q in questions]
    return state(dict(project_id=uid(), snapshot_revision=1, project=project, batches=[batch], tasks=tasks))


def add_file(doc, name, sha, source="other"):
    require(source in ("case", "cmf", "feedback", "other"))
    asset = dict(asset_id=uid(), label=word(name), version="1", source=source, library_id=None,
                 source_key=uid(), form="original", sha256=sha, previous_id=None, included=True)
    doc["assets"].append(asset)
    if not doc["received"]:
        for task in doc["tasks"]:
            task["asset_ids"].append(asset["asset_id"])
    return dict(asset_id=asset["asset_id"])


def location(doc, entry):
    asset = find(doc["assets"], "asset_id", entry["asset_id"])
    require(asset["included"], "INVALID", "未附原件不可新增精确位置")
    pos = entry["locator"]
    kind = pos["type"]
    fields = {"image": {"rect"}, "page": {"page", "rect"}, "file": set(),
              "sheet": {"sheet", "range"}, "text": {"start", "end", "rendition"},
              "model": {"node", "camera"}}
    if kind == "model" and "rendition" in pos:
        require(re.fullmatch(r"glb-sha256:[a-f0-9]{64}", pos["rendition"]))
        fields[kind].add("rendition")
    if kind == "page" and "rendition" in pos:
        require(re.fullmatch(r"pdf-sha256:[a-f0-9]{64}", pos["rendition"]))
        fields[kind].add("rendition")
        pos = dict(pos, rect=pos.get("rect"))
    require(kind in fields and (set(pos) - {"type"} == fields[kind] or
                                (kind == "page" and set(pos) == {"type", "page"})))
    if kind == "page":
        require(type(pos["page"]) is int and pos["page"] > 0)
        pos = dict(pos, rect=pos.get("rect"))
    if "rect" in pos and not (kind == "page" and pos["rect"] is None):
        rect = pos["rect"]
        require(isinstance(rect, list) and len(rect) == 4 and
                all(type(x) in (int, float) and 0 <= x <= 1 for x in rect))
        x, y, w, h = rect
        require(w > 0 and h > 0 and x + w <= 1 and y + h <= 1)
    if kind == "sheet":
        word(pos["sheet"])
        require(re.fullmatch(r"[A-Z]{1,3}[1-9]\d{0,6}(:[A-Z]{1,3}[1-9]\d{0,6})?", pos["range"]))
    if kind == "text":
        word(pos["rendition"])
        require(type(pos["start"]) is type(pos["end"]) is int and 0 <= pos["start"] < pos["end"])
    if kind == "model":
        word(pos["node"])
        require(len(pos["camera"]) == 16 and all(type(v) in (int, float) and math.isfinite(v) for v in pos["camera"]))
    return pos


def actor(doc, identity):
    if not doc["actors"]:
        doc["actors"].append(dict(actor_id=identity.actor, alias=identity.me["alias"], identity="declared"))
    return identity.actor


def bind(doc, row, key, target, revision, ordinal, obj=None):
    evidence = dict(evidence_id=uid(), revision=1, asset_id=row["asset_id"], locator=location(doc, row), checked=False)
    doc["evidence"].append(evidence)
    doc["bindings"].append(dict(binding_id=uid(), revision=1, target_type=key, target_id=target,
        target_revision=revision, evidence_id=evidence["evidence_id"], evidence_revision=1, object_id=obj,
        role="source" if key == "annotation" else "basis", ordinal=ordinal))
    return evidence["evidence_id"]


def followup(doc, body, **target):
    question, department = (word(body.get(k), True) for k in ("question", "department"))
    requested = body.get("requested", False)
    require(type(requested) is bool)
    if question or department or requested:
        item = dict(followup_id=uid(), record_id=None, annotation_id=None, task_id=None,
                    question=question, department=department, requested=requested, reason=None,
                    status="open", owner_id=None, result=None)
        item.update(target)
        doc["followups"].append(item)


def save_record(doc, body, identity):
    who = actor(doc, identity)
    body = dict(body)
    replace_followup = any(k in body for k in ("question", "department", "requested"))
    replace_locations = any(k in body for k in ("locations", "object_id", "object_label"))
    rid = body.get("record_id")
    if rid:
        rec = find(doc["records"], "record_id", rid)
        require(rec["actor_id"] == who, "SCOPE")
        old_points = {x["claim_id"] for x in doc["claims"] if x["record_id"] == rid}
        require(not any(x["from_id"] in old_points or x["to_id"] in old_points for x in doc["links"])
                and len(old_points) <= 1, "CONFLICT", "已拆分或已关联知识点，请保留原记录并另作补充")
        require(not body.get("speaker_alias"), "SCOPE")
        require(body.get("base_revision", rec["revision"]) == rec["revision"], "STALE")
        body.setdefault("text", rec["text"])
        body.setdefault("task_ids", [x["task_id"] for x in doc["answer_spans"] if x["record_id"] == rid])
        existing = [x for x in doc["bindings"] if x["target_type"] == "record" and x["target_id"] == rid]
        if replace_locations and "locations" not in body:
            body["locations"] = [find(doc["evidence"], "evidence_id", x["evidence_id"]) for x in existing]
        if existing and body.get("locations") and "object_id" not in body and "object_label" not in body:
            body["object_id"] = existing[0]["object_id"]
        for claim in doc["claims"]:
            if claim["record_id"] == rid:
                body.setdefault("kind", claim["kind"])
        for item in doc["followups"]:
            if item["record_id"] == rid:
                body.setdefault("question", item["question"])
                body.setdefault("department", item["department"])
                body.setdefault("requested", item["requested"])
        rec["revision"] += 1
        doc["source_checks"] = [s for s in doc["source_checks"] if s["target_id"] != rid]
        for binding in existing:
            find(doc["evidence"], "evidence_id", binding["evidence_id"])["checked"] = False
        if replace_locations:
            doc["bindings"] = [x for x in doc["bindings"]
                               if x["target_type"] != "record" or x["target_id"] != rid]
        else:
            for binding in existing:
                binding["target_revision"] = rec["revision"]
                binding["revision"] += 1
        if replace_followup:
            doc["followups"] = [x for x in doc["followups"] if x["record_id"] != rid]
        for table in ("decisions", "claims", "answer_spans"):
            doc[table] = [x for x in doc[table] if x["record_id"] != rid]
    else:
        rid = uid()
        rec = dict(record_id=rid, revision=1, sequence=len(doc["records"]) + 1,
                   actor_id=who, operator_id=who, editor_id=None, reference_ids=[])
        if body.get("speaker_alias"):
            rec["actor_id"] = uid()
            doc["actors"].append(dict(actor_id=rec["actor_id"], alias=word(body["speaker_alias"]), identity="declared"))
        doc["records"].append(rec)
    text = word(body["text"])
    tasks = ids(body.get("task_ids", []))
    rec["reference_ids"] = ids(body.get("reference_ids", rec["reference_ids"]))
    require(not set(tasks).intersection(rec["reference_ids"]), "INVALID", "同一事项不能既直答又仅参考")
    for key in rec["reference_ids"]:
        find(doc["tasks"], "task_id", key)
    rec.update(at=utc(), text=text, task_id=tasks[0] if tasks else None)
    for t in tasks:
        task = find(doc["tasks"], "task_id", t)
        doc["answer_spans"].append(dict(record_id=rid, revision=rec["revision"], start=0, end=len(text),
                                        task_id=t, task_revision=task["revision"]))
    obj = None
    if body.get("object_id"):
        obj = find(doc["objects"], "object_id", body["object_id"])["object_id"]
    elif body.get("object_label"):
        obj = uid()
        doc["objects"].append(dict(object_id=obj, label=word(body["object_label"]), code=None))
    require(not obj or body.get("locations"), "INVALID", "请为对象指定资料位置")
    for i, row in enumerate(body.get("locations", []), 1):
        bind(doc, row, "record", rid, rec["revision"], i, obj)
    kind = body.get("kind")
    if body.get("points"):
        split_points(doc, rec, body["points"])
    elif kind:
        require(kind in ("experience", "fact", "judgment", "hypothesis"))
        doc["claims"].append(dict(claim_id=uid(), revision=1, record_id=rid, kind=kind, text=text,
                                  condition=None, exception=None, span=[0, len(text)]))
    if replace_followup:
        followup(doc, body, record_id=rid)
    if not body.get("record_id"):
        doc["draft"] = {}
    return dict(record_id=rid, revision=rec["revision"])


def split_points(doc, rec, points):
    require(isinstance(points, list) and len(points) <= 100)
    bound = sorted((x for x in doc["bindings"] if x["target_id"] == rec["record_id"]),
                   key=lambda x: x["ordinal"])
    claims = []
    for p in points:
        require(p["kind"] in ("fact", "judgment", "experience", "hypothesis"))
        claim = dict(claim_id=uid(), record_id=rec["record_id"], revision=1,
                     text=word(p["text"]), kind=p["kind"], span=None,
                     condition=word(p.get("condition"), True), exception=None)
        claims.append(claim)
        doc["claims"].append(claim)
        if p.get("location") is not None:
            i = p["location"]
            require(type(i) is int and 0 <= i < len(bound))
            doc["bindings"].append(dict(bound[i], binding_id=uid(), revision=1, ordinal=1,
                target_type="claim", target_id=claim["claim_id"], target_revision=1))
    for i, p in enumerate(points):
        dest = p.get("supports")
        if dest is not None:
            require(type(dest) is int and dest != i and 0 <= dest < len(points))
            doc["links"].append(dict(link_id=uid(), revision=1, from_type="claim",
                from_id=claims[i]["claim_id"], predicate="supports", to_type="claim",
                to_id=claims[dest]["claim_id"], note=None))


def source_row(doc, entry):
    if entry["locator"]["type"] != "sheet":
        return None
    pos = entry["locator"]
    key = (entry["asset_id"], pos["sheet"], pos["range"], entry["field"])
    sha = hashlib.sha256(canonical({k: entry.get(k) or None for k in ("raw", "unit", "condition", "field")})).hexdigest()
    for row in doc["rows"]:
        if (row["asset_id"], row["sheet"], row["range"], row["field"]) == key:
            require(row["source_sha256"] == sha, "CONFLICT", "同一来源原值或条件不一致")
            return row["row_id"]
    row = dict(row_id=uid(), asset_id=key[0], sheet=key[1], range=key[2], field=key[3],
               source_key=uid(), source_sha256=sha)
    doc["rows"].append(row)
    return row["row_id"]


def candidate(doc, body):
    require(doc["batches"][0]["mode"] == "review" and not doc["history"], "SCOPE")
    task = find(doc["tasks"], "task_id", body["task_id"])
    pos = dict(position_id=uid(), revision=1, asset_id=body["asset_id"], locator=location(doc, body))
    doc["positions"].append(pos)
    item = dict(candidate_id=uid(), revision=1, task_id=task["task_id"], position_id=pos["position_id"],
                position_revision=1, row_id=source_row(doc, body), field=word(body["field"]),
                raw=word(body["raw"]), unit=word(body.get("unit"), True), condition=word(body.get("condition"), True),
                suggestion=word(body["suggestion"]), nature="unknown", origin="manual", rule_version="1")
    doc["candidates"].append(item)
    return dict(candidate_id=item["candidate_id"])


def validate_row(doc, row):
    location(doc, row)
    word(row["field"])
    word(row["raw"])
    if row.get("task_id"):
        find(doc["tasks"], "task_id", row["task_id"])
    action = row["action"]
    if row.get("candidate_id"):
        c = find(doc["candidates"], "candidate_id", row["candidate_id"])
        pos = find(doc["positions"], "position_id", c["position_id"])
        require(action in ("accepted", "corrected", "deferred", "rejected"))
        require(all((row.get(k) or None) == c[k] for k in ("field", "raw", "task_id", "unit", "condition"))
                and all(row[k] == pos[k] for k in ("asset_id", "locator")), "STALE")
        if action == "accepted":
            require(row.get("value") == c["suggestion"])
    else:
        require(action == "entered")
    if action in ("entered", "accepted", "corrected"):
        word(row["value"])
    if action in ("corrected", "rejected", "deferred"):
        require(word(row.get("note"), True), "INVALID", "更正、驳回或待核需填写理由")
    if action in ("rejected", "deferred"):
        require(row.get("value") in (None, ""), "INVALID", "驳回或待核不能带入采纳值")


def annotate(doc, rows, identity):
    who = actor(doc, identity)
    created = []
    for row in rows:
        validate_row(doc, row)
        aid, tid = uid(), row.get("task_id") or None
        ev = bind(doc, row, "annotation", aid, 1, 1)
        cid = row.get("candidate_id") or None
        doc["annotations"].append(dict(annotation_id=aid, revision=1, task_id=tid, record_id=None,
            object_id=None, evidence_id=ev, actor_id=who, operator_id=who, editor_id=None, at=utc(),
            field=row["field"], raw=row["raw"], unit=word(row.get("unit"), True),
            condition=word(row.get("condition"), True), exception=word(row.get("exception"), True),
            action=row["action"], value=word(row.get("value"), True), candidate_id=cid,
            candidate_revision=1 if cid else None, note=word(row.get("note"), True),
            row_id=source_row(doc, row), answer_task_ids=[tid] if tid else []))
        followup(doc, row, annotation_id=aid)
        created.append(aid)
    return dict(annotation_ids=created)


def check_source(doc, body, who):
    target = body["target_id"]
    eid = body["evidence_id"]
    bindings = [x for x in doc["bindings"] if x["target_id"] == target and x["evidence_id"] == eid]
    require(len(bindings) == 1)
    binding = bindings[0]
    key = binding["target_type"]
    require(key in ("record", "annotation"))
    item = find(doc[key + "s"], key + "_id", target)
    require(item["actor_id"] == who, "SCOPE")
    ev = find(doc["evidence"], "evidence_id", eid)
    require(find(doc["assets"], "asset_id", ev["asset_id"])["included"], "SCOPE")
    result = body["result"]
    require(result in ("matched", "different", "unclear"))
    ev["checked"] = result == "matched"
    if not ev["checked"]:
        doc["decisions"] = [d for d in doc["decisions"] if d[key + "_id"] != target
                            or d["value"] not in ("passed", "resolved")]
    doc["source_checks"] = [r for r in doc["source_checks"] if r["evidence_id"] != eid]
    check = dict(check_id=uid(), target_type=key, target_id=target, target_revision=item["revision"],
                 evidence_id=eid, evidence_revision=ev["revision"], actor_id=who, at=utc(), result=result)
    doc["source_checks"].append(check)
    return dict(check_id=check["check_id"])


def decide(doc, body, who):
    target = body["target_id"]
    key = "record_id" if any(r["record_id"] == target for r in doc["records"]) else "annotation_id"
    row = find(doc["records" if key == "record_id" else "annotations"], key, target)
    require(row["actor_id"] == who, "SCOPE")
    kind = "contribution" if body["kind"] == "confirm" else body["kind"]
    value = body["value"]
    basis = word(body.get("basis"), True)
    require((kind == "contribution" and value in ("confirmed", "withdrawn")) or
            (kind == "check" and value in ("checked", "unchecked")) or
            (kind == "resolution" and row["task_id"] and value in ("resolved", "unresolved")) or
            (kind == "validation" and value in ("passed", "failed", "pending")))
    if value in ("checked", "resolved", "passed", "failed"):
        require(basis and basis.strip() not in ("未核实", "未知", "待核实") and row.get("action") != "deferred",
                "INVALID", "请给出核实依据，待核标注不能标为已核实")
    method = version = result = None
    if value in ("passed", "failed"):
        method, version, result = (word(body[k]) for k in ("method", "target_version", "result"))
        require(result.strip() not in ("未核实", "未知", "待核实"))
    if value in ("resolved", "passed"):
        require(any(x[key] == target and x["revision"] == row["revision"] and x["value"] == "checked"
                    for x in doc["decisions"]), "INVALID", "请先专业核实当前修订")
        evidence = [find(doc["evidence"], "evidence_id", x["evidence_id"])
                    for x in doc["bindings"] if x["target_id"] == target]
        require(all(e["checked"] for e in evidence), "INVALID", "请先逐项核对引用")
        if value == "passed":
            require(any(find(doc["assets"], "asset_id", e["asset_id"])["version"] == version
                        for e in evidence), "INVALID", "缺少对应版本的已核对依据")
    doc["decisions"] = [d for d in doc["decisions"] if d[key] != target or
                        (d["kind"] != kind and not (value == "unchecked" and d["value"] in ("passed","resolved")))]
    decision = dict(decision_id=uid(), actor_id=who, at=utc(), record_id=None, annotation_id=None,
                    revision=row["revision"], kind=kind, value=value, basis=basis, method=method,
                    target_version=version, result=result)
    decision[key] = target
    doc["decisions"].append(decision)
    return dict(decision_id=decision["decision_id"])
