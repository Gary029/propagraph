"""Blender scene: the fluoride narrative as a physical evidence table, built from render/scene.json.

Each post is a sheet of newsprint, placed by the day it appeared (x) and its source type (y lane);
the paper stock is tinted by source type, as newspapers print on tinted newsprint. Citations are arched threads; the laundering chain behind the
national headline is lifted and strung in red. Nothing here is decorative: every sheet and thread is
a node or relationship in propagraph.rl.

Run:  blender -b --python render/chain_scene.py -- <out.png> [width height]
"""
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parent
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = str(Path(argv[0]).resolve()) if argv else str(ROOT.parent / "docs" / "chain-render.png")  # absolute: Blender reads relative paths from the drive root
W, H = (int(argv[1]), int(argv[2])) if len(argv) >= 3 else (1920, 1080)
data = json.loads((ROOT / "scene.json").read_text(encoding="utf-8"))

PAPER, SHEET, DESK, INK, GREY, THREAD, RED = "#fcfaf4", "#ebe3d1", "#cfc5b0", "#161513", "#5f5a52", "#9b9384", "#a4161a"
# Source type is printed on the paper stock itself (as newspapers use tinted newsprint), not as a stripe.
STOCK = {"anonymous": "#c4bfb5", "fringe": "#d8c29c", "influencer": "#cbbfd8", "mainstream": "#b6c7da"}
ORIGIN_STOCK = "#d59a94"
LANE = {"anonymous": 0.0, "fringe": 1.6, "influencer": 3.2, "mainstream": 4.8}
DAY = 1.25


def rgb(h, a=1.0):
    h = h.lstrip("#")
    srgb = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in srgb]
    return (*lin, a)


