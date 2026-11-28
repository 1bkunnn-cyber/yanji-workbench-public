"""Task profile resolution and built-in/package field configuration."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

CONFIG_PATH = Path(__file__).resolve().parent / "config" / "task_profiles.json"

ROLE_LABELS = {
    "design_input": "设计输入与任务书",
    "review_finding": "评审记录与问题单",
    "cmf_table": "CMF与工艺台账",
    "render_image": "方案图 / 局部标注",
    "kansei_explanation": "感性与用户研究资料",
    "model_engineering": "三维与工程模型",
    "generic_neutral": "通用资源资料",
    "fallback_archive": "归档与待转换资料",
}


@lru_cache(maxsize=1)
def load_builtin_config() -> dict[str, Any]:
    with CONFIG_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


def infer_capabilities(asset: dict, pages: list[dict], table_data: list[dict], model_meta: dict, has_pdf: bool) -> dict[str, Any]:
    ext = (asset.get("extension") or "").lower()
    kind = asset.get("kind") or "其他"
    audio_ext = {".wav", ".mp3", ".m4a", ".ogg"}
    video_ext = {".mp4", ".mov", ".webm"}
    is_audio = ext in audio_ext
    is_video = ext in video_ext
    has_text = bool((asset.get("text") or "").strip())
    is_ocr = "OCR" in (asset.get("text") or "")
    return {
        "kind": kind,
        "extension": ext,
        "can_preview_image": bool(pages) and kind == "图片",
        "can_draw_regions": bool(pages),
        "can_read_document": kind == "文档" or has_pdf or (kind == "文本" and has_text),
        "has_pdf_stream": bool(has_pdf),
        "has_text_layer": has_text and not is_ocr,
        "has_ocr_text": is_ocr,
        "can_table_map": bool(table_data),
        "sheet_count": len(table_data),
        "can_web_3d": bool(model_meta.get("web_3d")),
        "has_model_structure": bool(model_meta.get("objects") or model_meta.get("materials")),
        "can_play_media": is_audio or is_video,
        "media_type": "audio" if is_audio else ("video" if is_video else ""),
        "archive_only": not pages and not table_data and not has_text and not model_meta and not is_audio and not is_video,
    }


def propose_role(asset: dict, package: dict, capabilities: dict) -> str:
    rel = f"{asset.get('relative_path', '')} {asset.get('stage', '')}".lower()
    kind = asset.get("kind") or "其他"
    if kind == "表格" or capabilities.get("can_table_map"):
        return "cmf_table"
    if kind == "模型" or capabilities.get("can_web_3d") or capabilities.get("has_model_structure"):
        return "model_engineering"
    if "评审" in rel or "问题" in rel:
        return "review_finding"
    if "用户" in rel or "画像" in rel or "感性" in rel:
        return "kansei_explanation"
    if "设计输入" in rel or "订单" in rel or "任务书" in rel or "定型" in rel:
        return "design_input"
    if kind == "图片":
        return "render_image"
    if kind == "文档":
        return "design_input"
    if capabilities.get("archive_only") or capabilities.get("can_play_media"):
        return "fallback_archive"
    return "generic_neutral"


def resolve_task_profile(context: dict[str, Any], overrides: dict[str, Any] | None = None) -> dict[str, Any]:
    """Priority: explicit role/task -> confirmed document_role -> capability default -> generic_neutral."""
    cfg = load_builtin_config()
    profiles = cfg["profiles"]
    category = str(context.get("category") or "").strip()
    active_object_type = str(context.get("object_type_key") or "").strip()
    explicit_role = str(context.get("explicit_role") or "").strip()
    confirmed_role = str(context.get("confirmed_role") or "").strip()
    suggested_role = str(context.get("suggested_role") or "").strip()

    chosen_key = "generic_neutral"
    for candidate in (explicit_role, confirmed_role, suggested_role):
        if candidate and candidate in profiles:
            chosen_key = candidate
            break

    base = dict(profiles[chosen_key])
    pkg_override = (overrides or {}).get(chosen_key) or {}
    actions = list(pkg_override.get("actions") or base["actions"])
    panel_ids = list(pkg_override.get("panel_ids") or base["panel_ids"])
    field_keys = list(pkg_override.get("field_keys") or base["field_keys"])
    allowed_kinds = list(pkg_override.get("allowed_record_kinds") or base["allowed_record_kinds"])

    # Only use fridge-specific preset fields when package is specifically '冰箱' and not non-fridge generic object
    is_fridge_pkg = category == "冰箱"
    is_generic_or_non_fridge = category in {"", "通用资源", "待确认", "消费电子", "小家电", "洗衣机", "空调", "厨电"} or active_object_type in {"generic", "non_fridge"}
    uses_fridge = bool(base.get("uses_fridge_preset")) and is_fridge_pkg and not is_generic_or_non_fridge
    if uses_fridge:
        for fk in ("view", "door_state"):
            if fk not in field_keys:
                field_keys.append(fk)
    else:
        field_keys = [k for k in field_keys if k not in {"view", "door_state"}]

    return {
        "profile_key": chosen_key,
        "label": base["label"],
        "actions": actions,
        "panel_ids": panel_ids,
        "field_keys": field_keys,
        "allowed_record_kinds": allowed_kinds,
        "uses_fridge_preset": uses_fridge,
    }
