"""Construtores de alta qualidade para a réplica REF-0035 (árvore esculpida, dirigível, materiais PBR, HDRI, modelos)."""
import math
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector, noise

HERE = Path(__file__).resolve().parent
ASSETS = HERE / "assets"


def lin(h):
    h = h.lstrip("#"); return [(int(h[i:i + 2], 16) / 255) ** 2.2 for i in (0, 2, 4)] + [1]


# ---------------------------------------------------------------- céu
def world_hdri(rot_deg=110, strength=1.0, sat=1.35, tint="#ffffff"):
    w = bpy.data.worlds.new("HDRI"); bpy.context.scene.world = w; w.use_nodes = True
    N = w.node_tree.nodes; L = w.node_tree.links
    bg = N["Background"]
    tc = N.new("ShaderNodeTexCoord"); mp = N.new("ShaderNodeMapping")
    mp.inputs["Rotation"].default_value = (0, 0, math.radians(rot_deg))
    env = N.new("ShaderNodeTexEnvironment"); env.image = bpy.data.images.load(str(ASSETS / "sky/sky.hdr"))
    hsv = N.new("ShaderNodeHueSaturation"); hsv.inputs["Saturation"].default_value = sat
    mix = N.new("ShaderNodeMix"); mix.data_type = "RGBA"; mix.blend_type = "MULTIPLY"; mix.inputs["Factor"].default_value = 1
    mix.inputs[7].default_value = lin(tint)
    L.new(tc.outputs["Generated"], mp.inputs["Vector"]); L.new(mp.outputs["Vector"], env.inputs["Vector"])
    L.new(env.outputs["Color"], hsv.inputs["Color"]); L.new(hsv.outputs["Color"], mix.inputs[6])
    L.new(mix.outputs[2], bg.inputs["Color"]); bg.inputs["Strength"].default_value = strength
    return w


# ---------------------------------------------------------------- PBR
def pbr(name, folder, scale=1.0, tint=None, tint_amt=0.0, rough_mul=1.0, bump=0.6, uv=False, stretch=(1, 1, 1)):
    m = bpy.data.materials.new(name); m.use_nodes = True
    N = m.node_tree.nodes; L = m.node_tree.links; p = N["Principled BSDF"]
    d = ASSETS / folder
    tc = N.new("ShaderNodeTexCoord"); mp = N.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (scale * stretch[0], scale * stretch[1], scale * stretch[2])
    L.new(tc.outputs["UV" if uv else "Object"], mp.inputs["Vector"])

    def img(fname, color=True):
        f = next(d.glob(fname + ".*"))
        t = N.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(str(f))
        if not color: t.image.colorspace_settings.name = "Non-Color"
        if not uv: t.projection = "BOX"; t.projection_blend = 0.3
        L.new(mp.outputs["Vector"], t.inputs["Vector"]); return t
    dif = img("diff"); col = dif.outputs["Color"]
    if tint:
        mx = N.new("ShaderNodeMix"); mx.data_type = "RGBA"; mx.blend_type = "COLOR"
        mx.inputs["Factor"].default_value = tint_amt; L.new(col, mx.inputs[6]); mx.inputs[7].default_value = lin(tint)
        col = mx.outputs[2]
    L.new(col, p.inputs["Base Color"])
    ro = img("rough", False); mr = N.new("ShaderNodeMath"); mr.operation = "MULTIPLY"; mr.inputs[1].default_value = rough_mul
    L.new(ro.outputs["Color"], mr.inputs[0]); L.new(mr.outputs[0], p.inputs["Roughness"])
    nm = img("nor", False); nmap = N.new("ShaderNodeNormalMap"); nmap.inputs["Strength"].default_value = bump
    L.new(nm.outputs["Color"], nmap.inputs["Color"])
    if uv:
        L.new(nmap.outputs["Normal"], p.inputs["Normal"])
    else:   # mapa normal em projeção caixa não é confiável: usa disp como bump
        ds = img("disp", False); b = N.new("ShaderNodeBump"); b.inputs["Strength"].default_value = bump
        L.new(ds.outputs["Color"], b.inputs["Height"]); L.new(b.outputs["Normal"], p.inputs["Normal"])
    p.inputs["Specular IOR Level"].default_value = 0.35
    return m


# ---------------------------------------------------------------- árvore esculpida
def _hash(k, s=0.0):
    x = math.sin(k * 12.9898 + s * 78.233) * 43758.5453
    return x - math.floor(x)


def _noise_vec(q):
    """Ruído vetorial determinístico. Não usar mathutils.noise.noise_vector: no Blender 5.3 ele muda
    a cada execução (nem noise.seed_set fixa), o que deixava o tronco diferente em todo render."""
    return Vector((noise.noise(q), noise.noise(q + Vector((31.4, 7.7, 0.0))), noise.noise(q + Vector((0.0, 47.2, 13.9)))))


def _smooth(a, b, x):
    t = max(0.0, min(1.0, (x - a) / (b - a))); return t * t * (3 - 2 * t)


TREE_H = 7.75      # altura total do tronco (toco 0,45 + árvore 7,3): perfil em ampulheta definido em z absoluto


_NEAR_PROF = (
    (0.0, 1.34),
    (0.10, 1.05),
    (0.24, 0.85),
    (0.45, 0.66),
    (0.62, 0.78),
    (0.78, 1.18),
    (0.90, 1.50),
    (1.0, 1.68),
)


def trunk_radius_near(zw, th=0.0, seed=0, H=TREE_H, R0=0.5):
    """Perfil da árvore de perto: base suavemente alargada (sem saia plissada nem degrau em z=0,45),
    cintura estreita em ampulheta (~45 %) e copa larga/nodosa abrindo no topo."""
    t = max(0.0, min(1.0, zw / H)); k = _NEAR_PROF[-1][1]
    for (t0, k0), (t1, k1) in zip(_NEAR_PROF, _NEAR_PROF[1:]):
        if t <= t1:
            u = (t - t0) / (t1 - t0); u = 0.5 - 0.5 * math.cos(math.pi * u); k = k0 + (k1 - k0) * u; break
    # ondulação suave e orgânica na base (fase fixa para encaixe contínuo entre toco e tronco em z=0,45)
    lobe = 0.5 + 0.5 * math.cos(5.0 * th + 0.6 * math.sin(2.0 * th))
    k *= 1 + 0.08 * lobe * math.exp(-zw / 0.85)
    # lobos nodosos na copa superior (ombros largos e irregulares)
    ph = _hash(seed, 3) * math.tau
    nc = 6 + int(_hash(seed, 11) * 2)
    ac = nc * (th + ph * 0.6) + 0.5 * math.sin(2 * th - seed)
    clobe = (0.5 + 0.5 * math.cos(ac)) ** 1.4
    k *= 1 + 0.16 * clobe * _smooth(0.66, 0.96, t)
    return R0 * k


def trunk_radius(zw, th=0.0, seed=0, H=TREE_H):
    """Silhueta de vaso/ampulheta (árvore distante): base alargada, cintura marcada, copa larga e encorpada."""
    t = max(0.0, min(1.0, zw / H))
    base = 1 + 0.58 * math.exp(-zw / 0.75) + 0.12 * math.exp(-zw / 1.9)
    waist = 1 - 0.16 * math.exp(-((t - 0.45) / 0.22) ** 2)
    top = 1 + 0.92 * _smooth(0.55, 1.0, t) ** 1.5
    root = 1 + 0.24 * math.exp(-zw / 0.35) * max(0.0, math.sin(5 * th + seed * 1.7)) ** 2
    crown = 1 + 0.10 * _smooth(0.7, 1.0, t) * (0.5 + 0.5 * math.cos(6 * th + seed * 2.1))
    return 0.48 * base * waist * top * root * crown


def bark_mat(name, ridge="#c8bca8", groove="#262022", mid="#7e7266"):
    """Casca de árvore envelhecida (driftwood cinza-bege #C8BCA8 + fissuras carvão #1A1518) combinando
    atributo 'groove' + texturas PBR 2K de assets/bark_willow_02 (diff, disp, rough) + estrias fibrosas."""
    m = bpy.data.materials.new(name); m.use_nodes = True
    N = m.node_tree.nodes; L = m.node_tree.links; p = N["Principled BSDF"]
    d = ASSETS / "bark_willow_02"
    at = N.new("ShaderNodeAttribute"); at.attribute_name = "groove"
    cr = N.new("ShaderNodeValToRGB"); E = cr.color_ramp.elements
    E[0].position, E[0].color = 0.28, lin("#1a1518"); E[1].position, E[1].color = 0.76, lin(ridge)
    e0 = E.new(0.40); e0.color = lin(groove)
    e = E.new(0.56); e.color = lin(mid)
    L.new(at.outputs["Fac"], cr.inputs["Fac"])
    tc = N.new("ShaderNodeTexCoord")
    # manchas sutis de variação orgânica ao longo do tronco
    nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 1.6; nz.inputs["Detail"].default_value = 3
    L.new(tc.outputs["Object"], nz.inputs["Vector"])
    mv = N.new("ShaderNodeMix"); mv.data_type = "RGBA"; mv.blend_type = "MULTIPLY"
    vr = N.new("ShaderNodeValToRGB"); vr.color_ramp.elements[0].color = lin("#d8d4d2"); vr.color_ramp.elements[1].color = lin("#ffffff")
    L.new(nz.outputs["Fac"], vr.inputs["Fac"]); mv.inputs["Factor"].default_value = 1.0
    L.new(cr.outputs["Color"], mv.inputs[6]); L.new(vr.outputs["Color"], mv.inputs[7])
    # estrias horizontais finas + mapas PBR 2K de casca (diff, disp, rough)
    mp = N.new("ShaderNodeMapping"); L.new(tc.outputs["Object"], mp.inputs["Vector"])
    wv = N.new("ShaderNodeTexWave"); wv.wave_type = "BANDS"; wv.bands_direction = "Z"
    wv.inputs["Scale"].default_value = 18.0; wv.inputs["Distortion"].default_value = 1.5; wv.inputs["Detail"].default_value = 2
    wv.inputs["Detail Scale"].default_value = 2.0
    L.new(mp.outputs["Vector"], wv.inputs["Vector"])
    m2 = N.new("ShaderNodeMapping"); m2.inputs["Scale"].default_value = (1.5, 1.5, 0.55); L.new(tc.outputs["Object"], m2.inputs["Vector"])

    def bimg(fname, color=False):
        im = N.new("ShaderNodeTexImage"); im.image = bpy.data.images.load(str(next(d.glob(fname + ".*"))))
        if not color: im.image.colorspace_settings.name = "Non-Color"
        im.projection = "BOX"; im.projection_blend = 0.4
        L.new(m2.outputs["Vector"], im.inputs["Vector"]); return im

    t_dif = bimg("diff", True)
    t_disp = bimg("disp", False)
    t_rough = bimg("rough", False)
    ov = N.new("ShaderNodeMix"); ov.data_type = "RGBA"; ov.blend_type = "OVERLAY"; ov.inputs["Factor"].default_value = 0.40
    L.new(mv.outputs[2], ov.inputs[6]); L.new(t_dif.outputs["Color"], ov.inputs[7])
    # oclusão aprofunda as fissuras carvão
    sw = N.new("ShaderNodeMapRange"); sw.inputs["To Min"].default_value = 0.92; L.new(wv.outputs["Fac"], sw.inputs["Value"])
    ao = N.new("ShaderNodeAmbientOcclusion"); ao.inputs["Distance"].default_value = 0.25; ao.samples = 8
    ap = N.new("ShaderNodeMath"); ap.operation = "POWER"; ap.inputs[1].default_value = 2.8; L.new(ao.outputs["AO"], ap.inputs[0])
    mm = N.new("ShaderNodeMath"); mm.operation = "MULTIPLY"; L.new(sw.outputs[0], mm.inputs[0]); L.new(ap.outputs[0], mm.inputs[1])
    dk = N.new("ShaderNodeMix"); dk.data_type = "RGBA"; dk.blend_type = "MULTIPLY"; dk.inputs["Factor"].default_value = 1.0
    L.new(ov.outputs[2], dk.inputs[6]); L.new(mm.outputs[0], dk.inputs[7])
    # tom mais frio/driftwood (evita amarelado excessivo)
    hsv = N.new("ShaderNodeHueSaturation"); hsv.inputs["Saturation"].default_value = 0.72; hsv.inputs["Value"].default_value = 1.04; hsv.inputs["Hue"].default_value = 0.50
    L.new(dk.outputs[2], hsv.inputs["Color"])
    la_ = N.new("ShaderNodeAttribute"); la_.attribute_name = "lip"
    hl = N.new("ShaderNodeMix"); hl.data_type = "RGBA"
    lk = N.new("ShaderNodeMath"); lk.operation = "MULTIPLY"; lk.inputs[1].default_value = 0.65; L.new(la_.outputs["Fac"], lk.inputs[0])
    L.new(lk.outputs[0], hl.inputs["Factor"]); L.new(hsv.outputs["Color"], hl.inputs[6]); hl.inputs[7].default_value = lin("#c8bca8")
    fm = N.new("ShaderNodeAttribute"); fm.attribute_name = "farmix"
    fk = N.new("ShaderNodeMath"); fk.operation = "MULTIPLY"; fk.inputs[1].default_value = 0.82; L.new(fm.outputs["Fac"], fk.inputs[0])
    far_c = N.new("ShaderNodeMix"); far_c.data_type = "RGBA"; L.new(fk.outputs[0], far_c.inputs["Factor"])
    L.new(hl.outputs[2], far_c.inputs[6]); far_c.inputs[7].default_value = lin("#cdc0a8")
    L.new(far_c.outputs[2], p.inputs["Base Color"])
    # relevo tátil: disp PBR 2K + estrias finas
    hsum = N.new("ShaderNodeMath"); hsum.operation = "MULTIPLY_ADD"; hsum.inputs[1].default_value = 0.14
    L.new(wv.outputs["Fac"], hsum.inputs[0]); L.new(t_disp.outputs["Color"], hsum.inputs[2])
    b = N.new("ShaderNodeBump"); b.inputs["Strength"].default_value = 0.42; b.inputs["Distance"].default_value = 0.008
    L.new(hsum.outputs[0], b.inputs["Height"]); L.new(b.outputs["Normal"], p.inputs["Normal"])
    # rugosidade PBR nas cristas (0,56–0,78) e totalmente fosca (0,96) nas fissuras
    rmap = N.new("ShaderNodeMapRange"); rmap.inputs["To Min"].default_value = 0.56; rmap.inputs["To Max"].default_value = 0.78
    L.new(t_rough.outputs["Color"], rmap.inputs["Value"])
    rg = N.new("ShaderNodeMix"); rg.data_type = "FLOAT"; L.new(at.outputs["Fac"], rg.inputs["Factor"])
    rg.inputs[2].default_value = 0.96; L.new(rmap.outputs[0], rg.inputs[3])
    L.new(rg.outputs["Result"], p.inputs["Roughness"])
    sp = N.new("ShaderNodeMapRange"); sp.inputs["From Min"].default_value = 0.25; sp.inputs["From Max"].default_value = 0.8
    sp.inputs["To Min"].default_value = 0.02; sp.inputs["To Max"].default_value = 0.46
    L.new(at.outputs["Fac"], sp.inputs["Value"]); L.new(sp.outputs[0], p.inputs["Specular IOR Level"])
    return m


