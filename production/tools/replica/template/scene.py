"""Réplica de estudo de __REF__ — cena inicial gerada por new_replica.py (preencher a partir daqui).

Blender -b --factory-startup --python scene.py -- <sprites_dir> <out_dir> [--preview] [--frames a:b] [--step n]
    [--frame-list 0,35,108] [--cache <pasta>] [--build-only]

Antes de modelar, ler brain/RICKSCLIPS_BLENDER_PLAYBOOK.md e reaproveitar a biblioteca
(library/scenarios/env_kit.py, library/characters/char_studio.py, library/assets3d/blender_kit.py)
e o hq.py da réplica REF-0035 (production/study/ref0035-replica/hq.py: tronco esculpido, sacos, céu, sombras).
Regras de reprodutibilidade: toda aleatoriedade com random.Random(semente); nada de mathutils.noise.noise_vector.
Sprites: nomear "spr_<nome>"; sombras de contato com "shadow" no nome (o lint confere as duas coisas).
"""
import json
import math
import random
import sys
from pathlib import Path

import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parent
argv = sys.argv[sys.argv.index("--") + 1:]
SPR, OUT = Path(argv[0]), Path(argv[1])
PREVIEW = "--preview" in argv
FR = tuple(int(x) for x in argv[argv.index("--frames") + 1].split(":")) if "--frames" in argv else None
CFG = json.loads((HERE / "replica.json").read_text())
CAM = json.loads((HERE / "camera_keys.json").read_text())
FPS = CAM.get("fps", 30)
END = int(round(CFG["dur"] * FPS)) - 1
F = lambda t: int(round(t * FPS))
rng = random.Random(7)

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene

# ---------------- render ----------------
r = sc.render
w, h = CAM.get("res", [1080, 1920])
r.resolution_x, r.resolution_y = (w // 2, h // 2) if PREVIEW else (w, h)
r.fps = FPS; sc.frame_start = FR[0] if FR else 0; sc.frame_end = FR[1] if FR else END
r.engine = "BLENDER_EEVEE"
try:
    sc.eevee.taa_render_samples = 16 if PREVIEW else 48
    sc.eevee.use_shadows = True
    sc.eevee.use_raytracing = True
except AttributeError:
    pass
r.use_motion_blur = True; r.motion_blur_shutter = 0.5
r.filepath = str(OUT / "f_")
sc.view_settings.view_transform = "AgX"

# ---------------- mundo provisório (substituir pelo céu/cenário da referência) ----------------
world = bpy.data.worlds.new("ceu"); sc.world = world; world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.45, 0.62, 0.95, 1)
bpy.ops.mesh.primitive_plane_add(size=600, location=(0, 0, 0)); chao = bpy.context.object; chao.name = "chao"
m = bpy.data.materials.new("chao"); m.use_nodes = True
m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.42, 0.25, 0.16, 1)
chao.data.materials.append(m)
bpy.ops.object.light_add(type="SUN", rotation=(math.radians(50), 0, math.radians(30))); bpy.context.object.data.energy = 3.5

# ---------------- câmera: camera_keys.json (o frame_solver.py ajusta a inclinação) ----------------
bpy.ops.object.camera_add(); cam = bpy.context.object; sc.camera = cam
bpy.ops.object.empty_add(); tgt = bpy.context.object; tgt.name = "cam_alvo"
tc = cam.constraints.new("TRACK_TO"); tc.target = tgt; tc.track_axis = "TRACK_NEGATIVE_Z"; tc.up_axis = "UP_Y"
KEYS = CAM["keys"]
for k in KEYS:
    cam.location = k["cam"]; cam.keyframe_insert("location", frame=F(k["t"]))
    tgt.location = k["tgt"]; tgt.keyframe_insert("location", frame=F(k["t"]))
    cam.data.lens = k["lens"]; cam.data.keyframe_insert("lens", frame=F(k["t"]))


def _fcurves(idb):
    ad = idb.animation_data
    if not ad or not ad.action:
        return []
    act = ad.action
    if hasattr(act, "fcurves"):
        return list(act.fcurves)
    out = []
    for layer in act.layers:
        for strip in layer.strips:
            for cb in strip.channelbags:
                out += list(cb.fcurves)
    return out


MODE = {F(k["t"]): k["interp"] for k in KEYS}
for idb in (cam, tgt, cam.data):
    for fc in _fcurves(idb):
        for kp in fc.keyframe_points:
            md = MODE.get(int(round(kp.co.x)), "LIN")
            if md == "CONST": kp.interpolation = "CONSTANT"
            elif md == "LIN": kp.interpolation = "LINEAR"
            elif md == "OUT": kp.interpolation = "EXPO"; kp.easing = "EASE_OUT"
            else: kp.interpolation = "SINE"; kp.easing = "EASE_IN_OUT"

# ---------------- TODO: cenário, objetos e personagens de cada plano ----------------
# Ver references/analysis/__REF__/shots_sheet.jpg (meio de cada plano) e camera_keys.json (um par de chaves por plano).

if "--step" in argv:
    sc.frame_step = int(argv[argv.index("--step") + 1])
sys.path.insert(0, str(HERE.parents[1] / "tools" / "replica"))
import render_driver  # noqa: E402
render_driver.run(argv, OUT)
