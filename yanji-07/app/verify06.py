"""两条离线识别管线共用原始 PNG，以原图坐标核对。"""
import io
import json
import math
from pathlib import Path
import subprocess
import sys
import threading
import unicodedata

ROOT = Path(__file__).resolve().parent
DOC = ROOT / "engines/docling/Scripts/python.exe"
_BUSY = threading.BoundedSemaphore(1)


def _run(python, script, data, timeout, label):
    try:
        proc = subprocess.run([str(python), "-B", "-X", "utf8", script],
                              cwd=ROOT, input=data, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, timeout=timeout,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if proc.returncode:
            raise ValueError()
        output = json.loads(proc.stdout)
        if (not isinstance(output, dict) or output.get("error")
                or not isinstance(output.get("engine"), str)
                or not output["engine"].strip() or not isinstance(output.get("lines"), list)):
            raise ValueError()
        return output
    except subprocess.TimeoutExpired:
        raise ValueError(f"{label} 识别超时，双路核验未完成。") from None
    except (OSError, ValueError):
        raise ValueError(f"{label} 未能返回有效结果，请检查本机运行环境。") from None


def _line(text, box):
    if not isinstance(text, str) or not text.strip() or len(box) != 4:
        raise ValueError()
    if not all(isinstance(v, (int, float)) and math.isfinite(v) for v in box):
        raise ValueError()
    l, t, r, b = (max(0., min(1., v)) for v in box)
    if l >= r or t >= b:
        raise ValueError()
    return text, (l, t, r, b)


def _touch(a, b):
    x, y, r, d = a
    u, v, s, h = b
    return (min(r, s)-max(x, u) >= .55 * min(r-x, s-u)
            and min(d, h)-max(y, v) >= .60 * min(d-y, h-v)
            and abs((y+d)-(v+h)) <= .85 * max(d-y, h-v))


def _norm(s):
    return "".join(unicodedata.normalize("NFKC", s).split())


def compare(primary, secondary):
    if not primary.get("lines") or not secondary.get("lines"):
        raise ValueError("至少一路未识别到正文，无法核验，请对照原图。")
    if max(len(primary["lines"]), len(secondary["lines"])) > 2000:
        raise ValueError("单页文本过多，请分区域核验。")
    try:
        a = [_line(item[0], item[1:5]) for item in primary["lines"]]
        b = [_line(item["text"], item["box"]) for item in secondary["lines"]]
        tables = secondary["tables"]
        if not isinstance(tables, list) or any(
            not isinstance(tab, list) or not tab or any(
                not isinstance(row, list) or not row or not all(isinstance(c, str) for c in row)
                for row in tab) for tab in tables):
            raise ValueError()
    except (ValueError, KeyError, IndexError, TypeError):
        raise ValueError("返回的行坐标或表格结构不完整，无法核验。") from None

    # 跨引擎重叠关系的连通分量，每个框只进入一个差异项。
    lines = a + b
    parent = list(range(len(lines)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, (_, left) in enumerate(a):
        for j, (_, right) in enumerate(b, len(a)):
            if _touch(left, right):
                parent[find(j)] = find(i)
    groups = {}
    for i in range(len(lines)):
        groups.setdefault(find(i), []).append(i)
    rows = []
    for ids in groups.values():
        boxes = [lines[i][1] for i in ids]
        box = [fn(s[k] for s in boxes) for k, fn in enumerate((min, min, max, max))]
        ids.sort(key=lambda i: lines[i][1][0])
        x = " ".join(lines[i][0] for i in ids if i < len(a))
        y = " ".join(lines[i][0] for i in ids if i >= len(a))
        state = "single" if not x or not y else "same" if _norm(x) == _norm(y) else "different"
        rows.append(dict(a=x, b=y, box=box, state=state))
    rows.sort(key=lambda row: (row["box"][1], row["box"][0]))
    return dict(engine=primary["engine"], secondary=secondary["engine"], rows=rows, tables=tables)


def verify(data: bytes):
    if not _BUSY.acquire(blocking=False):
        raise ValueError("已有一页正在核验，请稍后重试。")
    try:
        from PIL import Image
        try:
            if not isinstance(data, bytes) or len(data) > 32 * 1024**2:
                raise ValueError()
            with Image.open(io.BytesIO(data), formats=["PNG"]) as image:
                if image.width * image.height > 24000000 or image.is_animated:
                    raise ValueError()
                image.verify()
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
            raise ValueError("请提供完整单帧 PNG，最大 32 MiB、2400 万像素。") from None
        if not DOC.is_file():raise ValueError("尚未配置本地双路核验引擎，请使用快速识别或手动选区。")
        primary = _run(sys.executable, "verify06.py", data, 45, "RapidOCR")
        if not primary["lines"]:
            raise ValueError("RapidOCR 未识别到正文，无法核验。")
        secondary = _run(DOC, "docling06.py", data, 180, "Docling")
        return compare(primary, secondary)
    finally:
        _BUSY.release()


if __name__ == "__main__":
    import local
    sys.stdout.buffer.write(json.dumps(local.rapid15(sys.stdin.buffer.read())).encode("utf8"))
