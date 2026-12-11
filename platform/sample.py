"""Read-only import of the supplied Haier case and existing derived evidence."""
from __future__ import annotations

import csv
import hashlib
import json
from collections import defaultdict
from pathlib import Path

from PIL import Image

from processing import classify, inspect_blend, suggest
from storage import Store


CASE_RELATIVE = "资料/Haier下一代冰箱设计-多门-脱敏数据"


def import_case(store: Store, workspace: Path) -> dict:
    case = (workspace / CASE_RELATIVE).resolve()
    result = workspace / "数据治理" / "结果"
    if not case.is_dir():
        raise ValueError("未找到已提供的海尔冰箱案例目录")
    existing = next((p for p in store.packages() if p["source"] == CASE_RELATIVE), None)
    package = existing or store.create_package({"name": "海尔多门冰箱设计资料", "kind": "历史项目", "brand": "海尔", "category": "冰箱", "source": CASE_RELATIVE, "notes": "真实案例，只读引用原件。预填来自既有治理结果及原文词条，尚待专业确认。", "missing": "部分方案/评审归属待确认；独立CMF资源、原始用户反馈等可后续补充。"})
    def read_csv(name: str) -> list[dict]:
        path = result / name
        if not path.exists():
            return []
        with path.open(encoding="utf-8-sig", newline="") as stream:
            return list(csv.DictReader(stream))
    assets = read_csv("资产台账.csv")
    by_path = {a["path"].replace("\\", "/"): a for a in assets}
    images = defaultdict(list)
    texts = defaultdict(list)
    cmf = defaultdict(list)
    for image in read_csv("图像台账.csv"):
        images[image["asset_id"]].append(image)
    text_file = result / "文本语料.jsonl"
    if text_file.exists():
        for line in text_file.read_text(encoding="utf-8").splitlines():
            item = json.loads(line)
            texts[item["asset_id"]].append(item.get("locator", "") + "：" + item.get("text", ""))
    for row in read_csv("CMF对照.csv"):
        cmf[row["asset_id"]].append(" | ".join([row["part"], row["material"], row["proposed_process"], row["look"], row["status"], row["note"]]))
    added = 0
    skipped = []
    for source in sorted(case.rglob("*")):
        if not source.is_file():
            continue
        path = source.relative_to(case).as_posix()
        if source.suffix.lower() == ".tmp" or source.name.startswith("~$"):
            skipped.append(path)
            continue
        kind, stage = classify(path)
        record, created = store.add_asset(package["id"], path, source, "reference", kind, stage)
        if not created:
            continue
        added += 1
        previous = by_path.get(path)
        pages = []
        text = ""
        if previous and previous["sha256"] == record["sha256"]:
            text = "\n".join(texts.get(previous["asset_id"], []))
            if cmf.get(previous["asset_id"]):
                text += "\n\n【既有治理CMF参考记录，待专业确认】\n" + "\n".join(cmf[previous["asset_id"]])
            for image in images.get(previous["asset_id"], []):
                preview = result / image["preview_rel"]
                if not preview.is_file() or hashlib.sha256(preview.read_bytes()).hexdigest() != image["preview_sha256"]:
                    continue
                with Image.open(preview) as pic:
                    width, height = pic.size
                pages.append({"path": str(preview), "label": image["locator"], "locator": image["locator"], "width": width, "height": height})
        if not pages and source.suffix.lower() in {".jpg", ".jpeg", ".png"}:
            with Image.open(source) as pic:
                width, height = pic.size
            pages.append({"path": str(source), "label": "原图", "locator": "整图", "width": width, "height": height})
        model_meta = {}
        if source.suffix.lower() == ".blend":
            try:
                model_meta = inspect_blend(source)
            except Exception:
                model_meta = {"web_3d": False, "format": "blend"}
        store.processed(record["id"], text=text, suggestions=suggest(text, path, stage, "既有治理/原文词条，待专业确认"), pages=pages, status="已整理" if pages or text or model_meta else "已归档", message="只读引用甲方原件；已复用可核对的治理预览与文字，基础归属和候选仍需确认。", kind=kind, stage=stage, model_meta=model_meta)
    store.event("导入真实案例", package["id"], detail=f"新增{added}个业务文件，跳过{len(skipped)}个临时文件")
    return {"package": store.package(package["id"]), "added": added, "skipped": skipped}
