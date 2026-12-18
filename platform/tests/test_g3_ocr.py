import base64
import os
from pathlib import Path
import struct
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from g2_domain import Problem
import g3_ocr


def body(width=80, height=50):
    raw = b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR" + struct.pack(">II", width, height) + bytes(20)
    return {"png": base64.b64encode(raw).decode()}


@pytest.mark.parametrize("payload", [{}, {"png":"!"}, {"png":"AAAA"}, body(0), body(5000), body(2000,1500)])
def test_bad_input(payload):
    with pytest.raises(Problem) as err:
        g3_ocr.recognize(payload)
    assert err.value.code in ("LIMIT", "INVALID")


def test_missing_runtime_and_timeout(monkeypatch):
    monkeypatch.delenv("YANJI_OCR_PYTHON", raising=False)
    with pytest.raises(Problem) as err:
        g3_ocr.recognize(body())
    assert err.value.code == "UNSUPPORTED"
    monkeypatch.setenv("YANJI_OCR_PYTHON", sys.executable)
    def timeout(*args, **kw):
        raise subprocess.TimeoutExpired("ocr", 45)
    monkeypatch.setattr(subprocess, "run", timeout)
    with pytest.raises(Problem) as err:
        g3_ocr.recognize(body())
    assert err.value.code == "LIMIT"
    assert not g3_ocr._LOCK.locked()


@pytest.mark.skipif(not os.getenv("YANJI_OCR_PYTHON"), reason="optional offline OCR runtime")
def test_rapidocr():
    code = """import io,base64
from PIL import Image, ImageDraw, ImageFont
im=Image.new("RGB",(550,140),"white")
ImageDraw.Draw(im).text((30,10),"12345",font=ImageFont.truetype("arial.ttf",88),fill="black")
out=io.BytesIO()
im.save(out,"PNG")
print(base64.b64encode(out.getvalue()).decode())
"""
    encoded = subprocess.check_output([os.environ["YANJI_OCR_PYTHON"], "-I", "-B", "-c", code])
    lines = g3_ocr.recognize(dict(png=encoded.strip().decode()))["lines"]
    assert lines and lines[0]["text"] == "12345" and 0 <= lines[0]["score"] <= 1