def material(name, colour, rough=0.85, emit=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = rgb(colour)
    b.inputs["Roughness"].default_value = rough
    if emit:
        b.inputs["Emission Color"].default_value = rgb(colour)
        b.inputs["Emission Strength"].default_value = emit
    return m


bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
M = {"paper": material("paper", PAPER, 0.9), "sheet": material("sheet", SHEET, 0.95), "desk": material("desk", DESK, 0.95),
     "ink": material("ink", INK, 0.6), "grey": material("grey", GREY, 0.7), "thread": material("thread", THREAD, 0.8),
     "red": material("red", RED, 0.45, emit=0.25)}
for t, c in STOCK.items():
    M[t] = material(t, c, 0.92)
M["origin"] = material("origin", ORIGIN_STOCK, 0.9)


def box(name, loc, size, mat, bevel=0.0):
    bpy.ops.mesh.primitive_cube_add(location=loc)
    o = bpy.context.object
    o.name = name
    o.scale = (size[0] / 2, size[1] / 2, size[2] / 2)
    o.data.materials.append(mat)
    if bevel:
        mod = o.modifiers.new("bevel", "BEVEL")
        mod.width = bevel
        mod.segments = 2
    return o


# Desk and the newspaper grid: one rule per day, one per source-type lane.
days = max(p["day"] for p in data["posts"])
x_max = (math.ceil(days) + 1) * DAY
box("desk", (x_max / 2 - 0.5, 2.4, -0.06), (x_max + 60, 60, 0.1), M["desk"])
box("sheet", (x_max / 2 - 0.5, 2.4, -0.005), (x_max + 2.2, 7.6, 0.01), M["sheet"])
for d in range(0, math.ceil(days) + 2):
    box(f"day-{d}", (d * DAY - 0.6, 2.4, 0.002), (0.012, 7.2, 0.002), M["grey"])
for t, y in LANE.items():
    box(f"lane-{t}", (x_max / 2 - 0.5, y - 0.8, 0.002), (x_max + 1.6, 0.02 if t != "anonymous" else 0.04, 0.002), M["ink"])

# Sheets: same lane and close days fan out sideways so nothing overlaps.
chain = data["chain"]
placed, pos = {}, {}
for p in data["posts"]:
    key = (p["type"], round(p["day"] / 0.8))
    k = placed.get(key, 0)
    placed[key] = k + 1
    on_chain = p["id"] in chain
    lift = 0.55 if on_chain else 0.0
    x = p["day"] * DAY + (k % 2) * 0.25
    y = LANE[p["type"]] + (-0.45 + 0.3 * (k % 4)) * (0 if on_chain else 1)
    z = 0.012 + 0.016 * (k // 4) + lift
    origin = p["id"] == chain[0]
    stock = M["origin"] if origin else M[p["type"]]
    sheet = box(f"post-{p['id']}", (x, y, z), (0.78, 0.52, 0.012), stock, bevel=0.004)
    sheet.rotation_euler[2] = math.radians(((int(p["id"][-3:]) % 9) - 4) * 1.4) if not on_chain else 0
    # printed lines on the sheet, so it reads as newsprint up close
    for i in range(4):
        box(f"line-{p['id']}-{i}", (x, y - 0.16 + i * 0.1, z + 0.0075), (0.6 if i < 3 else 0.36, 0.018, 0.001), M["grey"])
    if on_chain:  # a slim post holds the lifted sheet off the table
        box(f"pin-{p['id']}", (x, y, lift / 2), (0.02, 0.02, lift), M["ink"])
    pos[p["id"]] = Vector((x, y, z + 0.01))


def thread(a, b, mat, radius):
    mid = (a + b) / 2
    span = (b - a).length
    mid.z += 0.25 + span * 0.12
    curve = bpy.data.curves.new("thread", "CURVE")
    curve.dimensions = "3D"
    curve.bevel_depth = radius
    curve.bevel_resolution = 3
    spl = curve.splines.new("BEZIER")
    spl.bezier_points.add(1)
    p0, p1 = spl.bezier_points
    p0.co, p1.co = a, b
    p0.handle_left = p0.handle_right = a.lerp(mid, 0.6) + Vector((0, 0, 0.15))
    p1.handle_left = p1.handle_right = b.lerp(mid, 0.6) + Vector((0, 0, 0.15))
    o = bpy.data.objects.new("thread", curve)
    o.data.materials.append(mat)
    scene.collection.objects.link(o)


chain_pairs = set(zip(chain[1:], chain[:-1]))
for c in data["cites"]:
    if c["src"] in pos and c["dst"] in pos:
        red = (c["src"], c["dst"]) in chain_pairs
        thread(pos[c["src"]], pos[c["dst"]], M["red"] if red else M["thread"], 0.026 if red else 0.005)

# Light: soft daylight from the upper left, warm paper-coloured world.
sun = bpy.data.lights.new("sun", "SUN")
sun.energy = 4.0
sun.angle = math.radians(6)
sun_o = bpy.data.objects.new("sun", sun)
sun_o.rotation_euler = (math.radians(52), math.radians(-12), math.radians(-40))
scene.collection.objects.link(sun_o)
fill = bpy.data.lights.new("fill", "AREA")
fill.energy = 220
fill.size = 8
fill_o = bpy.data.objects.new("fill", fill)
fill_o.location = (x_max / 2, -6, 6)
fill_o.rotation_euler = (math.radians(55), 0, 0)
scene.collection.objects.link(fill_o)
world = bpy.data.worlds.new("world")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = rgb("#d9d1c0")
world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.35
scene.world = world

# Camera: three-quarter view down the timeline, focused on the middle of the chain.
cam = bpy.data.cameras.new("cam")
cam.lens = 33
cam.dof.use_dof = True
cam.dof.aperture_fstop = 6.0
cam_o = bpy.data.objects.new("cam", cam)
scene.collection.objects.link(cam_o)
scene.camera = cam_o
centre = Vector((x_max / 2 - 0.6, 2.4, 0.3))
focus = sum((pos[i] for i in chain), Vector()) / len(chain)
cam_o.location = centre + Vector((-4.0, -10.6, 9.4))
direction = centre + Vector((-1.4, 0.9, 0)) - cam_o.location
cam_o.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
cam.dof.focus_distance = (focus - cam_o.location).length

scene.render.engine = "BLENDER_EEVEE"
scene.render.resolution_x, scene.render.resolution_y = W, H
scene.render.film_transparent = False
scene.view_settings.view_transform = "Standard"
scene.view_settings.look = "None"
try:
    scene.eevee.taa_render_samples = 64
    scene.eevee.use_shadows = True
except AttributeError:
    pass
if OUT.lower().endswith((".jpg", ".jpeg")):
    scene.render.image_settings.file_format = "JPEG"
    scene.render.image_settings.quality = 86
scene.render.filepath = OUT
bpy.ops.render.render(write_still=True)
print("RENDERED", OUT)
