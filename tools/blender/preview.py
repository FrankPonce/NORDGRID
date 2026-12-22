"""Render a quick look-dev preview of each exported model (Eevee, dark studio)."""
import math, os, sys
import bpy
from mathutils import Vector
args = sys.argv[sys.argv.index("--") + 1:]
src, out = args[0], args[1]
os.makedirs(out, exist_ok=True)
for f in sorted(os.listdir(src)):
    if not f.endswith(".glb"):
        continue
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=os.path.join(src, f))
    objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    mn = Vector((min(v[i] for o in objs for v in [o.matrix_world @ Vector(c) for c in o.bound_box]) for i in range(3)))
    mx = Vector((max(v[i] for o in objs for v in [o.matrix_world @ Vector(c) for c in o.bound_box]) for i in range(3)))
    c, size = (mn + mx) / 2, (mx - mn).length
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    bpy.context.scene.collection.objects.link(cam)
    cam.location = c + Vector((size * 0.85, -size * 1.05, size * 0.6))
    cam.rotation_euler = (c - cam.location).to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.camera = cam
    for loc, e in (((5, -5, 8), 900), ((-6, 3, 4), 300)):
        l = bpy.data.objects.new("l", bpy.data.lights.new("l", "AREA"))
        l.data.energy, l.data.size = e * (size / 8) ** 2, size
        l.location = c + Vector(loc) * size / 8
        l.rotation_euler = (c - l.location).to_track_quat("-Z", "Y").to_euler()
        bpy.context.scene.collection.objects.link(l)
    w = bpy.data.worlds.new("w"); w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (0.012, 0.016, 0.022, 1)
    bpy.context.scene.world = w
    s = bpy.context.scene
    s.render.engine = "BLENDER_EEVEE" if "BLENDER_EEVEE" in [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items] else "BLENDER_EEVEE_NEXT"
    s.render.resolution_x, s.render.resolution_y = 900, 600
    s.render.filepath = os.path.join(out, f.replace(".glb", ".png"))
    bpy.ops.render.render(write_still=True)
