"""Background worker, run only with Blender --disable-autoexec."""
import sys,json,bpy
from pathlib import Path
dest=Path(sys.argv[-1])
scene=bpy.context.scene
start,end=scene.frame_start,scene.frame_end
models=[m for m in scene.objects if m.type=='MESH']
if not models or len(models)>2000:raise RuntimeError("Unsupported number of mesh objects")
if end-start>2400:raise RuntimeError("Please provide a shorter preview")
scene.frame_set(start)
total=sum(max(0,len(m.data.loops)-2*len(m.data.polygons)) for m in models)
ratio=min(1,185000/max(total,1))
for m in models:
 if ratio<1 and len(m.data.polygons)>64:
  dec=m.modifiers.new(name="PreviewOnly",type='DECIMATE')
  dec.ratio=ratio
moving=any(m.animation_data and (m.animation_data.action or m.animation_data.nla_tracks) for m in scene.objects)
args=dict(filepath=str(dest/'preview.glb'),export_format='GLB',export_apply=True,export_animations=moving,export_animation_mode='SCENE',export_frame_range=True,export_frame_step=max(1,(end-start)//360),export_materials='NONE',export_texcoords=False,export_normals=False,export_tangents=False,export_cameras=False,export_lights=False,export_skins=False,export_morph=False,export_optimize_animation_size=True)
valid=set(bpy.ops.export_scene.gltf.get_rna_type().properties.keys())
bpy.ops.export_scene.gltf(**{k:v for k,v in args.items() if k in valid})
(dest/'meta.json').write_text(json.dumps(dict(engine='Blender '+bpy.app.version_string,first=start,last=end,fps=scene.render.fps/scene.render.fps_base,parts=[dict(node=m.name,parent=m.parent.name if m.parent else '',materials=[slot.name for slot in m.material_slots]) for m in models],objects=len(models),originalTriangles=total,ratio=ratio,step=args['export_frame_step'])),encoding='utf8')
