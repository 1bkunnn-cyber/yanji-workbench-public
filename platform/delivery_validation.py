"""Offline, read-only validation of the yanji.delivery/1 extension to schema 0.4.

Resource descriptors follow the path/bytes/hash idea of Frictionless Data Resource.
This is a platform contract, not a claim of full Frictionless conformance or authenticity.
"""
from __future__ import annotations

import hashlib
import json
import zipfile
import zlib
from pathlib import Path, PurePosixPath
from typing import Any

from supply_rules import validate_record

TABLES = ("assets", "objects", "evidence", "records", "record_history", "relations", "candidates", "comments")
MAX_METADATA_BYTES = 64 * 1024 * 1024


def _safe_path(name: Any) -> bool:
    return (isinstance(name, str) and bool(name) and "\\" not in name and ":" not in name
            and not name.startswith("/") and ".." not in PurePosixPath(name).parts
            and str(PurePosixPath(name)) == name and not name.endswith("/"))


def _read_json(archive: zipfile.ZipFile, name: str) -> Any:
    if archive.getinfo(name).file_size > MAX_METADATA_BYTES:
        raise ValueError(f"元数据超过64MiB校验限额：{name}")
    return json.loads(archive.read(name).decode("utf-8"))


def _read_table(archive: zipfile.ZipFile, name: str) -> list[dict]:
    if archive.getinfo(name).file_size > MAX_METADATA_BYTES:
        raise ValueError(f"元数据超过64MiB校验限额：{name}")
    rows = [json.loads(line) for line in archive.read(name).decode("utf-8").splitlines() if line.strip()]
    if any(not isinstance(row, dict) for row in rows):
        raise ValueError(f"表中每行必须为对象：{name}")
    return rows


def validate_delivery(path: str | Path, *, max_total_bytes: int = 4 * 1024**3) -> dict[str, Any]:
    report: dict[str, Any] = {"valid": False, "export_id": "", "errors": [], "warnings": []}
    errors, warnings = report["errors"], report["warnings"]
    try:
        with zipfile.ZipFile(path) as archive:
            infos = archive.infolist()
            names = [info.filename for info in infos]
            if len(infos) > 10000 or sum(i.file_size for i in infos) > max_total_bytes:
                raise ValueError("交付包超过校验限额（10000个资源或允许的总解压字节数）")
            if len(names) != len(set(names)):
                raise ValueError("交付包含重复路径")
            if any(not _safe_path(name) for name in names):
                raise ValueError("交付包含不安全或不规范路径")
            if any(i.flag_bits & 1 for i in infos):
                raise ValueError("不支持加密资源")
            manifest = _read_json(archive, "manifest.json")
            if not isinstance(manifest, dict):
                raise ValueError("manifest必须为对象")
            if manifest.get("schema_version") != "0.4" or manifest.get("delivery_contract") != "yanji.delivery/1":
                raise ValueError("不支持此交付版本或旧包缺少完整校验清单；请使用新版重新导出")
            report["export_id"] = manifest.get("export_id", "")
            if not isinstance(report["export_id"], str) or not report["export_id"]:
                raise ValueError("缺少有效交付批次标识")
            resources = manifest.get("resources")
            if not isinstance(resources, list) or any(not isinstance(r, dict) for r in resources):
                raise ValueError("资源清单格式错误")
            resource_names = [r.get("path") for r in resources]
            if any(not _safe_path(name) for name in resource_names) or len(set(resource_names)) != len(resource_names):
                raise ValueError("资源清单含重复或非法路径")
            if set(resource_names) != set(names) - {"manifest.json"}:
                raise ValueError("资源清单与实际文件不一致（缺失或额外资源）")
            for resource in resources:
                name = resource["path"]
                info = archive.getinfo(name)
                if type(resource.get("bytes")) is not int or resource["bytes"] != info.file_size:
                    errors.append(f"资源尺寸不符：{name}")
                digest = hashlib.sha256()
                with archive.open(info) as stream:
                    for block in iter(lambda: stream.read(1024 * 1024), b""):
                        digest.update(block)
                if resource.get("sha256") != digest.hexdigest():
                    errors.append(f"资源SHA256不符：{name}")
            if errors:
                return report
            tables = {key: _read_table(archive, key + ".jsonl") for key in TABLES}
            _validate_references(manifest, tables, set(names), errors, warnings)
            report["valid"] = not errors
            report["resource_count"] = len(resources)
            warnings.append("校验只确认交付结构与完整性，不代表来源身份认证、业务事实审核或研究端接收回执。")
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, NotImplementedError, zipfile.BadZipFile, zlib.error, EOFError) as exc:
        errors.append(str(exc))
    return report


