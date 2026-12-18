"""Run inside Blender in an isolated background session."""
import sys
from pathlib import Path

import bpy

src, dst = map(Path, sys.argv[-2:])
bpy.ops.wm.read_factory_settings(use_empty=True)
if src.suffix == ".obj":
    bpy.ops.wm.obj_import(filepath=str(src), use_split_objects=True, use_split_groups=False)
elif src.suffix == ".stl":
    bpy.ops.wm.stl_import(filepath=str(src))
else:
    raise ValueError("Unexpected geometry")

meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
if not meshes or len(meshes) > 1000:
    raise ValueError("Invalid mesh count")
for mesh in meshes:
    mesh.data.materials.clear()
    mesh.data.calc_loop_triangles()
total = sum(len(m.data.loop_triangles) for m in meshes)
if not 0 < total <= 500_000:
    raise ValueError("Invalid triangle count")
bpy.ops.export_scene.gltf(filepath=str(dst), export_format="GLB", export_materials="NONE",
                          export_animations=False, export_texcoords=False, export_normals=False,
                          export_cameras=False, export_lights=False, export_skins=False, export_morph=False)
