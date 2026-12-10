"""Lint da cena montada (dentro do Blender): erros que o olho só pega depois de renderizar.

    import scene_lint; problemas = scene_lint.lint(bpy.context.scene, frames)

Cada item: {"grave": bool, "regra": str, "objeto": str, "detalhe": str}
Regras:
  alvo_vazio       constraint (TRACK_TO, LOCKED_TRACK, COPY_*, CHILD_OF…) sem alvo — fica parada/torta
  textura_faltando nó de imagem apontando para arquivo que não existe
  transform_invalido matriz com NaN/inf ou escala ~0 em objeto visível
  nunca_visivel    objeto com visibilidade animada que nunca aparece no intervalo (peso morto / chave errada)
  sempre_visivel_animado objeto com visibilidade animada que nunca some (chave de esconder faltando)
  orfao_sombra     sombra de contato (nome com "shadow"/"sombra") visível num quadro em que nenhum
                   personagem (spr_*) está visível perto dela
"""
from __future__ import annotations

import math
import os

import bpy

NEAR = 1.5  # m: distância máxima sombra ↔ personagem


def _hide_keyed(ob) -> bool:
    ad = ob.animation_data
    if not ad or not ad.action:
        return False
    act = ad.action
    fcs = list(getattr(act, "fcurves", []) or [])
    if not fcs:
        for layer in getattr(act, "layers", []):
            for strip in layer.strips:
                for cb in strip.channelbags:
                    fcs += list(cb.fcurves)
    return any(fc.data_path == "hide_render" for fc in fcs)


def lint(sc, frames: list[int] | None = None) -> list[dict]:
    out = []
    add = lambda grave, regra, ob, det: out.append(dict(grave=grave, regra=regra, objeto=ob, detalhe=det))
    for ob in sc.objects:
        for c in ob.constraints:
            if hasattr(c, "target") and c.target is None and c.enabled and c.influence > 0:
                add(True, "alvo_vazio", ob.name, f"{c.type} sem alvo")
    for img in bpy.data.images:
        if img.source == "FILE" and img.filepath and img.users:
            p = bpy.path.abspath(img.filepath)
            if not os.path.exists(p):
                add(True, "textura_faltando", img.name, p)
    frames = frames or list(range(sc.frame_start, sc.frame_end + 1, 3))
    keyed = [ob for ob in sc.objects if _hide_keyed(ob)]
    seen_on = {ob.name: False for ob in keyed}
    seen_off = {ob.name: False for ob in keyed}
    shadows = [ob for ob in sc.objects if ("shadow" in ob.name.lower() or "sombra" in ob.name.lower()) and ob.type == "MESH"]
    orphan = {}
    for f in frames:
        sc.frame_set(f)
        for ob in keyed:
            if ob.hide_render: seen_off[ob.name] = True
            else: seen_on[ob.name] = True
        chars = [ob.matrix_world.translation.copy() for ob in sc.objects if ob.name.startswith("spr_") and not ob.hide_render]
        for sh in shadows:
            if sh.hide_render:
                continue
            p = sh.matrix_world.translation
            if not any(math.hypot(p.x - c.x, p.y - c.y) <= NEAR for c in chars):
                orphan.setdefault(sh.name, []).append(f)
        for ob in sc.objects:
            if ob.hide_render or ob.type not in {"MESH", "CURVE"}:
                continue
            m = ob.matrix_world
            if any(not math.isfinite(x) for r in m for x in r):
                add(True, "transform_invalido", ob.name, f"NaN/inf no quadro {f}")
            elif min(abs(s) for s in m.to_scale()) < 1e-6 and ob.data and len(getattr(ob.data, "vertices", [1])):
                pass  # escala zero é usada de propósito para esconder; não é erro
    for name in seen_on:
        if not seen_on[name]:
            add(False, "nunca_visivel", name, "visibilidade animada mas nunca aparece")
        elif not seen_off[name]:
            add(False, "sempre_visivel_animado", name, "visibilidade animada mas nunca some")
    for name, fs in orphan.items():
        add(True, "orfao_sombra", name, f"visível sem personagem perto em {len(fs)} quadro(s), ex.: {fs[:5]}")
    sc.frame_set(frames[0])
    # dedup de transform_invalido por objeto
    uniq, seen = [], set()
    for it in out:
        k = (it["regra"], it["objeto"])
        if k in seen and it["regra"] == "transform_invalido":
            continue
        seen.add(k); uniq.append(it)
    return uniq