def _validate_references(manifest: dict, tables: dict[str, list[dict]], names: set[str], errors: list[str], warnings: list[str]) -> None:
    package = manifest.get("package")
    if not isinstance(package, dict) or not isinstance(package.get("id"), str) or not package["id"]:
        raise ValueError("缺少有效资料包身份")
    pid = package["id"]
    indexes: dict[str, dict[str, dict]] = {}
    for key, rows in tables.items():
        if key == "record_history":
            continue
        index = {}
        for row in rows:
            identity = row.get("id")
            if not isinstance(identity, str) or not identity or identity in index:
                raise ValueError(f"{key}包含缺失、非法或重复标识")
            if row.get("package_id") != pid:
                raise ValueError(f"{key}包含跨资料包记录")
            index[identity] = row
        indexes[key] = index
        counts = manifest.get("counts", {})
        if not isinstance(counts, dict) or counts.get(key) != len(rows):
            errors.append(f"{key}数量与清单不符")
    dependencies = manifest.get("declared_dependencies", [])
    if not isinstance(dependencies, list) or any(not isinstance(d, dict) for d in dependencies):
        raise ValueError("外部依赖格式错误")
    declared = {d.get("asset_id") for d in dependencies if isinstance(d.get("asset_id"), str)}
    if declared or manifest.get("historical_dependencies"):
        warnings.append("此包声明了未随包交付的依据/历史依赖，需研究端补齐或限制使用范围。")

    def reference(value: Any, table: str, label: str, optional: bool = False) -> None:
        if optional and value in (None, ""):
            return
        if not isinstance(value, str) or value not in indexes[table]:
            errors.append(f"{label}引用不存在的{table}：{value}")

    def evidence_links(row: dict, label: str) -> None:
        ids = row.get("evidence_ids", [])
        if not isinstance(ids, list):
            errors.append(f"{label}的evidence_ids必须为数组")
            return
        for eid in ids:
            reference(eid, "evidence", label)

    for row in tables["objects"]:
        reference(row.get("parent_id"), "objects", "父对象", optional=True)
    for row in tables["assets"]:
        original = row.get("original_in_archive")
        if manifest.get("includes_originals") is True and not original:
            errors.append("清单承诺包含原件，但文件未附原件")
        if original and (not isinstance(original, str) or original not in names):
            errors.append("原件路径未随包交付")
        elif original:
            resource = next((r for r in manifest["resources"] if r["path"] == original), {})
            if resource.get("sha256") != row.get("sha256") or resource.get("bytes") != row.get("size"):
                errors.append("原件资源与文件记录的SHA256或尺寸不符")
        pages = row.get("pages", [])
        if not isinstance(pages, list) or any(not isinstance(p, dict) for p in pages):
            raise ValueError("文件页信息格式错误")
        for page in pages:
            preview = page.get("preview_in_archive")
            if preview and (not isinstance(preview, str) or preview not in names):
                errors.append("预览路径未随包交付")
            elif preview:
                resource = next((r for r in manifest["resources"] if r["path"] == preview), {})
                if resource.get("sha256") != page.get("sha256"):
                    errors.append("预览资源与页记录SHA256不符")
    for row in tables["evidence"]:
        aid = row.get("asset_id")
        if not isinstance(aid, str) or aid not in declared:
            reference(aid, "assets", "依据文件")
        reference(row.get("object_id"), "objects", "依据对象", optional=True)
        if not isinstance(row.get("locator"), dict):
            errors.append("依据定位必须为对象")
    for row in tables["records"]:
        try:
            validate_record(row)
        except ValueError as exc:
            errors.append(f"专业记录格式错误：{exc}")
        reference(row.get("object_id"), "objects", "记录对象", optional=True)
        evidence_links(row, "专业记录")
    for row in tables["relations"]:
        reference(row.get("from_asset_id"), "assets", "关系起点")
        reference(row.get("to_asset_id"), "assets", "关系终点")
        reference(row.get("object_id"), "objects", "关系对象", optional=True)
        evidence_links(row, "资料关系")
    for row in tables["candidates"]:
        reference(row.get("asset_id"), "assets", "候选文件")
        evidence_links(row, "系统候选")
    for row in tables["comments"]:
        reference(row.get("asset_id"), "assets", "评论文件")
    history_dependencies = manifest.get("historical_dependencies", [])
    if not isinstance(history_dependencies, list) or any(not isinstance(d, dict) for d in history_dependencies):
        raise ValueError("历史依赖格式错误")
    historical_ids = {d["evidence_id"] for d in history_dependencies if isinstance(d.get("evidence_id"), str)}
    for row in tables["record_history"]:
        reference(row.get("entity_id"), "records", "修订历史所属记录")
        snapshot = row.get("snapshot")
        if row.get("package_id") != pid or row.get("entity_kind") != "record" or not isinstance(snapshot, dict):
            errors.append("修订历史归属或快照格式错误")
            continue
        if snapshot.get("id", row["entity_id"]) != row["entity_id"] or snapshot.get("package_id", pid) != pid:
            errors.append("修订历史快照身份与所属记录不符")
        links = snapshot.get("_evidence_ids", [])
        if not isinstance(links, list):
            errors.append("修订历史的依据标识必须为数组")
        else:
            for eid in links:
                if not isinstance(eid, str) or eid not in historical_ids:
                    reference(eid, "evidence", "历史依据")
    if any(row.get("review_state") != "confirmed" for row in tables["records"]):
        warnings.append("包内包含待确认或历史记录，不得直接作为研究金标或量产事实。")