def _base_collar(name, r_bot, parent):
    """Base escura arredondada de ferro/madeira no pé da árvore falsa (REF 1,6 s)."""
    prof = [
        (0.0, -0.06),
        (r_bot * 0.65, -0.055),
        (r_bot * 1.12, -0.03),
        (r_bot * 1.24, 0.03),
        (r_bot * 1.25, 0.11),
        (r_bot * 1.18, 0.17),
        (r_bot * 1.12, 0.27),
        (r_bot * 1.15, 0.32),
        (r_bot * 1.04, 0.37),
        (r_bot * 0.85, 0.37),
    ]
    bm = bmesh.new(); seg = 48; rows = []
    for (rr, zz) in prof:
        if rr <= 1e-5:
            v = bm.verts.new((0.0, 0.0, zz))
            rows.append([v] * seg)
        else:
            row = []
            for i in range(seg):
                th = math.tau * i / seg
                row.append(bm.verts.new((rr * math.cos(th), rr * math.sin(th), zz)))
            rows.append(row)
    for j in range(len(rows) - 1):
        for i in range(seg):
            v0, v1, v2, v3 = rows[j][i], rows[j][(i + 1) % seg], rows[j + 1][(i + 1) % seg], rows[j + 1][i]
            if v0 == v1:
                bm.faces.new((v0, v2, v3))
            elif v2 == v3:
                bm.faces.new((v0, v1, v2))
            else:
                bm.faces.new((v0, v1, v2, v3))
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for pl in me.polygons: pl.use_smooth = True
    co = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(co)
    m = bpy.data.materials.new(name + "_mat"); m.use_nodes = True
    N = m.node_tree.nodes; L = m.node_tree.links; p = N["Principled BSDF"]
    tc = N.new("ShaderNodeTexCoord")
    nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 9.0; nz.inputs["Detail"].default_value = 5
    L.new(tc.outputs["Object"], nz.inputs["Vector"])
    cr = N.new("ShaderNodeValToRGB")
    cr.color_ramp.elements[0].color = lin("#1a130e"); cr.color_ramp.elements[1].color = lin("#3b281c")
    L.new(nz.outputs["Fac"], cr.inputs["Fac"]); L.new(cr.outputs["Color"], p.inputs["Base Color"])
    b = N.new("ShaderNodeBump"); b.inputs["Strength"].default_value = 0.25; b.inputs["Distance"].default_value = 0.01
    L.new(nz.outputs["Fac"], b.inputs["Height"]); L.new(b.outputs["Normal"], p.inputs["Normal"])
    p.inputs["Metallic"].default_value = 0.35; p.inputs["Roughness"].default_value = 0.52
    p.inputs["Specular IOR Level"].default_value = 0.45
    me.materials.append(m); co.parent = parent
    return co


