"""Réplica de estudo dos planos 1–2 da REF-0035 (0–9,77 s).
Blender -b --factory-startup --python scene.py -- <sprites_dir> <out_dir> [--preview] [--frames a:b] [--step n]
    [--frame-list 0,35,108] [--cache <pasta>] [--build-only]   (ver production/tools/replica/render_driver.py)
"""
import json
import math
import random
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hq  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1:]
SCENE_ARGV = argv
SPR, OUT = Path(argv[0]), Path(argv[1])
PREVIEW = "--preview" in argv
FR = None
if "--frames" in argv:
    a, b = argv[argv.index("--frames") + 1].split(":"); FR = (int(a), int(b))
FPS = 30
END = int(9.77 * FPS)
rng = random.Random(7)
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene


def hexc(h, a=1.0):
    h = h.lstrip("#"); c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return [x ** 2.2 for x in c] + [a]


# ---------------- materiais ----------------
def mat_basic(name, col, rough=0.8, spec=0.3):
    m = bpy.data.materials.new(name); m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = hexc(col); p.inputs["Roughness"].default_value = rough
    p.inputs["Specular IOR Level"].default_value = spec
    return m


def mat_noise(name, c1, c2, scale=3.0, rough=0.85, bump=0.3, stretch=(1, 1, 1), puddles=False, wave=False):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; N = nt.nodes; L = nt.links
    p = N["Principled BSDF"]
    tc = N.new("ShaderNodeTexCoord"); mp = N.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = stretch
    L.new(tc.outputs["Object"], mp.inputs["Vector"])
    if wave:
        tx = N.new("ShaderNodeTexWave"); tx.wave_type = "BANDS"; tx.bands_direction = "X"
        tx.inputs["Scale"].default_value = scale; tx.inputs["Distortion"].default_value = 6
        tx.inputs["Detail"].default_value = 4
        fac = tx.outputs["Fac"]
    else:
        tx = N.new("ShaderNodeTexNoise"); tx.inputs["Scale"].default_value = scale; tx.inputs["Detail"].default_value = 6
        fac = tx.outputs["Fac"]
    L.new(mp.outputs["Vector"], tx.inputs["Vector"])
    ramp = N.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = hexc(c1); ramp.color_ramp.elements[1].color = hexc(c2)
    L.new(fac, ramp.inputs["Fac"]); L.new(ramp.outputs["Color"], p.inputs["Base Color"])
    b = N.new("ShaderNodeBump"); b.inputs["Strength"].default_value = bump
    L.new(fac, b.inputs["Height"]); L.new(b.outputs["Normal"], p.inputs["Normal"])
    p.inputs["Roughness"].default_value = rough
    if puddles:   # poças: manchas de baixa rugosidade, mais escuras/azuladas
        n2 = N.new("ShaderNodeTexNoise"); n2.inputs["Scale"].default_value = 0.08; n2.inputs["Detail"].default_value = 3
        L.new(tc.outputs["Object"], n2.inputs["Vector"])
        r2 = N.new("ShaderNodeValToRGB"); r2.color_ramp.elements[0].position = 0.64; r2.color_ramp.elements[1].position = 0.67
        r2.color_ramp.elements[0].color = (0, 0, 0, 1); r2.color_ramp.elements[1].color = (1, 1, 1, 1)
        L.new(n2.outputs["Fac"], r2.inputs["Fac"])
        mr = N.new("ShaderNodeMix"); mr.data_type = "FLOAT"
        L.new(r2.outputs["Color"], mr.inputs["Factor"]); mr.inputs[2].default_value = rough; mr.inputs[3].default_value = 0.04
        L.new(mr.outputs["Result"], p.inputs["Roughness"])
        mc = N.new("ShaderNodeMix"); mc.data_type = "RGBA"
        L.new(r2.outputs["Color"], mc.inputs["Factor"]); L.new(ramp.outputs["Color"], mc.inputs[6])
        mc.inputs[7].default_value = hexc("#2c3048")
        L.new(mc.outputs[2], p.inputs["Base Color"])
    return m


