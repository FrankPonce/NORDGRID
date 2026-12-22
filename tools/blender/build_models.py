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
import sys

import bmesh
import bpy
from mathutils import Vector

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
    box("pad", (6.4, 4.2, 0.12), (0, 0, 0.06), P["concrete"], root, bevel=0.03)
    # containment: cylinder with stiffening rings and a bevelled dome collar
    cylinder("containment", 0.95, 0.95, 1.6, (-1.6, 0.2, 0.12), P["concrete"], root, segs=64)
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
    box("airlock", (0.5, 0.4, 0.55), (-1.6, -0.85, 0.4), P["graphite"], root, bevel=0.03)
    # turbine hall: ribbed cladding, lit window band on the south (-y) face, roof plant
    box("turbine_hall", (2.6, 1.3, 1.1), (0.5, 0.6, 0.67), P["graphite"], root, bevel=0.04)
    for i in range(14):
        box(f"hall_rib_{i}", (0.03, 0.03, 1.0), (-0.72 + i * 0.188, -0.06, 0.67), P["graphite_dark"], root)
    box("hall_band", (2.4, 0.02, 0.16), (0.5, -0.055, 0.95), P["emit_data"], root)
    box("hall_roof", (2.64, 1.34, 0.08), (0.5, 0.6, 1.26), P["graphite_dark"], root, bevel=0.02)
    for k in range(3):
        box(f"roof_unit_{k}", (0.32, 0.28, 0.16), (-0.3 + k * 0.6, 0.7, 1.38), P["metal"], root, bevel=0.02)
    box("switchyard", (1.2, 0.8, 0.04), (0.6, -1.4, 0.14), P["graphite_dark"], root)
    for k in range(4):
        cylinder(f"insulator_{k}", 0.03, 0.03, 0.4, (0.2 + k * 0.26, -1.4, 0.16), P["metal"], root, segs=10)
    # stack with aviation bands
    cylinder("stack", 0.11, 0.08, 2.9, (1.9, -1.1, 0.12), P["concrete"], root, segs=28)
    for k, z in enumerate((2.3, 2.7)):
        cylinder(f"stack_band_{k}", 0.1, 0.095, 0.1, (1.9, -1.1, 0.12 + z), P["frame"], root, segs=28)
    # cooling tower: hyperboloid shell, ribs, lip
    prof = [(0.82, 0), (0.74, 0.35), (0.62, 0.9), (0.54, 1.5), (0.52, 1.8), (0.55, 2.3), (0.6, 2.6)]
    lathe("cooling_tower", prof, (2.2, 0.9, 0.12), P["concrete"], root, segs=72)
    for k in range(24):
        a = 2 * math.pi * k / 24
        r = box(f"tower_leg_{k}", (0.04, 0.04, 0.4), (2.2 + 0.8 * math.cos(a), 0.9 + 0.8 * math.sin(a), 0.32), P["frame"], root)
    cylinder("tower_lip", 0.62, 0.62, 0.06, (2.2, 0.9, 2.69), P["frame"], root, segs=72, cap=False)
    empty("anchor_plume", (2.2, 0.9, 2.8), root)
    export(os.path.join(OUT, "nuclear.glb"))


def chp():
    reset()
    P = palette()
    root = empty("chp")
    box("pad", (3.6, 2.6, 0.1), (0, 0, 0.05), P["concrete"], root, bevel=0.02)
    box("boiler_house", (1.4, 1.2, 1.6), (-0.7, 0, 0.9), P["graphite"], root, bevel=0.04)
    box("plant_hall", (1.6, 1.4, 0.9), (0.7, 0.2, 0.55), P["graphite"], root, bevel=0.04)
    for i in range(6):
        box(f"hall_window_{i}", (0.16, 0.02, 0.32), (0.1 + i * 0.24, 0.91, 0.6), P["emit_warm"], root)
    cylinder("chimney", 0.16, 0.11, 3.4, (-1.2, -0.7, 0.1), P["concrete"], root, segs=28)
    for k, z in enumerate((2.4, 2.9, 3.35)):
        cylinder(f"band_{k}", 0.135, 0.13, 0.12, (-1.2, -0.7, z), P["emit_data"], root, segs=28)
    empty("anchor_plume", (-1.2, -0.7, 3.6), root)
    export(os.path.join(OUT, "chp.glb"))


def dam():
    reset()
    P = palette()
    root = empty("dam")
    R, r, a0, a1 = 3.0, 2.7, math.radians(55), math.radians(125)
    bm = bmesh.new()
    n = 32
    rings = []
    for k in range(n + 1):
        a = a0 + (a1 - a0) * k / n
        rings.append([bm.verts.new((rad * math.cos(a), rad * math.sin(a) - 2.4, z)) for rad, z in
                      ((R, 0), (r, 0), (r + 0.05, 1.5), (R - 0.02, 1.5))])
    for k in range(n):
        a, b = rings[k], rings[k + 1]
        for i in range(4):
            bm.faces.new((a[i], a[(i + 1) % 4], b[(i + 1) % 4], b[i]))
    bm.faces.new(rings[0]); bm.faces.new(list(reversed(rings[-1])))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    obj_from_bm("arch", bm, P["concrete"], root, smooth=False)
    for k in range(5):
        a = math.radians(78 + k * 6)
        box(f"gate_{k}", (0.22, 0.12, 0.3), (2.86 * math.cos(a), 2.86 * math.sin(a) - 2.4, 1.6), P["metal"], root)
    bm = bmesh.new()
    pts = [bm.verts.new((rad * math.cos(a0 + (a1 - a0) * k / n), rad * math.sin(a0 + (a1 - a0) * k / n) - 2.4, 1.3))
           for k in range(n + 1) for rad in (r,)]
    far = [bm.verts.new((0.0, -2.4, 1.3))]  # upstream: fan from the arch's centre to its inner face
    for k in range(n):
        bm.faces.new((pts[k], pts[k + 1], far[0]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    water = mat("Twin_Water", (0.04, 0.12, 0.2), 0.12, 0.1)
    obj_from_bm("reservoir", bm, water, root)
    box("reservoir_basin", (3.4, 3.4, 0.02), (0, -1.9, 1.29), water, root)  # the lake behind the arch
    # valley: a ground pad and two hillside abutments the arch keys into, so the water reads as held back
    box("valley_floor", (7.5, 6.5, 0.1), (0, -0.6, -0.05), P["graphite_dark"], root)
    for side in (-1, 1):
        bm = bmesh.new()
        x0 = side * 1.55
        pts = [(x0, -3.6, 0), (x0 + side * 1.3, -3.6, 0), (x0 + side * 1.3, 2.6, 0), (x0, 2.6, 0),
               (x0 + side * 0.35, -3.2, 1.7), (x0 + side * 1.0, -3.0, 1.85), (x0 + side * 0.95, 1.8, 1.55),
               (x0 + side * 0.4, 1.4, 1.5)]
        v = [bm.verts.new(p) for p in pts]
        for f_ in ((0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)):
            bm.faces.new([v[i] for i in f_])
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        obj_from_bm(f"hillside_{'e' if side > 0 else 'w'}", bm, P["graphite"], root)
    box("powerhouse", (1.0, 0.7, 0.6), (0, 1.0, 0.3), P["graphite"], root, bevel=0.03)
    box("spill_light", (0.6, 0.02, 0.3), (0, 1.36, 0.3), P["emit_data"], root)
    export(os.path.join(OUT, "dam.glb"))


for build in (house, battery_module, turbine, nuclear, chp, dam):
    build()
