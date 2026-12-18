"""Shared isolated test client and upload helpers for V0.4 supply test suites."""
from __future__ import annotations

import io
import importlib.util
import sys
from pathlib import Path

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import create_app

# The legacy build pins a different openpyxl. G2 has a separate mandatory
# Windows job with --noconftest and its own dependency lock.
if importlib.util.find_spec("rfc8785") is None:
    collect_ignore_glob = ["test_g2*.py", "test_g3*.py", "test_g4*.py"]


@pytest.fixture
def client(tmp_path):
    app = create_app({"TESTING": True, "DATA_DIR": str(tmp_path / "data"), "SYNC_PROCESSING": True})
    c = app.test_client()
    token = c.get("/api/state").get_json()["csrf_token"]
    c.environ_base["HTTP_X_WORKSPACE_TOKEN"] = token
    yield c
    app.extensions["processor"].shutdown(wait=True)


def png(color=(30, 80, 120), size=(240, 180)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format="PNG")
    return buf.getvalue()


def create_pkg(client, name="V04测试资料包", **extra) -> str:
    payload = {"name": name, "brand": "海尔", "category": "冰箱", "source": "测试输入", **extra}
    return client.post("/api/packages", json=payload).get_json()["package"]["id"]


def upload_bytes(client, pid: str, filename: str = "sample.txt", content: bytes = b"ABS\n") -> dict:
    res = client.post(
        f"/api/packages/{pid}/files",
        data={"files": (io.BytesIO(content), filename), "paths": f'["{filename}"]'},
        content_type="multipart/form-data",
    )
    assert res.status_code == 201
    return res.get_json()["assets"][0]
