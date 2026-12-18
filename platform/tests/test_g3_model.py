import hashlib
from pathlib import Path
import struct
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from g2_domain import Problem
from g3_media import glb_nodes
from g3_model import blender_path, preview

OBJ = b"o Left\nv 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\no Right\nv 1 1 0\nf -3 -1 -2\n"
STL = bytes(80) + struct.pack("<I12fH", 1, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0)


@pytest.mark.parametrize("name,raw", [
    ("a.obj", b"mtllib elsewhere.mtl\n"+OBJ), ("a.obj", OBJ+b"call other.obj\n"),
    ("a.obj", OBJ+b"v nan 1 2\n"), ("a.obj", OBJ+b"f 9 2 3\n"),
    ("a.stl", STL[:-1]), ("a.stl", STL[:84]+struct.pack("<f", float("nan"))+STL[88:]),
    ("a.blend", OBJ)])
def test_reject_geometry(tmp_path, name, raw, monkeypatch):
    source = tmp_path / "object"
    source.write_bytes(raw)
    monkeypatch.setattr("g3_model.blender_path", lambda: pytest.fail("bad input reached Blender"))
    with pytest.raises(Problem), preview(source, name, tmp_path):
        pytest.fail("unexpected preview")
    assert list(tmp_path.iterdir()) == [source]


@pytest.mark.skipif(not blender_path(), reason="requires local Blender")
@pytest.mark.parametrize("name,raw,parts", [("示例.obj", OBJ, 2), ("sample.stl", STL, 1)])
def test_repeatable_blender_geometry(tmp_path, name, raw, parts):
    source = tmp_path / "object"
    source.write_bytes(raw)
    hashes = set()
    for _ in range(2):
        with preview(source, name, tmp_path) as model:
            assert len(glb_nodes(model)) == parts
            hashes.add(hashlib.sha256(model.read_bytes()).hexdigest())
        assert not model.exists() and source.read_bytes() == raw
    assert len(hashes) == 1