def sculpted_trunk(name, h=7.5, r_base=0.62, r_top=0.5, seed=0, broken=True, mat=None, seg=384, rings=260, stump=False, z0=0.0,
                   n_sheets=30, n_spikes=7, standalone=None, far=None, twist=0.18, collar=False):
    """Tronco em lâminas verticais (placas grossas separadas por fissuras fundas e sinuosas), bojo largo com raízes,
    cintura estreita em ampulheta e copa larga/nodosa quebrada em ~6–7 lascas grossas.
    collar=True adiciona anel/base escura arredondada no pé (árvore falsa pendurada, REF 1,6 s)."""
    import random
    rng = random.Random(seed * 31 + 5)
    # standalone (padrão quando seg < 200, ex. árvore de fundo): perfil completo da ampulheta no próprio h, com bojo no pé
    if standalone is None: standalone = seg < 200
    zprof = (lambda z: z * TREE_H / h) if standalone else (lambda z: z + z0)
    if far is None: far = standalone            # árvore distante: clara (#D2B483) e copa encorpada
    if far and broken: n_spikes = max(n_spikes, 8)
    RAD = trunk_radius if far else trunk_radius_near
    n_sheets = max(10, min(n_sheets, seg // 7))
    gdepth = 0.13 * min(1.0, seg / 300) + 0.05
    me = bpy.data.meshes.new(name); bm = bmesh.new()
    off = Vector((seed * 13.7, seed * 3.1, 0))
    # coroa quebrada: borda irregular + 6–7 placas grossas e largas
    rim0 = h - 0.52
    spikes = []
    if broken:
        k = max(6, n_spikes + rng.choice((-1, 0, 1))) if n_spikes else 0
        base_a = rng.uniform(0, math.tau)
        for s in range(k):
            a = base_a + math.tau * s / k + rng.uniform(-0.26, 0.26)
            Ls = rng.uniform(0.65, 1.15) if far else rng.uniform(0.55, 1.15)
            hw = (rng.uniform(0.18, 0.28) if not far else rng.uniform(0.14, 0.22)) / RAD(zprof(h))
            spikes.append((a, hw, Ls, rng.uniform(-0.15, 0.15)))

    def top_at(th):
        if not broken:
            return h
        t = rim0 + 0.22 * noise.noise(Vector((math.cos(th) * 3.0, math.sin(th) * 3.0, seed * 1.3)))
        t += 0.09 * noise.noise(Vector((math.cos(th) * 11, math.sin(th) * 11, seed)))
        for a, hw, L_, tilt in spikes:
            d = (th - a + math.pi) % math.tau - math.pi
            if abs(d) < hw:
                # topo da placa grosso, em degrau/diagonal irregular
                edge = 1 - 0.35 * (abs(d) / hw) ** 2.2
                t = max(t, rim0 + L_ * edge * (1 - 0.35 * (d / hw + 1) / 2 * (1 if tilt > 0 else -1) - (0.15 if tilt <= 0 else 0))
                        + 0.05 * noise.noise(Vector((th * 26, seed, 0))))
        return t
    tops = [top_at(math.tau * i / seg) for i in range(seg)]
    G = []; LIP = []
    for j in range(rings + 1):
        for i in range(seg):
            th = math.tau * i / seg
            # leve sobreposição de 2,5 cm na base quando z0>0 elimina fresta/degrau no encontro com o toco
            z = (-0.025 if (j == 0 and not stump and not far and z0 > 0) else tops[i] * j / rings)
            zw = max(0.0, z + z0)
            if not far:   # campo de fissuras não periódico (bifurcam e terminam), placas com 3–8 cm de relevo
                phi = th + twist * zw / TREE_H                                                # torção contínua em zw (sem salto em z=0,45)
                F = 5.0 + 2.5 * noise.noise(Vector((seed * 2.1, 0.0, zw * 0.12)))          # frequência 2–6 ao longo do tronco
                q = Vector((math.cos(phi) * F, math.sin(phi) * F, zw * 0.45)) + off
                q = q + _noise_vec(q * 0.7) * 0.5                                             # distorção ~0,5
                n1 = noise.noise(q)
                w1 = 0.045 + 0.05 * (0.5 + 0.5 * noise.noise(q * 0.5 + Vector((7.1, 3.3, 1.9))))
                d1 = 0.075 + 0.075 * (0.5 + 0.5 * noise.noise(q * 0.4 + Vector((1.7, 9.2, 4.4))))
                f1 = 1 - _smooth(0.0, w1, abs(n1))
                n2 = noise.noise(q * 2.3 + Vector((5.5, 2.2, 8.8)))
                on2 = _smooth(0.05, 0.3, noise.noise(q * 0.8 + Vector((3.0, 6.0, 2.0))))   # fissuras secundárias que terminam
                f2 = (1 - _smooth(0.0, 0.03, abs(n2))) * on2
                plate = _smooth(0.0, w1 * 3.0, abs(n1))                                     # placa arredondada nas bordas
                ph_ = 0.055 + 0.022 * noise.noise(q * 0.5 + Vector((9.9, 1.1, 5.5))) + 0.012 * (1 if n1 > 0 else -1)
                r = trunk_radius_near(zprof(z), th, seed)
                r += ph_ * plate - 0.055 - d1 * f1 - 0.038 * f2
                g = max(0.0, min(1.0, (0.78 + 0.22 * plate) * (1 - f1) * (1 - 0.6 * f2)))
                if broken and z > rim0 - 0.35:
                    r *= 1 + 0.26 * max(0.0, z - (rim0 - 0.35))
                gg = 0.02 + 0.98 * g ** 1.8
                if broken and z > rim0 - 0.35: gg = max(gg, 0.52)                     # lascas da copa sem preto
                lip = _smooth(w1 * 1.0, w1 * 1.3, abs(n1)) * (1 - _smooth(w1 * 1.5, w1 * 2.4, abs(n1)))
                bm.verts.new((r * math.cos(th), r * math.sin(th), z)); G.append(gg); LIP.append(lip)
                continue
            # (árvore distante) placas largas que serpenteiam com a altura
            u = (th + twist * z / h) * n_sheets / math.tau + 2.2 * noise.noise(Vector((math.cos(th) * 1.3, math.sin(th) * 1.3, zw * 0.3)) + off)
            u += 0.45 * noise.noise(Vector((math.cos(th) * 3, math.sin(th) * 3, zw * 0.9)) + off)
            kk = math.floor(u); f = u - kk
            hs = _hash(kk, seed); hs2 = _hash(kk + 0.5, seed + 3)
            # perfil de telha: fissura estreita e funda à esquerda, superfície inclinada, lábio arredondado à direita
            gl = _smooth(0.1 + 0.08 * hs, 0.2 + 0.1 * hs, f)
            lip = 1 - 0.35 * _smooth(0.86, 1.0, f) ** 2
            bulge = gl * lip * (0.82 + 0.18 * f ** 0.7)
            sub = 1.0
            if hs2 > 0.75:                                            # fissura secundária rasa dentro da placa
                c = 0.35 + 0.35 * hs
                sub = 1 - 0.45 * math.exp(-((f - c) / 0.03) ** 2)
            g = max(0.0, min(1.0, bulge * sub))
            r = trunk_radius(zprof(z), th, seed)
            r *= 1 + 0.05 * noise.noise(Vector((math.cos(th) * 1.4, math.sin(th) * 1.4, zw * 0.4 + seed)))
            r += (g - 1) * gdepth + (hs - 0.5) * 0.035 * g                # sulco fundo + placas em alturas diferentes
            if broken and z > rim0 - 0.3:                             # lascas abrem suavemente para fora
                r *= 1 + (0.30 if far else 0.26) * max(0.0, z - (rim0 - 0.3))
            bm.verts.new((r * math.cos(th), r * math.sin(th), z)); LIP.append(0.0)
            G.append(0.5 + 0.5 * g if far else 0.02 + 0.98 * g ** 2.2)
    bm.verts.ensure_lookup_table()
    for j in range(rings):
        for i in range(seg):
            a = j * seg + i; b = j * seg + (i + 1) % seg
            bm.faces.new((bm.verts[a], bm.verts[b], bm.verts[b + seg], bm.verts[a + seg]))
    stump_cap_idx = None
    if stump:   # tampa de corte levemente recuada e flat-shaded (evita vinco escuro de normal em z=0,45)
        top_coords = [(bm.verts[rings * seg + i].co.x * 0.92, bm.verts[rings * seg + i].co.y * 0.92, h - 0.004) for i in range(seg)]
        cap_ring = [bm.verts.new(c) for c in top_coords]
        G += [0.65] * seg
        bm.faces.new(cap_ring)
        stump_cap_idx = len(bm.faces) - 1
    if broken:  # miolo escuro dentro da coroa (evita ver o tronco oco)
        zc = rim0 - 0.32; rc = RAD(zprof(zc)) * 0.8
        ring = [bm.verts.new((rc * math.cos(math.tau * i / 48), rc * math.sin(math.tau * i / 48), zc + 0.05 * math.sin(i * 1.7)))
                for i in range(48)]
        G += [0.55] * 48
        bm.faces.new(ring)
    bm.to_mesh(me); bm.free()
    ca = me.color_attributes.new("groove", "FLOAT_COLOR", "POINT")
    for k_, g in enumerate(G):
        ca.data[k_].color = (g, g, g, 1)
    la = me.attributes.new("lip", "FLOAT", "POINT")
    LIP += [0.0] * (len(me.vertices) - len(LIP))
    for k_, d_ in enumerate(la.data): d_.value = LIP[k_]
    fa = me.attributes.new("farmix", "FLOAT", "POINT")
    for d_ in fa.data: d_.value = 1.0 if far else 0.0
    o = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(o)
    for idx, pl in enumerate(me.polygons):
        pl.use_smooth = (idx != stump_cap_idx)
    if broken:
        so = o.modifiers.new("solid", "SOLIDIFY"); so.thickness = 0.13; so.offset = -1; so.use_rim = True
    if mat: me.materials.append(mat)
    if collar:
        r_bot = RAD(zprof(0.0), 0.0, seed)
        _base_collar(f"{name}_collar", r_bot, o)
    o["rim"] = rim0; o["rtop"] = RAD(zprof(h)) * (1.15 if far else 1.02); o["z0"] = z0; o["far"] = bool(far)
    return o


def _shard(name, w, t, L_, mat, g=0.85, seed=0):
    """Lasca: prisma achatado afinando em ponta irregular, com atributo groove."""
    bm = bmesh.new(); rows = 5; prof = [(-w / 2, -t / 2), (w / 2, -t / 2), (w / 2, t / 2), (-w / 2, t / 2)]
    for j in range(rows + 1):
        s = j / rows; k = 1 - 0.75 * s ** 1.4
        for (x, y) in prof:
            bm.verts.new((x * k + (0.3 * w * s if x > 0 else 0), y * k, L_ * s * (1 - 0.25 * (x > 0) * s)))
    bm.verts.ensure_lookup_table()
    for j in range(rows):
        for i in range(4):
            a = j * 4 + i; b = j * 4 + (i + 1) % 4
            bm.faces.new((bm.verts[a], bm.verts[b], bm.verts[b + 4], bm.verts[a + 4]))
    bm.faces.new([bm.verts[rows * 4 + i] for i in range(4)])
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    ca = me.color_attributes.new("groove", "FLOAT_COLOR", "POINT")
    for k_ in range(len(me.vertices)):
        v = g * (0.75 + 0.25 * _hash(k_, seed)); ca.data[k_].color = (v, v, v, 1)
    o = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(o); me.materials.append(mat)
    return o


def splinters(parent, h, r, mat, seed=0, n=9):
    """Lascas encorpadas extras na borda da coroa quebrada (reforçando a silhueta nodosa do topo)."""
    import random
    rng = random.Random(seed)
    rim = parent.get("rim", h - 0.52); rt = parent.get("rtop", r)
    cnt = max(4, min(7, (n + 1) // 2 + 1))
    base_a = rng.uniform(0, math.tau)
    for k in range(cnt):
        th = base_a + math.tau * k / cnt + rng.uniform(-0.28, 0.28)
        L_ = rng.uniform(0.38, 0.78)
        s = _shard(f"{parent.name}_lasca{k}", rng.uniform(0.11, 0.19), rng.uniform(0.05, 0.09), L_, mat, seed=seed + k)
        if parent.get("far"):
            fa = s.data.attributes.new("farmix", "FLOAT", "POINT")
            for d_ in fa.data: d_.value = 1.0
        s.parent = parent
        s.location = ((rt * 0.92) * math.cos(th), (rt * 0.92) * math.sin(th), rim - 0.16)
        s.rotation_euler = (0, rng.uniform(0.14, 0.34), th)
        s.rotation_mode = "ZYX"


# ---------------------------------------------------------------- dirigível (balão de observação tipo Caquot)
def blimp_mat(name="blimp_canvas", base="#b97a34", hi="#d49a52", seam="#6e4a26", gores=14, panel=1.15):
    m = bpy.data.materials.new(name); m.use_nodes = True
    N = m.node_tree.nodes; L = m.node_tree.links; p = N["Principled BSDF"]
    tc = N.new("ShaderNodeTexCoord"); sep = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Object"], sep.inputs[0])

    def M(op, a, b=None, clamp=False):
        n = N.new("ShaderNodeMath"); n.operation = op; n.use_clamp = clamp
        for idx, v in enumerate((a, b)):
            if v is None: continue
            if isinstance(v, (int, float)): n.inputs[idx].default_value = v
            else: L.new(v, n.inputs[idx])
        return n.outputs[0]
    ang = M("ARCTAN2", sep.outputs["Z"], sep.outputs["Y"])
    s1 = M("ABSOLUTE", M("SINE", M("MULTIPLY", ang, gores / 2)))               # gomos longitudinais
    s2 = M("ABSOLUTE", M("SINE", M("MULTIPLY", sep.outputs["X"], math.pi / panel)))   # painéis transversais
    l1 = M("SUBTRACT", 1, M("MINIMUM", M("DIVIDE", s1, 0.045), 1), True)
    l2 = M("SUBTRACT", 1, M("MINIMUM", M("DIVIDE", s2, 0.03), 1), True)
    line = M("MAXIMUM", l1, M("MULTIPLY", l2, 0.7))
    # leve inchaço de cada gomo (sombreado entre costuras)
    puff = M("POWER", s1, 0.5)
    nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 0.9; nz.inputs["Detail"].default_value = 3
    L.new(tc.outputs["Object"], nz.inputs["Vector"])
    base_c = N.new("ShaderNodeValToRGB"); base_c.color_ramp.elements[0].color = lin(base); base_c.color_ramp.elements[1].color = lin(hi)
    base_c.color_ramp.elements[0].position = 0.25; base_c.color_ramp.elements[1].position = 0.8
    L.new(nz.outputs["Fac"], base_c.inputs["Fac"])
    mx = N.new("ShaderNodeMix"); mx.data_type = "RGBA"; L.new(M("MULTIPLY", line, 0.75), mx.inputs["Factor"])
    L.new(base_c.outputs["Color"], mx.inputs[6]); mx.inputs[7].default_value = lin(seam)
    L.new(mx.outputs[2], p.inputs["Base Color"])
    h_ = M("SUBTRACT", M("MULTIPLY", puff, 0.6), line)
    b = N.new("ShaderNodeBump"); b.inputs["Strength"].default_value = 0.25; b.inputs["Distance"].default_value = 0.05
    L.new(h_, b.inputs["Height"]); L.new(b.outputs["Normal"], p.inputs["Normal"])
    p.inputs["Roughness"].default_value = 0.42; p.inputs["Specular IOR Level"].default_value = 0.5
    p.inputs["Sheen Weight"].default_value = 0.15; p.inputs["Sheen Tint"].default_value = lin("#ffe6c0")
    p.inputs["Coat Weight"].default_value = 0.12; p.inputs["Coat Roughness"].default_value = 0.25
    return m


def _plain(name, col, rough=0.7, spec=0.3):
    m = bpy.data.materials.new(name); m.use_nodes = True; p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = lin(col); p.inputs["Roughness"].default_value = rough
    p.inputs["Specular IOR Level"].default_value = spec
    return m


def _lathe(name, prof, seg=64, axis_x=True):
    """Sólido de revolução ao longo de X: prof = [(x, r), ...]."""
    bm = bmesh.new(); rows = []
    for (x, r) in prof:
        row = []
        for i in range(seg):
            th = math.tau * i / seg
            row.append(bm.verts.new((x, r * math.cos(th), r * math.sin(th))))
        rows.append(row)
    for j in range(len(rows) - 1):
        for i in range(seg):
            bm.faces.new((rows[j][i], rows[j][(i + 1) % seg], rows[j + 1][(i + 1) % seg], rows[j + 1][i]))
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for pl in me.polygons: pl.use_smooth = True
    o = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(o)
    return o


def _rope(name, p0, p1, mat, r=0.018, parent=None):
    p0 = Vector(p0); p1 = Vector(p1); d = p1 - p0
    bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=r, depth=d.length, location=(p0 + p1) / 2)
    c = bpy.context.object; c.name = name
    c.rotation_euler = d.to_track_quat("Z", "Y").to_euler(); c.data.materials.append(mat)
    if parent: c.parent = parent
    return c


def blimp(loc, length=16.0, radius=2.4):
    """Corpo em gota com gomos e painéis costurados, cinta de amarração lateral, 3 lóbulos infláveis na cauda,
    cesto de vime pendurado por cordas. Raiz = corpo (animado por location)."""
    def body_r(t):   # t: 0 cauda .. 1 nariz
        if t <= 0 or t >= 1: return 0.0
        return radius * (math.sin(math.pi * t ** 1.25) ** 0.62) * (1 - 0.05 * (1 - t))
    prof = [((t - 0.5) * length, body_r(t)) for t in [i / 90 for i in range(91)]]
    env = _lathe("blimp", prof, seg=96); env.location = loc
    fabric = blimp_mat(); env.data.materials.append(fabric)
    lobe_m = blimp_mat("blimp_lobe", gores=8, panel=0.9)
    dark = _plain("blimp_rope", "#4a3520", 0.8)
    wick = _plain("blimp_wicker", "#7a5230", 0.85)
    # cinta de amarração (corda grossa seguindo a superfície, dos dois lados)
    for side in (1, -1):
        pts = []
        for i in range(8, 80):
            t = i / 90; x = (t - 0.5) * length; rr = body_r(t) * 1.01
            pts.append((x, rr * math.cos(math.radians(28)) * side, rr * math.sin(math.radians(28))))
        cu = bpy.data.curves.new(f"belt{side}", "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = 0.045; cu.bevel_resolution = 2
        sp = cu.splines.new("POLY"); sp.points.add(len(pts) - 1)
        for k, pt in enumerate(pts): sp.points[k].co = (*pt, 1)
        cb = bpy.data.objects.new(f"belt{side}", cu); bpy.context.collection.objects.link(cb); cb.parent = env
        cu.materials.append(dark)
        # tirantes da cinta até o ponto de suspensão do cesto (leque)
        for k in range(0, len(pts), 9):
            if abs(pts[k][0] - 0.6) < length * 0.32:
                _rope(f"tie{side}_{k}", pts[k], (0.6, 0, -radius - 0.15), dark, r=0.012, parent=env)
    # lóbulos infláveis da cauda (3, a 120°)
    for k, ang in enumerate((90, 210, 330)):
        a = math.radians(ang)
        lp = [(-2.4 + 4.8 * t, 0.78 * math.sin(math.pi * min(1, max(0, t)) ** 0.9) ** 0.7 * (0.75 + 0.25 * t)) for t in [i / 40 for i in range(41)]]
        lo = _lathe(f"lobe{k}", lp, seg=40); lo.data.materials.append(lobe_m); lo.parent = env
        rr = body_r(0.17) + 0.55
        lo.location = (-length * 0.36, rr * math.cos(a), rr * math.sin(a))
        lo.rotation_mode = "XYZ"
        lo.rotation_euler = (0, -math.sin(a) * 0.12, math.cos(a) * 0.12)
        _rope(f"lobe_tie{k}", (-length * 0.36 + 1.6, rr * 0.55 * math.cos(a), rr * 0.55 * math.sin(a)),
              (-length * 0.36 + 2.2, rr * math.cos(a), rr * math.sin(a)), dark, r=0.02, parent=env)
    # cesto de vime + aro
    gz = -radius - 0.55
    bpy.ops.mesh.primitive_cube_add(location=(0.6, 0, gz)); g = bpy.context.object; g.name = "cesto"
    g.scale = (0.42, 0.42, 0.36); g.parent = env
    bv = g.modifiers.new("b", "BEVEL"); bv.width = 0.06; bv.segments = 2
    wm = bpy.data.materials.new("vime"); wm.use_nodes = True
    Nw = wm.node_tree.nodes; Lw = wm.node_tree.links; pw = Nw["Principled BSDF"]
    tcw = Nw.new("ShaderNodeTexCoord"); bw = Nw.new("ShaderNodeTexBrick")
    bw.inputs["Scale"].default_value = 14; bw.inputs["Mortar Size"].default_value = 0.01
    bw.inputs["Color1"].default_value = lin("#8a5c32"); bw.inputs["Color2"].default_value = lin("#a8763f"); bw.inputs["Mortar"].default_value = lin("#3a2614")
    Lw.new(tcw.outputs["Object"], bw.inputs["Vector"]); Lw.new(bw.outputs["Color"], pw.inputs["Base Color"])
    bb = Nw.new("ShaderNodeBump"); bb.inputs["Strength"].default_value = 0.4; Lw.new(bw.outputs["Fac"], bb.inputs["Height"])
    Lw.new(bb.outputs["Normal"], pw.inputs["Normal"]); pw.inputs["Roughness"].default_value = 0.85
    g.data.materials.append(wm)
    bpy.ops.mesh.primitive_torus_add(major_radius=0.5, minor_radius=0.04, location=(0.6, 0, gz + 0.37))
    ri = bpy.context.object; ri.scale = (1, 1, 1); ri.parent = env; ri.data.materials.append(wick)
    for sx in (-1, 1):   # cordas do cesto ao anel de suspensão
        for sy in (-1, 1):
            _rope(f"cesto{sx}{sy}", (0.6 + sx * 0.38, sy * 0.38, gz + 0.36), (0.6, 0, -radius - 0.15), dark, r=0.014, parent=env)
    # válvula no nariz e corda de manobra
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.18, location=(length * 0.5 - 0.05, 0, 0)); v = bpy.context.object
    v.scale = (0.5, 1, 1); v.parent = env; v.data.materials.append(dark)
    for pl in v.data.polygons: pl.use_smooth = True
    return env


# ---------------------------------------------------------------- modelos
def import_model(name, loc=(0, 0, 0), rot=(0, 0, 0), scale=1.0):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(ASSETS / name / f"{name}.gltf"))
    new = [o for o in bpy.data.objects if o not in before]
    root = bpy.data.objects.new(name + "_root", None); bpy.context.collection.objects.link(root)
    for o in new:
        if o.parent is None: o.parent = root
    root.location = loc; root.rotation_euler = rot; root.scale = (scale,) * 3
    return root


# ---------------------------------------------------------------- sombra de contato dos bonecos
def contact_shadow(loc, rx=0.45, ry=0.25, strength=0.55):
    bpy.ops.mesh.primitive_circle_add(vertices=32, radius=1, fill_type="NGON", location=(loc[0], loc[1], loc[2] + 0.015))
    o = bpy.context.object; o.name = "contact_shadow"; o.scale = (rx, ry, 1)
    m = bpy.data.materials.new("cshadow"); m.use_nodes = True
    N = m.node_tree.nodes; L = m.node_tree.links; N.remove(N["Principled BSDF"])
    tc = N.new("ShaderNodeTexCoord"); gr = N.new("ShaderNodeTexGradient"); gr.gradient_type = "SPHERICAL"
    L.new(tc.outputs["Object"], gr.inputs["Vector"])
    mth = N.new("ShaderNodeMath"); mth.operation = "MULTIPLY"; mth.inputs[1].default_value = strength
    L.new(gr.outputs["Fac"], mth.inputs[0])
    tr = N.new("ShaderNodeBsdfTransparent"); em = N.new("ShaderNodeEmission"); em.inputs["Color"].default_value = (0.02, 0.015, 0.02, 1)
    mx = N.new("ShaderNodeMixShader"); L.new(mth.outputs[0], mx.inputs[0]); L.new(tr.outputs[0], mx.inputs[1]); L.new(em.outputs[0], mx.inputs[2])
    L.new(mx.outputs[0], N["Material Output"].inputs[0])
    o.data.materials.append(m); o.visible_shadow = False
    return o


# ---------------------------------------------------------------- céu pintado estratiforme (câmera, reflexos e luz ambiente)
def _mathf(N, L):
    def M(op, a, b=None, clamp=False):
        n = N.new("ShaderNodeMath"); n.operation = op; n.use_clamp = clamp
        for idx, v in enumerate((a, b)):
            if v is None: continue
            if isinstance(v, (int, float)): n.inputs[idx].default_value = v
            else: L.new(v, n.inputs[idx])
        return n.outputs[0]
    return M


def sky_tree(N, L, scale=0.75, cover=0.425):
    """Nuvens projetadas num plano (encolhem para o horizonte): topo branco, ventre cinza-azulado/lilás, aberturas azul forte."""
    M = _mathf(N, L)
    tc = N.new("ShaderNodeTexCoord"); sep = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Generated"], sep.inputs[0])
    zc = M("ADD", M("MAXIMUM", sep.outputs["Z"], 0.0), 0.3)
    cx = N.new("ShaderNodeCombineXYZ")
    L.new(M("DIVIDE", sep.outputs["X"], zc), cx.inputs["X"]); L.new(M("DIVIDE", sep.outputs["Y"], zc), cx.inputs["Y"])
    mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (scale * 0.72, scale * 1.12, 1)
    mp.inputs["Location"].default_value = (3.1, 7.7, 0)
    L.new(cx.outputs["Vector"], mp.inputs["Vector"])
    # amostra deslocada em direção ao zênite (topo da nuvem na tela)
    ln = N.new("ShaderNodeVectorMath"); ln.operation = "LENGTH"; L.new(cx.outputs["Vector"], ln.inputs[0])
    k_ = M("DIVIDE", -0.08, M("ADD", ln.outputs["Value"], 0.35))
    sv = N.new("ShaderNodeVectorMath"); sv.operation = "SCALE"; L.new(k_, sv.inputs["Scale"])
    L.new(cx.outputs["Vector"], sv.inputs[0])
    ad = N.new("ShaderNodeVectorMath"); ad.operation = "ADD"; L.new(mp.outputs["Vector"], ad.inputs[0]); L.new(sv.outputs[0], ad.inputs[1])

    def cloud(vec):   # faixas amplas e dramáticas de nuvens pintadas
        outs = []
        for sc_, det, dis in ((0.92, 3, 0.28), (3.1, 4, 0.32)):
            nz = N.new("ShaderNodeTexNoise"); nz.noise_dimensions = "2D"
            nz.inputs["Scale"].default_value = sc_; nz.inputs["Detail"].default_value = det; nz.inputs["Roughness"].default_value = 0.45
            nz.inputs["Distortion"].default_value = dis
            L.new(vec, nz.inputs["Vector"]); outs.append(nz.outputs["Fac"])
        return M("ADD", M("MULTIPLY", outs[0], 0.65), M("MULTIPLY", outs[1], 0.35))
    n0 = cloud(mp.outputs["Vector"]); n1 = cloud(ad.outputs[0])
    cov = M("MULTIPLY", M("SUBTRACT", n0, cover), 26.0, True)             # 0 céu azul .. 1 nuvem
    lit = M("ADD", M("MULTIPLY", M("SUBTRACT", n0, n1), 12.0), 0.36)
    thick = M("MULTIPLY", M("SUBTRACT", n0, cover + 0.015), 9.0, True)
    shade = M("SUBTRACT", M("ADD", lit, M("MULTIPLY", M("SUBTRACT", 1.0, thick), 0.22)), M("MULTIPLY", thick, 0.26))
    cr = N.new("ShaderNodeValToRGB"); E = cr.color_ramp.elements
    E[0].position, E[0].color = 0.16, lin("#464d7a"); E[1].position, E[1].color = 0.94, lin("#f2f4fa")
    for pos, col in ((0.34, "#686f9e"), (0.52, "#9ca2c6"), (0.68, "#dde0ee")):
        e = E.new(pos); e.color = lin(col)
    L.new(shade, cr.inputs["Fac"])
    # céu azul cerúleo forte contrastando com as nuvens dramáticas
    bl = N.new("ShaderNodeValToRGB"); bl.color_ramp.elements[0].color = lin("#6a9ae6"); bl.color_ramp.elements[1].color = lin("#2368cc")
    bl.color_ramp.elements[1].position = 0.44
    L.new(sep.outputs["Z"], bl.inputs["Fac"])
    mx = N.new("ShaderNodeMix"); mx.data_type = "RGBA"; L.new(cov, mx.inputs["Factor"])
    L.new(bl.outputs["Color"], mx.inputs[6]); L.new(cr.outputs["Color"], mx.inputs[7])
    # névoa lilás-azulada no horizonte
    hr = N.new("ShaderNodeMapRange"); hr.inputs["From Min"].default_value = -0.01; hr.inputs["From Max"].default_value = 0.11
    L.new(sep.outputs["Z"], hr.inputs["Value"])
    mh = N.new("ShaderNodeMix"); mh.data_type = "RGBA"; L.new(hr.outputs[0], mh.inputs["Factor"])
    mh.inputs[6].default_value = lin("#ccd0e4"); L.new(mx.outputs[2], mh.inputs[7])
    return mh.outputs[2]


def world_painted(hdri_strength=0.8, cam_strength=1.18, light_strength=None, hdri_mix=0.25):
    """Câmera vê o céu pintado; reflexos e luz ambiente usam o mesmo céu (sem desencontro nas poças),
    com uma fração do HDRI só para dar direção à luz difusa."""
    w = bpy.data.worlds.new("Painted"); bpy.context.scene.world = w; w.use_nodes = True
    N = w.node_tree.nodes; L = w.node_tree.links; out = N["World Output"]; bg = N["Background"]
    col = sky_tree(N, L)
    cam_bg = N.new("ShaderNodeBackground"); L.new(col, cam_bg.inputs["Color"]); cam_bg.inputs["Strength"].default_value = cam_strength
    env = N.new("ShaderNodeTexEnvironment"); env.image = bpy.data.images.load(str(ASSETS / "sky/sky.hdr"))
    mx = N.new("ShaderNodeMix"); mx.data_type = "RGBA"; mx.inputs["Factor"].default_value = hdri_mix
    L.new(col, mx.inputs[6]); L.new(env.outputs["Color"], mx.inputs[7])
    L.new(mx.outputs[2], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = light_strength if light_strength is not None else hdri_strength * 1.1
    lp = N.new("ShaderNodeLightPath"); ms = N.new("ShaderNodeMixShader")
    L.new(lp.outputs["Is Camera Ray"], ms.inputs[0]); L.new(bg.outputs[0], ms.inputs[1]); L.new(cam_bg.outputs[0], ms.inputs[2])
    L.new(ms.outputs[0], out.inputs["Surface"])
    return w


def world_fog(density=0.003, color="#b9b3d6"):
    w = bpy.context.scene.world; N = w.node_tree.nodes; L = w.node_tree.links
    v = N.new("ShaderNodeVolumePrincipled"); v.inputs["Density"].default_value = density
    v.inputs["Color"].default_value = lin(color)
    L.new(v.outputs[0], N["World Output"].inputs["Volume"])


# ---------------------------------------------------------------- lama molhada (2 tons) com poças / margem d'água real
def wet_mud(puddle_scale=0.13, puddle_cover=0.0, tone_scale=0.25, sat=0.95, puddle_col="#b4c4e4", water_z=None):
    """Argila molhada terracota-ferrugem (#8C5038 claro / #5C3123 sombra / #361D18 margem encharcada) com PBR 2K
    real (brown_mud_02), brilho úmido (Coat=0,42) e escurecimento automático de margem quando water_z é fornecido."""
    m = bpy.data.materials.new("mud"); m.use_nodes = True
    N = m.node_tree.nodes; L = m.node_tree.links; p = N["Principled BSDF"]
    M = _mathf(N, L)
    d = ASSETS / "brown_mud_02"
    geo = N.new("ShaderNodeNewGeometry")
    sep_pos = N.new("ShaderNodeSeparateXYZ"); L.new(geo.outputs["Position"], sep_pos.inputs[0])
    lw = N.new("ShaderNodeLayerWeight"); lw.inputs["Blend"].default_value = 0.35
    facing = lw.outputs["Facing"]                                                   # 0 de cima .. 1 ângulo rasante
    # PBR 2K em coordenadas de mundo (escala consistente em todos os terrenos)
    mp_pbr = N.new("ShaderNodeMapping"); mp_pbr.inputs["Scale"].default_value = (0.42, 0.42, 0.42)
    L.new(geo.outputs["Position"], mp_pbr.inputs["Vector"])

    def mimg(fname, color=False):
        im = N.new("ShaderNodeTexImage"); im.image = bpy.data.images.load(str(next(d.glob(fname + ".*"))))
        if not color: im.image.colorspace_settings.name = "Non-Color"
        im.projection = "BOX"; im.projection_blend = 0.35
        L.new(mp_pbr.outputs["Vector"], im.inputs["Vector"]); return im

    m_dif = mimg("diff", True)
    m_rough = mimg("rough", False)
    m_disp = mimg("disp", False)
    # tons: argila úmida terracota-ferrugem (#8C5038 claro / #5C3123 sombra)
    nb = N.new("ShaderNodeTexNoise"); nb.inputs["Scale"].default_value = tone_scale * 0.45; nb.inputs["Detail"].default_value = 4
    nb.inputs["Distortion"].default_value = 0.45; L.new(geo.outputs["Position"], nb.inputs["Vector"])
    dry = M("MULTIPLY", M("SUBTRACT", nb.outputs["Fac"], 0.36), 3.4, True)
    tone = N.new("ShaderNodeMix"); tone.data_type = "RGBA"; L.new(dry, tone.inputs["Factor"])
    tone.inputs[6].default_value = lin("#5c3123"); tone.inputs[7].default_value = lin("#8c5038")
    d_hs = N.new("ShaderNodeHueSaturation"); d_hs.inputs["Saturation"].default_value = 0.65; d_hs.inputs["Value"].default_value = 1.02
    L.new(m_dif.outputs["Color"], d_hs.inputs["Color"])
    det = N.new("ShaderNodeMix"); det.data_type = "RGBA"; det.blend_type = "OVERLAY"; det.inputs["Factor"].default_value = 0.52
    L.new(tone.outputs[2], det.inputs[6]); L.new(d_hs.outputs["Color"], det.inputs[7])
    hs_ = N.new("ShaderNodeHueSaturation")
    hs_.inputs["Saturation"].default_value = min(1.02, max(0.72, sat * 0.96))
    hs_.inputs["Hue"].default_value = 0.504
    L.new(det.outputs[2], hs_.inputs["Color"])

    # margem encharcada real em torno de water_z (0,0 .. 0,30 m acima do plano d'água)
    if water_z is not None:
        dz = M("SUBTRACT", sep_pos.outputs["Z"], float(water_z))
        shore = M("SUBTRACT", 1.0, M("DIVIDE", M("MAXIMUM", dz, 0.0), 0.30), True)
    else:
        shore = 0.0

    # poças procedurais só quando puddle_cover > 0 (quando usar water_plane, puddle_cover=0 evita manchas falsas)
    if puddle_cover > 0.0:
        nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = puddle_scale * 0.48; nz.inputs["Detail"].default_value = 2.2
        nz.inputs["Roughness"].default_value = 0.42; nz.inputs["Distortion"].default_value = 0.35
        L.new(geo.outputs["Position"], nz.inputs["Vector"])
        thr = 0.585 + 0.16 * (0.35 - min(0.5, max(0.0, puddle_cover)))
        pud_noise = M("MULTIPLY", M("SUBTRACT", nz.outputs["Fac"], thr), 18.0, True)
        cd = N.new("ShaderNodeCameraData"); df = N.new("ShaderNodeMapRange")
        df.inputs["From Min"].default_value = 85.0; df.inputs["From Max"].default_value = 220.0
        df.inputs["To Min"].default_value = 1.0; df.inputs["To Max"].default_value = 0.0
        L.new(cd.outputs["View Distance"], df.inputs["Value"])
        pud = M("MULTIPLY", pud_noise, df.outputs[0], True)
        wet_n = M("MULTIPLY", M("MULTIPLY", M("SUBTRACT", nz.outputs["Fac"], thr - 0.065), 11.0, True), df.outputs[0], True)
        wet = M("MAXIMUM", wet_n, shore) if water_z is not None else wet_n
    else:
        pud = 0.0
        wet = shore

    wc = N.new("ShaderNodeMix"); wc.data_type = "RGBA"
    if isinstance(wet, (int, float)):
        wc.inputs["Factor"].default_value = wet * 0.72
    else:
        L.new(M("MULTIPLY", wet, 0.72), wc.inputs["Factor"])
    L.new(hs_.outputs["Color"], wc.inputs[6]); wc.inputs[7].default_value = lin("#361d18")

    if puddle_cover > 0.0:
        pc = N.new("ShaderNodeMix"); pc.data_type = "RGBA"; L.new(M("ADD", 0.35, M("MULTIPLY", facing, 0.35), True), pc.inputs["Factor"])
        pc.inputs[6].default_value = lin(puddle_col); pc.inputs[7].default_value = lin("#c8d4ec")
        cc = N.new("ShaderNodeMix"); cc.data_type = "RGBA"; L.new(pud, cc.inputs["Factor"])
        L.new(wc.outputs[2], cc.inputs[6]); L.new(pc.outputs[2], cc.inputs[7])
        L.new(cc.outputs[2], p.inputs["Base Color"])
    else:
        L.new(wc.outputs[2], p.inputs["Base Color"])

    # rugosidade: argila úmida (0,22–0,48) + margem encharcada 0,12 (+ água 0,016 se procedural)
    rm = N.new("ShaderNodeMapRange"); rm.inputs["To Min"].default_value = 0.22; rm.inputs["To Max"].default_value = 0.48
    L.new(m_rough.outputs["Color"], rm.inputs["Value"])
    r1 = N.new("ShaderNodeMix"); r1.data_type = "FLOAT"
    if isinstance(wet, (int, float)):
        r1.inputs["Factor"].default_value = wet
    else:
        L.new(wet, r1.inputs["Factor"])
    L.new(rm.outputs[0], r1.inputs[2]); r1.inputs[3].default_value = 0.12
    if puddle_cover > 0.0:
        r2 = N.new("ShaderNodeMix"); r2.data_type = "FLOAT"; L.new(pud, r2.inputs["Factor"]); L.new(r1.outputs["Result"], r2.inputs[2]); r2.inputs[3].default_value = 0.016
        L.new(r2.outputs["Result"], p.inputs["Roughness"])
    else:
        L.new(r1.outputs["Result"], p.inputs["Roughness"])

    # especular + camada úmida brilhante (Coat=0,42) sem lavar em cinza nos ângulos rasantes
    spec_mud = M("MULTIPLY", 0.42, M("SUBTRACT", 1.0, M("MULTIPLY", facing, 0.55)), True)
    if puddle_cover > 0.0:
        sp = N.new("ShaderNodeMix"); sp.data_type = "FLOAT"; L.new(pud, sp.inputs["Factor"])
        L.new(spec_mud, sp.inputs[2]); sp.inputs[3].default_value = 0.95
        L.new(sp.outputs["Result"], p.inputs["Specular IOR Level"])
        L.new(M("MULTIPLY", pud, 0.88), p.inputs["Metallic"])
    else:
        L.new(spec_mud, p.inputs["Specular IOR Level"])
        p.inputs["Metallic"].default_value = 0.0
    p.inputs["Coat Weight"].default_value = 0.42; p.inputs["Coat Roughness"].default_value = 0.22

    # micro-relevo forte de lama PBR 2K (0,65) + sulcos orgânicos
    dryland = M("SUBTRACT", 1.0, pud) if puddle_cover > 0.0 else 1.0
    b0 = N.new("ShaderNodeBump"); b0.inputs["Distance"].default_value = 0.04
    L.new(m_disp.outputs["Color"], b0.inputs["Height"])
    if isinstance(dryland, (int, float)):
        b0.inputs["Strength"].default_value = 0.65
    else:
        L.new(M("MULTIPLY", dryland, 0.65), b0.inputs["Strength"])
    wv = N.new("ShaderNodeTexWave"); wv.bands_direction = "Y"; wv.inputs["Scale"].default_value = 0.34
    wv.inputs["Distortion"].default_value = 9; wv.inputs["Detail"].default_value = 3; wv.inputs["Detail Scale"].default_value = 1.5
    L.new(geo.outputs["Position"], wv.inputs["Vector"])
    vo = N.new("ShaderNodeTexVoronoi"); vo.inputs["Scale"].default_value = 2.8; L.new(geo.outputs["Position"], vo.inputs["Vector"])
    ruts = M("ADD", M("MULTIPLY", wv.outputs["Fac"], 0.25), M("MULTIPLY", vo.outputs["Distance"], 0.55))
    b1 = N.new("ShaderNodeBump"); b1.inputs["Distance"].default_value = 0.05
    L.new(ruts, b1.inputs["Height"]); L.new(b0.outputs["Normal"], b1.inputs["Normal"])
    if isinstance(dryland, (int, float)):
        b1.inputs["Strength"].default_value = 0.34
        L.new(b1.outputs["Normal"], p.inputs["Normal"])
    else:
        L.new(M("MULTIPLY", dryland, 0.34), b1.inputs["Strength"])
        nm = N.new("ShaderNodeMix"); nm.data_type = "VECTOR"; L.new(pud, nm.inputs["Factor"])
        L.new(b1.outputs["Normal"], nm.inputs[4]); nm.inputs[5].default_value = (0, 0, 1)
        L.new(nm.outputs[1], p.inputs["Normal"])
    return m


def water_plane(name="water_plane", loc=(0, 35, -0.18), size=160):
    """Plano d'água real que preenche automaticamente todas as bacias de crateras abaixo de loc[2],
    refletindo o céu dramático com micro-ondulações sutis."""
    bpy.ops.mesh.primitive_plane_add(size=size, location=loc)
    o = bpy.context.object; o.name = name
    m = bpy.data.materials.new(name + "_mat"); m.use_nodes = True
    N = m.node_tree.nodes; L = m.node_tree.links; p = N["Principled BSDF"]
    geo = N.new("ShaderNodeNewGeometry")
    nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 1.8; nz.inputs["Detail"].default_value = 3
    nz.inputs["Roughness"].default_value = 0.4; L.new(geo.outputs["Position"], nz.inputs["Vector"])
    b = N.new("ShaderNodeBump"); b.inputs["Strength"].default_value = 0.025; b.inputs["Distance"].default_value = 0.008
    L.new(nz.outputs["Fac"], b.inputs["Height"]); L.new(b.outputs["Normal"], p.inputs["Normal"])
    p.inputs["Base Color"].default_value = lin("#2c3b58")
    p.inputs["Metallic"].default_value = 0.65
    p.inputs["Roughness"].default_value = 0.025
    p.inputs["Specular IOR Level"].default_value = 0.95
    p.inputs["Coat Weight"].default_value = 0.6
    p.inputs["Coat Roughness"].default_value = 0.02
    o.data.materials.append(m); o.visible_shadow = False
    return o


# ---------------------------------------------------------------- cenário de fundo: cidade, cavaletes, estacas, cabo
def city(x0, x1, y, seed=0, z=0.0, col="#b6bdd2", fog="#d6d8ea", n=None):
    """Silhueta suave de cidade ao longe num só objeto: 25–40 prédios baixos com empenas, 2 torres,
    3–5 chaminés, fortemente dissolvida na névoa do horizonte."""
    import random
    rng = random.Random(seed)
    bm = bmesh.new()

    def box(cx, cy, w, d, h, zb=0.0):
        r = bmesh.ops.create_cube(bm, size=1.0)["verts"]
        for v in r: v.co = Vector((cx + v.co.x * w, cy + v.co.y * d, z + zb + (v.co.z + 0.5) * h))

    def gable(cx, cy, w, d, zb, rh):     # telhado de duas águas (prisma)
        vs = [bm.verts.new((cx + sx * w / 2, cy + sy * d / 2, z + zb)) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        r0 = bm.verts.new((cx - w / 2, cy, z + zb + rh)); r1 = bm.verts.new((cx + w / 2, cy, z + zb + rh))
        bm.faces.new((vs[0], vs[1], r1, r0)); bm.faces.new((vs[3], r0, r1, vs[2]))
        bm.faces.new((vs[0], r0, vs[3])); bm.faces.new((vs[1], vs[2], r1))

    def spire(cx, cy, w, zb, sh):
        vs = [bm.verts.new((cx + sx * w / 2, cy + sy * w / 2, z + zb)) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        t = bm.verts.new((cx, cy, z + zb + sh))
        for i in range(4): bm.faces.new((vs[i], vs[(i + 1) % 4], t))
    hs = 0.62
    n = n or rng.randint(25, 40)
    xs = sorted(rng.uniform(x0, x1) for _ in range(n))
    for x in xs:
        w = rng.uniform(5, 16); d = rng.uniform(5, 10); h = min(30, rng.uniform(4, 14) * (1.6 if rng.random() < 0.2 else 1)) * hs
        cy = y + rng.uniform(-15, 15)
        box(x, cy, w, d, h)
        if rng.random() < 0.7: gable(x, cy, w, d, h, rng.uniform(2, 5) * hs)
    for k in range(2):   # torres de igreja
        x = rng.uniform(x0 + (x1 - x0) * (0.2 + 0.4 * k), x0 + (x1 - x0) * (0.35 + 0.4 * k)); th = rng.uniform(18, 26) * hs; w = rng.uniform(4, 6)
        box(x, y - 5, w, w, th); spire(x, y - 5, w * 1.05, th, rng.uniform(10, 16) * hs)
    for k in range(rng.randint(3, 5)):   # chaminés de fábrica
        x = rng.uniform(x0, x1); hh = rng.uniform(20, 30) * hs
        r = bmesh.ops.create_cone(bm, cap_ends=True, segments=10, radius1=1.4, radius2=1.0, depth=hh)["verts"]
        for v in r: v.co = Vector((x + v.co.x, y + 6 + v.co.y, z + v.co.z + hh / 2))
    me = bpy.data.meshes.new("city"); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new("city", me); bpy.context.collection.objects.link(o)
    hm = haze_mat("city_haze", col, fog)
    # dissolve mais suavemente na névoa do horizonte (sem silhueta dura cinza)
    for nd in hm.node_tree.nodes:
        if nd.type == "MAP_RANGE":
            nd.inputs["To Min"].default_value = 0.62; nd.inputs["To Max"].default_value = 0.94
        elif nd.type == "EMISSION":
            nd.inputs["Strength"].default_value = 1.05
    me.materials.append(hm); o.visible_shadow = False
    return o


_WOOD = {}


def _wood_mat():
    if "w" not in _WOOD:
        m = pbr("cheval_wood", "brown_planks_05", scale=3.0, tint="#8a6b48", tint_amt=0.85, bump=0.4); _WOOD["w"] = m
        _WOOD["wire"] = _plain("barbed_wire", "#4a4a4c", 0.45, 0.6)
        _WOOD["wire"].node_tree.nodes["Principled BSDF"].inputs["Metallic"].default_value = 0.7
    return _WOOD["w"], _WOOD["wire"]


def _beam(p0, p1, r, mat, parent, v=7):
    o = _rope("beam", p0, p1, mat, r=r, parent=parent)
    if v != 6:
        pass
    return o


def _wire_curve(name, pts, parent, mat, r=0.006):
    cu = bpy.data.curves.new(name, "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = r; cu.bevel_resolution = 1
    sp = cu.splines.new("POLY"); sp.points.add(len(pts) - 1)
    for k, pt in enumerate(pts): sp.points[k].co = (*pt, 1)
    o = bpy.data.objects.new(name, cu); bpy.context.collection.objects.link(o); cu.materials.append(mat); o.parent = parent
    return o


def cheval(loc, rot=0.0, size=1.2, seed=0):
    """Cavalo-de-frisa: viga central (~size*1.6 m) com 3 pares de estacas cruzadas em X (madeira #8A6B48)
    e arame farpado em espiral. Retorna um Empty raiz (mover/girar por ele)."""
    import random
    rng = random.Random(seed)
    wood, wire = _wood_mat()
    root = bpy.data.objects.new("cheval", None); bpy.context.collection.objects.link(root)
    root.location = loc; root.rotation_euler = (0, 0, rot)
    L_ = size * 1.6; hz = size * 0.42
    _beam((-L_ / 2, 0, hz), (L_ / 2, 0, hz), 0.05 * size, wood, root)
    for i in range(3):
        x = -L_ / 2 + 0.15 + i * (L_ - 0.3) / 2
        for sgn in (1, -1):
            a = math.radians(45 + rng.uniform(-6, 6))
            d = Vector((0, math.cos(a) * sgn, math.sin(a))) * size * 0.62
            _beam((x, -d.y, hz - d.z), (x, d.y, hz + d.z), 0.035 * size, wood, root)
    # arame: espiral frouxa em volta do conjunto + farpas como pontos de jitter
    pts = []
    for k in range(160):
        t = k / 159; ang = t * math.tau * 9
        rr = size * (0.5 + 0.06 * math.sin(k * 2.3))
        pts.append((-L_ / 2 + t * L_, rr * math.cos(ang), hz + rr * 0.85 * math.sin(ang) + rng.uniform(-0.02, 0.02)))
    _wire_curve("cheval_wire", pts, root, wire)
    return root


def stake_line(p0, p1, n=8, h=1.1, seed=0, strands=3):
    """Linha de n estacas (madeira) entre p0 e p1 com fios de arame (com barriga) e uma espiral solta no pé.
    Retorna Empty raiz (filhos em coordenadas do mundo)."""
    import random
    rng = random.Random(seed)
    wood, wire = _wood_mat()
    root = bpy.data.objects.new("stake_line", None); bpy.context.collection.objects.link(root)
    p0 = Vector(p0); p1 = Vector(p1); tops = []
    for i in range(n):
        t = i / max(1, n - 1); b = p0.lerp(p1, t); hh = h * rng.uniform(0.85, 1.1)
        lean = Vector((rng.uniform(-.08, .08), rng.uniform(-.08, .08), 0))
        _beam(b - Vector((0, 0, 0.15)), b + Vector((0, 0, hh)) + lean * hh, 0.04, wood, root)
        tops.append((b, hh, lean))
    for s in range(strands):
        f = (s + 1) / (strands + 1); pts = []
        for i in range(n - 1):
            (ba, ha, la), (bb, hb, lb) = tops[i], tops[i + 1]
            pa = ba + Vector((0, 0, ha * f)) + la * ha * f; pb = bb + Vector((0, 0, hb * f)) + lb * hb * f
            for k in range(8):
                u = k / 8; q = pa.lerp(pb, u); q.z -= 0.08 * math.sin(math.pi * u); pts.append(tuple(q))
        b, hh, la = tops[-1]; pts.append(tuple(b + Vector((0, 0, hh * f)) + la * hh * f))
        _wire_curve(f"stake_wire{s}", pts, root, wire)
    d = p1 - p0; side = Vector((-d.y, d.x, 0)).normalized() if d.length > 0 else Vector((0, 1, 0)); pts = []
    for k in range(int(d.length * 4) + 2):   # concertina solta no chão
        t = k / (int(d.length * 4) + 1); ang = k * 1.9
        q = p0.lerp(p1, t) + side * 0.3 * math.cos(ang) + Vector((0, 0, 0.3 + 0.28 * math.sin(ang)))
        pts.append(tuple(q))
    _wire_curve("stake_concertina", pts, root, wire)
    return root


def cable(p0, p1, r=0.01, col="#3a3a3a"):
    """Cabo de 2 cm (#3A3A3A). Origem em p0, eixo local +Z aponta para p1 e a malha tem 1 m:
    scale.z = comprimento (animável por location/rotation/scale.z)."""
    p0 = Vector(p0); p1 = Vector(p1); d = p1 - p0
    bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=r, depth=1.0, location=(0, 0, 0.5))
    o = bpy.context.object; o.name = "cable"
    o.data.transform(__import__("mathutils").Matrix.Translation((0, 0, 0.5)))
    o.location = p0; o.rotation_euler = d.to_track_quat("Z", "Y").to_euler(); o.scale = (1, 1, max(d.length, 1e-3))
    o.data.materials.append(_plain("cable", col, 0.5, 0.4))
    return o


# ---------------------------------------------------------------- sacos de areia e caixas (opcionais p/ scene.py)
def sandbag_mat(name="sandbag", base="#e6dcc4", dark="#9a949e"):
    """Lona de saco de areia com trama PBR 2K real (assets/hessian_230): topo creme-bege ensolarado (#E6DCC4),
    base/dobras cinza-lavanda frio (#9A949E), costura lateral e pontas amarradas."""
    m = bpy.data.materials.new(name); m.use_nodes = True
    N = m.node_tree.nodes; L = m.node_tree.links; p = N["Principled BSDF"]; M = _mathf(N, L)
    d = ASSETS / "hessian_230"
    tc = N.new("ShaderNodeTexCoord"); sep = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Object"], sep.inputs[0])
    mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (2.6, 2.6, 2.6)
    L.new(tc.outputs["Object"], mp.inputs["Vector"])

    def simg(fname, color=False):
        im = N.new("ShaderNodeTexImage"); im.image = bpy.data.images.load(str(next(d.glob(fname + ".*"))))
        if not color: im.image.colorspace_settings.name = "Non-Color"
        im.projection = "BOX"; im.projection_blend = 0.3
        L.new(mp.outputs["Vector"], im.inputs["Vector"]); return im

    s_dif = simg("diff", True)
    s_rough = simg("rough", False)
    s_disp = simg("disp", False)
    # topo creme-bege quente / parte inferior cinza-lavanda frio (REF 6,4 s e 8,8 s)
    nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 2.4; nz.inputs["Detail"].default_value = 4
    L.new(tc.outputs["Object"], nz.inputs["Vector"])
    up_fac = M("ADD", M("MULTIPLY", sep.outputs["Z"], 0.65), M("MULTIPLY", nz.outputs["Fac"], 0.55), True)
    cr = N.new("ShaderNodeValToRGB"); cr.color_ramp.elements[0].color = lin(dark); cr.color_ramp.elements[1].color = lin(base)
    cr.color_ramp.elements[0].position = 0.22; cr.color_ramp.elements[1].position = 0.68
    L.new(up_fac, cr.inputs["Fac"])
    # trama real de juta (hessian_230) mesclada por OVERLAY
    ov = N.new("ShaderNodeMix"); ov.data_type = "RGBA"; ov.blend_type = "OVERLAY"; ov.inputs["Factor"].default_value = 0.38
    L.new(cr.outputs["Color"], ov.inputs[6]); L.new(s_dif.outputs["Color"], ov.inputs[7])
    seam = M("MULTIPLY", M("SUBTRACT", 0.06, M("ABSOLUTE", sep.outputs["Z"])), 20.0, True)        # costura no equador
    tie = M("MULTIPLY", M("SUBTRACT", M("ABSOLUTE", sep.outputs["X"]), 0.82), 6.0, True)           # pontas franzidas
    wr = N.new("ShaderNodeTexWave"); wr.bands_direction = "X"; wr.inputs["Scale"].default_value = 9; wr.inputs["Distortion"].default_value = 4
    L.new(tc.outputs["Object"], wr.inputs["Vector"])
    shade = M("MAXIMUM", M("MULTIPLY", seam, 0.45), M("MULTIPLY", tie, 0.40))
    mx = N.new("ShaderNodeMix"); mx.data_type = "RGBA"; L.new(shade, mx.inputs["Factor"])
    L.new(ov.outputs[2], mx.inputs[6]); mx.inputs[7].default_value = lin("#766f78")
    L.new(mx.outputs[2], p.inputs["Base Color"])
    h = M("ADD", M("ADD", M("MULTIPLY", s_disp.outputs["Color"], 0.55), M("MULTIPLY", M("MULTIPLY", wr.outputs["Fac"], tie), 0.7)), M("MULTIPLY", seam, -0.45))
    b = N.new("ShaderNodeBump"); b.inputs["Strength"].default_value = 0.42; b.inputs["Distance"].default_value = 0.015
    L.new(h, b.inputs["Height"]); L.new(b.outputs["Normal"], p.inputs["Normal"])
    rm = N.new("ShaderNodeMapRange"); rm.inputs["To Min"].default_value = 0.78; rm.inputs["To Max"].default_value = 0.95
    L.new(s_rough.outputs["Color"], rm.inputs["Value"]); L.new(rm.outputs[0], p.inputs["Roughness"])
    p.inputs["Sheen Weight"].default_value = 0.45; p.inputs["Specular IOR Level"].default_value = 0.22
    return m


def sandbag(loc, size=(0.62, 0.32, 0.17), rot=(0, 0, 0), mat=None):
    """Saco achatado: esfera com topo/base planos e pontas levemente afinadas."""
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=14, location=loc, rotation=rot)
    o = bpy.context.object
    for v in o.data.vertices:
        x, y, z = v.co
        z = math.copysign(min(abs(z), 0.55), z) * 1.4
        k = 1 - 0.18 * abs(x) ** 3
        v.co = (x, y * k, z * k)
    o.scale = (size[0] / 2, size[1] / 2, size[2] / 2 / 0.77)
    for pl in o.data.polygons: pl.use_smooth = True
    o.data.materials.append(mat or sandbag_mat())
    return o


def crate_mat(name="ammo_crate", tint="#5c6b3a", rough=0.7, sat=0.7):
    """Caixa de munição verde-oliva: tábuas PBR tingidas, bordas gastas mais claras."""
    m = pbr(name, "brown_planks_05", scale=2.2, tint=tint, tint_amt=0.9, bump=0.5)
    N = m.node_tree.nodes; L = m.node_tree.links; p = N["Principled BSDF"]
    src = p.inputs["Base Color"].links[0].from_socket
    dk = N.new("ShaderNodeMix"); dk.data_type = "RGBA"; dk.blend_type = "MULTIPLY"; dk.inputs["Factor"].default_value = 1.0
    L.new(src, dk.inputs[6]); dk.inputs[7].default_value = lin("#9a9a9a")
    hs_ = N.new("ShaderNodeHueSaturation"); hs_.inputs["Saturation"].default_value = sat
    L.new(dk.outputs[2], hs_.inputs["Color"]); L.new(hs_.outputs["Color"], p.inputs["Base Color"])
    for lk in list(p.inputs["Roughness"].links): L.remove(lk)
    p.inputs["Roughness"].default_value = rough
    return m


def corrugated_mat(name="trench_metal", base="#aeb4c2", seam="#2e2c34", panel_w=1.4, rib_scale=7.5):
    """Parede metálica cinza-claro frio (#AEB4C2) corrugada/painelada da trincheira (REF 6,4 s e 8,8 s):
    textura PBR 2K de chapa metálica (assets/metal_plate_02) + frisos horizontais + emendas verticais + rebites."""
    m = bpy.data.materials.new(name); m.use_nodes = True
    N = m.node_tree.nodes; L = m.node_tree.links; p = N["Principled BSDF"]; M = _mathf(N, L)
    d = ASSETS / "metal_plate_02"
    geo = N.new("ShaderNodeNewGeometry"); sep = N.new("ShaderNodeSeparateXYZ")
    L.new(geo.outputs["Position"], sep.inputs[0])
    mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (0.75, 0.75, 0.75)
    L.new(geo.outputs["Position"], mp.inputs["Vector"])

    def pimg(fname, color=False):
        im = N.new("ShaderNodeTexImage"); im.image = bpy.data.images.load(str(next(d.glob(fname + ".*"))))
        if not color: im.image.colorspace_settings.name = "Non-Color"
        im.projection = "BOX"; im.projection_blend = 0.3
        L.new(mp.outputs["Vector"], im.inputs["Vector"]); return im

    m_dif = pimg("diff", True)
    m_rough = pimg("rough", False)
    m_disp = pimg("disp", False)
    # corrugação horizontal (frisos ao longo de Z)
    rib = M("ADD", M("MULTIPLY", M("SINE", M("MULTIPLY", sep.outputs["Z"], math.tau * rib_scale)), 0.5), 0.5)
    # emendas verticais dos painéis a cada panel_w metros ao longo de X
    fx = M("FRACT", M("DIVIDE", sep.outputs["X"], panel_w))
    dist_seam = M("MINIMUM", fx, M("SUBTRACT", 1.0, fx))
    seam_line = M("MULTIPLY", M("SUBTRACT", 0.015, dist_seam), 95.0, True)
    # parafusos/rebites em grade regular (2 colunas por painel, 2–3 fileiras em Z)
    bx = M("MULTIPLY", M("SUBTRACT", M("FRACT", M("ADD", M("DIVIDE", sep.outputs["X"], panel_w * 0.5), 0.5)), 0.5), panel_w * 0.5)
    bz = M("MULTIPLY", M("SUBTRACT", M("FRACT", M("ADD", M("DIVIDE", M("SUBTRACT", sep.outputs["Z"], 0.16), 0.62), 0.5)), 0.5), 0.62)
    bd = M("SQRT", M("ADD", M("MULTIPLY", bx, bx), M("MULTIPLY", bz, bz)))
    bolt = M("MULTIPLY", M("SUBTRACT", 0.024, bd), 130.0, True)
    # cor base cinza-claro frio (#AEB4C2) + granulação sutil de metal pintado PBR 2K
    c_pbr = N.new("ShaderNodeMix"); c_pbr.data_type = "RGBA"; c_pbr.blend_type = "OVERLAY"; c_pbr.inputs["Factor"].default_value = 0.25
    c_pbr.inputs[6].default_value = lin(base); L.new(m_dif.outputs["Color"], c_pbr.inputs[7])
    rib_shade = M("ADD", 0.91, M("MULTIPLY", rib, 0.09))
    c1 = N.new("ShaderNodeMix"); c1.data_type = "RGBA"; c1.blend_type = "MULTIPLY"; c1.inputs["Factor"].default_value = 1.0
    L.new(c_pbr.outputs[2], c1.inputs[6]); L.new(rib_shade, c1.inputs[7])
    dark_mask = M("MAXIMUM", M("MULTIPLY", seam_line, 0.92), M("MULTIPLY", bolt, 0.78))
    c2 = N.new("ShaderNodeMix"); c2.data_type = "RGBA"; L.new(dark_mask, c2.inputs["Factor"])
    L.new(c1.outputs[2], c2.inputs[6]); c2.inputs[7].default_value = lin(seam)
    L.new(c2.outputs[2], p.inputs["Base Color"])
    # relevo: granulação PBR 2K + frisos horizontais + sulco da emenda + cabeças de parafuso
    h_ = M("ADD", M("ADD", M("MULTIPLY", m_disp.outputs["Color"], 0.14), M("SUBTRACT", M("MULTIPLY", rib, 0.30), M("MULTIPLY", seam_line, 0.85))), M("MULTIPLY", bolt, 0.55))
    b = N.new("ShaderNodeBump"); b.inputs["Strength"].default_value = 0.30; b.inputs["Distance"].default_value = 0.012
    L.new(h_, b.inputs["Height"]); L.new(b.outputs["Normal"], p.inputs["Normal"])
    rm = N.new("ShaderNodeMapRange"); rm.inputs["To Min"].default_value = 0.38; rm.inputs["To Max"].default_value = 0.58
    L.new(m_rough.outputs["Color"], rm.inputs["Value"]); L.new(rm.outputs[0], p.inputs["Roughness"])
    p.inputs["Metallic"].default_value = 0.32; p.inputs["Specular IOR Level"].default_value = 0.45
    return m


def utility_poles(x0, x1, y, z=0.0, n=6, h=8.0):
    """Linha de postes telegráficos/elétricos no horizonte com 2 fios finos em catenária (REF 4,8 s e 8,8 s)."""
    root = bpy.data.objects.new("utility_poles", None); bpy.context.collection.objects.link(root)
    mat = haze_mat("utility_pole_mat", "#3a322f", "#b9b3d6")
    n = max(2, int(n))
    r_pole = max(0.08, h * 0.016)
    arm_w = h * 0.14
    r_wire = max(0.025, h * 0.0045)
    sag = h * 0.10
    xs = [x0 + (x1 - x0) * i / (n - 1) for i in range(n)]
    bm = bmesh.new()
    for x in xs:
        # poste vertical levemente cônico
        vs = bmesh.ops.create_cone(bm, cap_ends=True, segments=8, radius1=r_pole, radius2=r_pole * 0.72, depth=h)["verts"]
        for v in vs:
            v.co = Vector((x + v.co.x, y + v.co.y, z + v.co.z + h * 0.5))
        # travessa horizontal perto do topo
        cs = bmesh.ops.create_cube(bm, size=1.0)["verts"]
        for v in cs:
            v.co = Vector((x + v.co.x * arm_w, y + v.co.y * (r_pole * 1.1), z + h * 0.93 + v.co.z * (r_pole * 1.1)))
    me = bpy.data.meshes.new("utility_poles_mesh"); bm.to_mesh(me); bm.free()
    po = bpy.data.objects.new("utility_poles_posts", me); bpy.context.collection.objects.link(po)
    me.materials.append(mat); po.parent = root; po.visible_shadow = False
    # 2 fios finos com barriga (catenária) entre postes adjacentes
    for w_idx, (dx_arm, dz_off) in enumerate(((-arm_w * 0.42, 0.0), (arm_w * 0.42, -h * 0.035))):
        pts = []
        for i in range(n - 1):
            xa, xb = xs[i] + dx_arm, xs[i + 1] + dx_arm
            za = z + h * 0.93 + dz_off
            steps = 12
            for k in range(steps):
                u = k / steps
                xx = xa + (xb - xa) * u
                zz = za - sag * 4.0 * u * (1.0 - u)
                pts.append((xx, y, zz))
        pts.append((xs[-1] + dx_arm, y, z + h * 0.93 + dz_off))
        wo = _wire_curve(f"utility_wire{w_idx}", pts, root, mat, r=r_wire)
        wo.visible_shadow = False
    return root


def open_crate(loc, mat_crate, mat_dark, rot=(0, 0, 0), size=(0.60, 0.42, 0.36)):
    """Caixa de munição aberta/recuada para o parapeito de sacos (REF 6,4 s e 8,8 s):
    moldura de madeira clara/oliva com abertura frontal (-Y) e interior escuro profundo."""
    W, D, H = size
    t = min(W, H) * 0.13   # espessura das paredes / borda frontal
    bm = bmesh.new()

    def add_part(cx, cy, cz, sx, sy, sz, mat_idx=0):
        ret = bmesh.ops.create_cube(bm, size=1.0)
        for v in ret["verts"]:
            v.co = Vector((cx + v.co.x * sx, cy + v.co.y * sy, cz + v.co.z * sz))
        vs_set = set(ret["verts"])
        for f in bm.faces:
            if all(v in vs_set for v in f.verts):
                f.material_index = mat_idx

    # moldura externa em madeira/oliva (topo, base, esquerda, direita, fundo)
    add_part(0.0, 0.0, (H - t) * 0.5, W, D, t, 0)                          # topo
    add_part(0.0, 0.0, -(H - t) * 0.5, W, D, t, 0)                         # base
    add_part(-(W - t) * 0.5, 0.0, 0.0, t, D, H - 2 * t, 0)                 # parede esquerda
    add_part((W - t) * 0.5, 0.0, 0.0, t, D, H - 2 * t, 0)                  # parede direita
    add_part(0.0, (D - t) * 0.5, 0.0, W - 2 * t, t, H - 2 * t, 0)          # fundo fechado (+Y)
    # revestimento interno escuro no recesso (abertura voltada para -Y)
    in_w, in_h = W - 2 * t - 0.008, H - 2 * t - 0.008
    in_d = D - t - 0.02
    add_part(0.0, t * 0.5 + 0.01, 0.0, in_w, 0.015, in_h, 1)               # fundo escuro
    add_part(0.0, 0.01, (in_h - 0.01) * 0.5, in_w, in_d, 0.012, 1)         # teto interno escuro
    add_part(0.0, 0.01, -(in_h - 0.01) * 0.5, in_w, in_d, 0.012, 1)        # piso interno escuro
    add_part(-(in_w - 0.01) * 0.5, 0.01, 0.0, 0.012, in_d, in_h, 1)        # lateral esq. escura
    add_part((in_w - 0.01) * 0.5, 0.01, 0.0, 0.012, in_d, in_h, 1)         # lateral dir. escura
    me = bpy.data.meshes.new("open_crate"); bm.to_mesh(me); bm.free()
    me.materials.append(mat_crate); me.materials.append(mat_dark)
    o = bpy.data.objects.new("open_crate", me); bpy.context.collection.objects.link(o)
    o.location = loc; o.rotation_euler = rot
    bv = o.modifiers.new("bevel", "BEVEL"); bv.width = 0.008; bv.segments = 2
    return o



def haze_mat(name, col, fog="#b9b3d6"):
    """Objeto distante que se dissolve na cor da névoa conforme a distância da câmera."""
    m = bpy.data.materials.new(name); m.use_nodes = True
    N = m.node_tree.nodes; L = m.node_tree.links; N.remove(N["Principled BSDF"])
    cd = N.new("ShaderNodeCameraData"); mr = N.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = 120; mr.inputs["From Max"].default_value = 520
    mr.inputs["To Min"].default_value = 0.35; mr.inputs["To Max"].default_value = 0.85
    L.new(cd.outputs["View Distance"], mr.inputs["Value"])
    mx = N.new("ShaderNodeMix"); mx.data_type = "RGBA"; L.new(mr.outputs[0], mx.inputs["Factor"])
    mx.inputs[6].default_value = lin(col); mx.inputs[7].default_value = lin(fog)
    e = N.new("ShaderNodeEmission"); L.new(mx.outputs[2], e.inputs["Color"]); e.inputs["Strength"].default_value = 0.9
    L.new(e.outputs[0], N["Material Output"].inputs[0])
    return m


def smoke_card(loc, w, h, col="#8e8a90", opacity=0.55):
    """Coluna de fumaça volumétrica sombreada: borda radial orgânica, 2 camadas de ruído e contraste
    claro/escuro bem legível no horizonte (REF 6,4 s e 1,6 s)."""
    from mathutils import Matrix
    m = bpy.data.materials.new("smoke_card"); m.use_nodes = True
    N = m.node_tree.nodes; L = m.node_tree.links; N.remove(N["Principled BSDF"]); M = _mathf(N, L)
    tc = N.new("ShaderNodeTexCoord"); sep = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["UV"], sep.inputs[0])
    u = sep.outputs["X"]; v = sep.outputs["Y"]
    # centro da pluma deriva diagonalmente com o vento à medida que sobe
    cx = M("ADD", 0.38, M("MULTIPLY", v, 0.24))
    dx = M("ABSOLUTE", M("SUBTRACT", u, cx))
    wd = M("ADD", 0.13, M("MULTIPLY", v, 0.34))
    # queda radial suave quadrática (sem arestas retas)
    rad = M("POWER", M("SUBTRACT", 1.0, M("POWER", M("MINIMUM", M("DIVIDE", dx, wd), 1.0), 2.0), True), 1.45)
    fade_bot = M("MULTIPLY", v, 6.0, True)
    fade_top = M("POWER", M("SUBTRACT", 1.0, v, True), 1.15)
    env_mask = M("MULTIPLY", rad, M("MULTIPLY", fade_bot, fade_top))
    # 2 camadas de ruído distorcido (nuvens/puffs bem definidos)
    n1 = N.new("ShaderNodeTexNoise"); n1.inputs["Scale"].default_value = 2.8; n1.inputs["Detail"].default_value = 5
    n1.inputs["Roughness"].default_value = 0.55; n1.inputs["Distortion"].default_value = 0.65
    L.new(tc.outputs["UV"], n1.inputs["Vector"])
    n2 = N.new("ShaderNodeTexNoise"); n2.inputs["Scale"].default_value = 6.0; n2.inputs["Detail"].default_value = 4
    n2.inputs["Roughness"].default_value = 0.5; n2.inputs["Distortion"].default_value = 0.4
    L.new(tc.outputs["UV"], n2.inputs["Vector"])
    puff = M("ADD", M("MULTIPLY", n1.outputs["Fac"], 0.65), M("MULTIPLY", n2.outputs["Fac"], 0.35))
    puff_soft = M("MULTIPLY", M("SUBTRACT", puff, 0.22), 2.5, True)
    alpha = M("MULTIPLY", M("MULTIPLY", env_mask, puff_soft), opacity * 1.95, True)
    # sombreamento volumétrico: lado iluminado creme-cinza claro vs núcleo cinza-chumbo
    shade = M("ADD", M("MULTIPLY", puff, 0.65), M("MULTIPLY", M("SUBTRACT", u, 0.2), 0.45), True)
    scol = N.new("ShaderNodeMix"); scol.data_type = "RGBA"; L.new(shade, scol.inputs["Factor"])
    scol.inputs[6].default_value = lin("#5c5864"); scol.inputs[7].default_value = lin("#d8d3d6")
    e = N.new("ShaderNodeEmission"); L.new(scol.outputs[2], e.inputs["Color"]); e.inputs["Strength"].default_value = 1.05
    tr = N.new("ShaderNodeBsdfTransparent"); ms = N.new("ShaderNodeMixShader")
    L.new(alpha, ms.inputs[0]); L.new(tr.outputs[0], ms.inputs[1]); L.new(e.outputs[0], ms.inputs[2])
    L.new(ms.outputs[0], N["Material Output"].inputs[0])
    bpy.ops.mesh.primitive_plane_add(size=1, location=loc)
    o = bpy.context.object; o.data.transform(Matrix.Rotation(math.radians(90), 4, "X"))
    for v_ in o.data.vertices: v_.co.z += 0.5
    o.scale = (w, 1, h); o.data.materials.append(m); o.visible_shadow = False
    c = o.constraints.new("LOCKED_TRACK"); c.target = bpy.context.scene.camera; c.track_axis = "TRACK_NEGATIVE_Y"; c.lock_axis = "LOCK_Z"
    return o


# ---------------------------------------------------------------- terreno esculpido, planície distante e cercas
def sculpted_mud_terrain(name, loc=(0, 50, 0), size=160, sub=220, n_craters=48, seed=1, mat=None, exclude_origin=False):
    """Malha contínua de lama esculpida com ondulações orgânicas e n_craters crateras profundas (0,55–1,35 m)
    com bordas elevadas bem esculpidas (+0,22–0,48 m) para receber o water_plane real."""
    import random
    rng = random.Random(seed * 97 + 13)
    cx0, cy0, cz0 = loc
    half = size * 0.5
    craters = []
    # se exclude_origin=True (Cena 1), garante uma cratera cênica com poça logo à frente do toco (REF 1,6 s)
    if exclude_origin:
        craters.append((-1.0 - cx0, -6.6 - cy0, 3.8, 0.78, 0.94, 0.34, 1.15))
    for _ in range(n_craters * 4):
        if len(craters) >= n_craters:
            break
        lx = rng.uniform(-half * 0.88, half * 0.88)
        ly = rng.uniform(-half * 0.88, half * 0.88)
        wx, wy = cx0 + lx, cy0 + ly
        rad = rng.uniform(1.6, 5.2)
        if exclude_origin and math.hypot(wx, wy) < rad + 4.2:
            continue
        depth = rng.uniform(0.55, 1.35) * (0.78 + 0.28 * (rad / 5.2))
        ang = rng.uniform(0, math.tau)
        sx = rng.uniform(0.80, 1.22)
        craters.append((lx, ly, rad, depth, math.cos(ang), math.sin(ang), sx))

    bm = bmesh.new()
    step = size / sub
    verts_grid = []
    basins = []
    for j in range(sub + 1):
        ly = -half + j * step
        wy = cy0 + ly
        row = []
        for i in range(sub + 1):
            lx = -half + i * step
            wx = cx0 + lx
            # ondulações orgânicas + textura fina de lama revolvida
            z = (noise.noise(Vector((wx * 0.042, wy * 0.042, seed * 1.7))) * 0.28
                 + noise.noise(Vector((wx * 0.11, wy * 0.11, seed * 3.1 + 5.0))) * 0.10
                 + noise.noise(Vector((wx * 0.32, wy * 0.32, seed * 5.3))) * 0.04)
            bowl_acc = 0.0
            for (clx, cly, rad, depth, ca, sa, sx) in craters:
                dx = lx - clx; dy = ly - cly
                if abs(dx) > rad * 2.1 or abs(dy) > rad * 2.1:
                    continue
                rx = (dx * ca + dy * sa) * sx
                ry = (-dx * sa + dy * ca) / sx
                d = math.hypot(rx, ry) / rad
                if d < 2.0:
                    bowl = math.exp(-2.5 * d * d)
                    rim = math.exp(-((d - 1.04) / 0.30) ** 2)
                    z += -depth * bowl + depth * 0.36 * rim
                    bowl_acc = max(bowl_acc, bowl)
            if exclude_origin:
                m_orig = _smooth(2.8, 5.2, math.hypot(wx, wy))
                z = 0.03 * (1.0 - m_orig) + z * m_orig
                bowl_acc *= m_orig
            row.append(bm.verts.new((lx, ly, z)))
            b_val = max(0.0, min(1.0, max(bowl_acc * 1.15 - 0.18, (-z - 0.18) * 2.2)))
            basins.append(b_val)
        verts_grid.append(row)

    for j in range(sub):
        r0 = verts_grid[j]; r1 = verts_grid[j + 1]
        for i in range(sub):
            bm.faces.new((r0[i], r0[i + 1], r1[i + 1], r1[i]))

    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    ba = me.attributes.new("basin", "FLOAT", "POINT")
    for k_, d_ in enumerate(ba.data):
        d_.value = basins[k_]
    for pl in me.polygons:
        pl.use_smooth = True
    o = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(o)
    o.location = loc
    if mat:
        me.materials.append(mat)
    return o


def distant_plain(loc=(0, 220, -0.2), w=900, d=320, col_near="#7c8478", col_far="#bcc4d4"):
    """Planície rural distante com colcha de retalhos de campos (#7C8478 / #929688 / #6E7470),
    faixa diagonal de estrada/arvoredo e névoa suave no horizonte (#BCC4D4), como em REF 4,8 s."""
    bm = bmesh.new()
    hw, hd = w * 0.5, d * 0.5
    rise = d * 0.018
    v0 = bm.verts.new((-hw, -hd, 0.0))
    v1 = bm.verts.new((hw, -hd, 0.0))
    v2 = bm.verts.new((hw, hd, rise))
    v3 = bm.verts.new((-hw, hd, rise))
    f = bm.faces.new((v0, v1, v2, v3))
    uv_layer = bm.loops.layers.uv.new("UVMap")
    uvs = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))
    for lp, uv in zip(f.loops, uvs):
        lp[uv_layer].uv = uv
    me = bpy.data.meshes.new("distant_plain"); bm.to_mesh(me); bm.free()
    m = bpy.data.materials.new("distant_plain_mat"); m.use_nodes = True
    N = m.node_tree.nodes; L = m.node_tree.links; N.remove(N["Principled BSDF"]); M = _mathf(N, L)
    tc = N.new("ShaderNodeTexCoord"); sep = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["UV"], sep.inputs[0])
    u = sep.outputs["X"]; v = sep.outputs["Y"]
    # campos em retalhos multi-escala
    mp_f = N.new("ShaderNodeMapping"); mp_f.inputs["Scale"].default_value = (12.0, 22.0, 1.0)
    L.new(tc.outputs["UV"], mp_f.inputs["Vector"])
    vo = N.new("ShaderNodeTexVoronoi"); vo.feature = "F1"; vo.inputs["Scale"].default_value = 1.6
    L.new(mp_f.outputs["Vector"], vo.inputs["Vector"])
    nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 6.0; nz.inputs["Detail"].default_value = 4
    L.new(mp_f.outputs["Vector"], nz.inputs["Vector"])
    patch = M("ADD", M("MULTIPLY", vo.outputs["Color"], 0.55), M("MULTIPLY", nz.outputs["Fac"], 0.45), True)
    cr = N.new("ShaderNodeValToRGB"); E = cr.color_ramp.elements
    E[0].position, E[0].color = 0.22, lin("#6e7470"); E[1].position, E[1].color = 0.80, lin("#929688")
    em = E.new(0.50); em.color = lin(col_near)
    L.new(patch, cr.inputs["Fac"])
    # linha diagonal sutil de estrada/arvoredo no campo distante (REF 4,8 s direita)
    diag = M("ABSOLUTE", M("SUBTRACT", u, M("ADD", 0.53, M("MULTIPLY", v, 0.09))))
    road = M("MULTIPLY", M("SUBTRACT", 0.008, diag), 180.0, True)
    c_rd = N.new("ShaderNodeMix"); c_rd.data_type = "RGBA"; L.new(M("MULTIPLY", road, 0.45), c_rd.inputs["Factor"])
    L.new(cr.outputs["Color"], c_rd.inputs[6]); c_rd.inputs[7].default_value = lin("#525858")
    # faixa escura cinza-marrom logo atrás da trincheira (v = 0 .. 0,14)
    nml = M("SUBTRACT", 1.0, M("DIVIDE", v, 0.14), True)
    c_nml = N.new("ShaderNodeMix"); c_nml.data_type = "RGBA"; L.new(M("MULTIPLY", nml, 0.78), c_nml.inputs["Factor"])
    L.new(c_rd.outputs[2], c_nml.inputs[6]); c_nml.inputs[7].default_value = lin("#585256")
    # névoa suave crescente para o horizonte distante
    grad = M("POWER", v, 0.9, True)
    mx = N.new("ShaderNodeMix"); mx.data_type = "RGBA"; L.new(M("MULTIPLY", grad, 0.82), mx.inputs["Factor"])
    L.new(c_nml.outputs[2], mx.inputs[6]); mx.inputs[7].default_value = lin(col_far)
    e = N.new("ShaderNodeEmission"); L.new(mx.outputs[2], e.inputs["Color"]); e.inputs["Strength"].default_value = 0.96
    L.new(e.outputs[0], N["Material Output"].inputs[0])
    me.materials.append(m)
    o = bpy.data.objects.new("distant_plain", me); bpy.context.collection.objects.link(o)
    o.location = loc; o.visible_shadow = False
    return o