def mat_emit(name, col, strength=1.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    N = m.node_tree.nodes; L = m.node_tree.links
    N.remove(N["Principled BSDF"]); e = N.new("ShaderNodeEmission")
    e.inputs["Color"].default_value = hexc(col); e.inputs["Strength"].default_value = strength
    L.new(e.outputs[0], N["Material Output"].inputs[0])
    return m


def put(obj, mat=None):
    if mat: obj.data.materials.append(mat)
    for p in obj.data.polygons: p.use_smooth = True
    return obj


def box(loc, size, mat, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(location=loc, rotation=rot)
    o = bpy.context.object; o.scale = (size[0] / 2, size[1] / 2, size[2] / 2)
    o.data.materials.append(mat); return o


def cyl(loc, r, h, mat, rot=(0, 0, 0), v=12):
    bpy.ops.mesh.primitive_cylinder_add(vertices=v, radius=r, depth=h, location=loc, rotation=rot)
    o = bpy.context.object; o.data.materials.append(mat); return o


def blob(loc, scale, mat, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=10, location=loc, rotation=rot)
    o = bpy.context.object; o.scale = scale; return put(o, mat)


# ---------------- render ----------------
r = sc.render
r.resolution_x, r.resolution_y = (540, 960) if PREVIEW else (1080, 1920)
r.fps = FPS; sc.frame_start = FR[0] if FR else 0; sc.frame_end = FR[1] if FR else END
r.engine = "BLENDER_EEVEE"
try:
    sc.eevee.taa_render_samples = 16 if PREVIEW else 48
    sc.eevee.use_shadows = True
    sc.eevee.use_raytracing = True
    sc.eevee.volumetric_end = 700
except AttributeError:
    pass
r.use_motion_blur = True; r.motion_blur_shutter = 0.5
sc.view_settings.view_transform = "AgX"; sc.view_settings.look = "AgX - Medium High Contrast"; sc.view_settings.exposure = 0.08
r.image_settings.file_format = "PNG"
r.filepath = str(OUT / "f_")

# ---------------- céu HDRI (Poly Haven, CC0) ----------------
hq.world_painted()

# luz: sol branco-quente nítido + preenchimento azul-lavanda nas sombras (paleta REF-0035)
bpy.ops.object.light_add(type="SUN", rotation=(math.radians(56), 0, math.radians(-35)))
sun = bpy.context.object; sun.data.energy = 4.6; sun.data.color = (1.0, 0.95, 0.88); sun.data.angle = math.radians(3)
bpy.ops.object.light_add(type="SUN", rotation=(math.radians(48), 0, math.radians(145)))
fill = bpy.context.object; fill.data.energy = 1.15; fill.data.color = (0.62, 0.68, 0.96); fill.data.angle = math.radians(35)
fill.data.use_shadow = False

# ---------------- chão / terra de ninguém ----------------
M_MUD = hq.wet_mud(puddle_cover=0.0, sat=0.95, water_z=-0.06)
bpy.ops.mesh.primitive_plane_add(size=6000, location=(150, 0, -0.45)); g = bpy.context.object
g.data.materials.append(M_MUD)
# Terreno esculpido com crateras profundas + plano d'água real preenchendo cada bacia topográfica!
hq.sculpted_mud_terrain("mud_terrain_1", loc=(0, 35, 0.0), size=160, sub=220, n_craters=54, seed=7, mat=M_MUD, exclude_origin=True)
hq.water_plane("water_1", loc=(0, 35, -0.06), size=160)
M_WOOD = mat_noise("bark", "#3b2d25", "#bba58a", scale=9, bump=1.2, wave=True, stretch=(1, 1, 0.12), rough=0.75)
M_WOOD_L = mat_noise("bark_light", "#4a3528", "#d9b98a", scale=9, bump=1.0, wave=True, stretch=(1, 1, 0.12))
M_CUT = mat_noise("cut", "#9a6f45", "#e8c895", scale=20, bump=0.2, wave=True)
M_DARK = mat_basic("dark", "#2e2622")
M_RUIN = hq.haze_mat("ruin", "#5e6278", "#b9b3d6")
M_POST = mat_basic("post", "#6a4a32")
M_BAG = mat_noise("bag", "#8f7e5c", "#c4b48e", scale=40, bump=0.3)
M_PLANK = hq.pbr("plank", "brown_planks_05", scale=0.9, tint="#a8a6a0", tint_amt=0.9, bump=0.5)
M_CRATE = hq.crate_mat()
MB = hq.sandbag_mat()
M_BLIMP = mat_noise("blimp", "#8a6234", "#d7a868", scale=4, bump=0.3, stretch=(0.3, 1, 1))
M_SMOKE = mat_emit("smoke", "#8a8794", 0.9)


M_PUD = mat_basic("puddle", "#8c97b4", rough=0.03, spec=0.9)
M_PUD.node_tree.nodes["Principled BSDF"].inputs["Metallic"].default_value = 0.75


def crater(x, y, rad, z=0.05, mat=None):
    bpy.ops.mesh.primitive_torus_add(major_radius=rad, minor_radius=rad * 0.28, location=(x, y, z))
    o = bpy.context.object; o.scale.z = 0.35; put(o, mat or M_MUD)
    return o


def set_const(obj):
    """Força interpolação CONSTANT em todos os fcurves (compatível com Blender 4 e 5)."""
    ad = obj.animation_data
    if not ad or not ad.action:
        return
    act = ad.action
    fcs = []
    if hasattr(act, "fcurves"):
        fcs = list(act.fcurves)
    else:
        for layer in act.layers:
            for strip in layer.strips:
                for cb in strip.channelbags:
                    fcs += list(cb.fcurves)
    for fc in fcs:
        if fc.data_path == "hide_render":
            for k in fc.keyframe_points:
                k.interpolation = "CONSTANT"


def hedgehog(x, y, s=1.0, z=0.0):   # cavalo-de-frisa
    for a in (35, -35):
        cyl((x, y, z + 0.45 * s), 0.04 * s, 1.4 * s, M_POST, rot=(0, math.radians(a), 0), v=6)
    cyl((x, y, z + 0.45 * s), 0.04 * s, 1.6 * s, M_POST, rot=(math.radians(90), 0, 0), v=6)


def tree_mesh(loc, h=7.5, r0=0.85, r1=0.66, mat=M_WOOD, name="tree"):
    bpy.ops.mesh.primitive_cone_add(vertices=48, radius1=r0, radius2=r1, depth=h, location=(loc[0], loc[1], loc[2] + h / 2))
    t = bpy.context.object; t.name = name
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.subdivide(number_cuts=14); bpy.ops.object.mode_set(mode="OBJECT")
    tex = bpy.data.textures.new(name + "_d", "WOOD"); tex.wood_type = "BANDNOISE"; tex.noise_scale = 0.25; tex.turbulence = 8
    d = t.modifiers.new("disp", "DISPLACE"); d.texture = tex; d.strength = 0.12; d.texture_coords = "LOCAL"
    put(t, mat)
    # topo quebrado: lascas
    for i in range(5):
        a = i / 5 * math.tau + rng.uniform(-.3, .3)
        bpy.ops.mesh.primitive_cone_add(vertices=6, radius1=0.16, depth=rng.uniform(0.6, 1.3),
                                        location=(loc[0] + math.cos(a) * r1 * 0.7, loc[1] + math.sin(a) * r1 * 0.7, loc[2] + h + 0.3),
                                        rotation=(math.cos(a) * 0.25, -math.sin(a) * 0.25, 0))
        s = bpy.context.object; put(s, mat); s.parent = t; s.matrix_parent_inverse = t.matrix_world.inverted()
    return t


# ===== CENA 1 (x≈0): árvore, soldado, dirigível =====
M_BARK = hq.bark_mat("bark_hq", ridge="#a2835e", groove="#2a1c12", mid="#6e5238")
M_BARK_L = hq.bark_mat("bark_hq_fake", ridge="#b4966f", groove="#2e2016", mid="#7c6044")
stump = hq.sculpted_trunk("stump", h=0.45, broken=False, stump=True, mat=M_BARK, rings=24)
stump.scale = (1.24, 1.24, 1.0)
cap = cyl((0, 0, 0.44), 0.62, 0.01, M_CUT, v=64)
cap.hide_render = True; cap.keyframe_insert("hide_render", frame=0); cap.hide_render = False; cap.keyframe_insert("hide_render", frame=40)
set_const(cap)
real = hq.sculpted_trunk("real_tree", h=7.3, z0=0.45, seed=0, mat=M_BARK)
hq.splinters(real, 7.3, 0.5, M_BARK, seed=1, n=7)
real.scale = (1.24, 1.24, 1.05)
fake = hq.sculpted_trunk("fake_tree", h=7.3, z0=0.45, seed=3, mat=M_BARK_L, collar=True)
hq.splinters(fake, 7.3, 0.5, M_BARK_L, seed=4, n=7)
fake.scale = (1.24, 1.24, 1.05)
real.location.z = 0.45
for c in range(34):
    o = hq.cheval((rng.uniform(-34, 34), rng.uniform(5, 56), 0), rot=rng.uniform(0, 3.14), size=rng.uniform(1.0, 1.35), seed=c)
# Estacas ferrugem densas em zigue-zague no 1º plano inferior e meio (4,8 s — igual à referência)
for k, (y0, y1, n_st) in enumerate(((-13.5, -12.8, 26), (-11.2, -10.8, 22), (-7.2, -7.8, 14), (-3.0, -2.6, 12), (4.5, 5.0, 14), (13.0, 12.2, 16), (26.0, 25.0, 18))):
    sl = hq.stake_line((-16, y0, -0.05), (16, y1, -0.05), n=n_st, h=0.95, seed=k)
    if y0 < 6:   # só aparecem no plano aéreo (3,7 s+): não cruzar os closes do soldado
        for ch in [sl] + list(sl.children_recursive):
            ch.hide_render = True; ch.keyframe_insert("hide_render", frame=0)
            ch.hide_render = False; ch.keyframe_insert("hide_render", frame=int(3.7 * 30))
            set_const(ch)
# Cercas de madeira pesadas, tortas e iluminadas pelo sol no 1º e 2º plano de 4,8 s (agrupamentos orgânicos)
for k, (p0, p1, pts) in enumerate((
    ((-9.8, -8.8, -0.05), (-2.2, -8.2, -0.05), 5),
    ((-0.5, -8.5, -0.05), (7.6, -10.2, -0.05), 5),
    ((-14.0, -5.5, -0.05), (-9.5, -6.2, -0.05), 3),
    ((-11.5, 14.5, -0.05), (-3.2, 15.2, -0.05), 5),
    ((3.0, 16.5, -0.05), (11.5, 15.6, -0.05), 5),
    ((-14.5, 30.0, -0.05), (14.5, 29.0, -0.05), 11),
)):
    tf = hq.trench_fence(p0, p1, posts=pts, h=1.22, seed=400 + k)
    if p0[1] < 6:
        for ch in [tf] + list(tf.children_recursive):
            ch.hide_render = True; ch.keyframe_insert("hide_render", frame=0)
            ch.hide_render = False; ch.keyframe_insert("hide_render", frame=int(3.7 * 30))
            set_const(ch)
# Destroços e caixas quebradas espalhadas pelo campo de batalha (4,8 s)
for k in range(18):
    dx, dy = rng.uniform(-16, 16), rng.uniform(-11, 32)
    if abs(dx) < 3.5 and abs(dy) < 3.5:
        continue
    box((dx, dy, 0.08), (rng.uniform(0.35, 0.8), rng.uniform(0.25, 0.5), rng.uniform(0.18, 0.42)), M_CRATE if k % 2 else M_WOOD_L, rot=(rng.uniform(-.25, .25), rng.uniform(-.25, .25), rng.uniform(0, 3.14)))
# Muralha espessa de 3 fiadas de sacos de areia bege ao fundo + caixas de trincheira atrás (4,8 s)
for row in range(3):
    for i in range(125):
        hq.sandbag((-75 + i * 1.2 + (row % 2) * 0.5, 62 + row * 0.25, 0.28 + row * 0.38),
                   size=(1.35, 0.72, 0.48), rot=(rng.uniform(-.06, .06), rng.uniform(-.06, .06), rng.uniform(-.1, .1)), mat=MB)
for cx in (-18, -6, 9, 22):
    box((cx, 64.2, 0.9), (1.8, 1.2, 1.1), M_CRATE, rot=(0, 0, rng.uniform(-.15, .15)))
# Planície verde-oliva texturizada com campos/divisa diagonal + postes mais presentes e fios escuros
hq.distant_plain(loc=(0, 765, 0.05), w=1800, d=1400, col_near="#7c8478", col_far="#bcc4d4")
hq.utility_poles(-105, 105, 96, z=0.0, n=6, h=9.2)
for c in range(4):   # cavaletes grandes no primeiro plano do aéreo
    cv = hq.cheval((rng.uniform(-7, 9), rng.uniform(-10, -6), 0), rot=rng.uniform(0, 3.14), size=1.3, seed=300 + c)
    for ch in [cv] + list(cv.children_recursive):   # só no plano aéreo
        ch.hide_render = True; ch.keyframe_insert("hide_render", frame=0)
        ch.hide_render = False; ch.keyframe_insert("hide_render", frame=int(3.7 * 30))
        set_const(ch)

# cascas voando (lascas) — animadas
chips = []
for i in range(28):
    c = box((0, 0, -5), (0.09, 0.03, 0.06), M_CUT); chips.append(c)
# dirigível
blimp = hq.blimp((-3, 3, 16))
cable = hq.cable((0, 0, 0), (0, 0, 1), r=0.03)


# ===== CENA 2 (x≈300): trincheira alemã =====
X2 = 300
Z2 = 2.1
# Lama molhada real com crateras profundas + plano d'água topográfico (começa em y>=1.0 p/ não vazar nos sacos!)
M_TRENCH_MUD = hq.wet_mud(puddle_cover=0.0, sat=0.95, water_z=Z2 - 0.24)
box((X2, 200.95, (Z2 - 0.45) / 2), (320, 400, Z2 - 0.45), M_TRENCH_MUD)
hq.sculpted_mud_terrain("mud_terrain_2", loc=(X2 + 2, 66.0, Z2), size=130, sub=180, n_craters=42, seed=19, mat=M_TRENCH_MUD, exclude_origin=False)
hq.water_plane("water_2", loc=(X2 + 2, 66.0, Z2 - 0.24), size=130)
M_FLOOR = hq.pbr("tfloor", "brown_planks_05", scale=0.8, tint="#5a4330", tint_amt=0.7, bump=0.6)
M_WALL = hq.corrugated_mat("trench_metal", base="#9492a0", seam="#2e2c34", panel_w=1.45, rib_scale=7.5)
box((X2, -5, 0.01), (30, 10, 0.02), M_FLOOR)
box((X2, 0.15, 0.8), (30, 0.3, 1.6), M_WALL)                    # parede metálica corrugada cinza
for row in range(5):                                            # parapeito de sacos (5 fiadas p/ mostrar árvore ao fundo em 6,4 s)
    for i in range(80):
        hq.sandbag((X2 - 12 + i * 0.34 + (row % 2) * 0.17 + rng.uniform(-.03, .03), 0.42 + row * 0.05, 1.62 + row * 0.145),
                   size=(0.4, 0.3, 0.17), rot=(rng.uniform(-.06, .06), rng.uniform(-.06, .06), rng.uniform(-.12, .12)), mat=MB)
for dx in (-0.6, 0.55):
    for k in range(2):                                         # caixas de munição empilhadas
        box((X2 + dx, -0.45, 0.2 + k * 0.4), (0.5, 0.36, 0.38), M_CRATE, rot=(0, 0, rng.uniform(-.08, .08)))
        box((X2 + dx, -0.45, 0.2 + k * 0.4 + 0.12), (0.52, 0.38, 0.04), M_DARK)
M_CRATE_WOOD = mat_noise("crate_wood", "#8a6842", "#c8a472", scale=12, bump=0.25, rough=0.72)


def straight_ladder(loc, h=2.6, w=0.52, rungs=7, rot=(0, 0, 0), mat=M_CRATE_WOOD):
    """Escada reta de madeira (2 longarinas + degraus) igual à referência."""
    root = bpy.data.objects.new("ladder_root", None)
    sc.collection.objects.link(root); root.location = loc; root.rotation_euler = rot
    for sx in (-w / 2, w / 2):
        r = box((sx, 0, h / 2), (0.055, 0.065, h), mat); r.parent = root
    for k in range(rungs):
        z = 0.25 + k * (h - 0.45) / max(rungs - 1, 1)
        rg = box((0, 0, z), (w - 0.04, 0.04, 0.045), mat); rg.parent = root
    return root


# Escada reta atrás do soldado da esquerda (6,4 s)
straight_ladder((X2 - 1.18, -0.18, 0.0), h=2.45, w=0.46, rungs=7, rot=(math.radians(14), 0, math.radians(6)))
# Caixas abertas embutidas nos sacos (6,4 s esquerda/direita e 8,8 s em ~38% X com 2 sacos em cima)
hq.open_crate((X2 - 1.65, 0.42, 2.38), M_CRATE_WOOD, M_DARK, size=(0.56, 0.42, 0.34))
hq.open_crate((X2 + 1.85, 0.42, 2.38), M_CRATE_WOOD, M_DARK, size=(0.62, 0.44, 0.36))
for sdx in (-0.15, 0.16):
    hq.sandbag((X2 + 1.85 + sdx, 0.45, 2.63), size=(0.34, 0.28, 0.15), rot=(0, 0, rng.uniform(-.05, .05)), mat=MB)
# Escada reta vertical encostada na parede em 8,8 s (~62% X, à direita da caixa)
lad = straight_ladder((X2 + 2.62, -0.02, 0.0), h=2.45, w=0.48, rungs=7, rot=(math.radians(5), 0, 0))
for ch in [lad] + list(lad.children_recursive):   # só no plano 8,4 s+
    ch.hide_render = True; ch.keyframe_insert("hide_render", frame=0)
    ch.hide_render = False; ch.keyframe_insert("hide_render", frame=int(8.4 * 30))
    set_const(ch)
for k in range(14):   # lascas paradas aos pés do soldado (3,2 s)
    c = box((1.6 + rng.uniform(-0.6, 0.6), -0.3 + rng.uniform(-0.5, 0.4), 0.02), (0.09, 0.03, 0.05), M_CUT); c.rotation_euler.z = rng.uniform(0, 3.14)
    c.hide_render = True; c.keyframe_insert("hide_render", frame=0)
    c.hide_render = False; c.keyframe_insert("hide_render", frame=int(2.9 * FPS)); set_const(c)
hq.import_model("wooden_lantern_01", loc=(X2 - 1.0, -0.35, 1.45), scale=0.7)
blob((X2 - 1.0, -0.35, 1.62), (0.06, 0.06, 0.08), mat_emit("lamp", "#ffdc78", 32))
# Luz quente dourada da lanterna iluminando a escada e os sacos ao redor (igual à referência!)
bpy.ops.object.light_add(type="POINT", location=(X2 - 1.02, -0.42, 1.72))
lan_l = bpy.context.object.data; lan_l.energy = 36; lan_l.color = (1.0, 0.78, 0.36); lan_l.shadow_soft_size = 0.35
# Sacos no parapeito traseiro: moldura no canto inferior esquerdo de 6,4 s + rodapé de 8,8 s
for i in range(4):
    hq.sandbag((X2 + 0.15 + i * 0.42, -2.25 - (i % 2) * 0.05, 1.32), size=(0.52, 0.38, 0.20), mat=MB)
for i in range(12):
    hq.sandbag((X2 + 1.5 + i * 0.42, -2.35 - (i % 2) * 0.04, 1.08), size=(0.46, 0.34, 0.18), mat=MB)
far = hq.sculpted_trunk("far_fake", h=7.8, z0=0.45, seed=5, mat=M_BARK_L, rings=120, seg=96); hq.splinters(far, 7.8, 0.5, M_BARK_L, seed=6, n=7); far.location = (X2 + 3.2, 54, Z2); far.scale = (1.24, 1.24, 1.05)
# Árvore distante no canto superior direito do plano 6,4 s (oculta após 8,20 s fora do quadro)
far64 = hq.sculpted_trunk("far_fake_64", h=7.6, z0=0.45, seed=5, mat=M_BARK_L, rings=80, seg=64); hq.splinters(far64, 7.6, 0.5, M_BARK_L, seed=6, n=7); far64.location = (X2 - 12.5, 50, Z2); far64.scale = (1.24, 1.24, 1.05)
for ch in [far64] + list(far64.children_recursive):
    ch.hide_render = True; ch.keyframe_insert("hide_render", frame=0)
    ch.hide_render = False; ch.keyframe_insert("hide_render", frame=int(5.86 * FPS))
    ch.hide_render = True; ch.keyframe_insert("hide_render", frame=int(8.22 * FPS))
    set_const(ch)
for c in range(70):
    hq.cheval((X2 + rng.uniform(-45, 45), rng.uniform(10, 110), Z2), rot=rng.uniform(0, 3.14), size=rng.uniform(1.0, 1.3), seed=100 + c)
for k, yy in enumerate((12, 18, 26, 36, 48, 62, 74)):
    hq.stake_line((X2 - 32, yy, Z2), (X2 + 32, yy + rng.uniform(-2, 2), Z2), n=18, seed=200 + k)
# Cercas de madeira iluminadas no campo atrás da trincheira (6,4 s e 8,8 s)
for k, (p0, p1) in enumerate((
    ((X2 - 14, 24, Z2), (X2 - 2, 25, Z2)),
    ((X2 + 1, 22, Z2), (X2 + 13, 21, Z2)),
    ((X2 - 10, 42, Z2), (X2 + 10, 41, Z2)),
)):
    hq.trench_fence(p0, p1, posts=5, h=1.2, seed=500 + k)
# Linha de sacos distante + planície texturizada + postes + ruínas APENAS na esquerda distante de 6,4 s
for row in range(2):
    for i in range(95):
        hq.sandbag((X2 - 48 + i * 1.1 + (row % 2) * 0.4, 78 + row * 0.2, Z2 + 0.28 + row * 0.36), size=(1.2, 0.6, 0.45), rot=(0, 0, rng.uniform(-.08, .08)), mat=MB)
hq.distant_plain(loc=(X2, 775, Z2 + 0.05), w=1800, d=1400, col_near="#7c8478", col_far="#bcc4d4")
hq.utility_poles(X2 - 45, X2 + 45, 92, z=Z2, n=6, h=8.8)
hq.city(X2 - 155, X2 - 108, 145, seed=9, z=Z2)



# ---------------- sprites (planos sempre de frente p/ câmera) ----------------
def sprite(png, loc, height, cam, shadow=True):
    img = bpy.data.images.load(str(SPR / png))
    w_, h_ = img.size
    m = bpy.data.materials.new(png); m.use_nodes = True
    N = m.node_tree.nodes; L = m.node_tree.links
    N.remove(N["Principled BSDF"])
    t = N.new("ShaderNodeTexImage"); t.image = img
    e = N.new("ShaderNodeEmission"); e.inputs["Strength"].default_value = 1.0
    tr = N.new("ShaderNodeBsdfTransparent"); mix = N.new("ShaderNodeMixShader")
    L.new(t.outputs["Color"], e.inputs["Color"]); L.new(t.outputs["Alpha"], mix.inputs[0])
    L.new(tr.outputs[0], mix.inputs[1]); L.new(e.outputs[0], mix.inputs[2])
    L.new(mix.outputs[0], N["Material Output"].inputs[0])
    try:
        m.surface_render_method = "DITHERED"
    except AttributeError:
        pass
    bpy.ops.mesh.primitive_plane_add(size=1, location=loc)
    o = bpy.context.object; o.name = "spr_" + Path(png).stem; o.data.materials.append(m); o.visible_shadow = False
    from mathutils import Matrix
    o.data.transform(Matrix.Rotation(math.radians(90), 4, "X"))   # plano em pé (normal -Y)
    for v in o.data.vertices: v.co.z += 0.5          # origem nos pés
    o.scale = (height * w_ / h_, 1, height)
    c = o.constraints.new("LOCKED_TRACK"); c.target = cam; c.track_axis = "TRACK_NEGATIVE_Y"; c.lock_axis = "LOCK_Z"
    if shadow: hq.contact_shadow(loc)
    return o


def vis(o, ranges):
    """mostra o objeto só nos intervalos de frame dados."""
    o.hide_render = True; o.keyframe_insert("hide_render", frame=0)
    for a, b in ranges:
        o.hide_render = False; o.keyframe_insert("hide_render", frame=a)
        o.hide_render = True; o.keyframe_insert("hide_render", frame=b)
    set_const(o)


# ---------------- câmera ----------------
bpy.ops.object.camera_add(); cam = bpy.context.object; sc.camera = cam
bpy.ops.object.empty_add(); tgt = bpy.context.object
tc_ = cam.constraints.new("TRACK_TO"); tc_.target = tgt; tc_.track_axis = "TRACK_NEGATIVE_Z"; tc_.up_axis = "UP_Y"
cam.data.dof.use_dof = True; cam.data.dof.focus_object = tgt; cam.data.dof.aperture_fstop = 11
cam.data.clip_end = 2000
# Plumas de fumaça volumétricas visíveis e animadas (subindo e derivando com o vento!)
for idx, (sx, sy, sz, sw, sh, op) in enumerate((
    (-48, 120, 0, 26, 48, 0.55),
    (36, 145, 0, 28, 52, 0.50),
    (X2 - 132, 138, Z2, 26, 52, 0.75),
    (X2 - 118, 142, Z2, 22, 44, 0.70),
)):
    sm = hq.smoke_card((sx, sy, sz), sw, sh, col="#a8a4b0", opacity=op)
    sm.location = (sx, sy, sz); sm.keyframe_insert("location", frame=0)
    sm.location = (sx + 6.5, sy, sz + 3.2); sm.keyframe_insert("location", frame=END)
# (criada depois da câmera: o LOCKED_TRACK precisa de scene.camera)
# Névoa solar dourada suave atrás do parapeito em 6,4 s (oculta após 8,1 s)
warm_haze = hq.smoke_card((X2 + 0.1, 6.5, 2.8), 4.8, 4.2, col="#ffd99a", opacity=0.20)
warm_haze.hide_render = True; warm_haze.keyframe_insert("hide_render", frame=0)
warm_haze.hide_render = False; warm_haze.keyframe_insert("hide_render", frame=int(5.85 * FPS))
warm_haze.hide_render = True; warm_haze.keyframe_insert("hide_render", frame=int(8.15 * FPS))
set_const(warm_haze)
# Bruma solar dourada animada passando atrás da trincheira em 6,4 s
warm_haze.location = (X2 - 0.8, 6.5, 2.8); warm_haze.keyframe_insert("location", frame=int(5.85 * FPS))
warm_haze.location = (X2 + 1.2, 6.5, 3.1); warm_haze.keyframe_insert("location", frame=int(8.15 * FPS))
# Névoa suave apenas no horizonte distante da trincheira
hq.smoke_card((X2 + 4, 210, Z2 + 1.0), 420, 18, col="#b8c4c8", opacity=0.22)


def F(t): return round(t * FPS)


# (tempo, posição câmera, alvo, lente, interpolação até a próxima chave)
# (tempo, posição câmera, alvo, lente, interpolação até a próxima chave) — fonte: camera_keys.json
# (editável à mão ou pelo solver de enquadramento: production/tools/replica/frame_solver.py)
CAM_JSON = Path(__file__).resolve().parent / "camera_keys.json"
KEYS = [(k["t"], tuple(k["cam"]), tuple(k["tgt"]), k["lens"], k["interp"]) for k in json.load(open(CAM_JSON))["keys"]]
for t, cl, tl, lens, _ in KEYS:
    cam.location = cl; cam.keyframe_insert("location", frame=F(t))
    tgt.location = tl; tgt.keyframe_insert("location", frame=F(t))
    cam.data.lens = lens; cam.data.keyframe_insert("lens", frame=F(t))


def set_interp(obj):
    ad = obj.animation_data
    if not ad or not ad.action: return
    fcs = []
    act = ad.action
    if hasattr(act, "fcurves"):
        fcs = list(act.fcurves)
    else:  # Blender 5 (actions em camadas)
        for layer in act.layers:
            for strip in layer.strips:
                for cb in strip.channelbags:
                    fcs += list(cb.fcurves)
    keymode = {F(t): m for t, *_, m in KEYS}
    for fc in fcs:
        for k in fc.keyframe_points:
            m = keymode.get(int(round(k.co.x)), "LIN")
            if m == "CONST": k.interpolation = "CONSTANT"
            elif m == "LIN": k.interpolation = "LINEAR"
            elif m == "OUT": k.interpolation = "EXPO"; k.easing = "EASE_OUT"
            else: k.interpolation = "SINE"; k.easing = "EASE_IN_OUT"
    return fcs


set_interp(cam); set_interp(tgt); set_interp(cam.data)

# ---------------- animação de objetos ----------------
# árvore real: some puxada para cima ANTES de o dirigível descer (ZERO sobreposição/clipping!)
real.location = (0, 0, 0.45); real.keyframe_insert("location", frame=F(0.95))
real.location = (0, 0.2, 7.2); real.keyframe_insert("location", frame=F(1.22))
for ch in [real] + list(real.children_recursive):
    ch.hide_render = False; ch.keyframe_insert("hide_render", frame=0)
    ch.hide_render = True; ch.keyframe_insert("hide_render", frame=F(1.23))
    set_const(ch)
# árvore falsa: aparece só depois de real sumir (1,24 s) e pousa no toco em 2,78 s (antes de 2,95 s!)
fake.location = (0, 0.3, 6.2); fake.keyframe_insert("location", frame=F(1.24))
fake.location = (0, 0.2, 3.6); fake.keyframe_insert("location", frame=F(1.60))
fake.location = (0, 0.1, 1.1); fake.keyframe_insert("location", frame=F(2.55))
fake.location = (0, 0, 0.45); fake.keyframe_insert("location", frame=F(2.78))
for ch in [fake] + list(fake.children_recursive):
    ch.hide_render = True; ch.keyframe_insert("hide_render", frame=0)
    ch.hide_render = False; ch.keyframe_insert("hide_render", frame=F(1.24))
    if "collar" in ch.name:
        ch.hide_render = True; ch.keyframe_insert("hide_render", frame=F(2.76))
    set_const(ch)
blimp.location = (-1.5, 3, 42); blimp.keyframe_insert("location", frame=0)
blimp.location = (-1.5, 3, 40); blimp.keyframe_insert("location", frame=F(1.23))
blimp.location = (-2.6, 2.5, 21.5); blimp.keyframe_insert("location", frame=F(1.48))
blimp.location = (-2.4, 2.5, 21.7); blimp.keyframe_insert("location", frame=F(2.80))
blimp.location = (-6, 3, 48); blimp.keyframe_insert("location", frame=F(2.95))
# cabo: liga o topo da árvore falsa ao cesto, quadro a quadro (as duas pontas sempre presas)
basket = next(o for o in blimp.children_recursive if o.name.startswith("cesto") and o.type == "MESH")
CABLE_ON, CABLE_OFF = F(1.24), F(2.79)
cable.hide_render = True; cable.keyframe_insert("hide_render", frame=0)
cable.hide_render = False; cable.keyframe_insert("hide_render", frame=CABLE_ON)
cable.hide_render = True; cable.keyframe_insert("hide_render", frame=CABLE_OFF)
set_const(cable)
for fr in range(CABLE_ON, CABLE_OFF + 1):
    sc.frame_set(fr)
    cs = [fake.matrix_world @ Vector(c) for c in fake.bound_box]
    p0 = Vector((sum(c.x for c in cs) / 8, sum(c.y for c in cs) / 8, max(c.z for c in cs) - 0.6))   # topo do tronco (dentro da copa)
    p1 = basket.matrix_world @ Vector((0, 0, -1.0))                              # fundo do cesto
    d = p1 - p0
    cable.location = p0; cable.rotation_euler = d.to_track_quat("Z", "Y").to_euler(); cable.scale = (1, 1, max(d.length, 0.01))
    for path in ("location", "rotation_euler", "scale"):
        cable.keyframe_insert(path, frame=fr)
sc.frame_set(0)
# lascas: duas rajadas (golpe 0,25 s e corte 0,95 s), balísticas
for i, c in enumerate(chips):
    t0 = 0.25 if i < 12 else 0.95
    p0 = Vector((rng.uniform(-0.4, 0.6), -0.6, rng.uniform(0.3, 1.2)))
    v = Vector((rng.uniform(-1.5, 3.5), rng.uniform(-3, -0.5), rng.uniform(2, 5)))
    c.location = (0, 0, -5); c.keyframe_insert("location", frame=F(t0) - 1)
    for k in range(0, 40, 2):
        tt = k / FPS; pos = p0 + v * tt + Vector((0, 0, -4.9 * tt * tt))
        if pos.z < 0.03: pos.z = 0.03
        c.location = pos; c.rotation_euler = (tt * 9 + i, tt * 7, tt * 5)
        c.keyframe_insert("location", frame=F(t0) + k); c.keyframe_insert("rotation_euler", frame=F(t0) + k)

# soldados — cada personagem é uma sequência determinística sem lacunas nem sobreposições
def animate_char(loc, height, seq, shadow=True, start_f=None, end_f=None):
    """Converte (nome, t0, t1) em intervalos frame-a-frame exclusivos (ZERO lacunas e ZERO sobreposições)."""
    f_min = F(min(t0 for _, t0, _ in seq)) if start_f is None else start_f
    f_max = F(max(t1 for _, _, t1 in seq)) if end_f is None else end_f
    timeline = {}
    for name, t0, t1 in seq:
        a, b = F(t0), F(t1)
        for fr in range(a, b):
            timeline[fr] = name
    # Preenche qualquer lacuna de 1+ frames com o último sprite válido para NUNCA sumir o personagem
    last_name = seq[0][0]
    for fr in range(f_min, f_max):
        if fr in timeline:
            last_name = timeline[fr]
        else:
            timeline[fr] = last_name
    # Agrupa em faixas contíguas por sprite
    by_name = {}
    cur_name, cur_start = None, None
    for fr in range(f_min, f_max + 1):
        nm = timeline.get(fr) if fr < f_max else None
        if nm != cur_name:
            if cur_name is not None:
                by_name.setdefault(cur_name, []).append((cur_start, fr))
            cur_name, cur_start = nm, fr
    for name, rng_ in by_name.items():
        o = sprite(name + ".png", loc, height, cam, shadow=False)
        vis(o, rng_)
    if shadow:
        vis(hq.contact_shadow(loc), [(f_min, f_max)])


animate_char((1.75, -0.8, 0), 2.3, [
    ("brit_chop_up", 0.0, 0.1), ("brit_chop_up2", 0.1, 0.15), ("brit_chop_mid", 0.15, 0.2), ("brit_chop_impact", 0.2, 0.3), ("brit_chop_down", 0.3, 0.5),
    ("brit_chop_up2", 0.5, 0.56), ("brit_chop_up", 0.56, 0.6), ("brit_chop_up_blink", 0.6, 0.68), ("brit_chop_up2", 0.68, 0.73),
    ("brit_chop_mid_strain", 0.73, 0.8), ("brit_chop_impact", 0.8, 0.93), ("brit_chop_down", 0.93, 1.6)])
animate_char((1.6, -0.3, 0), 2.3, [("brit_pole", 1.6, 5.87)])
# Lip-sync expressivo com 3 formatos de boca (5,95 s -> 8,05 s) + piscadas
talk = [("ger_lantern", 5.87, 5.95)]
mouth_cycle = ["ger_lantern_talk", "ger_lantern_talk2", "ger_lantern_talk", "ger_lantern"]
t = 5.95
step_i = 0
while t < 8.05:
    t_end = min(t + 3 / 30, 8.05)
    talk.append((mouth_cycle[step_i % len(mouth_cycle)], t, t_end))
    t = t_end; step_i += 1
talk.append(("ger_lantern", 8.05, 9.8))
talk.append(("ger_lantern_blink", 6.9, 6.97))   # piscar sem lacunas!
animate_char((X2 - 0.6, -0.45, 0.8), 2.25, talk)
animate_char((X2 + 0.55, -0.45, 0.8), 2.25, [
    ("ger_bored", 5.87, 7.05), ("ger_bored_talk", 7.05, 7.22), ("ger_bored", 7.22, 7.32),
    ("ger_bored_talk", 7.32, 7.45), ("ger_bored", 7.45, 7.55), ("ger_bored_blink", 7.55, 7.65),
    ("ger_bored", 7.65, 9.8)])

if "--step" in argv:
    sc.frame_step = int(argv[argv.index("--step") + 1])
# final comum: --build-only, --frame-list, --cache (reaproveita quadros que não mudaram)
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "replica"))
import render_driver  # noqa: E402
render_driver.run(argv, OUT)
