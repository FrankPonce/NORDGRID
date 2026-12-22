"""NORDGRID digital-twin models, authored procedurally in Blender (headless) and exported as glTF binaries.

    "C:/Program Files (x86)/Steam/steamapps/common/Blender/blender.exe" -b --factory-startup \
        --python tools/blender/build_models.py -- apps/web/public/models/twin

Style: matte graphite / concrete architectural-model materials with real detail (bevels, frames, seams). Data is
NOT baked in: parts that light up carry names (e.g. `battery_led`, `pv_array`, `rotor`) and an `Emit_*` material
whose colour and strength the web app sets from the solver results. Own work; no third-party meshes.
"""

from __future__ import annotations

import math
import os
import random
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

OUT = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "twin"


# ---------------------------------------------------------------- scene helpers
def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


MATS: dict[str, bpy.types.Material] = {}


def mat(name: str, color, rough=0.75, metal=0.0, emit=None, alpha=1.0):
    if name in MATS:
        return MATS[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emit is not None:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = 1.0
    if alpha < 1:
        b.inputs["Alpha"].default_value = alpha
        m.blend_method = "BLEND" if hasattr(m, "blend_method") else None
    MATS[name] = m
    return m


def palette():
    MATS.clear()
    return {
        "graphite": mat("Twin_Graphite", (0.105, 0.12, 0.14), 0.82),
        "graphite_dark": mat("Twin_GraphiteDark", (0.055, 0.065, 0.078), 0.7),
        "concrete": mat("Twin_Concrete", (0.36, 0.38, 0.40), 0.9),
        "metal": mat("Twin_Metal", (0.42, 0.45, 0.48), 0.35, 0.8),
        "glass": mat("Twin_Glass", (0.03, 0.05, 0.07), 0.08, 0.2),
        "pv": mat("Twin_PV", (0.025, 0.04, 0.075), 0.25, 0.3),
        "frame": mat("Twin_Frame", (0.20, 0.22, 0.25), 0.5, 0.5),
        "emit_data": mat("Emit_Data", (0.0, 0.0, 0.0), 0.4, emit=(0.13, 0.88, 0.81)),
        "emit_warm": mat("Emit_Window", (0.02, 0.02, 0.02), 0.5, emit=(1.0, 0.72, 0.35)),
    }


def obj_from_bm(name: str, bm: bmesh.types.BMesh, material, parent=None, smooth=False):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    o.data.materials.append(material)
    if smooth:
        for p in o.data.polygons:
            p.use_smooth = True
    if parent:
        o.parent = parent
    return o


def box(name, size, loc, material, parent=None, bevel=0.0, segs=2):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co = Vector((v.co.x * size[0], v.co.y * size[1], v.co.z * size[2])) + Vector(loc)
    o = obj_from_bm(name, bm, material, parent)
    if bevel > 0:
        md = o.modifiers.new("bevel", "BEVEL")
        md.width = bevel
        md.segments = segs
        md.limit_method = "ANGLE"
    return o


def cylinder(name, r1, r2, h, loc, material, parent=None, segs=32, smooth=True, cap=True):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=cap, cap_tris=False, segments=segs, radius1=r1, radius2=r2, depth=h)
    for v in bm.verts:
        v.co += Vector(loc) + Vector((0, 0, h / 2))
    return obj_from_bm(name, bm, material, parent, smooth)


