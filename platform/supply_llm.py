"""Opt-in local / private LLM candidate pre-extraction (zero external deps, offline by default)."""
from __future__ import annotations

import json
import os
import re
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from supply_rules import RECORD_KINDS

DEFAULT_LLM_CONFIG = {
    "enabled": False,
    "provider": "openai_compatible",  # 'openai_compatible' | 'ollama'
    "endpoint": "http://127.0.0.1:11434/v1/chat/completions",
    "model": "qwen2.5:7b",
    "api_key": "",
    "timeout_sec": 30,
}

SYSTEM_PROMPT = """你是工业设计与工艺工程数据预抽取助手。请从提供的资料文本中抽取结构化候选条目，只输出严格 JSON 数组，不要输出任何额外解释。
每条对象格式：
{
  "object_name": "部件或对象名称（如：门板、把手、搁架、整机）",
  "record_kind": "property | manufacturing_constraint | engineering_verification | design_intent | requirement | review_finding",
  "quote": "原文依据短句（不超过150字）",
  "content": {
    "materials": ["材料名"],
    "processes": ["工艺名"],
    "color_name": "",
    "color_code": "",
    "params": [{"name": "壁厚", "value": "1.5", "unit": "mm", "condition": ""}],
    "constraint_category": "",
    "condition": "",
    "limit_spec": "",
    "mitigation": "",
    "stage": "",
    "verdict": "",
    "summary": "简明摘要"
  }
}
要求：只抽取原文明确出现的事实，严禁编造数值；最多返回12条。"""


def merge_llm_config(stored: dict[str, Any] | None) -> dict[str, Any]:
    cfg = dict(DEFAULT_LLM_CONFIG)
    if os.environ.get("YANJI_LLM_ENDPOINT"):
        cfg["endpoint"] = os.environ["YANJI_LLM_ENDPOINT"].strip()
        cfg["enabled"] = True
    if os.environ.get("YANJI_LLM_MODEL"):
        cfg["model"] = os.environ["YANJI_LLM_MODEL"].strip()
    if os.environ.get("YANJI_LLM_PROVIDER") in {"openai_compatible", "ollama"}:
        cfg["provider"] = os.environ["YANJI_LLM_PROVIDER"].strip()
    if os.environ.get("YANJI_LLM_API_KEY"):
        cfg["api_key"] = os.environ["YANJI_LLM_API_KEY"].strip()
    if isinstance(stored, dict):
        for k in ("enabled", "provider", "endpoint", "model", "api_key", "timeout_sec"):
            if k in stored and stored[k] is not None:
                cfg[k] = stored[k]
    cfg["enabled"] = bool(cfg["enabled"])
    cfg["provider"] = cfg["provider"] if cfg["provider"] in {"openai_compatible", "ollama"} else "openai_compatible"
    cfg["endpoint"] = str(cfg["endpoint"] or "").strip()
    cfg["model"] = str(cfg["model"] or "").strip()
    cfg["api_key"] = str(cfg["api_key"] or "").strip()
    cfg["timeout_sec"] = max(5, min(120, int(cfg.get("timeout_sec") or 30)))
    return cfg


def public_llm_config(cfg: dict[str, Any]) -> dict[str, Any]:
    return {
        "enabled": bool(cfg.get("enabled")),
        "provider": cfg.get("provider", "openai_compatible"),
        "endpoint": cfg.get("endpoint", ""),
        "model": cfg.get("model", ""),
        "timeout_sec": int(cfg.get("timeout_sec") or 30),
        "api_key_configured": bool(cfg.get("api_key")),
    }


def _default_transport(url: str, headers: dict[str, str], body: dict[str, Any], timeout: int) -> dict[str, Any]:
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = Request(url, data=data, headers=headers, method="POST")
    try:
        with urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return json.loads(raw)
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:200]
        raise RuntimeError(f"模型接口返回 HTTP {exc.code}：{detail}") from exc
    except URLError as exc:
        raise RuntimeError(f"无法连接本地/私有模型服务：{exc.reason}") from exc


