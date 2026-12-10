"""Final comum dos scene.py de réplica: decide o que renderizar e reaproveita quadros que não mudaram.

No fim do scene.py:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "replica"))
    import render_driver; render_driver.run(argv, OUT)

Flags (depois de `--`):
  --build-only            monta a cena e sai (solver, lint)
  --frame-list 0,35,108   renderiza só esses quadros
  --frames a:b / --step n continuam valendo (definidos pelo scene.py em frame_start/end/step)
  --cache <pasta>         cache por quadro: calcula a "impressão digital" do que a câmera vê em cada quadro
                          e só renderiza os quadros cuja impressão mudou (os outros são copiados do cache)
  --no-cache              ignora o cache mesmo se a variável PZ_FRAME_CACHE existir

Impressão digital de um quadro = configurações de render + mundo + para cada objeto visível no render:
nome, matriz, geometria (hash dos vértices e modificadores), materiais (nós, valores, imagens com mtime),
luzes, câmera. Com motion blur, entram também os quadros vizinhos. Objetos com modificadores "vivos"
(geometry nodes, partículas, onda…) ou drivers dependentes do tempo forçam o número do quadro na impressão.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import time
from pathlib import Path

import bpy

VERSION = "1"
LIVE_MODS = {"NODES", "PARTICLE_SYSTEM", "OCEAN", "WAVE", "DYNAMIC_PAINT", "FLUID", "CLOTH", "SOFT_BODY", "EXPLODE"}


def _h(*parts) -> str:
    m = hashlib.blake2b(digest_size=16)
    for p in parts:
        m.update(repr(p).encode())
    return m.hexdigest()


def _val(v):
    if isinstance(v, (set, frozenset)):
        return tuple(sorted(map(str, v)))        # ordem de set muda a cada processo
    if isinstance(v, bpy.types.ID):
        return v.name                             # repr/str de ID inclui endereço de memória
    if hasattr(v, "__len__") and not isinstance(v, str):
        try:
            return tuple(round(float(x), 5) for x in v)
        except (TypeError, ValueError):
            return str(v)
    if isinstance(v, float):
        return round(v, 5)
    if isinstance(v, (int, str, bool, type(None))):
        return v
    s = str(v)
    return s.split(" at 0x")[0]                   # nunca deixar endereço de memória entrar no hash


def _image_sig(img) -> tuple:
    if img is None:
        return ()
    p = bpy.path.abspath(img.filepath) if img.filepath else ""
    st = os.stat(p) if p and os.path.exists(p) else None
    return (img.name, p, st.st_size if st else None, st.st_mtime_ns if st else None, tuple(img.size), img.source)


def _tree_sig(tree, seen=None) -> str:
    if tree is None:
        return ""
    seen = seen or set()
    if tree.name in seen:
        return tree.name
    seen.add(tree.name)
    items = []
    for n in tree.nodes:
        row = [n.bl_idname, n.name]
        for k in ("blend_type", "operation", "data_type", "interpolation", "noise_dimensions", "wave_type",
                  "distribution", "color_ramp", "mapping", "image", "node_tree", "label"):
            if hasattr(n, k):
                v = getattr(n, k)
                if k == "image":
                    row.append(_image_sig(v))
                elif k == "node_tree":
                    row.append(_tree_sig(v, seen))
                elif k == "color_ramp" and v is not None:
                    row.append(tuple((round(e.position, 5), tuple(round(c, 5) for c in e.color)) for e in v.elements))
                elif k == "mapping" and v is not None:
                    row.append(tuple(tuple((round(p.location[0], 5), round(p.location[1], 5)) for p in c.points) for c in v.curves))
                else:
                    row.append(_val(v))
        row.append(tuple(_val(getattr(i, "default_value", None)) for i in n.inputs))
        items.append(tuple(row))
    links = sorted((l.from_node.name, l.from_socket.identifier, l.to_node.name, l.to_socket.identifier) for l in tree.links)
    return _h(items, links)


def _is_time_dependent(idb) -> bool:
    ad = getattr(idb, "animation_data", None)
    if ad and (ad.action or len(ad.drivers)):
        return True
    return False


class Fingerprinter:
    def __init__(self, sc):
        self.sc = sc
        self.geo = {}      # data name -> hash
        self.mat = {}      # material name -> hash (estáticos)
        r = sc.render
        props = [r.engine, r.resolution_x, r.resolution_y, r.resolution_percentage, r.use_motion_blur,
                 getattr(r, "motion_blur_shutter", None), r.film_transparent, sc.view_settings.view_transform,
                 sc.view_settings.look, sc.view_settings.exposure, sc.view_settings.gamma]
        ee = getattr(sc, "eevee", None)
        if ee:
            for k in ("taa_render_samples", "use_shadows", "use_raytracing", "volumetric_end", "volumetric_start",
                      "volumetric_tile_size", "use_volumetric_shadows", "shadow_ray_count", "shadow_step_count"):
                if hasattr(ee, k):
                    props.append((k, _val(getattr(ee, k))))
        self.static = _h(VERSION, props, bpy.app.version_string)

    def geometry(self, ob) -> str:
        d = ob.data
        if d is None:
            return ""
        key = (d.name, tuple((m.type, m.name) for m in getattr(ob, "modifiers", [])))
        if key in self.geo:
            return self.geo[key]
        parts = [type(d).__name__, d.name]
        if ob.type == "MESH":
            import numpy as np
            co = np.empty(len(d.vertices) * 3, dtype=np.float32)
            d.vertices.foreach_get("co", co)
            parts += [len(d.vertices), len(d.polygons), hashlib.blake2b(np.round(co, 4).tobytes(), digest_size=16).hexdigest()]
            if d.shape_keys:
                parts.append(tuple((k.name, round(k.value, 4)) for k in d.shape_keys.key_blocks))
        elif ob.type == "LIGHT":
            parts += [d.type, _val(d.color), _val(d.energy), _val(getattr(d, "shadow_soft_size", 0)),
                      _val(getattr(d, "angle", 0)), _val(getattr(d, "spot_size", 0))]
        elif ob.type == "CAMERA":
            parts += [_val(d.lens), d.sensor_fit, _val(d.sensor_width), _val(d.shift_x), _val(d.shift_y),
                      _val(d.clip_start), _val(d.clip_end), d.dof.use_dof, _val(d.dof.aperture_fstop), _val(d.dof.focus_distance)]
        elif ob.type in {"CURVE", "FONT", "SURFACE"}:
            parts += [_val(getattr(d, "bevel_depth", 0)), _val(getattr(d, "extrude", 0)),
                      tuple(tuple(_val(p.co) for p in s.points) + tuple(_val(p.co) for p in s.bezier_points) for s in d.splines)]
        for m in getattr(ob, "modifiers", []):
            parts.append((m.type, m.name, tuple((p.identifier, _val(getattr(m, p.identifier)))
                          for p in m.bl_rna.properties if not p.is_readonly and p.type in {"INT", "FLOAT", "BOOLEAN", "ENUM"})))
        h = _h(*parts)
        if ob.type not in {"LIGHT", "CAMERA"} and not (d.shape_keys if ob.type == "MESH" else None):
            self.geo[key] = h   # luz/câmera/shape keys podem estar animados: recalcula por quadro
        return h

    def material(self, m) -> str:
        if m is None:
            return ""
        live = _is_time_dependent(m) or (m.node_tree is not None and _is_time_dependent(m.node_tree))
        if not live and m.name in self.mat:
            return self.mat[m.name]
        h = _h(m.name, _tree_sig(m.node_tree), _val(m.diffuse_color), getattr(m, "surface_render_method", ""),
               getattr(m, "blend_method", ""))
        if not live:
            self.mat[m.name] = h
        return h

    def state(self, frame: int) -> str:
        sc = self.sc
        sc.frame_set(frame)
        dg = bpy.context.evaluated_depsgraph_get()
        rows = []
        force_frame = False
        world = sc.world
        rows.append(("world", _tree_sig(world.node_tree) if world else "", _is_time_dependent(world) if world else False))
        if world and (_is_time_dependent(world) or (world.node_tree and _is_time_dependent(world.node_tree))):
            force_frame = True
        for inst in dg.object_instances:
            ob = inst.object
            orig = ob.original
            if orig.hide_render:
                continue
            if ob.type not in {"MESH", "CURVE", "SURFACE", "FONT", "META", "LIGHT", "CAMERA", "VOLUME", "POINTCLOUD", "CURVES", "GPENCIL", "GREASEPENCIL"}:
                continue
            mods = {m.type for m in getattr(orig, "modifiers", [])}
            if mods & LIVE_MODS or (orig.type == "MESH" and orig.data and orig.data.shape_keys and _is_time_dependent(orig.data.shape_keys)):
                force_frame = True
            mats = tuple(self.material(s.material) for s in getattr(orig, "material_slots", []))
            rows.append((orig.name, inst.is_instance, tuple(round(x, 5) for r in inst.matrix_world for x in r),
                         self.geometry(orig), mats, orig.visible_camera, orig.visible_shadow))
        rows.sort()
        if os.environ.get("PZ_DIGEST_DEBUG"):
            with open(os.environ["PZ_DIGEST_DEBUG"], "a") as fh:
                for r in rows:
                    fh.write(f"{frame}\t{r[0]}\t{_h(r)}\t" + "\t".join(_h(x) for x in r[1:]) + "\n")
                fh.write(f"{frame}\t__static\t{self.static}\t{force_frame}\n")
        return _h(self.static, rows, frame if force_frame else None, sc.camera.name if sc.camera else None)


def _frames(sc, argv) -> list[int]:
    if "--frame-list" in argv:
        return [int(x) for x in argv[argv.index("--frame-list") + 1].split(",") if x.strip()]
    return list(range(sc.frame_start, sc.frame_end + 1, max(1, sc.frame_step)))


def run(argv: list[str], out_dir: Path) -> None:
    sc = bpy.context.scene
    if "--build-only" in argv:
        print("BUILD_OK")
        return
    out_dir = Path(out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    frames = _frames(sc, argv)
    cache = None
    if "--cache" in argv:
        cache = Path(argv[argv.index("--cache") + 1])
    elif os.environ.get("PZ_FRAME_CACHE") and "--no-cache" not in argv:
        cache = Path(os.environ["PZ_FRAME_CACHE"])

    if cache is None and "--frame-list" not in argv:
        bpy.ops.render.render(animation=True)
        print("RENDER_OK")
        return

    t0 = time.time()
    digests = {}
    if cache is not None:
        cache.mkdir(parents=True, exist_ok=True)
        fp = Fingerprinter(sc)
        need = set(frames)
        if sc.render.use_motion_blur:
            need |= {f - 1 for f in frames} | {f + 1 for f in frames}
        states = {f: fp.state(f) for f in sorted(need)}
        for f in frames:
            digests[f] = _h(states.get(f - 1), states[f], states.get(f + 1)) if sc.render.use_motion_blur else states[f]
    reused = rendered = 0
    base = sc.render.filepath
    for f in frames:
        dst = out_dir / f"f_{f:04d}.png"
        hit = cache / f"{digests[f]}.png" if cache is not None else None
        if hit is not None and hit.exists():
            shutil.copyfile(hit, dst); reused += 1
            continue
        sc.frame_set(f)
        sc.render.filepath = str(dst)
        bpy.ops.render.render(write_still=True)
        rendered += 1
        if hit is not None:
            shutil.copyfile(dst, hit)
    sc.render.filepath = base
    if cache is not None:
        (out_dir / "frame_digests.json").write_text(json.dumps({str(k): v for k, v in digests.items()}))
    print(f"RENDER_OK renderizados={rendered} reaproveitados={reused} ({time.time() - t0:.0f}s)")
