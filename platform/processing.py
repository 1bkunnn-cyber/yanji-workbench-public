"""Local, bounded preview/text extraction. Suggestions never mutate human fields."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import re
import shutil
import struct
import subprocess
import tempfile
import threading
import zipfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from xml.etree import ElementTree as ET

from PIL import Image, ImageOps

from storage import Store, relative_name

Image.MAX_IMAGE_PIXELS = 60_000_000
STAGES = {"1": "设计输入", "2": "项目立项", "3": "项目企划", "4": "概念草图", "5": "方案效果图", "6": "三维模型", "7": "评审记录", "8": "项目移交", "9": "项目变更"}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff", ".gif"}
WEB_3D_EXT = {".glb", ".gltf", ".stl", ".obj", ".fbx", ".dae", ".ply", ".off", ".3ds", ".3mf", ".amf", ".wrl"}
OFFICE_CONVERT_EXT = {".doc", ".docx", ".ppt", ".pptx", ".rtf", ".odt"}
OFFICE_MAX_MEMBER = 50_000_000
OFFICE_MAX_TOTAL = 200_000_000
ZIP_MAX_FILES = 300
ZIP_MAX_MEMBER = 128_000_000
ZIP_MAX_TOTAL = 300_000_000
BLEND_MAX_BYTES = 256_000_000
_BLEND_BLOCK = struct.Struct("<4sIQQQ")


def build_table_sheet(
    name: str,
    raw_rows: list[list[str]],
    header_row: int = 0,
    sheet_id: str = "",
    raw_row_indices: list[int] | None = None,
) -> dict:
    sid = sheet_id or name or "sheet-0"
    if raw_row_indices is not None and len(raw_row_indices) == len(raw_rows):
        non_empty_pairs = [(raw_row_indices[i], r) for i, r in enumerate(raw_rows) if any(str(c).strip() for c in r)]
    else:
        non_empty_pairs = [(i, r) for i, r in enumerate(raw_rows) if any(str(c).strip() for c in r)]
    if not non_empty_pairs:
        return {"sheet_id": sid, "name": name, "raw_rows": [], "raw_row_indices": [], "header_row": 0, "preamble_rows": [], "headers": [], "rows": []}
    used_cols = max((max((i + 1 for i, c in enumerate(r) if str(c).strip()), default=0) for _, r in non_empty_pairs), default=1)
    kept_indices = [pair[0] for pair in non_empty_pairs]
    trimmed = [[str(c) if c is not None else "" for c in pair[1][:used_cols]] for pair in non_empty_pairs]
    idx = max(0, min(header_row, len(trimmed) - 1))
    preamble = trimmed[:idx]
    raw_headers = trimmed[idx]
    headers = [h.strip() or f"列{i + 1}" for i, h in enumerate(raw_headers)]
    body_rows = trimmed[idx + 1:]
    return {
        "sheet_id": sid,
        "name": name,
        "raw_rows": trimmed,
        "raw_row_indices": kept_indices,
        "header_row": idx,
        "preamble_rows": preamble,
        "headers": headers,
        "rows": body_rows,
    }


def check_office_archive(source: Path) -> None:
    with zipfile.ZipFile(source) as archive:
        members = archive.infolist()
        if len(members) > 10_000 or sum(v.file_size for v in members) > OFFICE_MAX_TOTAL or any(v.file_size > OFFICE_MAX_MEMBER for v in members):
            raise ValueError("Office展开大小超过限制")


def classify(path: str) -> tuple[str, str]:
    ext = Path(path).suffix.lower()
    stage = next((value for key, value in STAGES.items() if path.startswith((key + "、", key + ".", key + "_"))), "")
    if ext in IMAGE_EXT:
        kind = "图片"
    elif ext in {".pdf", ".doc", ".docx", ".ppt", ".pptx", ".odt", ".rtf"}:
        kind = "文档"
    elif ext in {".csv", ".tsv", ".xls", ".xlsx"}:
        kind = "表格"
    elif ext in {".blend", ".step", ".stp", ".iges", ".igs", ".stl", ".obj", ".fbx", ".glb", ".dwg"}:
        kind = "模型"
    elif ext in {".mp4", ".mov", ".avi", ".mp3", ".wav", ".m4a"}:
        kind = "音视频"
    elif ext in {".zip", ".rar", ".7z"}:
        kind = "压缩包"
    elif ext in {".txt", ".md", ".json", ".jsonl", ".html", ".xml", ".log"}:
        kind = "文本"
    else:
        kind = "其他"
    return kind, stage


def suggest(text: str, path: str, stage: str, source: str = "原文词条匹配") -> dict:
    result = {}
    def put(key: str, value: str, basis: str = source) -> None:
        if value:
            result[key] = {"value": value, "source": basis, "status": "待确认"}
    put("stage", stage, "来源目录线索")
    for term in ("预涂钢板", "不锈钢", "涂层钢板", "柔性 PVC", "柔性PVC", "铝型材", "透光 PC", "ABS", "玻璃", "金属板"):
        if term in text:
            put("material", term)
            break
    for term in ("注塑成型", "挤出成型", "竖向拉丝", "覆膜", "喷涂", "丝印", "镀膜", "注塑", "挤出"):
        if term in text:
            put("process", term)
            break
    for term in ("哑光", "高光", "金属质感", "透明", "拉丝纹理"):
        if term in text:
            put("appearance", term)
            break
    for term in ("正视", "侧视", "斜侧", "特写", "展开"):
        if term in Path(path).name:
            put("view", term, "文件名称线索")
            break
    for term in ("门封条", "门面板", "门板", "瓶座", "搁架", "把手", "灯罩", "显示面板"):
        if term in Path(path).stem:
            put("part", term, "文件名称线索")
            break
    if "展示设定" in text:
        put("nature", "展示设定（文档含此限定，需检查适用对象）")
    elif "参考" in Path(path).stem:
        put("nature", "参考资料", "文件名称线索")
    return result


_MATERIAL_TERMS = ("预涂钢板", "不锈钢", "涂层钢板", "柔性 PVC", "柔性PVC", "铝型材", "透光 PC", "ABS", "微晶玻璃", "玻璃", "金属板")
_PROCESS_TERMS = ("注塑成型", "挤出成型", "竖向拉丝", "覆膜", "喷涂", "丝印", "镀膜", "倒角", "注塑", "挤出")


def _match_terms(text: str, terms: tuple[str, ...]) -> list[str]:
    found: list[str] = []
    for t in terms:
        if t in text and not any(t in prev for prev in found):
            found.append(t)
    return found


def extract_supply_candidates(asset: dict, text: str, table_data: list[dict]) -> list[dict]:
    """Extract provenance-grouped candidates without cross-combining rows or mutating human records."""
    items: list[dict] = []
    if table_data:
        for si, sheet in enumerate(table_data):
            sid = sheet.get("sheet_id") or f"sheet-{si}"
            headers = sheet.get("headers") or []
            raw_indices = sheet.get("raw_row_indices") or []
            h_row = int(sheet.get("header_row") or 0)
            h_orig = raw_indices[h_row] if h_row < len(raw_indices) else h_row
            for ri, row in enumerate(sheet.get("rows") or []):
                joined = " ".join(str(c) for c in row if c)
                if not joined.strip():
                    continue
                trimmed_idx = h_row + 1 + ri
                orig_idx = raw_indices[trimmed_idx] if trimmed_idx < len(raw_indices) else trimmed_idx
                row_mats = _match_terms(joined, _MATERIAL_TERMS)
                row_procs = _match_terms(joined, _PROCESS_TERMS)
                part_clue = str(row[0]).strip() if row else ""
                if row_mats or row_procs or part_clue:
                    content = {}
                    if part_clue:
                        content["object_clue"] = part_clue
                    if row_mats:
                        content["materials"] = row_mats
                    if row_procs:
                        content["processes"] = row_procs
                    quote_parts = [f"{headers[ci]}:{row[ci]}" for ci in range(min(len(headers), len(row))) if str(row[ci]).strip()]
                    items.append({
                        "seed": f"{asset['id']}:tbl:{sid}:{orig_idx}",
                        "proposed_kind": "property",
                        "proposed_content": content,
                        "locator_kind": "table_row",
                        "locator": {"sheet_id": sid, "sheet_name": sheet.get("name", sid), "raw_row_index": orig_idx, "header_row_index": h_orig, "columns": headers},
                        "quote": "；".join(quote_parts)[:400],
                        "extraction_method": "table_row_rule",
                    })
        return items

    if text and text.strip():
        for li, line in enumerate(text.splitlines()[:80]):
            sline = line.strip()
            if len(sline) < 3:
                continue
            mats = _match_terms(sline, _MATERIAL_TERMS)
            procs = _match_terms(sline, _PROCESS_TERMS)
            if mats or procs:
                items.append({
                    "seed": f"{asset['id']}:txt:{li}",
                    "proposed_kind": "property",
                    "proposed_content": {**({"materials": mats} if mats else {}), **({"processes": procs} if procs else {}), "note": sline[:200]},
                    "locator_kind": "text",
                    "locator": {"line": li + 1},
                    "quote": sline[:400],
                    "extraction_method": "text_line_rule",
                })
    return items[:60]


def save_image(data: bytes | Path, destination: Path) -> tuple[int, int]:
    with Image.open(io.BytesIO(data) if isinstance(data, bytes) else data) as image:
        image = ImageOps.exif_transpose(image)
        image.thumbnail((1800, 1800))
        if image.mode in ("RGBA", "LA", "P"):
            rgba = image.convert("RGBA")
            rgb = Image.new("RGB", rgba.size, "white")
            rgb.paste(rgba, mask=rgba.getchannel("A"))
            image = rgb
        else:
            image = image.convert("RGB")
        image.save(destination, "JPEG", quality=88)
        return image.size


def local_ocr(path: Path) -> str:
    script = Path(__file__).with_name("scripts") / "ocr_image.ps1"
    if os.name != "nt" or not script.exists():
        return ""
    run = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(script), "-ImagePath", str(path.resolve())], capture_output=True, encoding="utf-8", errors="replace", timeout=25, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if run.returncode:
        return ""
    data = json.loads(run.stdout.strip().lstrip("\ufeff"))
    return str(data.get("text", ""))[:20000]


def ocr_crop(image_path: Path, box: dict) -> str:
    with Image.open(image_path) as image:
        w, h = image.size
        x = max(0.0, min(1.0, float(box.get("x", 0))))
        y = max(0.0, min(1.0, float(box.get("y", 0))))
        bw = max(0.01, min(1.0 - x, float(box.get("width", 0))))
        bh = max(0.01, min(1.0 - y, float(box.get("height", 0))))
        crop = image.crop((int(x * w), int(y * h), max(int((x + bw) * w), int(x * w) + 2), max(int((y + bh) * h), int(y * h) + 2)))
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
            tmp_path = Path(tmp.name)
        try:
            crop.save(tmp_path, "PNG")
            return local_ocr(tmp_path)
        finally:
            tmp_path.unlink(missing_ok=True)


def _find_soffice() -> str | None:
    found = shutil.which("soffice") or shutil.which("libreoffice")
    if found:
        return found
    if os.name == "nt":
        for candidate in (
            Path(r"C:\Program Files\LibreOffice\program\soffice.exe"),
            Path(r"C:\Program Files (x86)\LibreOffice\program\soffice.exe"),
        ):
            if candidate.is_file():
                return str(candidate)
    return None


def convert_office_to_pdf(source: Path, ext: str, work_dir: Path) -> Path | None:
    if ext not in OFFICE_CONVERT_EXT:
        return None
    staged = work_dir / f"source{ext}"
    shutil.copy2(source, staged)
    out_pdf = work_dir / "source.pdf"
    soffice = _find_soffice()
    if soffice:
        try:
            run = subprocess.run([soffice, "--headless", "--convert-to", "pdf", "--outdir", str(work_dir), str(staged)], capture_output=True, timeout=45, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if run.returncode == 0 and out_pdf.is_file():
                return out_pdf
        except (OSError, subprocess.TimeoutExpired):
            pass
    if os.name != "nt":
        return None
    if ext in {".doc", ".docx", ".rtf", ".odt"}:
        ps = (
            "$ErrorActionPreference='Stop';"
            "$w = New-Object -ComObject Word.Application; $w.Visible=$false; $w.DisplayAlerts=0;"
            "$doc=$null;"
            "try { $doc = $w.Documents.Open($env:HAIER_IN, $false, $true); $doc.SaveAs2([ref]$env:HAIER_OUT, [ref]17); }"
            "finally { if($doc){$doc.Close($false)}; $w.Quit(); }"
        )
    elif ext in {".ppt", ".pptx"}:
        ps = (
            "$ErrorActionPreference='Stop';"
            "$p = New-Object -ComObject PowerPoint.Application;"
            "$pres=$null;"
            "try { $pres = $p.Presentations.Open($env:HAIER_IN, 1, 0, 0); $pres.SaveAs($env:HAIER_OUT, 32); }"
            "finally { if($pres){$pres.Close()}; $p.Quit(); }"
        )
    else:
        return None
    env = os.environ.copy()
    env["HAIER_IN"] = str(staged.resolve())
    env["HAIER_OUT"] = str(out_pdf.resolve())
    try:
        run = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps], env=env, capture_output=True, timeout=45, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if run.returncode == 0 and out_pdf.is_file():
            return out_pdf
    except (OSError, subprocess.TimeoutExpired):
        return None
    return None


def _read_blend_stream(stream, max_bytes: int = BLEND_MAX_BYTES) -> tuple[bytes, int]:
    """Read raw or zstd-compressed Blender stream up to max_bytes without truncating valid multi-frame blocks."""
    compressed = stream.read(4) == b"\x28\xb5\x2f\xfd"
    stream.seek(0)
    chunks = []
    total = 0
    if compressed:
        import zstandard

        with zstandard.ZstdDecompressor().stream_reader(stream, read_across_frames=True) as reader:
            while True:
                chunk = reader.read(8_388_608)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise ValueError("Blender 解压体积超过256MB上限，可粘贴截图补页")
                chunks.append(chunk)
    else:
        while True:
            chunk = stream.read(8_388_608)
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                raise ValueError("Blender 文件体积超过256MB上限，可粘贴截图补页")
            chunks.append(chunk)
    return b"".join(chunks), total


def inspect_blend(path: Path) -> dict:
    try:
        import zstandard  # noqa: F401
    except ImportError:
        return {"web_3d": False, "format": "blend", "hint": "缺少 zstandard 解析库，可粘贴截图补页"}
    with path.open("rb") as file:
        compressed = file.read(4) == b"\x28\xb5\x2f\xfd"
        file.seek(0)
        try:
            raw, _ = _read_blend_stream(file, BLEND_MAX_BYTES)
        except ValueError as err:
            return {"web_3d": False, "format": "blend", "hint": str(err)}
    header = raw[:17]
    match = re.fullmatch(rb"BLENDER17-01v(\d{4})", header)
    if not match:
        return {"web_3d": False, "format": "blend", "hint": "仅支持标准 Blender 64 位文件解析，可粘贴截图补页"}
    version = int(match[1])
    blocks = []
    offset = len(header)
    ended = False
    while offset + _BLEND_BLOCK.size <= len(raw):
        code, schema, address, size, count = _BLEND_BLOCK.unpack_from(raw, offset)
        start = offset + _BLEND_BLOCK.size
        offset = start + size
        code = code.rstrip(b"\0").decode("ascii", errors="replace")
        if not code.isalnum() or offset > len(raw):
            break
        blocks.append((code, schema, address, start, size, count))
        if code == "ENDB":
            ended = True
            break
    if not ended:
        return {"web_3d": False, "format": "blend", "hint": "Blender 文件块未完整结束，可粘贴截图补页"}
    dna_entries = [(b, s) for c, _, _, b, s, _ in blocks if c == "DNA1"]
    if not dna_entries:
        return {"web_3d": False, "format": "blend", "version": f"{version // 100}.{version % 100}"}
    dna_begin, dna_len = dna_entries[0]
    dna = raw[dna_begin:dna_begin + dna_len]
    if dna[:4] != b"SDNA":
        return {"web_3d": False, "format": "blend"}
    def read_strings(pos: int, tag: bytes) -> tuple[list[str], int]:
        if dna[pos:pos + 4] != tag:
            raise ValueError("SDNA invalid")
        length = struct.unpack_from("<I", dna, pos + 4)[0]
        pos += 8
        items = []
        for _ in range(length):
            end = dna.index(0, pos)
            items.append(dna[pos:end].decode("ascii", errors="replace"))
            pos = end + 1
        return items, (pos + 3) & ~3
    names, off = read_strings(4, b"NAME")
    types, off = read_strings(off, b"TYPE")
    lengths = struct.unpack_from(f"<{len(types)}H", dna, off + 4)
    off = (off + 4 + 2 * len(types) + 3) & ~3
    total = struct.unpack_from("<I", dna, off + 4)[0]
    off += 8
    structs = []
    for _ in range(total):
        type_index, count = struct.unpack_from("<HH", dna, off)
        off += 4
        pos = 0
        fields = {}
        for _ in range(count):
            type_id, name_id = struct.unpack_from("<HH", dna, off)
            off += 4
            name = names[name_id]
            width = 8 if "*" in name else lengths[type_id]
            if "(" not in name:
                for dim in re.findall(r"\[(\d+)\]", name):
                    width *= int(dim)
            fields[name] = (pos, width)
            pos += width
        structs.append((types[type_index], lengths[type_index], fields))
    id_fields = next(fields for n, _, fields in structs if n == "ID")
    name_offset, name_size = next(v for k, v in id_fields.items() if k.startswith("name["))
    objects, materials = [], []
    for code, schema, _, begin, length, count in blocks:
        if code not in {"OB", "MA"}:
            continue
        type_name, struct_size, _ = structs[schema]
        if count != 1 or length != struct_size:
            continue
        raw_name = raw[begin + name_offset:begin + name_offset + name_size].split(b"\0", 1)[0]
        label = raw_name[2:].decode("utf-8", errors="replace") if len(raw_name) > 2 else ""
        if code == "OB" and type_name == "Object" and label:
            objects.append(label)
        elif code == "MA" and type_name == "Material" and label:
            materials.append(label)
    return {
        "web_3d": False,
        "format": "blend",
        "version": f"{version // 100}.{version % 100}",
        "compression": "Zstandard" if compressed else "无",
        "decompressed_bytes": len(raw),
        "block_types": dict(Counter(c for c, *_ in blocks)),
        "objects": objects[:300],
        "materials": materials[:300],
        "mesh_object_count": len(objects),
        "hint": "已解析全部对象与材质清单；可粘贴本机 Blender 截图或导出 .glb/.obj/.stl 做三维预览",
    }


def extract_zip_entries(archive_stream: io.BytesIO | Path, prefix: str = "") -> list[tuple[str, bytes]]:
    entries: list[tuple[str, bytes]] = []
    total_size = 0
    with zipfile.ZipFile(archive_stream) as archive:
        infos = [i for i in archive.infolist() if not i.is_dir()]
        if len(infos) > ZIP_MAX_FILES:
            raise ValueError(f"压缩包内文件超过上限（最多{ZIP_MAX_FILES}个），请分批上传")
        for info in infos:
            if info.file_size > ZIP_MAX_MEMBER:
                raise ValueError("压缩包内存在超过128MB的单文件")
            total_size += info.file_size
            if total_size > ZIP_MAX_TOTAL:
                raise ValueError("压缩包展开总大小超过300MB限制")
            raw_name = info.filename
            if not (info.flag_bits & 0x800):
                try:
                    raw_name = raw_name.encode("cp437").decode("gb18030")
                except (UnicodeEncodeError, UnicodeDecodeError):
                    pass
            rel = relative_name((prefix.rstrip("/") + "/" if prefix else "") + raw_name)
            with archive.open(info, "r") as stream:
                data = stream.read(ZIP_MAX_MEMBER + 1)
                if len(data) > ZIP_MAX_MEMBER:
                    raise ValueError("压缩包展开内容超出单文件大小限制")
            entries.append((rel, data))
    return entries


class Processor:
    def __init__(self, store: Store, synchronous: bool = False, enable_ocr: bool = True, enable_office_convert: bool = True):
        self.store = store
        self.synchronous = synchronous
        self.enable_ocr = enable_ocr
        self.enable_office_convert = enable_office_convert
        self.pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="haier-extract")
        self.pending: set[str] = set()
        self.lock = threading.Lock()

    def submit(self, aid: str) -> None:
        with self.lock:
            if aid in self.pending:
                return
            self.pending.add(aid)
        self.store.processing_status(aid, "等待处理")
        if self.synchronous:
            self.process(aid)
        else:
            self.pool.submit(self.process, aid)

    def shutdown(self, wait: bool = False) -> None:
        self.pool.shutdown(wait=wait)

    def process(self, aid: str) -> None:
        try:
            self._process(aid)
        except Exception as exc:
            self.store.processing_status(aid, "处理受限", f"原件已保留；内容处理未完成：{type(exc).__name__}。可补说明或稍后重试。")
        finally:
            with self.lock:
                self.pending.discard(aid)

    def _process(self, aid: str) -> None:
        asset = self.store.asset(aid)
        source = Path(asset["storage_path"])
        self.store.processing_status(aid, "处理中")
        if not source.is_file() or hashlib.sha256(source.read_bytes()).hexdigest() != asset["sha256"]:
            raise ValueError("原件缺失或已改变，请重新导入新版本")
        directory = self.store.root / "previews" / aid
        directory.mkdir(exist_ok=True)
        pages = []
        text = ""
        table_data: list[dict] = []
        model_meta: dict = {}
        message = "原件已保留，可添加说明和下载"
        kind, stage = classify(asset["relative_path"])
        ext = asset["extension"]
        def add(data: bytes | Path, label: str, locator: str) -> None:
            target = directory / (hashlib.sha256(locator.encode()).hexdigest()[:16] + ".jpg")
            try:
                width, height = save_image(data, target)
                pages.append({"path": str(target), "label": label, "locator": locator, "width": width, "height": height})
            except (OSError, ValueError):
                pass
        def render_pdf(pdf_path: Path, locator_prefix: str = "PDF物理页") -> tuple[str, int]:
            import pymupdf
            with pymupdf.open(pdf_path) as doc:
                snippets = []
                for i in range(min(len(doc), 40)):
                    page = doc[i]
                    snippets.append(f"第{i+1}页\n" + page.get_text())
                    scale = min(1.7, 1500 / max(page.rect.width, page.rect.height))
                    add(page.get_pixmap(matrix=pymupdf.Matrix(scale, scale)).tobytes("png"), f"第 {i+1} 页", f"{locator_prefix} {i+1}")
                joined = "\n\n".join(snippets)
                if len(joined.strip()) < max(40, len(pages) * 10) and self.enable_ocr:
                    ocr = []
                    for preview in pages[:3]:
                        try:
                            value = local_ocr(Path(preview["path"]))
                            if value:
                                ocr.append(preview["label"] + " OCR候选\n" + value)
                        except (OSError, ValueError, subprocess.TimeoutExpired):
                            pass
                    joined += "\n" + "\n".join(ocr)
                return joined, len(doc)
        if ext in IMAGE_EXT:
            add(source, "原图预览", "整图")
            if self.enable_ocr and pages:
                try:
                    text = local_ocr(Path(pages[0]["path"]))
                except (OSError, ValueError, subprocess.TimeoutExpired):
                    text = ""
            message = "图片已生成预览；文字为本地OCR候选" if text else "图片已生成预览，可圈画和补充设计说明"
        elif ext == ".pdf":
            text, total_pages = render_pdf(source, "PDF物理页")
            message = f"已生成 {len(pages)}/{total_pages} 页预览；最多自动处理前40页"
        elif ext in OFFICE_CONVERT_EXT:
            converted = False
            if self.enable_office_convert:
                with tempfile.TemporaryDirectory(prefix="haier-office-") as tmp:
                    pdf_path = convert_office_to_pdf(source, ext, Path(tmp))
                    if pdf_path:
                        cached_pdf = directory / "document.pdf"
                        shutil.copy2(pdf_path, cached_pdf)
                        text, total_pages = render_pdf(cached_pdf, "Office转换页")
                        converted = bool(pages)
                        if converted:
                            message = f"已通过本机Office/转换器生成 {len(pages)}/{total_pages} 页整页预览，支持连续阅读与单页圈画"
                        else:
                            cached_pdf.unlink(missing_ok=True)
            if not converted and ext in {".docx", ".pptx"}:
                check_office_archive(source)
                with zipfile.ZipFile(source) as archive:
                    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main", "a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
                    if ext == ".docx":
                        root = ET.fromstring(archive.read("word/document.xml"))
                        text = "\n".join("".join(t.text or "" for t in p.findall(".//w:t", ns)) for p in root.findall(".//w:p", ns))
                    else:
                        names = sorted((n for n in archive.namelist() if n.startswith("ppt/slides/slide") and n.endswith(".xml")), key=lambda n: int(Path(n).stem[5:]))
                        sections = []
                        for name in names[:80]:
                            root = ET.fromstring(archive.read(name))
                            sections.append(f"幻灯片 {Path(name).stem[5:]}\n" + "\n".join(t.text or "" for t in root.findall(".//a:t", ns)))
                        text = "\n\n".join(sections)
                    prefix = "word/media/" if ext == ".docx" else "ppt/media/"
                    for name in [n for n in archive.namelist() if n.startswith(prefix) and Path(n).suffix.lower() in IMAGE_EXT][:60]:
                        add(archive.read(name), f"嵌图 {len(pages)+1}", f"Office媒体部件 {name}（非完整页面）")
                    message = "已提取原生文字和可读嵌图；嵌图不代表完整页面排版"
            elif not converted:
                message = "旧版Office原件已归档；可点“转为整页预览”或补充截图"
        elif ext == ".xlsx":
            check_office_archive(source)
            import openpyxl
            default_header = int(asset.get("table_header_row") or 0)
            sheet_headers = json.loads(asset.get("table_headers_json") or "{}")
            with source.open("rb") as source_stream, source.open("rb") as formula_stream:
                workbook = openpyxl.load_workbook(source_stream, read_only=True, data_only=True)
                formula_book = openpyxl.load_workbook(formula_stream, read_only=True, data_only=False)
                try:
                    sections = []
                    for si, sheet in enumerate(list(workbook)[:12]):
                        sheet_id = f"sheet-{si}"
                        raw_rows = [[str(v) if v is not None else "" for v in row] for row in sheet.iter_rows(max_row=200, max_col=30, values_only=True)]
                        formulas = {}
                        for ri, row in enumerate(formula_book.worksheets[si].iter_rows(max_row=200, max_col=30, values_only=True)):
                            for ci, value in enumerate(row):
                                if isinstance(value, str) and value.startswith("="):
                                    formulas[f"{ri}:{ci}"] = value
                                    # openpyxl does not evaluate formulas. Preserve the original expression
                                    # when Excel has not supplied a cached result, rather than silently blanking it.
                                    if ri < len(raw_rows) and ci < len(raw_rows[ri]) and raw_rows[ri][ci] == "":
                                        raw_rows[ri][ci] = value
                        rows = [" | ".join(r) for r in raw_rows]
                        sections.append(f"工作表：{sheet.title}\n" + "\n".join(rows))
                        hr = int(sheet_headers.get(sheet_id, sheet_headers.get(sheet.title, default_header)))
                        built = build_table_sheet(sheet.title, raw_rows, header_row=hr, sheet_id=sheet_id)
                        built["cell_formulas"] = formulas
                        if built["raw_rows"]:
                            table_data.append(built)
                    text = "\n\n".join(sections)
                finally:
                    workbook.close()
                    formula_book.close()
            message = "已提取工作表结构化表格与文本（支持任意行设为表头及按行映射对象）"
        elif ext in {".csv", ".tsv"}:
            data = source.read_bytes()[:1_000_000]
            for encoding in ("utf-8-sig", "gb18030", "utf-16"):
                try:
                    text = data.decode(encoding)
                    break
                except UnicodeError:
                    continue
            else:
                text = data.decode("utf-8", errors="replace")
            delimiter = "\t" if ext == ".tsv" else ","
            parsed_rows = list(csv.reader(io.StringIO(text), delimiter=delimiter))[:300]
            sheet_headers = json.loads(asset.get("table_headers_json") or "{}")
            header_row = int(sheet_headers.get("sheet-0", asset.get("table_header_row") or 0))
            built = build_table_sheet(Path(asset["filename"]).stem, [[c for c in r[:30]] for r in parsed_rows], header_row=header_row, sheet_id="sheet-0")
            if built["raw_rows"]:
                table_data.append(built)
            message = "已提取结构化表格与文本预览，支持任意行设为表头及按行映射对象"
        elif ext in WEB_3D_EXT:
            model_meta = {"web_3d": True, "format": ext.lstrip("."), "hint": "支持网页3D交互旋转，可拍摄当前视角存为可圈画页"}
            message = "支持网页3D交互旋转预览，可一键拍摄当前视角作为可圈画页"
        elif ext == ".blend":
            try:
                model_meta = inspect_blend(source)
            except Exception:
                model_meta = {"web_3d": False, "format": "blend", "hint": "可粘贴本机 Blender 截图作为可圈画页"}
            message = f"已解析 Blender 模型：{model_meta.get('mesh_object_count', 0)} 个对象；可结合截图补页标注"
        elif ext in {".step", ".stp", ".iges", ".igs", ".3dm", ".dwg"}:
            model_meta = {"web_3d": False, "format": ext.lstrip("."), "hint": "专有/CAD 格式支持一键粘贴本机截图或导出 .glb/.obj/.stl 在线预览"}
            message = "CAD/专有三维文件已归档；支持粘贴本机软件截图生成可圈画页"
        elif ext in {".txt", ".md", ".json", ".jsonl", ".xml", ".log", ".html"}:
            data = source.read_bytes()[:1_000_000]
            for encoding in ("utf-8-sig", "gb18030", "utf-16"):
                try:
                    text = data.decode(encoding)
                    break
                except UnicodeError:
                    continue
            else:
                text = data.decode("utf-8", errors="replace")
            message = "已提取文本预览，内容按纯文本显示"
        elif ext in {".zip", ".rar", ".7z"}:
            message = "压缩包原件已归档；ZIP支持在上传时选择“自动解包”展开内部文件"
        elif ext == ".xls":
            message = "旧版Excel原件已归档；可补充截图或另存为 .xlsx 以提取表格"
        self.store.processed(aid, text=text, suggestions=suggest(text, asset["relative_path"], stage), pages=pages, status="已整理" if pages or text or table_data or model_meta else "已归档", message=message, kind=kind, stage=stage, table_data=table_data, model_meta=model_meta)