def _call_chat(cfg: dict[str, Any], user_prompt: str, max_tokens: int = 1200,
               transport: Callable[[str, dict[str, str], dict[str, Any], int], dict[str, Any]] | None = None) -> str:
    if not cfg.get("endpoint") or not cfg.get("model"):
        raise ValueError("请先配置模型服务地址（endpoint）和模型名称（model）")
    fn = transport or _default_transport
    headers = {"Content-Type": "application/json"}
    if cfg.get("api_key"):
        headers["Authorization"] = f"Bearer {cfg['api_key']}"
    if cfg["provider"] == "ollama":
        body = {
            "model": cfg["model"],
            "stream": False,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
        }
        data = fn(cfg["endpoint"], headers, body, int(cfg.get("timeout_sec") or 30))
        return str((data.get("message") or {}).get("content") or data.get("response") or "")
    body = {
        "model": cfg["model"],
        "temperature": 0.1,
        "max_tokens": max_tokens,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
    }
    data = fn(cfg["endpoint"], headers, body, int(cfg.get("timeout_sec") or 30))
    choices = data.get("choices") or []
    if not choices:
        return ""
    return str(((choices[0] or {}).get("message") or {}).get("content") or "")


def test_llm_connection(cfg: dict[str, Any],
                        transport: Callable[[str, dict[str, str], dict[str, Any], int], dict[str, Any]] | None = None) -> dict[str, Any]:
    reply = _call_chat(cfg, '请只返回空数组 []', max_tokens=16, transport=transport)
    return {"ok": True, "model": cfg.get("model", ""), "reply_preview": reply.strip()[:80]}


def parse_llm_items(raw_text: str) -> list[dict[str, Any]]:
    text = (raw_text or "").strip()
    if not text:
        return []
    fenced = re.search(r"```(?:json)?\s*([\s\S]*?)```", text, re.IGNORECASE)
    if fenced:
        text = fenced.group(1).strip()
    start = text.find("[")
    end = text.rfind("]")
    if start >= 0 and end > start:
        text = text[start:end + 1]
    parsed = json.loads(text)
    if isinstance(parsed, dict) and isinstance(parsed.get("items"), list):
        parsed = parsed["items"]
    if not isinstance(parsed, list):
        raise ValueError("模型未返回 JSON 数组")
    clean: list[dict[str, Any]] = []
    for raw in parsed[:20]:
        if not isinstance(raw, dict):
            continue
        kind = str(raw.get("record_kind", "property") or "property").strip()
        if kind not in RECORD_KINDS or kind == "legacy":
            kind = "property"
        content = raw.get("content")
        if not isinstance(content, dict) or not any(v not in (None, "", [], {}) for v in content.values()):
            continue
        clean.append({
            "object_name": str(raw.get("object_name", "") or "").strip()[:120],
            "record_kind": kind,
            "quote": str(raw.get("quote", "") or "").strip()[:300],
            "content": content,
        })
    return clean


def build_asset_excerpt(asset: dict[str, Any], max_chars: int = 5000) -> str:
    parts = [f"文件名：{asset.get('filename', '')}", f"路径：{asset.get('relative_path', '')}"]
    text = str(asset.get("text") or "").strip()
    if text:
        parts.append("提取文本：\n" + text[:max_chars])
    else:
        raw_tables = asset.get("table_data_json")
        if raw_tables:
            try:
                sheets = json.loads(raw_tables)
                lines = []
                for s in sheets[:2]:
                    hdr = s.get("headers") or []
                    lines.append(f"工作表 {s.get('name', '')}: " + " | ".join(hdr))
                    for row in (s.get("rows") or [])[:25]:
                        lines.append(" | ".join(str(x or "") for x in row))
                parts.append("表格摘录：\n" + "\n".join(lines)[:max_chars])
            except Exception:
                pass
    return "\n\n".join(parts)


def extract_candidates_via_llm(
    asset: dict[str, Any],
    cfg: dict[str, Any],
    transport: Callable[[str, dict[str, str], dict[str, Any], int], dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    if not cfg.get("enabled"):
        raise ValueError("本地/私有模型预抽取默认处于关闭状态，请先在模型设置中启用并配置端点")
    excerpt = build_asset_excerpt(asset)
    if len(excerpt.strip()) < 20:
        raise ValueError("该文件暂无足够的可提取文本或表格内容供模型预抽取")
    raw = _call_chat(cfg, excerpt, max_tokens=1600, transport=transport)
    return parse_llm_items(raw)
