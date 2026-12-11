"""Persistent packages, immutable assets, and versioned human annotations."""
from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any, Iterator


class Conflict(ValueError):
    pass


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def uid() -> str:
    return uuid.uuid4().hex


def relative_name(value: str) -> str:
    value = str(value).replace("\\", "/")
    parts = value.split("/")
    if not value or len(value) > 1000 or value.startswith("/") or any(p in {"", ".", ".."} for p in parts):
        raise ValueError("文件相对路径无效，请勿包含上级目录或绝对路径")
    if any(":" in p or any(ord(c) < 32 for c in p) for p in parts):
        raise ValueError("文件路径包含不支持的字符")
    return str(PurePosixPath(value))


FIELDS = {"tags", "part", "material", "process", "appearance", "view", "door_state", "brand", "category", "stage", "version", "nature", "description", "intent", "semantics", "reason", "judgement_source", "target_group", "params", "evidence_refs"}
STATUSES = {"整理中", "已提交", "待补充", "已补交", "已接收"}
TAG_GROUPS = {"部件", "材料", "工艺", "感性", "资料", "自定义"}
COMMENT_KINDS = {"设计讲解", "待补备忘", "疑问留话", "评审回复"}
KANSEI_POLARITIES = {"", "加分亮点", "一般", "扣分痛点"}
KANSEI_PERSPECTIVES = {"", "工程师自评", "方案设计意图", "评审或用户反馈", "原文描述"}
TEMPLATE_LIST_KEYS = {"views", "door_states", "parts", "materials", "processes", "natures", "semantics", "perspectives", "relation_types", "param_names"}
DEFAULT_TAGS = [("门板", "部件", "#198679"), ("把手", "部件", "#238bad"), ("显示面板", "部件", "#6366b3"), ("预涂钢板", "材料", "#4c789e"), ("玻璃", "材料", "#4c789e"), ("拉丝", "工艺", "#b67b34"), ("注塑", "工艺", "#b67b34"), ("精致", "感性", "#9672a1"), ("简洁", "感性", "#9672a1"), ("科技感", "感性", "#9672a1"), ("高端感", "感性", "#9672a1"), ("方案参考", "资料", "#677f91"), ("待核实", "资料", "#bc8741"), ("评审意见", "资料", "#677f91")]
DEFAULT_TEMPLATES = [
    ("冰箱", "冰箱品类工作台模板", 1, {
        "views": ["正视", "侧视", "斜侧45°", "俯视", "内部展开", "局部特写"],
        "door_states": ["关门", "开门", "抽屉拉出", "通电亮灯", "不适用"],
        "parts": ["整机", "门板", "门封条", "把手", "显示面板", "搁架", "瓶座", "抽屉", "内胆", "灯罩", "侧板/背板", "待确认"],
        "materials": ["预涂钢板", "不锈钢", "金属板", "涂层钢板", "玻璃", "ABS", "柔性PVC", "铝型材", "透光PC", "待核实"],
        "processes": ["竖向拉丝", "覆膜", "喷涂", "注塑成型", "挤出成型", "丝印", "镀膜", "倒角", "待核实"],
        "natures": ["参考资料", "设计要求", "方案建议", "展示设定", "待验证", "评审结论", "实测记录", "量产确认"],
        "semantics": ["精致", "简洁", "科技感", "温暖", "克制", "自然", "高端感", "协调", "艺术感", "显廉价", "割裂感"],
        "perspectives": ["工程师自评", "方案设计意图", "评审或用户反馈", "原文描述"],
        "relation_types": ["包含部件", "采用材料/工艺", "感性/讲解指向", "评审/修改指向", "同款对照"],
        "param_names": ["壁厚", "装配间隙", "R角", "拔模斜度", "表面粗糙度Ra", "膜厚", "公差", "耐刮/耐温", "DFM风险"],
    }),
    ("洗衣机", "洗衣机品类模板（预留接口）", 0, {"reserved": True}),
    ("空调", "空调品类模板（预留接口）", 0, {"reserved": True}),
    ("厨电", "厨电品类模板（预留接口）", 0, {"reserved": True}),
    ("小家电", "小家电品类模板（预留接口）", 0, {"reserved": True}),
]


def validate_tags(value: Any, limit: int = 60) -> list[str]:
    if not isinstance(value, list) or len(value) > limit or any(not isinstance(v, str) or not v.strip() or len(v) > 60 for v in value):
        raise ValueError(f"标签最多{limit}项，每项1至60字")
    return list(dict.fromkeys(v.strip() for v in value))


def validate_params(value: Any) -> list[dict]:
    if not isinstance(value, list) or len(value) > 100:
        raise ValueError("工艺参数最多100条")
    cleaned = []
    for item in value:
        if not isinstance(item, dict):
            raise ValueError("工艺参数格式无效")
        allowed = {"id", "name", "value", "unit", "certainty", "basis", "note"}
        if set(item) - allowed:
            raise ValueError("工艺参数包含不支持的字段")
        name = str(item.get("name", "")).strip()
        if not name or len(name) > 80:
            raise ValueError("参数名称需为1至80字")
        entry: dict[str, Any] = {"id": str(item.get("id") or uid())[:80], "name": name}
        for key, maxlen in (("value", 120), ("unit", 40), ("certainty", 60), ("basis", 300), ("note", 500)):
            if key in item and item[key] is not None:
                val = str(item[key])
                if len(val) > maxlen:
                    raise ValueError("工艺参数字段过长")
                if val:
                    entry[key] = val
        cleaned.append(entry)
    return cleaned


def validate_evidence_refs(value: Any) -> list[dict]:
    if not isinstance(value, list) or len(value) > 50:
        raise ValueError("证据引用最多50条")
    cleaned = []
    for item in value:
        if not isinstance(item, dict):
            raise ValueError("证据引用格式无效")
        allowed = {"id", "asset_id", "asset_name", "page_id", "locator", "row_index", "region_id", "quote"}
        if set(item) - allowed:
            raise ValueError("证据引用包含不支持的字段")
        entry: dict[str, Any] = {"id": str(item.get("id") or uid())[:80]}
        for key in ("asset_id", "asset_name", "page_id", "locator", "region_id"):
            if key in item and item[key]:
                val = str(item[key])
                if len(val) > 200:
                    raise ValueError("证据引用字段过长")
                entry[key] = val
        if "row_index" in item and item["row_index"] is not None:
            if type(item["row_index"]) is not int or item["row_index"] < 0:
                raise ValueError("证据行号无效")
            entry["row_index"] = item["row_index"]
        if "quote" in item and item["quote"]:
            q = str(item["quote"])
            if len(q) > 1000:
                raise ValueError("摘录原文过长")
            entry["quote"] = q
        cleaned.append(entry)
    return cleaned


