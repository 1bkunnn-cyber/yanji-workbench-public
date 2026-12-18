"""Validate precise citations against the original file or its local rendition."""
import hashlib
import json
import re
import struct
from pathlib import Path

from g2_domain import Problem, require


def glb_nodes(path):
    def safe(obj):
        require("uri" not in obj and "extensions" not in obj, "UNSUPPORTED")
        return obj

    try:
        size = path.stat().st_size
        require(size <= 64 << 20, "LIMIT")
        with path.open("rb") as stream:
            magic, version, total, n, tag = struct.unpack("<4sIII4s", stream.read(20))
            require((magic, version, total, tag) == (b"glTF", 2, size, b"JSON"))
            require(0 < n <= size - 28 and n % 4 == 0)
            meta = json.loads(stream.read(n).decode("utf8"), object_hook=safe)
            length, tag = struct.unpack("<I4s", stream.read(8))
            require(tag == b"BIN\x00" and length + n + 28 == size and length % 4 == 0)
        require(meta["asset"]["version"] == "2.0" and not meta.get("extensionsUsed")
                and not meta.get("extensionsRequired"))
        require(len(meta["buffers"]) == 1 and 0 < meta["buffers"][0]["byteLength"] <= length)
        require(isinstance(meta["nodes"], list) and len(meta["nodes"]) <= 10000)
        for a in meta.get("accessors", []):
            require(type(a["count"]) is int and 0 < a["count"] <= 2000000)
        for image in meta.get("images", []):
            require(type(image["bufferView"]) is int and image["mimeType"] in ("image/png", "image/jpeg"))
        # The Three.js picker also exposes assembly parents with a visible mesh descendant.
        nodes = meta["nodes"]
        scene = meta.get("scene", 0)
        require(type(scene) is int and 0 <= scene < len(meta["scenes"]))
        stack = [(idx, None) for idx in meta["scenes"][scene]["nodes"]]
        parents, visible = {}, set()
        while stack:
            idx, parent = stack.pop()
            require(type(idx) is int and 0 <= idx < len(nodes) and idx not in parents)
            parents[idx] = parent
            node = nodes[idx]
            stack.extend((child, idx) for child in node.get("children", []))
            if "mesh" in node:
                mesh = node["mesh"]
                require(type(mesh) is int and 0 <= mesh < len(meta["meshes"]))
                require(meta["meshes"][mesh]["primitives"])
                while idx is not None and idx not in visible:
                    visible.add(idx)
                    idx = parents[idx]
        require(visible, "INVALID", "模型没有可定位的几何节点")
        return visible
    except (KeyError, AttributeError, ValueError, TypeError, IndexError, struct.error, RecursionError) as exc:
        raise Problem("INVALID", "模型结构无法核对") from exc


def render(service, source, label):
    is_model = Path(label).suffix.lower() in (".obj", ".stl")
    if is_model:
        from g3_model import preview
    else:
        from g3_office import preview
    with preview(source, label, service.temp) as path:
        nodes = glb_nodes(path) if is_model else None
        data = path.read_bytes()
    service.auth()
    with service.lock:
        digest = ("glb-sha256:" if is_model else "pdf-sha256:") + hashlib.sha256(data).hexdigest()
        service.renditions[(source.name, Path(label).suffix.lower())] = (digest, nodes)
    return data


_MEDIA = {
    "page": (".pdf", ".docx", ".pptx"),
    "model": (".glb", ".obj", ".stl"),
    "image": (".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"),
    "text": (".txt", ".md"),
    "sheet": (".csv", ".xlsx"),
}


def validate(service, doc, entries):
    checked = {}
    assets = {a["asset_id"]: a for a in doc["assets"]}
    for entry in entries:
        loc = entry["locator"]
        kind = loc["type"]
        if kind == "file":
            continue
        aid = entry["asset_id"]
        require(isinstance(aid, str) and aid in assets, "INVALID", "资料不存在")
        asset = assets[aid]
        suffix = Path(asset["label"]).suffix.lower()
        # PDF.js checks page bounds in the viewer. A file-level citation is
        # always available when a precise preview format is unsupported.
        require(isinstance(kind, str) and suffix in _MEDIA.get(kind, ()),
                "INVALID", "位置与资料格式不符，请重新定位或选择整件")
        if kind not in ("model", "page"):
            continue
        derived = suffix in (".docx", ".pptx", ".obj", ".stl")
        if derived:
            key = (asset["sha256"], suffix)
            if key not in service.renditions:
                render(service, *service.asset(doc["project_id"], aid))
            digest, nodes = service.renditions[key]
            require(digest == loc.get("rendition"), "STALE", "派生版本变化，请重新定位")
            require((nodes is not None) == (loc["type"] == "model"))
            checked[aid] = nodes
        else:
            require("rendition" not in loc)
        if loc["type"] == "model":
            require(re.fullmatch(r"node-(0|[1-9][0-9]{0,3})", loc["node"]))
            if aid not in checked:
                checked[aid] = glb_nodes(service.asset(doc["project_id"], aid)[0])
            idx = int(loc["node"][5:])
            require(idx in checked[aid], "INVALID", "模型节点无对应网格")
