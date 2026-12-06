"""Research-side multi-package ZIP merge & Inter-Annotator Agreement (IAA) verification."""
from __future__ import annotations

import hashlib
import io
import json
import zipfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any

MAX_ZIP_BYTES = 256 * 1024 * 1024
MAX_JSONL_BYTES = 32 * 1024 * 1024


def _read_jsonl(zf: zipfile.ZipFile, name: str) -> list[dict[str, Any]]:
    if name not in zf.namelist():
        return []
    info = zf.getinfo(name)
    if info.file_size > MAX_JSONL_BYTES:
        raise ValueError(f"交付包内 {name} 体积超出限制")
    raw = zf.read(name).decode("utf-8", errors="replace")
    rows: list[dict[str, Any]] = []
    for line in raw.splitlines():
        s = line.strip()
        if not s:
            continue
        item = json.loads(s)
        if isinstance(item, dict):
            rows.append(item)
    return rows


def parse_delivery_zip(data: bytes, label: str = "") -> dict[str, Any]:
    if not data or len(data) > MAX_ZIP_BYTES:
        raise ValueError(f"交付包「{label}」为空或超出 256MB 限制")
    try:
        zf = zipfile.ZipFile(io.BytesIO(data), "r")
    except zipfile.BadZipFile as exc:
        raise ValueError(f"「{label}」不是有效的 ZIP 交付包") from exc
    with zf:
        manifest = json.loads(zf.read("manifest.json").decode("utf-8")) if "manifest.json" in zf.namelist() else {}
        objects = _read_jsonl(zf, "objects.jsonl")
        records = _read_jsonl(zf, "records.jsonl")
        evidence = _read_jsonl(zf, "evidence.jsonl")
        relations = _read_jsonl(zf, "relations.jsonl")
        obj_relations = _read_jsonl(zf, "object_relations.jsonl")
    return {
        "label": label or manifest.get("package_name") or "未命名交付包",
        "manifest": manifest,
        "objects": objects,
        "records": records,
        "evidence": evidence,
        "relations": relations,
        "object_relations": obj_relations,
    }


def _norm_text(v: Any) -> str:
    return " ".join(str(v or "").strip().lower().split())


def _canonical_content_tokens(rec: dict[str, Any]) -> tuple[str, set[str]]:
    c = rec.get("content") or {}
    if not isinstance(c, dict):
        c = {}
    exact_parts: list[str] = []
    tokens: set[str] = set()
    for list_key in ("materials", "processes", "semantics"):
        vals = sorted(_norm_text(x) for x in (c.get(list_key) or []) if _norm_text(x))
        if vals:
            exact_parts.append(f"{list_key}=" + ",".join(vals))
            tokens.update(f"{list_key}:{x}" for x in vals)
    for scalar_key in ("color_code", "color_name", "constraint_category", "limit_spec", "verdict", "stage", "defect_type", "param_name", "param_value"):
        val = _norm_text(c.get(scalar_key))
        if val:
            exact_parts.append(f"{scalar_key}={val}")
            tokens.add(f"{scalar_key}:{val}")
    for p in (c.get("params") or []):
        if isinstance(p, dict):
            pn = _norm_text(p.get("name"))
            pv = _norm_text(p.get("value"))
            pu = _norm_text(p.get("unit"))
            if pn or pv:
                sig = f"param:{pn}={pv}{pu}"
                exact_parts.append(sig)
                tokens.add(sig)
    for txt_key in ("summary", "explanation", "note", "mitigation", "action_plan"):
        val = _norm_text(c.get(txt_key))
        if val:
            exact_parts.append(f"{txt_key}={val}")
            tokens.add(f"text:{val[:80]}")
    exact_sig = "|".join(exact_parts) or _norm_text(json.dumps(c, sort_keys=True, ensure_ascii=False))
    if not tokens:
        tokens.add(exact_sig)
    return exact_sig, tokens


def _extract_bundle_records(bundle: dict[str, Any]) -> list[dict[str, Any]]:
    obj_by_id = {o.get("id", ""): o.get("name", "") for o in bundle["objects"]}
    items: list[dict[str, Any]] = []
    for r in bundle["records"]:
        if r.get("archived"):
            continue
        obj_name = obj_by_id.get(r.get("object_id", ""), "") or str(r.get("object_name") or "未绑定对象")
        kind = str(r.get("record_kind") or "unknown")
        exact_sig, tokens = _canonical_content_tokens(r)
        items.append({
            "bundle": bundle["label"],
            "record_id": r.get("id", ""),
            "object_name": obj_name,
            "key": f"{_norm_text(obj_name)}::{kind}",
            "record_kind": kind,
            "exact_sig": exact_sig,
            "tokens": tokens,
            "review_state": r.get("review_state", "unreviewed"),
            "certainty": r.get("certainty", ""),
            "raw": r,
        })
    return items