def validate_objects(value: Any) -> list[dict]:
    if not isinstance(value, list) or len(value) > 300:
        raise ValueError("单文件对象记录最多300个")
    cleaned = []
    seen = set()
    for obj in value:
        if not isinstance(obj, dict):
            raise ValueError("对象格式无效")
        oid = obj.get("id") or uid()
        if not isinstance(oid, str) or not 1 <= len(oid) <= 80 or oid in seen:
            raise ValueError("对象标识无效或重复")
        seen.add(oid)
        name = str(obj.get("name", "")).strip()
        if not name or len(name) > 120:
            raise ValueError("对象名称需为1至120字")
        item: dict[str, Any] = {"id": oid, "name": name}
        for key, maxlen in (("parent_id", 80), ("category", 60), ("certainty", 60), ("source_row", 120), ("note", 2000)):
            if key in obj and obj[key] is not None:
                val = str(obj[key])
                if len(val) > maxlen:
                    raise ValueError("对象属性过长")
                if val:
                    item[key] = val
        if "materials" in obj:
            item["materials"] = validate_tags(obj["materials"], 30)
        if "processes" in obj:
            item["processes"] = validate_tags(obj["processes"], 30)
        if "params" in obj:
            item["params"] = validate_params(obj["params"])
        if "evidence_refs" in obj:
            item["evidence_refs"] = validate_evidence_refs(obj["evidence_refs"])
        cleaned.append(item)
    return cleaned


def validate_fields(fields: Any) -> dict:
    if not isinstance(fields, dict) or set(fields) - FIELDS:
        raise ValueError("标注字段无效")
    result = dict(fields)
    for key, value in fields.items():
        if key in {"tags", "semantics"}:
            result[key] = validate_tags(value, 30 if key == "semantics" else 60)
        elif key == "params":
            result[key] = validate_params(value)
        elif key == "evidence_refs":
            result[key] = validate_evidence_refs(value)
        elif not isinstance(value, str) or len(value) > 6000:
            raise ValueError("字段内容过长或类型无效")
    return result


def validate_kansei_eval(value: Any) -> dict:
    if not isinstance(value, dict):
        raise ValueError("感性评价格式无效")
    allowed = {"polarity", "tags", "explanation", "perspective"}
    if set(value) - allowed:
        raise ValueError("感性评价包含不支持的字段")
    polarity = value.get("polarity", "")
    perspective = value.get("perspective", "")
    explanation = value.get("explanation", "")
    if polarity not in KANSEI_POLARITIES:
        raise ValueError("感性评价倾向无效")
    if perspective not in KANSEI_PERSPECTIVES:
        raise ValueError("感性评价视角无效")
    if not isinstance(explanation, str) or len(explanation) > 2000:
        raise ValueError("感性讲解过长或格式无效")
    tags = validate_tags(value.get("tags", []), 20) if "tags" in value else []
    result: dict[str, Any] = {}
    if polarity:
        result["polarity"] = polarity
    if tags:
        result["tags"] = tags
    if explanation:
        result["explanation"] = explanation
    if perspective:
        result["perspective"] = perspective
    return result


def validate_relations(value: Any, region_ids: set[str]) -> list[dict]:
    if not isinstance(value, list) or len(value) > 300:
        raise ValueError("区域关系最多300条")
    cleaned = []
    seen = set()
    for rel in value:
        if not isinstance(rel, dict):
            raise ValueError("关系对象格式无效")
        rid = rel.get("id")
        src = rel.get("from_region_id")
        dst = rel.get("to_region_id")
        rtype = rel.get("relation_type", "")
        label = rel.get("label", "")
        if not isinstance(rid, str) or not 1 <= len(rid) <= 80 or rid in seen:
            raise ValueError("关系标识无效或重复")
        if src not in region_ids or dst not in region_ids or src == dst:
            raise ValueError("关系必须连接当前文件中的两个不同区域")
        if not isinstance(rtype, str) or not rtype.strip() or len(rtype) > 60:
            raise ValueError("关系类型无效")
        if not isinstance(label, str) or len(label) > 200:
            raise ValueError("关系说明过长")
        seen.add(rid)
        item = {"id": rid, "from_region_id": src, "to_region_id": dst, "relation_type": rtype.strip()}
        if label:
            item["label"] = label
        cleaned.append(item)
    return cleaned


