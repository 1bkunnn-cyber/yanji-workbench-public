"""Optional local RapidOCR subprocess. No business state or image files."""
import base64
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import threading

_LOCK = threading.Lock()
MAX_BYTES = 4 << 20
MAX_PIXELS = 2_000_000


def _worker():
    if len(sys.argv) > 1:
        sys.path.insert(0, sys.argv[1])
    import io
    from PIL import Image
    from rapidocr_onnxruntime import RapidOCR
    payload = sys.stdin.buffer.read(MAX_BYTES + 1)
    with Image.open(io.BytesIO(payload), formats=["PNG"]) as im:
        if im.width * im.height > MAX_PIXELS or im.mode not in ("RGB", "RGBA") or im.is_animated:
            raise ValueError()
        im.verify()
    engine = RapidOCR(intra_op_num_threads=3, inter_op_num_threads=1)
    lines, _ = engine(payload)
    output = [dict(text=t[:2048], score=round(float(s), 4))
              for _, t, s in (lines or [])[:100] if t.strip() and 0 <= s <= 1]
    sys.stdout.buffer.write(json.dumps(output, allow_nan=False).encode("ascii"))


def recognize(body):
    from g2_domain import Problem, require

    require(type(body) is dict and set(body) == {"png"} and type(body["png"]) is str)
    require(len(body["png"]) <= 4 * ((MAX_BYTES + 2) // 3), "LIMIT")
    try:
        payload = base64.b64decode(body["png"], validate=True)
    except ValueError as exc:
        raise Problem("INVALID", "选区格式无效") from exc
    require(len(payload) > 32 and payload.startswith(b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR"))
    w, h = struct.unpack_from(">II", payload, 16)
    require(0 < w <= 4096 and 0 < h <= 4096 and w*h <= MAX_PIXELS and len(payload) <= MAX_BYTES, "LIMIT")
    python = Path(os.getenv("YANJI_OCR_PYTHON", ""))
    deps = os.getenv("YANJI_OCR_DEPS")
    require(python.is_absolute() and not str(python).startswith("\\\\") and python.is_file()
            and (not deps or (Path(deps).is_absolute() and not deps.startswith("\\\\") and Path(deps).is_dir())),
            "UNSUPPORTED", "未配置本机 OCR，可手动录入资料原值")
    if not _LOCK.acquire(blocking=False):
        raise Problem("BUSY", "另一处选区正在识别，请稍后重试")
    try:
        args = [str(python), "-I", "-B", str(Path(__file__).resolve())] + ([deps] if deps else [])
        result = subprocess.run(args, input=payload, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                timeout=45, check=True, cwd=python.parent,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return dict(engine="RapidOCR / ONNX Runtime", lines=json.loads(result.stdout))
    except subprocess.TimeoutExpired as exc:
        raise Problem("LIMIT", "识别超时，请缩小选区") from exc
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        raise Problem("UNSUPPORTED", "本机识别失败，请核对离线 OCR 环境或手动录入") from exc
    finally:
        _LOCK.release()


if __name__ == "__main__":
    _worker()
