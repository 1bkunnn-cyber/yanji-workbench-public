"""M0 T04 export archive generation and HTTP download reliability tests."""
from __future__ import annotations

import io
import json
import zipfile

from conftest import create_pkg, png, upload_bytes


def test_export_returns_complete_zip_with_content_length_and_sequential_downloads(client):
    pid = create_pkg(client)
    for idx in range(3):
        aid = upload_bytes(client, pid, f"img-{idx}.png", png((10 * idx + 1, 20, 30)))["id"]
        client.put(f"/api/assets/{aid}/annotation", json={"revision": 0, "fields": {"part": f"部件{idx}"}})

    for query in ["originals=1", "originals=0", "current_only=1&originals=1"]:
        res = client.get(f"/api/packages/{pid}/export?{query}")
        assert res.status_code == 200
        assert res.content_length and res.content_length == len(res.data)
        with zipfile.ZipFile(io.BytesIO(res.data)) as z:
            manifest = json.loads(z.read("manifest.json"))
            assert manifest["file_count"] == 3
            assert len(z.read("records.jsonl").decode().splitlines()) == 3
