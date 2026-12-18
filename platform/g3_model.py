"""Restricted geometry-only Blender preview. Originals stay immutable."""
from contextlib import contextmanager
import math
import os
from pathlib import Path
import re
import struct
import subprocess
import tempfile
import threading

from g2_domain import Problem, require
from g3_media import glb_nodes

_slot = threading.BoundedSemaphore(1)
_MAX_TRIANGLES = 500_000


def blender_path():
    configured = os.environ.get("YANJI_BLENDER")
    base = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Blender Foundation"
    paths = [Path(configured)] if configured else sorted(base.glob("Blender */blender.exe"), reverse=True)
    return next((p for p in paths if p.is_absolute() and p.name.lower() == "blender.exe" and p.is_file()), None)


def _finite(values):
    require(all(math.isfinite(v) and abs(v) <= 1e9 for v in values), "INVALID", "模型坐标超出范围")


def _obj(src, dst):
    """Write only typed geometry records, never forwarding source directives."""
    vertices = triangles = objects = 0
    with src.open("rb") as source, dst.open("w", encoding="utf8", newline="\n") as out:
        while line := source.readline(8193):
            require(len(line) <= 8192, "LIMIT")
            fields = line.split(b"#", 1)[0].decode("utf8").split()
            if not fields:
                continue
            key, *args = fields
            if key == "v":
                require(len(args) == 3)
                coords = list(map(float, args))
                _finite(coords)
                vertices += 1
                require(vertices <= 1_000_000, "LIMIT")
                print("v", *coords, file=out)
            elif key == "f":
                require(3 <= len(args) <= 64)
                triangles += len(args)-2
                require(triangles <= _MAX_TRIANGLES, "LIMIT")
                face = []
                for token in args:
                    require(re.fullmatch(r"-?[0-9]{1,8}(?:/(?:-?[0-9]{1,8})?(?:/-?[0-9]{1,8})?)?", token))
                    idx = int(token.split("/")[0])
                    idx = idx if idx >= 0 else vertices+idx+1
                    require(0 < idx <= vertices)
                    face.append(idx)
                require(len(set(face)) == len(face))
                print("f", *face, file=out)
            elif key == "o":
                objects += 1
                require(objects <= 1000, "LIMIT")
                name = re.sub(r"[^\w.-]", "_", "_".join(args))[:40]
                print("o", f"Part_{objects}_{name}", file=out)
            else:
                require(key in ("vn", "vt", "s", "g", "usemtl"), "UNSUPPORTED",
                        "只支持自包含几何 OBJ，请去除外部材质库和引用")
        require(triangles > 0)


def _stl(src, dst):
    with src.open("rb") as source, dst.open("wb") as out:
        header = source.read(84)
        require(len(header) == 84)
        count = struct.unpack_from("<I", header, 80)[0]
        require(0 < count <= _MAX_TRIANGLES and 84+count*50 == src.stat().st_size,
                "UNSUPPORTED", "仅支持完整二进制 STL，最多五十万三角面")
        out.write(bytes(80)+header[80:])
        for _ in range(count):
            record = source.read(50)
            _finite(struct.unpack("<12f", record[:48]))
            out.write(record[:48]+bytes(2))


@contextmanager
def preview(source_path, label, temp_root):
    ext = Path(label).suffix.lower()
    source = Path(source_path)
    require(ext in (".obj", ".stl"), "UNSUPPORTED")
    require(0 < source.stat().st_size <= 32 << 20, "LIMIT", "模型原件需在 32 MiB 以内")
    with _slot, tempfile.TemporaryDirectory(dir=temp_root) as tmp:
        folder = Path(tmp).resolve()
        src, dst = folder/("source"+ext), folder/"preview.glb"
        try:
            (_obj if ext == ".obj" else _stl)(source, src)
            exe = blender_path()
            require(exe, "UNSUPPORTED", "未配置 Blender，请提供自包含 GLB")
            env = dict(os.environ, BLENDER_USER_CONFIG=str(folder), BLENDER_USER_SCRIPTS=str(folder),
                       BLENDER_USER_EXTENSIONS=str(folder), TEMP=str(folder), TMP=str(folder))
            worker = Path(__file__).with_name("g3_model_worker.py").resolve()
            subprocess.run([str(exe), "--background", "--factory-startup", "--disable-autoexec",
                            "--offline-mode", "--threads", "1", "--python-exit-code", "7",
                            "--python", str(worker), "--", str(src), str(dst)], cwd=folder, env=env,
                           timeout=90, check=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            glb_nodes(dst)
        except subprocess.TimeoutExpired as exc:
            raise Problem("LIMIT", "三维转换超时，请提供精简模型") from exc
        except (ValueError, OSError, struct.error, subprocess.CalledProcessError) as exc:
            raise Problem("INVALID", "模型转换失败，请核对几何和 Blender 版本") from exc
        yield dst