def trench_fence(p0, p1, posts=5, h=1.05, seed=0):
    """Cerca de madeira pesada ensolarada (#D8A45C) com mourões grossos irregulares/inclinados e
    1–2 travessas robustas ligeiramente tortas (REF 4,8 s). Retorna Empty raiz."""
    import random
    rng = random.Random(seed * 41 + 9)
    if "fence_wood" not in _WOOD:
        _WOOD["fence_wood"] = pbr("fence_tan_wood", "brown_planks_05", scale=2.2, tint="#d8a45c", tint_amt=0.92, rough_mul=0.82, bump=0.4)
    mat = _WOOD["fence_wood"]
    root = bpy.data.objects.new("trench_fence", None); bpy.context.collection.objects.link(root)
    p0 = Vector(p0); p1 = Vector(p1)
    posts = max(2, int(posts))
    d = p1 - p0
    dir_v = d.normalized() if d.length > 1e-4 else Vector((1, 0, 0))
    side = Vector((-dir_v.y, dir_v.x, 0))
    for i in range(posts):
        t = i / (posts - 1)
        b = p0.lerp(p1, t)
        hh = h * rng.uniform(0.84, 1.18)
        lean = Vector((rng.uniform(-0.14, 0.14), rng.uniform(-0.14, 0.14), 0.0))
        _beam(b - Vector((0, 0, 0.22)), b + Vector((0, 0, hh)) + lean * hh, 0.065, mat, root)
    # 1–2 travessas horizontais grossas com leve inclinação orgânica/danificada
    ext = dir_v * 0.30
    rails = (0.58,) if rng.random() < 0.35 else (0.38, 0.78)
    for r_frac in rails:
        za = h * r_frac + rng.uniform(-0.08, 0.08)
        zb = h * r_frac + rng.uniform(-0.10, 0.10)
        pa = p0 - ext + Vector((0, 0, za)) + side * 0.06
        pb = p1 + ext + Vector((0, 0, zb)) + side * 0.06
        _beam(pa, pb, 0.055, mat, root)
    return root
