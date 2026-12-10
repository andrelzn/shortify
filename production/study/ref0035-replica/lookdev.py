"""Lookdev isolado (árvore / dirigível / céu / lama) para o hq.py.
Blender -b --factory-startup --python lookdev.py -- <saida.png> [tree|blimp]"""
import math, sys
from pathlib import Path
import bpy
sys.path.insert(0, str(Path(__file__).resolve().parent))
import hq  # noqa
argv = sys.argv[sys.argv.index("--") + 1:]
out = argv[0]; what = argv[1] if len(argv) > 1 else "tree"
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene; r = sc.render
r.resolution_x, r.resolution_y = 540, 960; r.engine = "BLENDER_EEVEE"
sc.eevee.taa_render_samples = 16; sc.eevee.use_raytracing = True
sc.view_settings.view_transform = "AgX"; sc.view_settings.look = "AgX - Medium High Contrast"; sc.view_settings.exposure = -0.3
hq.world_painted()
bpy.ops.object.light_add(type="SUN", rotation=(math.radians(58), 0, math.radians(-35)))
sun = bpy.context.object; sun.data.energy = 4.2; sun.data.color = (1.0, 0.86, 0.72); sun.data.angle = math.radians(3)
bpy.ops.mesh.primitive_plane_add(size=400); bpy.context.object.data.materials.append(hq.wet_mud())
bpy.ops.object.camera_add(); cam = bpy.context.object; sc.camera = cam
if what == "tree":
    M = hq.bark_mat("b", ridge="#a2835e", groove="#2a1c12", mid="#6e5238")
    hq.sculpted_trunk("stump", h=0.45, broken=False, stump=True, mat=M, rings=24)
    t = hq.sculpted_trunk("t", h=7.3, z0=0.45, seed=0, mat=M); t.location.z = 0.45
    hq.splinters(t, 7.3, 0.5, M, seed=1, n=7)
    cam.location = (0.6, -3.9, 1.2); cam.data.lens = 15
    d = (bpy.app.driver_namespace, None)
    from mathutils import Vector
    cam.rotation_euler = (Vector((0.2, 0, 3.4)) - cam.location).to_track_quat("-Z", "Y").to_euler()
elif what == "bg":
    from mathutils import Vector
    bpy.data.objects.remove(bpy.data.objects["Plane"])
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=200, y_subdivisions=200, size=60, location=(0, 20, 0))
    bpy.context.object.data.materials.append(hq.wet_mud())
    bpy.ops.mesh.primitive_plane_add(size=3000, location=(0, 0, -0.2)); bpy.context.object.data.materials.append(hq.wet_mud())
    M = hq.bark_mat("b", ridge="#b4966f", groove="#2e2016", mid="#7c6044")
    t = hq.sculpted_trunk("far", h=7.3, z0=0.45, seed=5, mat=M, rings=120, seg=96); hq.splinters(t, 7.3, 0.5, M, seed=6, n=7)
    t.location = (2, 22, 0)
    hq.city(-260, 260, 400, seed=1)
    for i in range(4): hq.cheval((-6 + i * 4, 10 + i * 2, 0), rot=i * 0.5, seed=i)
    hq.stake_line((-8, 6, 0), (8, 7, 0), n=8)
    hq.cable((2, 22, 7.7), (2, 22, 20))
    cam.location = (0, -12, 14); cam.data.lens = 24; cam.data.clip_end = 2000
    cam.rotation_euler = (math.radians(90 - 24), 0, 0)
elif what == "props":
    from mathutils import Vector
    mb = hq.sandbag_mat()
    for row in range(3):
        for i in range(5):
            hq.sandbag((i * 0.6 + (row % 2) * 0.3 - 1.2, 0, 0.09 + row * 0.16), mat=mb, rot=(0, 0, (i * 7 % 5 - 2) * 0.05))
    bpy.ops.mesh.primitive_cube_add(location=(0.4, -0.9, 0.2)); c = bpy.context.object; c.scale = (0.25, 0.18, 0.19)
    c.data.materials.append(hq.crate_mat("c", tint="#5C6B3A"))
    cam.location = (1.2, -3.0, 1.0); cam.data.lens = 35
    cam.rotation_euler = (Vector((0, 0, 0.3)) - cam.location).to_track_quat("-Z", "Y").to_euler()
else:
    b = hq.blimp((0, 0, 0))
    cam.location = (6, -16, -6); cam.data.lens = 35
    from mathutils import Vector
    cam.rotation_euler = (Vector((0, 0, 0)) - cam.location).to_track_quat("-Z", "Y").to_euler()
r.filepath = out
bpy.ops.render.render(write_still=True)
