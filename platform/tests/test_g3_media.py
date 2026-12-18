"""Bind precise evidence to source bytes across the offline handoff."""
from contextlib import contextmanager
import hashlib
import json
import struct

from test_g2_flow import pair, DELIVERY, TASK
from test_g3_office import sample
import g3_office


def model(extra=None):
    meta = dict(asset={"version": "2.0"}, scene=0, scenes=[dict(nodes=[0])],
                nodes=[dict(mesh=0)], buffers=[dict(byteLength=36)],
                bufferViews=[dict(buffer=0, byteLength=36)],
                accessors=[dict(bufferView=0, count=3, componentType=5126, type="VEC3",
                                min=[0, 0, 0], max=[1, 1, 0])],
                meshes=[dict(primitives=[dict(attributes=dict(POSITION=0))])])
    if extra:
        meta["buffers"][0].update(extra)
    raw = json.dumps(meta).encode()
    raw += b" " * (-len(raw) % 4)
    return (struct.pack("<4sIII4s", b"glTF", 2, 64 + len(raw), len(raw), b"JSON") + raw
            + struct.pack("<I4s9f", 36, b"BIN\0", 0, 0, 0, 1, 0, 0, 0, 1, 0))


def test_model_delivery_and_bad_node(pair):
    a, b = pair
    a.create()
    aid = a.upload("panel.glb", model())
    b.receive(a.issue(TASK))
    loc = dict(type="model", node="node-0", camera=[int(i % 5 == 0) for i in range(16)])
    bind = dict(asset_id=aid, locator=loc)
    b.change("records", 422, text="无此节点", locations=[dict(bind, locator=dict(loc, node="node-7"))])
    b.change("records", 201, text="隔板", locations=[bind])
    a.receive(b.issue(DELIVERY))
    assert a.read()["inbox"][0]["data"]["evidence"][0]["locator"] == loc


def test_reject_external_glb(tmp_path):
    from g3_media import glb_nodes
    from g2_domain import Problem
    import pytest
    path = tmp_path / "linked.glb"
    path.write_bytes(model({"uri": "linked.bin"}))
    with pytest.raises(Problem):
        glb_nodes(path)


def test_rendition_digest_and_inbox(pair, tmp_path, monkeypatch):
    pdf = b"%PDF-1.4\nsynthetic\n%%EOF"

    @contextmanager
    def convert(path, name, folder):
        out = folder / "preview.pdf"
        out.write_bytes(pdf)
        try:
            yield out
        finally:
            out.unlink()

    monkeypatch.setattr(g3_office, "preview", convert)
    a, b = pair
    a.create()
    aid = a.upload("sample.docx", sample(tmp_path).read_bytes())
    b.receive(a.issue(TASK))
    resp = b.client.get("/api/v07/" + b.path + "renditions/" + aid)
    assert resp.content == pdf and resp.headers["content-type"] == "application/pdf"
    loc = dict(type="page", page=1, rendition="pdf-sha256:" + hashlib.sha256(pdf).hexdigest())
    bind = dict(asset_id=aid, locator=loc)
    b.change("records", 409, text="摘要不同", locations=[dict(bind, locator=dict(loc, rendition="pdf-sha256:"+"0"*64))])
    b.change("records", 201, text="本页", locations=[bind])
    a.receive(b.issue(DELIVERY))
    entry = a.read()["inbox"][0]
    assert entry["data"]["evidence"][0]["locator"]["rendition"] == loc["rendition"]
    route = "/api/v07/" + a.path + "inbox/" + entry["receipt_id"] + "/renditions/" + aid
    assert a.client.get(route).content == pdf