def compare_delivery_zips(zips: list[tuple[str, bytes]]) -> dict[str, Any]:
    if len(zips) < 2:
        raise ValueError("请至少上传 2 份交付 ZIP 包进行一致性比对")
    bundles = [parse_delivery_zip(data, label) for label, data in zips]
    grouped: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(lambda: defaultdict(list))
    summaries = []
    for b in bundles:
        recs = _extract_bundle_records(b)
        summaries.append({
            "label": b["label"],
            "object_count": len(b["objects"]),
            "record_count": len(recs),
            "confirmed_count": sum(1 for r in recs if r["review_state"] == "confirmed"),
            "object_relation_count": len(b["object_relations"]),
        })
        for r in recs:
            grouped[r["key"]][b["label"]].append(r)

    labels = [b["label"] for b in bundles]
    total_keys = len(grouped)
    shared_keys = 0
    exact_matches = 0
    relaxed_matches = 0
    discrepancies: list[dict[str, Any]] = []

    # For pairwise Cohen's Kappa on the first two bundles over all keys
    dist_a: Counter[str] = Counter()
    dist_b: Counter[str] = Counter()
    pair_agree = 0
    pair_total = 0

    for key, per_bundle in sorted(grouped.items()):
        obj_name = next(iter(per_bundle.values()))[0]["object_name"]
        rec_kind = next(iter(per_bundle.values()))[0]["record_kind"]
        present_labels = [lbl for lbl in labels if lbl in per_bundle]
        if len(present_labels) >= 2:
            shared_keys += 1
            sigs = [sorted({x["exact_sig"] for x in per_bundle[lbl]}) for lbl in present_labels]
            toks = [set().union(*(x["tokens"] for x in per_bundle[lbl])) for lbl in present_labels]
            is_exact = all(s == sigs[0] for s in sigs[1:])
            union_t = set().union(*toks)
            inter_t = set.intersection(*toks)
            jaccard = (len(inter_t) / len(union_t)) if union_t else 1.0
            is_relaxed = is_exact or jaccard >= 0.6
            if is_exact:
                exact_matches += 1
            if is_relaxed:
                relaxed_matches += 1
            else:
                discrepancies.append({
                    "key": key,
                    "object_name": obj_name,
                    "record_kind": rec_kind,
                    "reason": "标注内容不一致",
                    "jaccard": round(jaccard, 3),
                    "values": {lbl: [x["exact_sig"] for x in per_bundle[lbl]] for lbl in present_labels},
                })
        else:
            discrepancies.append({
                "key": key,
                "object_name": obj_name,
                "record_kind": rec_kind,
                "reason": f"仅 {present_labels[0]} 标注，其余交付包缺失",
                "jaccard": 0.0,
                "values": {present_labels[0]: [x["exact_sig"] for x in per_bundle[present_labels[0]]]},
            })

        # Pairwise Cohen's Kappa tracking (bundle 0 vs bundle 1)
        a_lbl = "||".join(sorted({x["exact_sig"] for x in per_bundle.get(labels[0], [])})) or "__MISSING__"
        b_lbl = "||".join(sorted({x["exact_sig"] for x in per_bundle.get(labels[1], [])})) or "__MISSING__"
        dist_a[a_lbl] += 1
        dist_b[b_lbl] += 1
        pair_total += 1
        if a_lbl == b_lbl:
            pair_agree += 1

    denom = max(1, total_keys)
    exact_rate = round(100.0 * exact_matches / denom, 2)
    relaxed_rate = round(100.0 * relaxed_matches / denom, 2)
    shared_relaxed_rate = round(100.0 * relaxed_matches / max(1, shared_keys), 2) if shared_keys else 0.0

    po = pair_agree / max(1, pair_total)
    pe = sum((dist_a[k] / max(1, pair_total)) * (dist_b[k] / max(1, pair_total)) for k in set(dist_a) | set(dist_b))
    kappa = 1.0 if po == 1.0 else (round((po - pe) / (1.0 - pe), 4) if pe < 1.0 else 0.0)

    return {
        "annotator_summaries": summaries,
        "total_aligned_items": total_keys,
        "shared_items": shared_keys,
        "exact_matches": exact_matches,
        "relaxed_matches": relaxed_matches,
        "exact_agreement_rate": exact_rate,
        "relaxed_agreement_rate": relaxed_rate,
        "shared_agreement_rate": shared_relaxed_rate,
        "cohens_kappa": kappa,
        "target_threshold": 95.0,
        "meets_target_95": bool(total_keys > 0 and relaxed_rate >= 95.0),
        "discrepancies": discrepancies[:200],
    }