def validate_annotation(payload: dict, page_ids: set[str]) -> dict:
    if not isinstance(payload, dict) or not isinstance(payload.get("fields", {}), dict):
        raise ValueError("标注内容格式无效")
    fields = validate_fields(payload.get("fields", {}))
    regions = payload.get("regions", [])
    if not isinstance(regions, list) or len(regions) > 500:
        raise ValueError("单文件最多保存500个区域")
    cleaned = []
    ids = set()
    for region in regions:
        if not isinstance(region, dict) or region.get("page_id") not in page_ids:
            raise ValueError("标注区域未关联到此文件的有效预览页")
        if region.get("type") not in {"rect", "ellipse", "pen", "polygon"}:
            raise ValueError("暂不支持该圈画类型")
        rid = region.get("id")
        if not isinstance(rid, str) or not 1 <= len(rid) <= 80 or rid in ids:
            raise ValueError("区域标识无效或重复")
        ids.add(rid)
        label = region.get("label", "")
        if not isinstance(label, str) or len(label) > 200:
            raise ValueError("区域说明过长")
        item = {"id": rid, "page_id": region["page_id"], "type": region["type"], "label": label}
        if "tags" in region:
            item["tags"] = validate_tags(region["tags"])
        if "fields" in region:
            item["fields"] = validate_fields(region["fields"])
        if "kansei_eval" in region:
            item["kansei_eval"] = validate_kansei_eval(region["kansei_eval"])
        if "object_id" in region and region["object_id"]:
            if not isinstance(region["object_id"], str) or len(region["object_id"]) > 80:
                raise ValueError("区域关联对象标识无效")
            item["object_id"] = region["object_id"]
        if "certainty" in region and region["certainty"]:
            if not isinstance(region["certainty"], str) or len(region["certainty"]) > 60:
                raise ValueError("区域确定度无效")
            item["certainty"] = region["certainty"]
        if "materials" in region:
            item["materials"] = validate_tags(region["materials"], 30)
        if "processes" in region:
            item["processes"] = validate_tags(region["processes"], 30)
        if "params" in region:
            item["params"] = validate_params(region["params"])
        if "evidence_refs" in region:
            item["evidence_refs"] = validate_evidence_refs(region["evidence_refs"])
        if "color" in region:
            if not isinstance(region["color"], str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", region["color"]):
                raise ValueError("标签颜色无效")
            item["color"] = region["color"]
        if "hidden" in region:
            if not isinstance(region["hidden"], bool):
                raise ValueError("区域显隐状态无效")
            item["hidden"] = region["hidden"]
        def number(v: Any) -> bool:
            return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and 0 <= v <= 1
        if region["type"] in {"rect", "ellipse"}:
            if not all(number(region.get(k)) for k in ("x", "y", "width", "height")):
                raise ValueError("区域坐标应在0至1之间")
            if region["width"] <= 0 or region["height"] <= 0 or region["x"] + region["width"] > 1.000001 or region["y"] + region["height"] > 1.000001:
                raise ValueError("标注区域超出图片范围")
            item.update({k: region[k] for k in ("x", "y", "width", "height")})
        else:
            points = region.get("points")
            minimum = 6 if region["type"] == "polygon" else 4
            if not isinstance(points, list) or not minimum <= len(points) <= 4000 or len(points) % 2 or not all(number(v) for v in points):
                raise ValueError("自由圈画坐标无效")
            item["points"] = points
        cleaned.append(item)
    checked = payload.get("checked", False)
    if not isinstance(checked, bool):
        raise ValueError("检查状态无效")
    author = payload.get("author", "本机工程师")
    if not isinstance(author, str) or len(author) > 100:
        raise ValueError("记录人无效")
    result = {"fields": fields, "regions": cleaned, "checked": checked, "author": author or "本机工程师"}
    if "relations" in payload:
        result["relations"] = validate_relations(payload["relations"], ids)
    if "objects" in payload:
        result["objects"] = validate_objects(payload["objects"])
    return result


class Store:
    def __init__(self, root: Path):
        self.root = root.resolve()
        for sub in ("originals", "previews", "exports"):
            (self.root / sub).mkdir(parents=True, exist_ok=True)
        self.db = self.root / "workspace.sqlite"
        with self.connection() as db:
            needs_tag_seed = not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='tag_definitions'").fetchone()
            db.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS packages (
              id TEXT PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL DEFAULT '历史项目',
              brand TEXT NOT NULL DEFAULT '', category TEXT NOT NULL DEFAULT '', year TEXT NOT NULL DEFAULT '',
              source TEXT NOT NULL DEFAULT '本机录入', status TEXT NOT NULL DEFAULT '整理中',
              missing TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '', created TEXT NOT NULL, updated TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS assets (
              id TEXT PRIMARY KEY, package_id TEXT NOT NULL REFERENCES packages(id), filename TEXT NOT NULL,
              relative_path TEXT NOT NULL, storage_path TEXT NOT NULL, sha256 TEXT NOT NULL, size INTEGER NOT NULL,
              extension TEXT NOT NULL, kind TEXT NOT NULL DEFAULT '其他', stage TEXT NOT NULL DEFAULT '',
              processing_status TEXT NOT NULL DEFAULT '等待处理', processing_message TEXT NOT NULL DEFAULT '',
              text TEXT NOT NULL DEFAULT '', suggestions_json TEXT NOT NULL DEFAULT '{}',
              annotation_json TEXT NOT NULL DEFAULT '{}', revision INTEGER NOT NULL DEFAULT 0,
              checked INTEGER NOT NULL DEFAULT 0, source_mode TEXT NOT NULL DEFAULT 'upload',
              table_data_json TEXT NOT NULL DEFAULT '[]', model_meta_json TEXT NOT NULL DEFAULT '{}',
              created TEXT NOT NULL, updated TEXT NOT NULL,
              UNIQUE(package_id, relative_path, sha256));
            CREATE TABLE IF NOT EXISTS pages (
              id TEXT PRIMARY KEY, asset_id TEXT NOT NULL REFERENCES assets(id), position INTEGER NOT NULL,
              label TEXT NOT NULL, preview_path TEXT NOT NULL, locator TEXT NOT NULL DEFAULT '',
              width INTEGER NOT NULL DEFAULT 0, height INTEGER NOT NULL DEFAULT 0,
              source_origin TEXT NOT NULL DEFAULT 'auto');
            CREATE TABLE IF NOT EXISTS events (
              id INTEGER PRIMARY KEY AUTOINCREMENT, package_id TEXT, asset_id TEXT,
              action TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '', created TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS asset_package ON assets(package_id);
            CREATE INDEX IF NOT EXISTS page_asset ON pages(asset_id);
            CREATE TABLE IF NOT EXISTS tag_definitions (
              id TEXT PRIMARY KEY, package_id TEXT NOT NULL REFERENCES packages(id),
              name TEXT NOT NULL, group_name TEXT NOT NULL, color TEXT NOT NULL,
              UNIQUE(package_id,name));
            CREATE TABLE IF NOT EXISTS category_templates (
              category TEXT PRIMARY KEY, label TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 0,
              config_json TEXT NOT NULL DEFAULT '{}', updated TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS comments (
              id TEXT PRIMARY KEY, package_id TEXT NOT NULL REFERENCES packages(id),
              asset_id TEXT NOT NULL REFERENCES assets(id), page_id TEXT NOT NULL DEFAULT '',
              region_id TEXT NOT NULL DEFAULT '', anchor_x REAL, anchor_y REAL,
              comment_kind TEXT NOT NULL DEFAULT '设计讲解', content TEXT NOT NULL,
              status TEXT NOT NULL DEFAULT 'open', parent_id TEXT NOT NULL DEFAULT '',
              author TEXT NOT NULL DEFAULT '本机工程师', created TEXT NOT NULL, updated TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS comment_asset ON comments(asset_id);
            """)
            asset_cols = {r[1] for r in db.execute("PRAGMA table_info(assets)").fetchall()}
            if "table_data_json" not in asset_cols:
                db.execute("ALTER TABLE assets ADD COLUMN table_data_json TEXT NOT NULL DEFAULT '[]'")
            if "model_meta_json" not in asset_cols:
                db.execute("ALTER TABLE assets ADD COLUMN model_meta_json TEXT NOT NULL DEFAULT '{}'")
            if "table_header_row" not in asset_cols:
                db.execute("ALTER TABLE assets ADD COLUMN table_header_row INTEGER NOT NULL DEFAULT 0")
            if "table_headers_json" not in asset_cols:
                db.execute("ALTER TABLE assets ADD COLUMN table_headers_json TEXT NOT NULL DEFAULT '{}'")
            if "version_group_id" not in asset_cols:
                db.execute("ALTER TABLE assets ADD COLUMN version_group_id TEXT NOT NULL DEFAULT ''")
            if "version_number" not in asset_cols:
                db.execute("ALTER TABLE assets ADD COLUMN version_number INTEGER NOT NULL DEFAULT 1")
            if "supersedes_asset_id" not in asset_cols:
                db.execute("ALTER TABLE assets ADD COLUMN supersedes_asset_id TEXT NOT NULL DEFAULT ''")
            if "is_current_version" not in asset_cols:
                db.execute("ALTER TABLE assets ADD COLUMN is_current_version INTEGER NOT NULL DEFAULT 1")
            if "review_note" not in asset_cols:
                db.execute("ALTER TABLE assets ADD COLUMN review_note TEXT NOT NULL DEFAULT ''")
            db.execute("UPDATE assets SET version_group_id=id WHERE version_group_id=''")
            page_cols = {r[1] for r in db.execute("PRAGMA table_info(pages)").fetchall()}
            if "source_origin" not in page_cols:
                db.execute("ALTER TABLE pages ADD COLUMN source_origin TEXT NOT NULL DEFAULT 'auto'")
            comment_cols = {r[1] for r in db.execute("PRAGMA table_info(comments)").fetchall()}
            if "anchor_status" not in comment_cols:
                db.execute("ALTER TABLE comments ADD COLUMN anchor_status TEXT NOT NULL DEFAULT 'active'")
            if "deleted_region_label" not in comment_cols:
                db.execute("ALTER TABLE comments ADD COLUMN deleted_region_label TEXT NOT NULL DEFAULT ''")
            for col in ("object_id", "record_id", "evidence_id"):
                if col not in comment_cols:
                    db.execute(f"ALTER TABLE comments ADD COLUMN {col} TEXT NOT NULL DEFAULT ''")
            self._seed_templates(db)
            if needs_tag_seed:
                for row in db.execute("SELECT id FROM packages").fetchall():
                    self._seed_tags(db, row[0])

    @staticmethod
    def _seed_tags(db: sqlite3.Connection, pid: str) -> None:
        db.executemany("INSERT INTO tag_definitions(id,package_id,name,group_name,color) VALUES(?,?,?,?,?)", [(uid(), pid, *definition) for definition in DEFAULT_TAGS])

    @staticmethod
    def _seed_templates(db: sqlite3.Connection) -> None:
        stamp = now()
        for category, label, enabled, config in DEFAULT_TEMPLATES:
            existing = db.execute("SELECT config_json FROM category_templates WHERE category=?", (category,)).fetchone()
            if not existing:
                db.execute(
                    "INSERT INTO category_templates(category,label,enabled,config_json,updated) VALUES(?,?,?,?,?)",
                    (category, label, enabled, json.dumps(config, ensure_ascii=False), stamp),
                )
            elif enabled and isinstance(config, dict):
                current_cfg = json.loads(existing["config_json"])
                changed = False
                for key, val in config.items():
                    if key not in current_cfg:
                        current_cfg[key] = val
                        changed = True
                if changed:
                    db.execute("UPDATE category_templates SET config_json=?,updated=? WHERE category=?", (json.dumps(current_cfg, ensure_ascii=False), stamp, category))

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(str(self.db), timeout=20)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def event(self, action: str, package_id: str = "", asset_id: str = "", detail: str = "") -> None:
        with self.connection() as db:
            db.execute("INSERT INTO events(package_id,asset_id,action,detail,created) VALUES(?,?,?,?,?)", (package_id, asset_id, action, detail, now()))

    def create_package(self, values: dict) -> dict:
        name = values.get("name", "")
        if not isinstance(name, str) or not name.strip() or len(name) > 160:
            raise ValueError("请填写160字以内的资料包名称")
        data = {"id": uid(), "name": name.strip(), "kind": "历史项目", "brand": "", "category": "", "year": "", "source": "本机录入", "status": "整理中", "missing": "", "notes": "", "created": now(), "updated": now()}
        for key in ("kind", "brand", "category", "year", "source", "missing", "notes"):
            if key in values:
                if not isinstance(values[key], str) or len(values[key]) > 6000:
                    raise ValueError("资料包字段无效或过长")
                data[key] = values[key]
        with self.connection() as db:
            cols = ",".join(data)
            db.execute(f"INSERT INTO packages({cols}) VALUES({','.join('?' for _ in data)})", tuple(data.values()))
            self._seed_tags(db, data["id"])
        self.event("建立资料包", data["id"], detail=data["name"])
        return self.package(data["id"])

    def package(self, pid: str) -> dict:
        with self.connection() as db:
            row = db.execute("SELECT * FROM packages WHERE id=?", (pid,)).fetchone()
            if not row:
                raise KeyError("资料包不存在")
            result = dict(row)
            result.update(dict(db.execute("SELECT count(*) file_count,coalesce(sum(revision>0),0) annotated_count,coalesce(sum(checked),0) checked_count,coalesce(sum(size),0) total_size FROM assets WHERE package_id=?", (pid,)).fetchone()))
            page = db.execute("SELECT p.id FROM pages p JOIN assets a ON a.id=p.asset_id WHERE a.package_id=? ORDER BY CASE WHEN a.filename LIKE '%方案1%正视%' THEN 0 WHEN a.stage LIKE '%效果%' THEN 1 ELSE 2 END,p.position LIMIT 1", (pid,)).fetchone()
            result["cover_url"] = f"/api/pages/{page[0]}/image" if page else None
        return result

    def packages(self) -> list[dict]:
        with self.connection() as db:
            ids = [r[0] for r in db.execute("SELECT id FROM packages ORDER BY updated DESC")]
        return [self.package(pid) for pid in ids]

    def update_package(self, pid: str, values: dict) -> dict:
        self.package(pid)
        allowed = {"name", "kind", "brand", "category", "year", "source", "status", "missing", "notes"}
        update = {}
        for key, value in values.items():
            if key not in allowed or not isinstance(value, str) or len(value) > 6000:
                raise ValueError("资料包字段无效")
            if key == "name" and (not value.strip() or len(value) > 160):
                raise ValueError("资料包名称无效")
            if key == "status" and value not in STATUSES:
                raise ValueError("资料包状态无效")
            update[key] = value
        update["updated"] = now()
        with self.connection() as db:
            db.execute(f"UPDATE packages SET {','.join(k+'=?' for k in update)} WHERE id=?", (*update.values(), pid))
        self.event("更新资料包", pid, detail=json.dumps(values, ensure_ascii=False))
        return self.package(pid)

    def add_asset(self, pid: str, path: str, source: Path, source_mode: str = "upload", kind: str = "其他", stage: str = "") -> tuple[dict, bool]:
        self.package(pid)
        path = relative_name(path)
        source = source.resolve()
        digest = hashlib.sha256()
        with source.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        sha = digest.hexdigest()
        with self.connection() as db:
            exists = db.execute("SELECT id FROM assets WHERE package_id=? AND relative_path=? AND sha256=?", (pid, path, sha)).fetchone()
            if exists:
                return self.asset(exists[0]), False
            aid = uid()
            prev = db.execute(
                "SELECT id, version_group_id, version_number FROM assets WHERE package_id=? AND relative_path=? ORDER BY version_number DESC, created DESC LIMIT 1",
                (pid, path),
            ).fetchone()
            if prev:
                group_id = prev["version_group_id"] or prev["id"]
                ver_num = int(prev["version_number"] or 1) + 1
                supersedes = prev["id"]
                db.execute("UPDATE assets SET is_current_version=0 WHERE version_group_id=? AND package_id=?", (group_id, pid))
            else:
                group_id = aid
                ver_num = 1
                supersedes = ""
            db.execute(
                "INSERT INTO assets(id,package_id,filename,relative_path,storage_path,sha256,size,extension,kind,stage,source_mode,version_group_id,version_number,supersedes_asset_id,is_current_version,created,updated) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (aid, pid, PurePosixPath(path).name, path, str(source), sha, source.stat().st_size, PurePosixPath(path).suffix.lower(), kind, stage, source_mode, group_id, ver_num, supersedes, 1, now(), now()),
            )
            db.execute("UPDATE packages SET updated=? WHERE id=?", (now(), pid))
        return self.asset(aid), True

    def set_current_version(self, aid: str) -> dict:
        target = self.asset(aid)
        gid = target.get("version_group_id") or aid
        with self.connection() as db:
            db.execute("UPDATE assets SET is_current_version=0 WHERE version_group_id=? AND package_id=?", (gid, target["package_id"]))
            db.execute("UPDATE assets SET is_current_version=1,updated=? WHERE id=?", (now(), aid))
        self.event("切换有效版本", target["package_id"], aid, detail=f"V{target.get('version_number', 1)}")
        return self.asset(aid)

    def migrate_annotation(self, source_aid: str, target_aid: str, overwrite: bool = False) -> dict:
        src = self.asset(source_aid)
        dst = self.asset(target_aid)
        if src["package_id"] != dst["package_id"]:
            raise ValueError("仅支持同一资料包内跨版本迁移标注")
        src_group = src.get("version_group_id") or src["id"]
        dst_group = dst.get("version_group_id") or dst["id"]
        if src_group != dst_group:
            raise ValueError("仅支持同一版本族文件之间迁移标注")
        dst_ann = self.annotation(target_aid)
        has_dst_fields = any(bool(v) for v in (dst_ann.get("fields") or {}).values())
        has_dst_content = (
            dst["revision"] > 0
            or bool(dst_ann.get("objects"))
            or bool(dst_ann.get("regions"))
            or bool(dst_ann.get("relations"))
            or has_dst_fields
            or bool(self.comments(target_aid))
        )
        if has_dst_content and not overwrite:
            raise Conflict("目标版本已有人工修订或标注记录，已阻止整版覆盖；请先核对差异后再迁移")
        src_ann = self.annotation(source_aid)
        dst_pages = self.pages(target_aid)
        src_pages = {p["id"]: i for i, p in enumerate(self.pages(source_aid))}
        mapped_regions = []
        if dst_pages:
            for r in src_ann.get("regions", []):
                pos = src_pages.get(r.get("page_id", ""), 0)
                target_page = dst_pages[min(pos, len(dst_pages) - 1)]
                mapped_regions.append({**r, "page_id": target_page["id"]})
        valid_ids = {r["id"] for r in mapped_regions}
        mapped_rels = [rel for rel in src_ann.get("relations", []) if rel["from_region_id"] in valid_ids and rel["to_region_id"] in valid_ids]
        payload = {
            "revision": dst["revision"],
            "fields": src_ann.get("fields", {}),
            "objects": src_ann.get("objects", []),
            "regions": mapped_regions,
            "relations": mapped_rels,
            "checked": False,
            "author": src_ann.get("author", "本机工程师"),
        }
        return self.save_annotation(target_aid, payload)

    def set_table_header(self, aid: str, header_row: int, sheet_id: str | None = None) -> list[dict]:
        from processing import build_table_sheet
        asset = self.asset(aid)
        if type(header_row) is not int or header_row < 0 or header_row > 100:
            raise ValueError("表头行号无效")
        sheets = json.loads(asset.get("table_data_json") or "[]")
        if not sheets:
            raise ValueError("当前文件暂无可校正的工作表")
        if len(sheets) > 1 and not sheet_id:
            raise ValueError("多工作表文件请指定要校正的工作表")
        headers_map = json.loads(asset.get("table_headers_json") or "{}")
        rebuilt = []
        matched = False
        matched_label = ""
        for idx, s in enumerate(sheets):
            sid = s.get("sheet_id") or f"sheet-{idx}"
            is_target = (sid == sheet_id or s.get("name") == sheet_id) if sheet_id else (idx == 0)
            if is_target:
                matched = True
                matched_label = s.get("name") or sid
                raw = s.get("raw_rows") or ([s.get("headers", [])] + s.get("rows", []))
                raw_indices = s.get("raw_row_indices")
                rebuilt.append(build_table_sheet(s.get("name", "工作表"), raw, header_row=header_row, sheet_id=sid, raw_row_indices=raw_indices))
                headers_map[sid] = header_row
            else:
                kept = dict(s)
                kept.setdefault("sheet_id", sid)
                if "raw_row_indices" not in kept:
                    kept["raw_row_indices"] = list(range(len(kept.get("raw_rows") or [])))
                rebuilt.append(kept)
        if not matched:
            raise KeyError("指定的工作表不存在")
        top_header = header_row if len(sheets) == 1 else int(asset.get("table_header_row") or 0)
        with self.connection() as db:
            db.execute(
                "UPDATE assets SET table_header_row=?,table_headers_json=?,table_data_json=?,updated=? WHERE id=?",
                (top_header, json.dumps(headers_map, ensure_ascii=False), json.dumps(rebuilt, ensure_ascii=False), now(), aid),
            )
        self.event("校正表头行", asset["package_id"], aid, detail=f"{matched_label} 第{header_row + 1}行")
        return rebuilt

    def asset(self, aid: str) -> dict:
        with self.connection() as db:
            row = db.execute("SELECT * FROM assets WHERE id=?", (aid,)).fetchone()
            if not row:
                raise KeyError("文件不存在")
        return dict(row)

    def assets(self, pid: str) -> list[dict]:
        self.package(pid)
        with self.connection() as db:
            return [dict(r) for r in db.execute("SELECT * FROM assets WHERE package_id=? ORDER BY relative_path,created", (pid,))]

    def pages(self, aid: str) -> list[dict]:
        with self.connection() as db:
            return [dict(r) for r in db.execute("SELECT * FROM pages WHERE asset_id=? ORDER BY position", (aid,))]

    def page(self, page_id: str) -> dict:
        with self.connection() as db:
            row = db.execute("SELECT * FROM pages WHERE id=?", (page_id,)).fetchone()
            if not row:
                raise KeyError("预览不存在")
            return dict(row)

    def processed(self, aid: str, *, text: str, suggestions: dict, pages: list[dict], status: str, message: str, kind: str, stage: str, table_data: list | None = None, model_meta: dict | None = None) -> None:
        with self.connection() as db:
            row = db.execute("SELECT annotation_json FROM assets WHERE id=?", (aid,)).fetchone()
            ann = json.loads(row["annotation_json"]) if row and row["annotation_json"] else {}
            used_page_ids = {r.get("page_id") for r in ann.get("regions", []) if r.get("page_id")}
            db.execute(
                "UPDATE assets SET text=?,suggestions_json=?,processing_status=?,processing_message=?,kind=?,stage=?,table_data_json=?,model_meta_json=?,updated=? WHERE id=?",
                (text[:120000], json.dumps(suggestions, ensure_ascii=False), status, message[:2000], kind, stage, json.dumps(table_data if table_data is not None else [], ensure_ascii=False), json.dumps(model_meta if model_meta is not None else {}, ensure_ascii=False), now(), aid),
            )
            new_ids = set()
            for i, page in enumerate(pages):
                page_id = hashlib.sha256((aid + ":" + str(i) + ":" + page["locator"]).encode()).hexdigest()[:32]
                new_ids.add(page_id)
                db.execute(
                    "INSERT INTO pages(id,asset_id,position,label,preview_path,locator,width,height,source_origin) VALUES(?,?,?,?,?,?,?,?,?) "
                    "ON CONFLICT(id) DO UPDATE SET position=excluded.position,label=excluded.label,preview_path=excluded.preview_path,width=excluded.width,height=excluded.height",
                    (page_id, aid, i, page["label"], str(page["path"]), page["locator"], page.get("width", 0), page.get("height", 0), page.get("source_origin", "auto")),
                )
            if pages:
                for old_p in db.execute("SELECT id FROM pages WHERE asset_id=? AND source_origin='auto'", (aid,)).fetchall():
                    if old_p["id"] not in new_ids and old_p["id"] not in used_page_ids:
                        db.execute("DELETE FROM pages WHERE id=?", (old_p["id"],))
            manual_rows = db.execute("SELECT id FROM pages WHERE asset_id=? AND source_origin!='auto' ORDER BY position,id", (aid,)).fetchall()
            for offset, mrow in enumerate(manual_rows, start=len(pages)):
                db.execute("UPDATE pages SET position=? WHERE id=?", (offset, mrow[0]))

    def add_manual_page(self, aid: str, *, label: str, locator: str, preview_path: Path, width: int, height: int, source_origin: str = "user_paste") -> dict:
        asset = self.asset(aid)
        if source_origin not in {"user_paste", "user_upload", "3d_snapshot"}:
            raise ValueError("补充页面来源类型无效")
        page_id = uid()
        with self.connection() as db:
            max_pos = db.execute("SELECT coalesce(max(position), -1) FROM pages WHERE asset_id=?", (aid,)).fetchone()[0]
            db.execute(
                "INSERT INTO pages(id,asset_id,position,label,preview_path,locator,width,height,source_origin) VALUES(?,?,?,?,?,?,?,?,?)",
                (page_id, aid, max_pos + 1, label[:120], str(preview_path), locator[:240], width, height, source_origin),
            )
            db.execute("UPDATE packages SET updated=? WHERE id=?", (now(), asset["package_id"]))
        self.event("补充预览页", asset["package_id"], aid, detail=label[:120])
        return self.page(page_id)

    def processing_status(self, aid: str, status: str, message: str = "") -> None:
        with self.connection() as db:
            db.execute("UPDATE assets SET processing_status=?,processing_message=? WHERE id=?", (status, message, aid))

    @staticmethod
    def _region_center(region: dict) -> tuple[float, float]:
        if region.get("type") in {"rect", "ellipse"}:
            return (
                round(max(0.0, min(1.0, float(region["x"]) + float(region["width"]) / 2)), 4),
                round(max(0.0, min(1.0, float(region["y"]) + float(region["height"]) / 2)), 4),
            )
        pts = region.get("points") or []
        xs = pts[0::2]
        ys = pts[1::2]
        if not xs or not ys:
            return 0.5, 0.5
        return round((min(xs) + max(xs)) / 2, 4), round((min(ys) + max(ys)) / 2, 4)

    def annotation(self, aid: str) -> dict:
        asset = self.asset(aid)
        result = json.loads(asset["annotation_json"])
        return {"fields": {}, "regions": [], "checked": False, "author": "本机工程师", **result, "revision": asset["revision"], "review_note": asset.get("review_note", "")}

    def save_annotation(self, aid: str, payload: dict) -> dict:
        self.asset(aid)
        data = validate_annotation(payload, {p["id"] for p in self.pages(aid)})
        revision = payload.get("revision")
        if not isinstance(revision, int) or isinstance(revision, bool):
            raise ValueError("缺少有效修订号")
        review_note = payload.get("review_note")
        if review_note is not None and (not isinstance(review_note, str) or len(review_note) > 300):
            raise ValueError("复核说明过长")
        new_region_ids = {r["id"] for r in data["regions"]}
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute("SELECT revision,annotation_json,package_id,review_note FROM assets WHERE id=?", (aid,)).fetchone()
            if old["revision"] != revision:
                raise Conflict("资料已被修改，请刷新后对比并重新保存")
            old_ann = json.loads(old["annotation_json"]) if old["annotation_json"] else {}
            old_regions = {r["id"]: r for r in old_ann.get("regions", []) if isinstance(r, dict) and "id" in r}
            # Supply records depend on the saved anchor, not merely on its reusable region ID.
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='supply_evidence'").fetchone():
                from supply_rules import GEOMETRY_KEYS, invalidate_evidence_records
                new_regions = {r["id"]: r for r in data["regions"]}
                keys = (*GEOMETRY_KEYS, "page_id", "object_id")
                changed_ids = {rid for rid, region in old_regions.items()
                               if rid not in new_regions or any(region.get(k) != new_regions[rid].get(k) for k in keys)}
                affected = [r["id"] for r in db.execute("SELECT id,locator_json FROM supply_evidence WHERE asset_id=? AND locator_kind='region'", (aid,))
                            if json.loads(r["locator_json"]).get("region_id") in changed_ids]
                invalidate_evidence_records(db, affected, "来源区域变化或删除，需重新核实")
            removed_ids = set(old_regions) - new_region_ids
            if removed_ids:
                stamp = now()
                for crow in db.execute("SELECT * FROM comments WHERE asset_id=? AND region_id!=''", (aid,)).fetchall():
                    if crow["region_id"] in removed_ids:
                        reg = old_regions[crow["region_id"]]
                        cx, cy = self._region_center(reg)
                        ax = crow["anchor_x"] if crow["anchor_x"] is not None else cx
                        ay = crow["anchor_y"] if crow["anchor_y"] is not None else cy
                        db.execute(
                            "UPDATE comments SET region_id='',page_id=?,anchor_x=?,anchor_y=?,anchor_status='region_deleted',deleted_region_label=?,updated=? WHERE id=?",
                            (crow["page_id"] or reg.get("page_id", ""), ax, ay, reg.get("label", "已删除区域")[:120], stamp, crow["id"]),
                        )
            db.execute("INSERT INTO events(package_id,asset_id,action,detail,created) VALUES(?,?,?,?,?)", (old["package_id"], aid, "保存标注", json.dumps({"previous_revision": revision, "previous": old_ann}, ensure_ascii=False), now()))
            next_note = review_note if review_note is not None else old["review_note"]
            db.execute("UPDATE assets SET annotation_json=?,revision=revision+1,checked=?,review_note=?,updated=? WHERE id=?", (json.dumps(data, ensure_ascii=False), int(data["checked"]), next_note, now(), aid))
            db.execute("UPDATE packages SET updated=? WHERE id=?", (now(), old["package_id"]))
        return self.annotation(aid)

    def stats(self) -> dict:
        with self.connection() as db:
            totals = dict(db.execute("SELECT count(*) files,coalesce(sum(revision>0),0) annotated,coalesce(sum(checked),0) checked,coalesce(sum(size),0) bytes,coalesce(sum(processing_status IN ('等待处理','处理中')),0) processing FROM assets").fetchone())
            totals["packages"] = db.execute("SELECT count(*) FROM packages").fetchone()[0]
            intent_count = 0
            for (raw,) in db.execute("SELECT annotation_json FROM assets WHERE revision>0"):
                parsed = json.loads(raw)
                fields = parsed.get("fields", {})
                has_region_kansei = any(bool(r.get("kansei_eval")) for r in parsed.get("regions", []))
                if fields.get("intent") or fields.get("semantics") or has_region_kansei:
                    intent_count += 1
            totals["intent_records"] = intent_count
            totals["comments"] = db.execute("SELECT count(*) FROM comments").fetchone()[0]
            totals["kinds"] = [dict(r) for r in db.execute("SELECT kind name,count(*) count FROM assets GROUP BY kind ORDER BY count(*) DESC")]
        return totals

    def templates(self) -> list[dict]:
        with self.connection() as db:
            rows = db.execute("SELECT category,label,enabled,config_json,updated FROM category_templates ORDER BY enabled DESC, category").fetchall()
        return [{"category": r["category"], "label": r["label"], "enabled": bool(r["enabled"]), "config": json.loads(r["config_json"]), "updated": r["updated"]} for r in rows]

    def template(self, category: str) -> dict:
        with self.connection() as db:
            row = db.execute("SELECT category,label,enabled,config_json,updated FROM category_templates WHERE category=?", (category,)).fetchone()
            if not row:
                raise KeyError("品类模板不存在")
        return {"category": row["category"], "label": row["label"], "enabled": bool(row["enabled"]), "config": json.loads(row["config_json"]), "updated": row["updated"]}

    def update_template(self, category: str, payload: dict) -> dict:
        tpl = self.template(category)
        if not tpl["enabled"]:
            raise ValueError("该品类模板尚未开放启用")
        cfg = dict(tpl["config"])
        action = payload.get("action", "replace")
        key = payload.get("group")
        if key:
            if key not in TEMPLATE_LIST_KEYS:
                raise ValueError("模板字段分组无效")
            items = list(cfg.get(key, []))
            if action == "add":
                val = str(payload.get("value", "")).strip()
                if not val or len(val) > 60:
                    raise ValueError("选项名称需为1至60字")
                if val not in items:
                    if payload.get("pin"):
                        items.insert(0, val)
                    else:
                        items.append(val)
                elif payload.get("pin"):
                    items = [val] + [x for x in items if x != val]
            elif action == "remove":
                val = str(payload.get("value", "")).strip()
                items = [x for x in items if x != val]
            elif action == "replace":
                items = validate_tags(payload.get("values", []), 120)
            else:
                raise ValueError("不支持的模板修改动作")
            cfg[key] = items[:120]
        else:
            for k, v in payload.items():
                if k in TEMPLATE_LIST_KEYS:
                    cfg[k] = validate_tags(v, 120)
        stamp = now()
        with self.connection() as db:
            db.execute("UPDATE category_templates SET config_json=?,updated=? WHERE category=?", (json.dumps(cfg, ensure_ascii=False), stamp, category))
        return self.template(category)

    def issues(self, pid: str = "", status: str = "") -> dict:
        with self.connection() as db:
            cond = "WHERE c.package_id=?" if pid else "WHERE 1=1"
            params: list[Any] = [pid] if pid else []
            if status in {"open", "resolved"}:
                cond += " AND c.status=?"
                params.append(status)
            comment_rows = [
                dict(r) for r in db.execute(
                    f"SELECT c.*, a.filename, a.relative_path, p.name package_name FROM comments c "
                    f"JOIN assets a ON a.id=c.asset_id JOIN packages p ON p.id=c.package_id {cond} ORDER BY c.status, c.updated DESC",
                    params,
                ).fetchall()
            ]
            pkg_cond = "WHERE id=?" if pid else ""
            pkg_params = [pid] if pid else []
            missing_packages = [
                dict(r) for r in db.execute(f"SELECT id, name, status, missing, updated FROM packages {pkg_cond} ORDER BY updated DESC", pkg_params).fetchall()
                if (r["missing"] or "").strip()
            ]
            asset_cond = "WHERE package_id=?" if pid else ""
            pending_items = []
            for row in db.execute(f"SELECT id, package_id, filename, relative_path, annotation_json FROM assets {asset_cond}", pkg_params).fetchall():
                ann = json.loads(row["annotation_json"] or "{}")
                for obj in ann.get("objects", []):
                    has_pending = obj.get("certainty") in {"待核实", "待确认", "待验证"} or any(p.get("certainty") in {"待核实", "待确认", "待验证"} for p in obj.get("params", []))
                    if has_pending:
                        pending_items.append({"asset_id": row["id"], "package_id": row["package_id"], "filename": row["filename"], "object_id": obj["id"], "object_name": obj["name"], "certainty": obj.get("certainty", "待核实")})
        return {"comments": comment_rows, "missing_packages": missing_packages, "pending_objects": pending_items}

    def comments(self, aid: str) -> list[dict]:
        self.asset(aid)
        with self.connection() as db:
            rows = db.execute("SELECT * FROM comments WHERE asset_id=? ORDER BY created,id", (aid,)).fetchall()
        return [dict(r) for r in rows]

    def package_comments(self, pid: str) -> list[dict]:
        self.package(pid)
        with self.connection() as db:
            rows = db.execute("SELECT * FROM comments WHERE package_id=? ORDER BY created,id", (pid,)).fetchall()
        return [dict(r) for r in rows]

    def add_comment(self, aid: str, payload: dict) -> dict:
        asset = self.asset(aid)
        content = payload.get("content", "")
        if not isinstance(content, str) or not content.strip() or len(content) > 2000:
            raise ValueError("留话或讲解内容需为1至2000字")
        kind = payload.get("comment_kind", "设计讲解")
        if kind not in COMMENT_KINDS:
            raise ValueError("批注类型无效")
        page_id = payload.get("page_id", "") or ""
        if page_id and page_id not in {p["id"] for p in self.pages(aid)}:
            raise ValueError("批注关联的预览页无效")
        region_id = payload.get("region_id", "") or ""
        if not isinstance(region_id, str) or len(region_id) > 80:
            raise ValueError("关联区域标识无效")
        if region_id:
            ann_regions = {r.get("id") for r in json.loads(asset["annotation_json"] or "{}").get("regions", [])}
            if region_id not in ann_regions:
                raise ValueError("批注关联的区域不存在于当前文件")
        anchor_x = payload.get("anchor_x")
        anchor_y = payload.get("anchor_y")
        for coord in (anchor_x, anchor_y):
            if coord is not None and (not isinstance(coord, (int, float)) or isinstance(coord, bool) or not math.isfinite(coord) or not 0 <= coord <= 1):
                raise ValueError("批注坐标应在0至1之间")
        parent_id = payload.get("parent_id", "") or ""
        if parent_id:
            with self.connection() as db:
                if not db.execute("SELECT 1 FROM comments WHERE id=? AND asset_id=?", (parent_id, aid)).fetchone():
                    raise ValueError("回复的父批注不存在")
        author = payload.get("author", "本机工程师")
        if not isinstance(author, str) or len(author) > 100:
            raise ValueError("记录人无效")
        object_id = str(payload.get("object_id", "") or "").strip()[:80]
        record_id = str(payload.get("record_id", "") or "").strip()[:80]
        evidence_id = str(payload.get("evidence_id", "") or "").strip()[:80]
        cid = uid()
        stamp = now()
        with self.connection() as db:
            db.execute(
                "INSERT INTO comments(id,package_id,asset_id,page_id,region_id,anchor_x,anchor_y,comment_kind,content,status,parent_id,author,object_id,record_id,evidence_id,created,updated) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (cid, asset["package_id"], aid, page_id, region_id, anchor_x, anchor_y, kind, content.strip(), "open", parent_id, author or "本机工程师", object_id, record_id, evidence_id, stamp, stamp),
            )
            db.execute("UPDATE packages SET updated=? WHERE id=?", (stamp, asset["package_id"]))
            row = dict(db.execute("SELECT * FROM comments WHERE id=?", (cid,)).fetchone())
        self.event("新增留话讲解", asset["package_id"], aid, detail=kind)
        return row

    def update_comment(self, cid: str, payload: dict) -> dict:
        with self.connection() as db:
            old = db.execute("SELECT * FROM comments WHERE id=?", (cid,)).fetchone()
            if not old:
                raise KeyError("批注记录不存在")
            updates: dict[str, Any] = {"updated": now()}
            if "status" in payload:
                if payload["status"] not in {"open", "resolved"}:
                    raise ValueError("批注状态无效")
                updates["status"] = payload["status"]
            if "content" in payload:
                text = payload["content"]
                if not isinstance(text, str) or not text.strip() or len(text) > 2000:
                    raise ValueError("留话内容需为1至2000字")
                updates["content"] = text.strip()
            if "region_id" in payload:
                rid = str(payload["region_id"] or "")
                if len(rid) > 80:
                    raise ValueError("关联区域标识无效")
                updates["region_id"] = rid
                updates["anchor_status"] = "active"
                updates["deleted_region_label"] = ""
            if "page_id" in payload:
                updates["page_id"] = str(payload["page_id"] or "")
            if "anchor_x" in payload or "anchor_y" in payload:
                updates["anchor_x"] = payload.get("anchor_x")
                updates["anchor_y"] = payload.get("anchor_y")
            db.execute(f"UPDATE comments SET {','.join(k+'=?' for k in updates)} WHERE id=?", (*updates.values(), cid))
            row = dict(db.execute("SELECT * FROM comments WHERE id=?", (cid,)).fetchone())
        return row

    def delete_comment(self, cid: str) -> None:
        with self.connection() as db:
            row = db.execute("SELECT package_id, asset_id FROM comments WHERE id=?", (cid,)).fetchone()
            if not row:
                raise KeyError("批注记录不存在")
            db.execute("DELETE FROM comments WHERE id=? OR parent_id=?", (cid, cid))
            db.execute("UPDATE packages SET updated=? WHERE id=?", (now(), row["package_id"]))

    def events(self) -> list[dict]:
        with self.connection() as db:
            return [dict(r) for r in db.execute("SELECT e.*,p.name package_name FROM events e LEFT JOIN packages p ON p.id=e.package_id ORDER BY e.id DESC LIMIT 60")]

    def tags(self, pid: str) -> list[dict]:
        self.package(pid)
        with self.connection() as db:
            return [dict(r) for r in db.execute('SELECT id,name,group_name AS "group",color FROM tag_definitions WHERE package_id=? ORDER BY group_name,name', (pid,))]

    def save_tag(self, pid: str, payload: dict) -> dict:
        self.package(pid)
        names = validate_tags([payload.get("name")])
        group, color = payload.get("group", "自定义"), payload.get("color", "#198679")
        if not isinstance(group, str) or group not in TAG_GROUPS or not isinstance(color, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
            raise ValueError("标签分组或颜色无效")
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("SELECT id FROM tag_definitions WHERE package_id=? AND name=?", (pid, names[0])).fetchone()
            if not existing and db.execute("SELECT count(*) FROM tag_definitions WHERE package_id=?", (pid,)).fetchone()[0] >= 200:
                raise ValueError("资料包词库最多200项")
            tid = existing[0] if existing else uid()
            db.execute("INSERT INTO tag_definitions(id,package_id,name,group_name,color) VALUES(?,?,?,?,?) ON CONFLICT(package_id,name) DO UPDATE SET group_name=excluded.group_name,color=excluded.color", (tid, pid, names[0], group, color))
        return {"id": tid, "name": names[0], "group": group, "color": color}

    def delete_tag(self, pid: str, tid: str) -> None:
        self.package(pid)
        with self.connection() as db:
            if not db.execute("DELETE FROM tag_definitions WHERE id=? AND package_id=?", (tid, pid)).rowcount:
                raise KeyError("词库标签不存在")

    def batch_annotate(self, pid: str, payload: dict) -> list[str]:
        self.package(pid)
        items = payload.get("items")
        if not isinstance(items, list) or not 1 <= len(items) <= 200 or any(not isinstance(i, dict) or not isinstance(i.get("id"), str) or type(i.get("revision")) is not int for i in items):
            raise ValueError("请选择1至200个文件并提供修订号")
        if len({i["id"] for i in items}) != len(items):
            raise ValueError("批量文件标识重复")
        add, remove = validate_tags(payload.get("add_tags", [])), validate_tags(payload.get("remove_tags", []))
        if "stage" in payload and (not isinstance(payload["stage"], str) or len(payload["stage"]) > 120):
            raise ValueError("阶段名称无效")
        reset_checked = bool(payload.get("reset_checked", False))
        if not add and not remove and "stage" not in payload and not reset_checked:
            raise ValueError("请指定标签或阶段")
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            changes = []
            for item in items:
                old = db.execute("SELECT * FROM assets WHERE id=? AND package_id=?", (item["id"], pid)).fetchone()
                if not old:
                    raise ValueError("批量操作包含其他资料包或不存在的文件")
                if old["revision"] != item["revision"]:
                    raise Conflict("部分文件已被修改，整批未写入；请刷新后重试")
                data = json.loads(old["annotation_json"])
                fields = data.setdefault("fields", {})
                current = [t for t in fields.get("tags", []) if t not in remove]
                fields["tags"] = validate_tags(list(dict.fromkeys(current + add)))
                if "stage" in payload:
                    fields["stage"] = payload["stage"]
                next_checked = False if reset_checked else bool(old["checked"])
                data["checked"] = next_checked
                pages = {r[0] for r in db.execute("SELECT id FROM pages WHERE asset_id=?", (old["id"],))}
                changes.append((old, validate_annotation(data, pages), next_checked))
            for old, data, next_checked in changes:
                db.execute("INSERT INTO events(package_id,asset_id,action,detail,created) VALUES(?,?,?,?,?)", (pid, old["id"], "批量标签与分类", json.dumps({"previous_revision": old["revision"], "previous": json.loads(old["annotation_json"])}, ensure_ascii=False), now()))
                db.execute("UPDATE assets SET annotation_json=?,revision=revision+1,checked=?,updated=? WHERE id=?", (json.dumps(data, ensure_ascii=False), int(next_checked), now(), old["id"]))
            db.execute("UPDATE packages SET updated=? WHERE id=?", (now(), pid))
        return [item["id"] for item in items]