def lathe(name, profile, loc, material, parent=None, segs=48):
    """profile: [(radius, z), ...] revolved around Z."""
    bm = bmesh.new()
    rings = []
    for k in range(segs):
        a = 2 * math.pi * k / segs
        rings.append([bm.verts.new((r * math.cos(a) + loc[0], r * math.sin(a) + loc[1], z + loc[2])) for r, z in profile])
    for k in range(segs):
        a, b = rings[k], rings[(k + 1) % segs]
        for i in range(len(profile) - 1):
            bm.faces.new((a[i], b[i], b[i + 1], a[i + 1]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return obj_from_bm(name, bm, material, parent, smooth=True)


def empty(name, loc=(0, 0, 0), parent=None):
    e = bpy.data.objects.new(name, None)
    e.location = loc
    bpy.context.scene.collection.objects.link(e)
    if parent:
        e.parent = parent
    return e


def export(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", export_apply=True, export_yup=True,
                              export_materials="EXPORT", export_extras=True)
    print("wrote", path)


def merge(root, group):
    """Join meshes that share a group and a material, so a model costs a handful of draw calls."""
    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()
    parts: dict[tuple[str, str], list] = {}
    for o in [o for o in bpy.context.scene.objects if o.type == "MESH"]:
        me = bpy.data.meshes.new_from_object(o.evaluated_get(deps))
        me.transform(o.matrix_world)
        parts.setdefault((group(o.name), o.data.materials[0].name), []).append(me)
    for o in [o for o in bpy.context.scene.objects if o is not root]:
        bpy.data.objects.remove(o)
    for (g, m), meshes in parts.items():
        bm = bmesh.new()
        for me in meshes:
            bm.from_mesh(me)
        obj_from_bm(f"{g}__{m}", bm, MATS[m], root)


# ---------------------------------------------------------------- models (metres, Z up; exported Y up)
def house():
    reset()
    P = palette()
    root = empty("house")
    W, D, H = 9.0, 7.0, 5.6  # two storeys
    box("walls", (W, D, H), (0, 0, H / 2), P["graphite"], root, bevel=0.04)
    box("plinth", (W + 0.3, D + 0.3, 0.45), (0, 0, 0.225), P["concrete"], root, bevel=0.03)
    # board-and-batten cladding seams (thin vertical ribs on the long facades)
    for i in range(-21, 22):
        x = i * 0.21
        for y in (D / 2 + 0.012, -D / 2 - 0.012):
            box(f"rib_{i}_{'s' if y > 0 else 'n'}", (0.03, 0.025, H - 0.5), (x, y, H / 2 + 0.2), P["graphite_dark"], root)
    # gable roof with standing seams
    pitch, over = 0.62, 0.45
    half = W / 2 + over
    rise = (D / 2 + over) * math.tan(pitch)
    bm = bmesh.new()
    v = [bm.verts.new(p) for p in (
        (-half, -D / 2 - over, H), (half, -D / 2 - over, H), (half, 0, H + rise), (-half, 0, H + rise),
        (-half, D / 2 + over, H), (half, D / 2 + over, H))]
    bm.faces.new((v[0], v[1], v[2], v[3]))
    bm.faces.new((v[3], v[2], v[5], v[4]))
    sol = bmesh.ops.extrude_face_region(bm, geom=list(bm.faces))
    for e in sol["geom"]:
        if isinstance(e, bmesh.types.BMVert):
            e.co.z += 0.18
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    roof = obj_from_bm("roof", bm, P["graphite_dark"], root)
    roof.modifiers.new("bevel", "BEVEL").width = 0.02
    slope_len = math.hypot(D / 2 + over, rise)
    for i in range(-9, 10):  # seams every 0.5 m across the 9.9 m roof
        x = i * 0.5
        for side in (-1, 1):
            r = box(f"seam_{i}_{side}", (0.035, slope_len, 0.05), (0, 0, 0), P["metal"], root)
            r.rotation_euler = (-side * pitch, 0, 0)  # -y slope rises toward +y: positive tilt
            r.location = (x, side * (D / 2 + over) / 2, H + rise / 2 + 0.2)
    # gable end walls (triangles)
    for x in (-W / 2, W / 2):
        bm = bmesh.new()
        a = bm.verts.new((x, -D / 2, H)); b = bm.verts.new((x, D / 2, H)); c = bm.verts.new((x, 0, H + rise * D / (D + 2 * over)))
        bm.faces.new((a, b, c))
        obj_from_bm(f"gable_{'e' if x > 0 else 'w'}", bm, P["graphite"], root)
    # windows: recessed frame + glass + warm emissive pane behind (named so the app can dim/brighten)
    def window(name, x, z, w, h, face=1):
        y = face * (D / 2 + 0.02)
        box(f"{name}_frame", (w + 0.16, 0.12, h + 0.16), (x, y, z), P["frame"], root, bevel=0.015)
        box(f"{name}_glass", (w, 0.13, h), (x, y + face * 0.005, z), P["glass"], root)
        box(f"window_light_{name}", (w * 0.92, 0.02, h * 0.92), (x, y - face * 0.08, z), P["emit_warm"], root)
    for k, x in enumerate((-3.2, -1.1, 1.1, 3.2)):
        window(f"s1_{k}", x, 1.5, 1.3, 1.3, -1)  # south facade (-y), under the PV slope
        window(f"s2_{k}", x, 4.0, 1.3, 1.1, -1)
    window("n1_0", -2.4, 1.6, 2.6, 1.6, 1)
    window("n2_0", 2.0, 4.0, 1.0, 1.0, 1)
    box("door_frame", (1.0, 0.14, 2.2), (W / 2 - 0.8, -D / 2 - 0.02, 1.35), P["frame"], root, bevel=0.015)
    # PV array on the south slope: 3 x 6 modules with frames and cell lines
    pv = empty("pv_array", parent=root)
    run = 1.68 * math.cos(pitch)  # horizontal footprint of one module along the slope
    for r in range(2):  # the 3.95 m horizontal slope fits two 1.68 m rows below the ridge
        for c in range(7):
            x = -3.54 + c * 1.18
            t = 0.45 + r * (run + 0.08) + run / 2  # horizontal distance from the south eave to the module centre
            y = -(D / 2 + over) + t
            z = H + t * math.tan(pitch) + 0.18 + 0.07
            m = box(f"pv_{r}_{c}", (1.1, 1.68, 0.05), (0, 0, 0), P["pv"], pv, bevel=0.01)
            m.rotation_euler = (pitch, 0, 0)
            m.location = (x, y, z)
            line = box(f"pv_line_{r}_{c}", (1.12, 0.02, 0.056), (0, 0, 0), P["frame"], pv)
            line.rotation_euler = (pitch, 0, 0)
            line.location = (x, y, z + 0.004)
    # wall battery cabinet + inverter + meter on the east facade
    bx = W / 2 + 0.2
    box("battery", (0.36, 0.9, 1.55), (bx, 1.2, 1.25), P["concrete"], root, bevel=0.06, segs=3)
    box("battery_led", (0.02, 0.06, 0.9), (bx + 0.185, 1.2, 1.35), P["emit_data"], root)
    box("inverter", (0.22, 0.6, 0.7), (bx - 0.05, -0.4, 1.7), P["graphite_dark"], root, bevel=0.03)
    box("meter", (0.16, 0.36, 0.5), (bx - 0.07, -1.6, 1.3), P["metal"], root, bevel=0.02)
    # anchor points for data overlays
    empty("anchor_pv", (0, -1.2, H + rise * 0.75), root)
    empty("anchor_battery", (bx + 0.3, 1.2, 1.9), root)
    empty("anchor_grid", (bx + 0.2, -1.6, 1.3), root)
    empty("anchor_house", (0, D / 2 + 0.5, 3.0), root)
    export(os.path.join(OUT, "house.glb"))
    # the same house for the village, where six stand side by side: one mesh per part and material
    merge(root, lambda n: "pv" if n.startswith("pv_") else "battery" if n.startswith(("battery", "inverter")) else "lights" if n.startswith("window_light") else "body")
    export(os.path.join(OUT, "house_village.glb"))


def battery_module():
    reset()
    P = palette()
    root = empty("battery_module")
    box("shell", (0.9, 0.55, 0.24), (0, 0, 0.12), P["concrete"], root, bevel=0.05, segs=4)
    box("face", (0.86, 0.02, 0.2), (0, 0.276, 0.12), P["graphite_dark"], root, bevel=0.01)
    for i in range(9):
        box(f"vent_{i}", (0.012, 0.03, 0.12), (-0.34 + i * 0.03, 0.29, 0.12), P["graphite"], root)
    box("module_led", (0.22, 0.012, 0.022), (0.26, 0.29, 0.12), P["emit_data"], root)
    export(os.path.join(OUT, "battery_module.glb"))


def turbine():
    reset()
    P = palette()
    root = empty("turbine")
    cylinder("tower", 0.11, 0.045, 3.6, (0, 0, 0), P["concrete"], root, segs=24)
    box("nacelle", (0.16, 0.42, 0.15), (0, -0.04, 3.66), P["concrete"], root, bevel=0.06, segs=3)
    rotor = empty("rotor", (0, 0.2, 3.66), root)
    cylinder("hub", 0.07, 0.02, 0.14, (0, 0, -0.07), P["concrete"], rotor, segs=20).rotation_euler = (math.pi / 2, 0, 0)
    for k in range(3):
        bm = bmesh.new()
        prof = [(-0.05, 0), (0.07, 0.25), (0.035, 1.55), (-0.01, 1.62), (-0.04, 0.3)]
        verts_f = [bm.verts.new((x, 0.012, z)) for x, z in prof]
        verts_b = [bm.verts.new((x * 0.9, -0.012, z)) for x, z in prof]
        bm.faces.new(verts_f)
        bm.faces.new(list(reversed(verts_b)))
        n = len(prof)
        for i in range(n):
            bm.faces.new((verts_f[i], verts_f[(i + 1) % n], verts_b[(i + 1) % n], verts_b[i]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        b = obj_from_bm(f"blade_{k}", bm, P["concrete"], rotor, smooth=True)
        b.rotation_euler = (0, k * 2 * math.pi / 3, 0)
    box("aviation_light", (0.03, 0.03, 0.03), (0, -0.2, 3.76), P["emit_data"], root)
    export(os.path.join(OUT, "turbine.glb"))


def nuclear():
    reset()
    P = palette()
    root = empty("nuclear")
    # no base plate: the walls run 0.6 into the ground, so the plant stands on sloping terrain
    # containment: cylinder with stiffening rings and a bevelled dome collar
    cylinder("containment", 0.95, 0.95, 2.32, (-1.6, 0.2, -0.6), P["concrete"], root, segs=64)
    for k, z in enumerate((0.55, 1.0, 1.45)):
        cylinder(f"ring_{k}", 0.965, 0.965, 0.04, (-1.6, 0.2, 0.12 + z), P["frame"], root, segs=64)
    cylinder("collar", 0.99, 0.99, 0.1, (-1.6, 0.2, 1.67), P["metal"], root, segs=64)
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=64, v_segments=20, radius=0.95)
    for v in list(bm.verts):
        if v.co.z < -0.001:
            bm.verts.remove(v)
    for v in bm.verts:
        v.co += Vector((-1.6, 0.2, 1.72))
    obj_from_bm("dome", bm, P["concrete"], root, smooth=True)
    box("airlock", (0.5, 0.4, 1.2), (-1.6, -0.85, 0.075), P["graphite"], root, bevel=0.03)
    # turbine hall: ribbed cladding, lit window band on the south (-y) face, roof plant
    box("turbine_hall", (2.6, 1.3, 1.82), (0.5, 0.6, 0.31), P["graphite"], root, bevel=0.04)
    for i in range(14):
        box(f"hall_rib_{i}", (0.03, 0.03, 1.0), (-0.72 + i * 0.188, -0.06, 0.67), P["graphite_dark"], root)
    box("hall_band", (2.4, 0.02, 0.16), (0.5, -0.055, 0.95), P["emit_data"], root)
    box("hall_roof", (2.64, 1.34, 0.08), (0.5, 0.6, 1.26), P["graphite_dark"], root, bevel=0.02)
    for k in range(3):
        box(f"roof_unit_{k}", (0.32, 0.28, 0.16), (-0.3 + k * 0.6, 0.7, 1.38), P["metal"], root, bevel=0.02)
    # stack with aviation bands
    cylinder("stack", 0.11, 0.08, 3.62, (1.35, -0.75, -0.6), P["concrete"], root, segs=28)
    for k, z in enumerate((2.3, 2.7)):
        cylinder(f"stack_band_{k}", 0.1, 0.095, 0.1, (1.35, -0.75, 0.12 + z), P["frame"], root, segs=28)
    # cooling tower: hyperboloid shell, ribs, lip
    prof = [(0.9, -0.7), (0.82, 0), (0.74, 0.35), (0.62, 0.9), (0.54, 1.5), (0.52, 1.8), (0.55, 2.3), (0.6, 2.6)]
    lathe("cooling_tower", prof, (2.2, 0.9, 0.12), P["concrete"], root, segs=72)
    for k in range(24):
        a = 2 * math.pi * k / 24
        r = box(f"tower_leg_{k}", (0.04, 0.04, 0.4), (2.2 + 0.8 * math.cos(a), 0.9 + 0.8 * math.sin(a), 0.32), P["frame"], root)
    cylinder("tower_lip", 0.62, 0.62, 0.06, (2.2, 0.9, 2.69), P["frame"], root, segs=72, cap=False)
    merge(root, lambda n: "body")
    export(os.path.join(OUT, "nuclear.glb"))


def chp():
    reset()
    P = palette()
    root = empty("chp")
    box("boiler_house", (1.4, 1.2, 2.3), (-0.7, 0, 0.55), P["graphite"], root, bevel=0.04)
    box("plant_hall", (1.6, 1.4, 1.6), (0.7, 0.2, 0.2), P["graphite"], root, bevel=0.04)
    for i in range(6):
        box(f"hall_window_{i}", (0.16, 0.02, 0.32), (0.1 + i * 0.24, -0.51, 0.62), P["emit_warm"], root)
    cylinder("chimney", 0.16, 0.11, 4.1, (-1.2, -0.85, -0.6), P["concrete"], root, segs=28)
    for k, z in enumerate((2.4, 2.9, 3.35)):
        cylinder(f"band_{k}", 0.135, 0.13, 0.12, (-1.2, -0.85, z), P["emit_data"], root, segs=28)
    merge(root, lambda n: "body")
    export(os.path.join(OUT, "chp.glb"))


def dam():
    """An arch dam in a valley: hills round a lake, open towards the viewer (-y), where the wall holds the water back."""
    reset()
    P = palette()
    rng = random.Random(5)
    root = empty("dam")
    ay, r_in, r_out, top = -2.0, 2.35, 2.62, 1.5  # the wall is an arc round (0, ay), convex towards the lake
    a0, a1, n = math.radians(48), math.radians(132), 36
    bm = bmesh.new()
    rings = [[bm.verts.new((rad * math.cos(a), rad * math.sin(a) + ay, z)) for rad, z in
              ((r_out + 0.1, -0.6), (r_in - 0.1, -0.6), (r_in, top), (r_out, top))] for a in (a0 + (a1 - a0) * k / n for k in range(n + 1))]
    for k in range(n):
        for i in range(4):
            bm.faces.new((rings[k][i], rings[k][(i + 1) % 4], rings[k + 1][(i + 1) % 4], rings[k + 1][i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    obj_from_bm("arch", bm, P["concrete"], root)
    for k in range(5):
        a = math.radians(78 + k * 6)
        box(f"gate_{k}", (0.2, 0.14, 0.26), (2.48 * math.cos(a), 2.48 * math.sin(a) + ay, top + 0.08), P["metal"], root)
    # hills: a ring-shaped ridge round the lake, cut open in front of the wall
    lake = Vector((0, 2.05))
    waves = [(rng.uniform(1.5, 4), rng.uniform(1.5, 4), rng.uniform(0, 6.3)) for _ in range(5)]
    def ground(x, y):
        q, a = math.hypot((x - lake.x) / 1.95, (y - lake.y) / 1.85), math.atan2(y - lake.y, x - lake.x)
        peak = 1.9 + 0.55 * max(0.0, math.sin(2 * a + 0.9)) + 0.45 * max(0.0, math.sin(5 * a + 2.0))  # some shoulders, some low saddles
        spread = 0.42 + 0.16 * math.sin(3 * a + 1.0)
        if q > 1.25:
            ridge = peak * math.exp(-(((q - 1.25) / spread) ** 2))
            ridge += 0.09 * sum(math.sin(fx * x + fy * y + ph) for fx, fy, ph in waves) * min(1, ridge)
        else:
            ridge = 0.7 + (peak - 0.7) * math.exp(-(((q - 1.25) / 0.2) ** 2))
        gap = max(0.0, 1 - max(0.0, abs(x) - 1.0) / 0.75) * min(1.0, max(0.0, (0.75 - y) / 0.35))  # the valley below the wall
        return (ridge - 0.45) * (1 - gap) - 0.5 * gap
    bm = bmesh.new()
    rows, cols = 18, 40
    grid = []
    for i in range(rows):
        q = 0.75 + 1.75 * i / (rows - 1)
        grid.append([])
        for k in range(cols):
            a = 2 * math.pi * k / cols
            x, y = lake.x + 1.95 * q * math.cos(a), lake.y + 1.85 * q * math.sin(a)
            grid[-1].append(bm.verts.new((x, y, ground(x, y))))
    for i in range(rows - 1):
        for k in range(cols):
            bm.faces.new((grid[i][k], grid[i + 1][k], grid[i + 1][(k + 1) % cols], grid[i][(k + 1) % cols]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if sum(f.normal.z for f in bm.faces) < 0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
    obj_from_bm("hills", bm, mat("Twin_Hill", (0.05, 0.075, 0.1), 0.95), root)
    # the lake: out to the hills, and stopped by the wall
    water = mat("Twin_Water", (0.04, 0.12, 0.2), 0.12, 0.1)
    bm = bmesh.new()
    mid = bm.verts.new((lake.x, lake.y, 1.28))
    edge = []
    for k in range(64):
        a = 2 * math.pi * k / 64
        v = Vector((lake.x + 1.95 * 1.12 * math.cos(a), lake.y + 1.85 * 1.12 * math.sin(a)))
        d = v - Vector((0, ay))
        if d.length < r_in + 0.12:
            v = Vector((0, ay)) + d.normalized() * (r_in + 0.12)
        edge.append(bm.verts.new((v.x, v.y, 1.28)))
    for k in range(64):
        bm.faces.new((mid, edge[k], edge[(k + 1) % 64]))
    obj_from_bm("lake", bm, water, root)
    box("powerhouse", (1.1, 0.5, 1.0), (0, -0.15, -0.05), P["graphite"], root, bevel=0.03)
    box("spill_light", (0.8, 0.02, 0.16), (0, -0.41, 0.24), P["emit_data"], root)
    merge(root, lambda n: "body")
    export(os.path.join(OUT, "dam.glb"))


def apartment():
    """Four floors: a common ground floor and six flats, each with its own named lights (`flat_0` to `flat_5`)."""
    reset()
    P = palette()
    root = empty("apartment")
    W, D, F, N = 15.0, 9.0, 2.9, 4
    H = F * N
    box("walls", (W, D, H), (0, 0, H / 2), P["graphite"], root, bevel=0.05)
    box("plinth", (W + 0.4, D + 0.4, 0.4), (0, 0, 0.2), P["concrete"], root, bevel=0.03)
    for f in range(1, N):
        box(f"band_{f}", (W + 0.08, D + 0.08, 0.1), (0, 0, f * F), P["graphite_dark"], root)
    box("parapet", (W + 0.3, D + 0.3, 0.5), (0, 0, H + 0.15), P["graphite_dark"], root, bevel=0.04)
    box("roof_deck", (W - 0.5, D - 0.5, 0.06), (0, 0, H + 0.41), P["frame"], root)
    box("lift_house", (3.0, 2.6, 1.6), (-3.5, 1.8, H + 1.2), P["graphite"], root, bevel=0.05)
    for k in range(3):
        cylinder(f"vent_{k}", 0.2, 0.2, 0.7, (1.5 + k * 1.3, 2.4, H + 0.4), P["metal"], root, segs=12)

    def pane(name, x, z, w, h, side):
        if side == "s":
            box(f"{name}_frame", (w + 0.16, 0.12, h + 0.16), (x, -D / 2 - 0.02, z), P["frame"], root)
            box(name, (w, 0.05, h), (x, -D / 2 - 0.075, z), P["emit_warm"], root)
        else:
            box(f"{name}_frame", (0.12, w + 0.16, h + 0.16), (W / 2 + 0.02, x, z), P["frame"], root)
            box(name, (0.05, w, h), (W / 2 + 0.075, x, z), P["emit_warm"], root)

    for f in range(1, N):
        z = f * F + 1.45
        for c, sx in enumerate((-1, 1)):
            k = (f - 1) * 2 + c
            pane(f"flat_{k}_a", sx * 5.6, z, 1.5, 1.5, "s")
            pane(f"flat_{k}_b", sx * 2.6, z - 0.1, 2.6, 2.0, "s")
            box(f"slab_{k}", (3.5, 1.5, 0.16), (sx * 2.6, -D / 2 - 0.75, f * F + 0.12), P["concrete"], root, bevel=0.02)
            box(f"rail_{k}", (3.5, 0.06, 0.95), (sx * 2.6, -D / 2 - 1.46, f * F + 0.65), P["glass"], root)
            box(f"rail_top_{k}", (3.56, 0.09, 0.06), (sx * 2.6, -D / 2 - 1.46, f * F + 1.15), P["metal"], root)
            if sx > 0:
                pane(f"flat_{k}_c", -1.9, z, 1.4, 1.5, "e")
                pane(f"flat_{k}_d", 1.9, z, 1.4, 1.5, "e")
    pane("common_door", 0, 1.35, 1.8, 2.1, "s")
    box("canopy", (3.2, 1.6, 0.14), (0, -D / 2 - 0.8, 2.75), P["concrete"], root, bevel=0.03)
    for x in (-5.6, -3.2, 3.2, 5.6):
        pane(f"common_{x}", x, 1.6, 1.5, 1.0, "s")
    pv = empty("pv_array", parent=root)
    for r in range(2):
        for c in range(6):
            m = box(f"pv_{r}_{c}", (1.55, 1.05, 0.05), (0, 0, 0), P["pv"], pv, bevel=0.01)
            m.rotation_euler = (0.3, 0, 0)
            m.location = (-1.0 + c * 1.62, -2.9 + r * 1.9, H + 0.85)
            box(f"pv_leg_{r}_{c}", (1.4, 0.06, 0.5), (-1.0 + c * 1.62, -2.55 + r * 1.9, H + 0.65), P["frame"], pv)
    merge(root, lambda n: "pv" if n.startswith("pv_") else n[:6] if n.startswith("flat_") and not n.endswith("frame")
          else "common" if n.startswith("common_") and not n.endswith("frame") else "body")
    export(os.path.join(OUT, "apartment.glb"))


def carport():
    """Shared solar over four parking bays with charging posts."""
    reset()
    P = palette()
    root = empty("carport")
    for x in (-5.4, 0, 5.4):
        for y, h in ((-2.4, 2.7), (2.4, 3.5)):
            box(f"post_{x}_{y}", (0.16, 0.16, h), (x, y, h / 2), P["metal"], root)
    tilt = math.atan2(0.8, 4.8)
    deck = box("deck", (11.6, 6.0, 0.12), (0, 0, 0), P["frame"], root, bevel=0.02)
    deck.rotation_euler, deck.location = (tilt, 0, 0), (0, 0, 3.15)
    for r in range(3):
        for c in range(7):
            t = -1.9 + r * 1.9
            m = box(f"pv_{r}_{c}", (1.55, 1.8, 0.05), (0, 0, 0), P["pv"], root, bevel=0.01)
            m.rotation_euler = (tilt, 0, 0)
            m.location = (-4.86 + c * 1.62, t * math.cos(tilt), 3.27 + t * math.sin(tilt))
    merge(root, lambda n: "pv" if n.startswith("pv_") else "body")
    export(os.path.join(OUT, "carport.glb"))


def charger():
    reset()
    P = palette()
    root = empty("charger")
    box("foot", (0.6, 0.5, 0.12), (0, 0, 0.06), P["concrete"], root, bevel=0.02)
    box("post", (0.34, 0.24, 1.5), (0, 0, 0.85), P["graphite_dark"], root, bevel=0.05, segs=3)
    box("charger_led", (0.2, 0.03, 0.5), (0, -0.125, 1.2), P["emit_data"], root)
    merge(root, lambda n: "led" if n.endswith("led") else "body")
    export(os.path.join(OUT, "charger.glb"))


def car():
    reset()
    P = palette()
    paint = mat("Twin_Paint", (0.30, 0.34, 0.38), 0.35, 0.4)
    root = empty("car")
    box("hull", (4.3, 1.8, 0.62), (0, 0, 0.62), paint, root, bevel=0.2, segs=4)
    bm = bmesh.new()
    base, top = [(-1.75, 0.8), (1.25, 0.8)], [(-1.2, 0.66), (0.45, 0.66)]
    lo = [bm.verts.new((x, s * w, 0.9)) for x, w in base for s in (-1, 1)]
    hi = [bm.verts.new((x, s * w, 1.48)) for x, w in top for s in (-1, 1)]
    for f in ((0, 1, 3, 2),):
        bm.faces.new([hi[i] for i in f])
        bm.faces.new([lo[i] for i in reversed(f)])
    for a, b in ((0, 1), (1, 3), (3, 2), (2, 0)):
        bm.faces.new((lo[a], lo[b], hi[b], hi[a]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    cabin = obj_from_bm("cabin", bm, P["glass"], root)
    cabin.modifiers.new("bevel", "BEVEL").width = 0.08
    box("roof", (1.5, 1.24, 0.06), (-0.38, 0, 1.49), paint, root, bevel=0.03)
    for x in (-1.35, 1.35):
        for y in (-0.82, 0.82):
            w = cylinder(f"wheel_{x}_{y}", 0.34, 0.34, 0.22, (0, 0, -0.11), P["graphite_dark"], root, segs=20)
            w.rotation_euler, w.location = (math.pi / 2, 0, 0), (x, y, 0.34)
    merge(root, lambda n: "body")
    export(os.path.join(OUT, "car.glb"))


def battery_container():
    """Shared battery: a ten-foot container with one light bar per door."""
    reset()
    P = palette()
    root = empty("battery_container")
    box("pad", (3.8, 3.0, 0.2), (0, 0, 0.1), P["concrete"], root, bevel=0.03)
    box("shell", (3.0, 2.2, 2.4), (0, 0, 1.42), P["graphite"], root, bevel=0.05)
    for k in range(3):
        box(f"door_{k}", (0.9, 0.05, 2.1), (-0.96 + k * 0.96, -1.12, 1.42), P["graphite_dark"], root, bevel=0.02)
        box(f"bar_{k}", (0.07, 0.03, 1.5), (-0.66 + k * 0.96, -1.155, 1.42), P["emit_data"], root)
    for k in range(6):
        box(f"fin_{k}", (0.03, 1.6, 0.09), (1.52, 0, 0.8 + k * 0.24), P["metal"], root)
    box("cooler", (1.6, 1.2, 0.35), (0, 0.2, 2.78), P["frame"], root, bevel=0.04)
    merge(root, lambda n: "led" if n.startswith("bar") else "body")
    export(os.path.join(OUT, "battery_container.glb"))


def pine():
    reset()
    P = palette()
    needles = mat("Twin_Pine", (0.045, 0.105, 0.085), 0.95)
    root = empty("pine")
    cylinder("trunk", 0.16, 0.11, 1.2, (0, 0, 0), P["graphite_dark"], root, segs=7, smooth=False)
    for k, (r, z, h) in enumerate(((1.35, 0.8, 2.0), (1.08, 1.9, 1.8), (0.76, 2.95, 1.7))):
        cylinder(f"tier_{k}", r, 0.05, h, (0, 0, z), needles, root, segs=8, smooth=False)
    merge(root, lambda n: "body")
    export(os.path.join(OUT, "pine.glb"))


def crown(name, r, loc, material, root, seed):
    """A rough, faceted ball of leaves."""
    rng = random.Random(seed)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=1, radius=r)
    for v in bm.verts:
        v.co = Vector((v.co.x, v.co.y, v.co.z * 0.92)) * rng.uniform(0.86, 1.1) + Vector(loc)
    return obj_from_bm(name, bm, material, root)


def birch():
    reset()
    P = palette()
    leaves = mat("Twin_Birch", (0.16, 0.25, 0.075), 0.95)
    bark = mat("Twin_Bark", (0.62, 0.62, 0.58), 0.9)
    root = empty("birch")
    cylinder("trunk", 0.13, 0.08, 2.6, (0, 0, 0), bark, root, segs=7, smooth=False)
    for k, z in enumerate((0.5, 1.0, 1.35, 1.9)):
        box(f"mark_{k}", (0.12, 0.05, 0.05), (0.02, -0.1, z), P["graphite_dark"], root)
    for k, (r, x, y, z) in enumerate(((1.0, 0, 0, 2.9), (0.8, 0.45, 0.2, 3.7), (0.7, -0.45, -0.1, 3.6), (0.6, 0.02, 0, 4.5))):
        crown(f"leaves_{k}", r, (x, y, z), leaves, root, k)
    merge(root, lambda n: "body")
    export(os.path.join(OUT, "birch.glb"))


def lamp():
    reset()
    P = palette()
    root = empty("lamp")
    cylinder("post", 0.09, 0.06, 3.6, (0, 0, 0), P["graphite_dark"], root, segs=8)
    cylinder("light", 0.2, 0.26, 0.34, (0, 0, 3.6), P["emit_warm"], root, segs=8, smooth=False)
    cylinder("hat", 0.4, 0.08, 0.22, (0, 0, 3.94), P["graphite_dark"], root, segs=8, smooth=False)
    merge(root, lambda n: "body")
    export(os.path.join(OUT, "lamp.glb"))


def garden():
    """What stands round a house on its plot: hedge, picket fence, path, flower beds, letterbox, bench. The house and the
    driveway are left free. The same garden stands round the house in the village and in the household view."""
    reset()
    P = palette()
    white = mat("Twin_White", (0.62, 0.63, 0.62), 0.85)
    hedge = mat("Twin_Hedge", (0.055, 0.13, 0.07), 0.95)
    wood = mat("Twin_Wood", (0.30, 0.17, 0.09), 0.85)
    red = mat("Twin_Red", (0.36, 0.055, 0.035), 0.8)
    yellow = mat("Twin_Yellow", (0.72, 0.42, 0.06), 0.8)
    root = empty("garden")
    rng = random.Random(4)
    # hedge along the back and the west side, clipped by hand rather than by machine
    for k in range(10):
        box(f"hedge_n_{k}", (1.24, 0.6, rng.uniform(0.95, 1.15)), (-5.4 + k * 1.2, 5.1, 0.5), hedge, root, bevel=0.12, segs=1)
    for k in range(5):
        box(f"hedge_w_{k}", (0.6, 1.24, rng.uniform(0.95, 1.15)), (-5.75, 4.2 - k * 1.2, 0.5), hedge, root, bevel=0.12, segs=1)
    # picket fence in front, with a gap for the path; the west half stays open as the driveway
    def pickets(a, b, y=-6.2):
        for z in (0.35, 0.75):
            box(f"rail_{a}_{z}", (b - a, 0.05, 0.08), ((a + b) / 2, y, z), white, root)
        n = round((b - a) / 0.32)
        for i in range(n + 1):
            box(f"picket_{a}_{i}", (0.13, 0.06, 1.0), (a + (b - a) * i / n, y - 0.04, 0.55), white, root)
    pickets(1.7, 2.95)
    pickets(4.35, 5.9)
    for i in range(9):  # and up the east side as far as the meter
        box(f"picket_e_{i}", (0.06, 0.13, 1.0), (5.94, -5.9 + i * 0.36, 0.55), white, root)
    for z in (0.35, 0.75):
        box(f"rail_e_{z}", (0.05, 3.0, 0.08), (5.9, -4.5, z), white, root)
    for i in range(4):  # stepping stones to the door
        box(f"stone_{i}", (0.95, 0.55, 0.08), (3.68 + (i % 2) * 0.06, -4.1 - i * 0.68, 0.04), P["concrete"], root, bevel=0.03, segs=1)
    # flower beds under the south windows
    for bx in (-2.1, 1.4):
        box(f"bed_{bx}", (2.2, 0.5, 0.18), (bx, -3.95, 0.09), wood, root)
        for i in range(9):
            c = (red, yellow, white)[i % 3]
            box(f"flower_{bx}_{i}", (0.17, 0.17, 0.17), (bx - 0.95 + i * 0.24, -3.95 + rng.uniform(-0.12, 0.12), 0.34 + rng.uniform(0, 0.12)), c, root)
            box(f"stem_{bx}_{i}", (0.2, 0.2, 0.16), (bx - 0.95 + i * 0.24, -3.95, 0.23), hedge, root)
    box("letterbox_post", (0.09, 0.09, 0.95), (4.7, -6.45, 0.48), wood, root)
    box("letterbox", (0.36, 0.28, 0.3), (4.7, -6.45, 1.08), red, root, bevel=0.04)
    box("bench_seat", (1.5, 0.42, 0.07), (-3.4, 4.2, 0.46), wood, root)
    box("bench_back", (1.5, 0.07, 0.4), (-3.4, 4.42, 0.78), wood, root)
    for x in (-4.0, -2.8):
        box(f"bench_leg_{x}", (0.08, 0.4, 0.44), (x, 4.2, 0.22), wood, root)
    merge(root, lambda n: "body")
    export(os.path.join(OUT, "garden.glb"))


def sauna():
    """The shared sauna by the water, with its jetty. Scenery only."""
    reset()
    P = palette()
    red = mat("Twin_Red", (0.36, 0.055, 0.035), 0.8)
    white = mat("Twin_White", (0.62, 0.63, 0.62), 0.85)
    wood = mat("Twin_Wood", (0.30, 0.17, 0.09), 0.85)
    root = empty("sauna")
    W, D, H = 4.4, 3.2, 2.2
    box("walls", (W, D, H), (0, 0, H / 2 + 0.2), red, root)
    for x in (-W / 2, W / 2):
        for y in (-D / 2, D / 2):
            box(f"corner_{x}_{y}", (0.16, 0.16, H), (x, y, H / 2 + 0.2), white, root)
    rise = 1.2
    for side in (-1, 1):
        r = box(f"roof_{side}", (W + 0.7, math.hypot(D / 2 + 0.35, rise), 0.12), (0, 0, 0), P["graphite_dark"], root)
        r.rotation_euler = (-side * math.atan2(rise, D / 2 + 0.35), 0, 0)
        r.location = (0, side * (D / 2 + 0.35) / 2, H + 0.2 + rise / 2)
    for x in (-W / 2, W / 2):
        bm = bmesh.new()
        bm.faces.new([bm.verts.new(p) for p in ((x, -D / 2, H + 0.2), (x, D / 2, H + 0.2), (x, 0, H + 0.2 + rise * 0.82))])
        obj_from_bm(f"gable_{x}", bm, red, root)
    box("chimney", (0.42, 0.42, 1.3), (1.0, 0.55, H + 1.25), P["concrete"], root)
    box("win_frame", (1.0, 0.08, 0.9), (-1.0, -D / 2 - 0.02, 1.4), white, root)
    box("win", (0.8, 0.08, 0.7), (-1.0, -D / 2 - 0.05, 1.4), P["emit_warm"], root)
    box("door", (0.85, 0.08, 1.75), (0.9, -D / 2 - 0.03, 1.1), white, root)
    box("deck", (W + 0.6, 1.5, 0.14), (0, -D / 2 - 0.7, 0.16), wood, root)
    box("jetty", (1.1, 5.2, 0.14), (-W / 2 - 1.2, 2.2, 0.14), wood, root)
    box("jetty_link", (2.4, 1.1, 0.14), (-W / 2 - 0.5, -0.9, 0.14), wood, root)
    merge(root, lambda n: "body")
    export(os.path.join(OUT, "sauna.glb"))


def city():
    """The town across the water: a backdrop for the village, in scene units, on an arc round the origin. It stands for no
    data. Only the sides that face the village have windows; a third of them are lit."""
    reset()
    P = palette()
    rng = random.Random(11)
    walls = [mat("Twin_CityGrey", (0.13, 0.15, 0.18), 0.9), mat("Twin_CityBrick", (0.23, 0.095, 0.065), 0.9),
             mat("Twin_CityPlaster", (0.36, 0.29, 0.18), 0.9), mat("Twin_CityPale", (0.34, 0.36, 0.37), 0.9)]
    dark = mat("Twin_CityGlass", (0.035, 0.045, 0.06), 0.4)
    root = empty("city")
    lit, unlit = bmesh.new(), bmesh.new()

    def place(r, deg):
        a = math.radians(deg)  # 0 = straight behind the village (+y)
        return Vector((math.sin(a) * r, math.cos(a) * r, 0)), -a

    def block(name, r, deg, w, d, h, wall, floor=0.42, roof="flat"):
        at, turn = place(r, deg)
        rot = Matrix.Rotation(turn, 4, "Z")
        def put(o):
            o.rotation_euler, o.location = (0, 0, turn), at
        put(box(name, (w, d, h), (0, 0, h / 2), wall, root))
        if roof == "gable":
            bm = bmesh.new()
            q = [bm.verts.new(p) for p in ((-w / 2 - 0.05, -d / 2 - 0.05, h), (w / 2 + 0.05, -d / 2 - 0.05, h), (w / 2 + 0.05, d / 2 + 0.05, h),
                                           (-w / 2 - 0.05, d / 2 + 0.05, h), (-w / 2 - 0.05, 0, h + d * 0.45), (w / 2 + 0.05, 0, h + d * 0.45))]
            for f in ((0, 1, 5, 4), (2, 3, 4, 5), (1, 2, 5), (3, 0, 4)):
                bm.faces.new([q[i] for i in f])
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            put(obj_from_bm(f"{name}_roof", bm, P["graphite_dark"], root))
        else:
            put(box(f"{name}_roof", (w + 0.06, d + 0.06, 0.08), (0, 0, h), P["graphite_dark"], root))
        for f in range(int((h - 0.12) / floor)):
            for face, width in (("s", w), ("e", d), ("w", d)):
                n = int((width - 0.1) / 0.36)
                for c in range(n):
                    u, z = (c - (n - 1) / 2) * 0.36, 0.26 + f * floor
                    bm = lit if rng.random() < 0.34 else unlit
                    quad = []
                    for du, dz in ((-0.09, -0.11), (0.09, -0.11), (0.09, 0.11), (-0.09, 0.11)):
                        x, y = u + du, -d / 2 - 0.012
                        if face == "e":
                            x, y = w / 2 + 0.012, u + du
                        elif face == "w":
                            x, y = -w / 2 - 0.012, -(u + du)
                        quad.append(bm.verts.new(rot @ Vector((x, y, z + dz)) + at))
                    bm.faces.new(quad)

    k = 0
    for ring, (r, lo, hi) in enumerate(((17.2, 0.9, 1.7), (19.2, 1.2, 2.4), (21.4, 1.5, 3.2), (23.8, 1.8, 3.9))):
        deg = -84.0 + ring * 2.3
        while deg < 84:
            w = rng.uniform(1.1, 2.1)
            step = math.degrees((w + rng.uniform(0.25, 0.8)) / r)
            if not (ring == 1 and -21 < deg < -12) and rng.random() > 0.1:  # the church has its own square
                h = rng.uniform(lo, hi) * (1.15 - abs(deg) / 200)
                block(f"b{k}", r + rng.uniform(-0.3, 0.3), deg, w, rng.uniform(0.9, 1.3), h, rng.choice(walls), roof="gable" if ring < 2 and rng.random() < 0.6 else "flat")
                k += 1
            deg += step
    # landmarks: a church, two towers and the district-heating plant with its chimney
    block("church", 19.2, -16.5, 1.1, 2.2, 1.3, walls[3], roof="gable")
    at, turn = place(18.3, -16.5)
    for name, o in (("tower", box("church_tower", (0.72, 0.72, 2.6), (0, 0, 1.3), walls[3], root)),
                    ("spire", cylinder("church_spire", 0.52, 0.02, 1.9, (0, 0, 2.6), P["graphite_dark"], root, segs=4, smooth=False))):
        o.rotation_euler, o.location = (0, 0, turn + (math.pi / 4 if name == "spire" else 0)), at
    block("tower_a", 22.6, 11, 1.5, 1.4, 5.4, walls[0])
    block("tower_b", 24.0, 19, 1.4, 1.4, 4.7, walls[3])
    block("heat_plant", 20.6, 40, 2.6, 1.7, 1.8, walls[1])
    at, _ = place(20.9, 45)
    for j in range(6):
        cylinder(f"chimney_{j}", 0.24 - j * 0.02, 0.22 - j * 0.02, 0.9, (at.x, at.y, j * 0.9), walls[3] if j % 2 else walls[1], root, segs=14)
    obj_from_bm("city_lit", lit, P["emit_warm"], root)
    obj_from_bm("city_unlit", unlit, dark, root)
    merge(root, lambda n: "body")
    export(os.path.join(OUT, "city.glb"))


ONLY = sys.argv[sys.argv.index("--") + 2 :] if "--" in sys.argv else []  # e.g. "-- <out> house car": just these
for build in (house, battery_module, turbine, nuclear, chp, dam, apartment, carport, charger, car, battery_container, pine,
              birch, lamp, garden, sauna, city):
    if not ONLY or build.__name__ in ONLY:
        build()