def merge_delivery_zips(zips: list[tuple[str, bytes]]) -> tuple[bytes, dict[str, Any]]:
    if len(zips) < 2:
        raise ValueError("请至少上传 2 份交付 ZIP 包进行合并")
    bundles = [parse_delivery_zip(data, label) for label, data in zips]
    merged_objects: dict[str, dict[str, Any]] = {}
    merged_records: dict[str, dict[str, Any]] = {}
    merged_obj_rels: dict[str, dict[str, Any]] = {}
    conflicts: list[dict[str, Any]] = []
    seen_by_key: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for b in bundles:
        obj_by_id = {o.get("id", ""): o.get("name", "") for o in b["objects"]}
        for o in b["objects"]:
            if o.get("archived"):
                continue
            k = _norm_text(o.get("name"))
            if not k:
                continue
            if k not in merged_objects:
                merged_objects[k] = {
                    "canonical_id": "obj_" + hashlib.sha1(k.encode("utf-8")).hexdigest()[:12],
                    "name": o.get("name", ""),
                    "type_key": o.get("type_key", "component"),
                    "source_zips": [b["label"]],
                }
            elif b["label"] not in merged_objects[k]["source_zips"]:
                merged_objects[k]["source_zips"].append(b["label"])

        for r in b["records"]:
            if r.get("archived"):
                continue
            obj_name = obj_by_id.get(r.get("object_id", ""), "") or "未绑定对象"
            exact_sig, _ = _canonical_content_tokens(r)
            fp = hashlib.sha1(f"{_norm_text(obj_name)}::{r.get('record_kind')}::{exact_sig}".encode("utf-8")).hexdigest()[:16]
            if fp not in merged_records:
                entry = {
                    "merged_id": "rec_" + fp,
                    "object_name": obj_name,
                    "record_kind": r.get("record_kind"),
                    "content": r.get("content", {}),
                    "source_kind": r.get("source_kind", "engineer"),
                    "certainty": r.get("certainty", ""),
                    "review_state": r.get("review_state", "unreviewed"),
                    "source_zips": [b["label"]],
                }
                merged_records[fp] = entry
                seen_by_key[f"{_norm_text(obj_name)}::{r.get('record_kind')}"].append(entry)
            else:
                if b["label"] not in merged_records[fp]["source_zips"]:
                    merged_records[fp]["source_zips"].append(b["label"])

        for rel in b["object_relations"]:
            if rel.get("archived"):
                continue
            src_name = obj_by_id.get(rel.get("source_object_id", ""), rel.get("source_object_id", ""))
            dst_name = obj_by_id.get(rel.get("target_object_id", ""), rel.get("target_object_id", ""))
            rk = hashlib.sha1(f"{_norm_text(src_name)}::{rel.get('relation_type')}::{_norm_text(dst_name)}".encode("utf-8")).hexdigest()[:14]
            if rk not in merged_obj_rels:
                merged_obj_rels[rk] = {
                    "merged_id": "orel_" + rk,
                    "source_object_name": src_name,
                    "relation_type": rel.get("relation_type"),
                    "target_object_name": dst_name,
                    "note": rel.get("note", ""),
                    "source_zips": [b["label"]],
                }
            elif b["label"] not in merged_obj_rels[rk]["source_zips"]:
                merged_obj_rels[rk]["source_zips"].append(b["label"])

    for k, entries in seen_by_key.items():
        if len(entries) > 1:
            conflicts.append({"key": k, "variant_count": len(entries), "variants": entries})

    iaa = compare_delivery_zips(zips)
    manifest = {
        "merge_contract": "yanji.research.merge/1",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source_zips": [b["label"] for b in bundles],
        "merged_object_count": len(merged_objects),
        "merged_record_count": len(merged_records),
        "merged_object_relation_count": len(merged_obj_rels),
        "conflict_group_count": len(conflicts),
        "iaa_summary": {
            "exact_agreement_rate": iaa["exact_agreement_rate"],
            "relaxed_agreement_rate": iaa["relaxed_agreement_rate"],
            "cohens_kappa": iaa["cohens_kappa"],
            "meets_target_95": iaa["meets_target_95"],
        },
    }

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zout:
        zout.writestr("merge_manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
        zout.writestr("merged_objects.jsonl", "\n".join(json.dumps(x, ensure_ascii=False) for x in merged_objects.values()))
        zout.writestr("merged_records.jsonl", "\n".join(json.dumps(x, ensure_ascii=False) for x in merged_records.values()))
        zout.writestr("merged_object_relations.jsonl", "\n".join(json.dumps(x, ensure_ascii=False) for x in merged_obj_rels.values()))
        zout.writestr("conflicts.jsonl", "\n".join(json.dumps(x, ensure_ascii=False) for x in conflicts))
    return buf.getvalue(), manifest
