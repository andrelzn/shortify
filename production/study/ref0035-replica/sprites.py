"""Desenha os soldados 2D (PNG transparente) no estilo da REF-0035. Uso: python sprites.py <out_dir>

Canvas final 600x1200, pés em y=H-20, centro x=W/2. Desenho em S× (supersample) e redução LANCZOS.
Proporções medidas nos quadros 0,6 s (britânico) e 7,0 s (alemães) do original:
cabeça ≈ 27 % da altura total, tronco em feijão ≈ 0,9–1,1 × diâmetro da cabeça,
pernas finas ≈ 1,5 × diâmetro da cabeça, contorno ≈ 3 % do diâmetro da cabeça.
"""
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

OUT = Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
OUT_W, OUT_H = 600, 1200   # saída
W, H = 720, 1440           # espaço de desenho (reduzido a 600x1200 => pés em 1180)
S = 3                      # supersample
K = (24, 16, 16)           # traço (preto-marrom bem marcado do original)
OL = 17                    # contorno grosso e marcante das peças
LW = 21                    # espessura de braços/pernas
HAND = 23                  # raio da mão (bolinha)
FOOT = H - 24
CX = W / 2


def sc(p):
    return (p[0] * S, p[1] * S)


def rot(p, c, a):
    ca, sa = math.cos(a), math.sin(a)
    x, y = p[0] - c[0], p[1] - c[1]
    return (c[0] + x * ca - y * sa, c[1] + x * sa + y * ca)


# ---------------------------------------------------------------- máscaras / pintura
def new_mask():
    return Image.new("L", (W * S, H * S), 0)


def poly_mask(pts):
    m = new_mask(); ImageDraw.Draw(m).polygon([sc(p) for p in pts], fill=255); return m


def ellipse_pts(c, rx, ry, a=0.0, a0=0, a1=360, n=90):
    out = []
    for i in range(n + 1):
        t = math.radians(a0 + (a1 - a0) * i / n)
        out.append(rot((c[0] + rx * math.cos(t), c[1] + ry * math.sin(t)), c, a))
    return out


def dilate(mask, w):
    """dilatação suave (blur + limiar) — contorno arredondado e com anti-aliasing"""
    bb = mask.getbbox()
    if not bb:
        return mask
    pad = int(w * 3) + 4
    box = (bb[0] - pad, bb[1] - pad, bb[2] + pad, bb[3] + pad)
    b = np.asarray(mask.crop(box).filter(ImageFilter.GaussianBlur(w / 2.05)), np.float32)
    a = np.clip((b - 2.0) / 10.0, 0, 1) * 255
    out = new_mask(); out.paste(Image.fromarray(a.astype(np.uint8)), box[:2]); return out


def erode(mask, w):
    inv = mask.point(lambda v: 255 - v)
    return dilate(inv, w).point(lambda v: 255 - v)


def solid(canvas, mask, col):
    lay = Image.new("RGBA", canvas.size, col + (0,)); lay.putalpha(mask); canvas.alpha_composite(lay)


_rng = np.random.default_rng(35)


def shaded(canvas, mask, base, dark=0.30, light=(-0.55, -0.85), soft=0.22, hi=None, noise=0.0,
           rim=None, grad=0.10, shadow_col=None, crescent=0.0, cyl=0.0, grain=0.0):
    """preenche a máscara com volume pintado (cel + soft shading):
    - shadow_col: cor rica da sombra (em vez de escurecer para cinza/preto)
    - crescent: sombra em meia-lua curvada no lado oposto à luz (estilo Ricksclips)
    - cyl: iluminação cilíndrica lateral (esquerda iluminada -> direita sombreada, para troncos)
    - grain: textura sutil de tecido/metal pintado
    - hi: brilho especular (u, v, raio, força) ou lista de brilhos
    - rim: luz de recorte quente (cor, força)"""
    bb = mask.getbbox()
    if not bb:
        return
    x0, y0, x1, y1 = bb
    w, h = x1 - x0, y1 - y0
    R = max(w, h) / 2
    pad = int(R * soft * 3) + 4
    box = (x0 - pad, y0 - pad, x1 + pad, y1 + pad)
    mc = mask.crop(box)
    m = np.asarray(mc, np.float32) / 255
    bl = np.asarray(mc.filter(ImageFilter.GaussianBlur(R * soft)), np.float32) / 255
    inner = np.clip((bl - 0.5) * 2.0, 0, 1)
    Y, X = np.mgrid[0:m.shape[0], 0:m.shape[1]].astype(np.float32)
    cx, cy = pad + w / 2, pad + h / 2
    L = np.hypot(*light)
    lx, ly = light[0] / L, light[1] / L
    d = np.clip(-((X - cx) * lx + (Y - cy) * ly) / R, -1, 1)       # -1 lado iluminado … +1 sombra
    u_nx = np.clip((X - cx) / (w / 2 + 1e-5), -1, 1)

    base_arr = np.array(base, np.float32)[None, None, :]
    if shadow_col is not None:
        sh_arr = np.array(shadow_col, np.float32)[None, None, :]
        # peso de sombra combinando gradiente direcional + borda interna + meia-lua + cilindro
        sh_w = np.clip((d + 0.15) * 0.55, 0, 1) * grad * 2.2
        sh_w += (1 - inner) ** 1.5 * dark * (0.25 + 0.75 * np.clip((d + 0.4) / 1.4, 0, 1))
        if crescent > 0:
            # meia-lua suave porém legível no lado sombreado (bottom-right)
            c_band = np.clip((d - 0.18) / 0.55, 0, 1) * np.clip((1.0 - inner * 0.72), 0, 1)
            sh_w += c_band * crescent
        if cyl > 0:
            sh_w += np.clip((u_nx + 0.10) / 1.10, 0, 1) ** 1.25 * cyl
        sh_w = np.clip(sh_w, 0, 1)[..., None]
        col = base_arr * (1.0 - sh_w) + sh_arr * sh_w
        # leve levantamento de luz no lado iluminado
        lit = np.clip(-d - 0.1, 0, 1)[..., None]
        col = col + (255 - col) * (lit * 0.10)
    else:
        f = 1.0 - grad * d - dark * (1 - inner) ** 1.6 * (0.35 + 0.65 * (d + 1) / 2)
        if cyl > 0:
            f -= np.clip((u_nx + 0.10) / 1.10, 0, 1) ** 1.2 * cyl * 0.45
        col = base_arr * f[..., None]

    if noise:
        n = _rng.normal(0, 1, (m.shape[0] // 8 + 2, m.shape[1] // 8 + 2)).astype(np.float32)
        n = np.asarray(Image.fromarray(((n * 42) + 128).clip(0, 255).astype(np.uint8)).resize(
            (m.shape[1], m.shape[0]), Image.BICUBIC), np.float32) / 128 - 1
        col *= (1 + noise * n)[..., None]

    if grain:
        # textura fina de tecido/tinta pintada (multi-escala)
        g1 = _rng.normal(0, 1, (m.shape[0] // 3 + 2, m.shape[1] // 3 + 2)).astype(np.float32)
        g1 = np.asarray(Image.fromarray(((g1 * 38) + 128).clip(0, 255).astype(np.uint8)).resize(
            (m.shape[1], m.shape[0]), Image.BILINEAR), np.float32) / 128 - 1
        g2 = _rng.normal(0, 1, (m.shape[0] // 14 + 2, m.shape[1] // 14 + 2)).astype(np.float32)
        g2 = np.asarray(Image.fromarray(((g2 * 40) + 128).clip(0, 255).astype(np.uint8)).resize(
            (m.shape[1], m.shape[0]), Image.BICUBIC), np.float32) / 128 - 1
        col *= (1 + grain * (0.55 * g1 + 0.45 * g2))[..., None]

    if hi:
        his = hi if isinstance(hi, list) else [hi]
        for h_item in his:
            if len(h_item) == 4:
                u, v, r, s = h_item
                g = np.exp(-(((X - (pad + u * w)) ** 2 + (Y - (pad + v * h)) ** 2) / (2 * (r * R) ** 2)))
            else:
                u, v, rx, ry, s = h_item
                g = np.exp(-(((X - (pad + u * w)) ** 2) / (2 * (rx * R) ** 2) +
                             ((Y - (pad + v * h)) ** 2) / (2 * (ry * R) ** 2)))
            col += (255 - col) * (g * s)[..., None]

    if rim:
        rc, rs = rim
        rr = np.clip(-d, 0, 1) * (1 - inner) ** 1.8 * rs
        col = col * (1 - rr[..., None]) + np.array(rc, np.float32) * rr[..., None]
    rgba = np.dstack([col.clip(0, 255), m * 255]).astype(np.uint8)
    lay = Image.new("RGBA", canvas.size, (0, 0, 0, 0)); lay.paste(Image.fromarray(rgba, "RGBA"), box[:2])
    canvas.alpha_composite(lay)


def part(canvas, mask, base, ol=OL, **kw):
    solid(canvas, dilate(mask, ol * S), K)
    shaded(canvas, mask, base, **kw)


def stroke(canvas, pts, w=LW, col=K):
    m = new_mask(); d = ImageDraw.Draw(m)
    p = [sc(q) for q in pts]
    d.line(p, fill=255, width=int(w * S), joint="curve")
    for x, y in p:
        d.ellipse((x - w * S / 2, y - w * S / 2, x + w * S / 2, y + w * S / 2), fill=255)
    solid(canvas, m, col)


def smooth(pts, n=12):
    """Catmull-Rom pelos pontos (membros curvos em vez de quebrados)"""
    if len(pts) < 3:
        return pts
    P = [pts[0]] + list(pts) + [pts[-1]]
    out = []
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        for k in range(n):
            t = k / n
            out.append(tuple(0.5 * ((2 * p1[j]) + (-p0[j] + p2[j]) * t + (2 * p0[j] - 5 * p1[j] + 4 * p2[j] - p3[j]) * t * t
                                    + (-p0[j] + 3 * p1[j] - 3 * p2[j] + p3[j]) * t ** 3) for j in (0, 1)))
    out.append(pts[-1])
    return out


def limb(canvas, pts, w=LW, s_amp=5.0):
    """membro em S suave: passa pelo cotovelo/joelho (marcado) com leve contra-curva em cada segmento"""
    if len(pts) == 3:
        a, e, b = pts
        def off(p, q, t, k):
            dx, dy = q[0] - p[0], q[1] - p[1]; L = math.hypot(dx, dy) or 1
            return (p[0] + dx * t - dy / L * k, p[1] + dy * t + dx / L * k)
        pts = [a, off(a, e, 0.5, s_amp), e, off(e, b, 0.5, -s_amp), b]
    stroke(canvas, smooth(pts, 10), w)


def hand(canvas, p, r=HAND, ang=None, thumb=1):
    """punho (bolinha) ou, com ang, mão pendurada: palma oval no sentido do antebraço + polegar"""
    if ang is None:
        pts = ellipse_pts(p, r, r * 0.92, 0.3)
    else:
        c = (p[0] + math.cos(ang) * r * 0.25, p[1] + math.sin(ang) * r * 0.25)
        pts = ellipse_pts(c, r * 1.18, r * 0.86, ang)
    m = poly_mask(pts)
    if ang is not None:
        tp = (p[0] + math.cos(ang) * r * 0.1 - math.sin(ang) * r * 0.85 * thumb,
              p[1] + math.sin(ang) * r * 0.1 + math.cos(ang) * r * 0.85 * thumb)
        ImageDraw.Draw(m).ellipse(sc((tp[0] - r * 0.42, tp[1] - r * 0.42)) + sc((tp[0] + r * 0.42, tp[1] + r * 0.42)), fill=255)
    shaded(canvas, m, (52, 40, 44), dark=0.5, hi=(0.32, 0.3, 0.25, 0.25))


def rounded_rect_pts(P, x0, y0, x1, y1, rad, n=6):
    """retângulo com cantos arredondados em coordenadas locais da cabeça via P(x,y)"""
    pts = []
    corners = [
        (x1 - rad, y0 + rad, -math.pi / 2, 0),
        (x1 - rad, y1 - rad, 0, math.pi / 2),
        (x0 + rad, y1 - rad, math.pi / 2, math.pi),
        (x0 + rad, y0 + rad, math.pi, 3 * math.pi / 2),
    ]
    for cx, cy, a0, a1 in corners:
        for i in range(n + 1):
            t = a0 + (a1 - a0) * i / n
            pts.append(P(cx + rad * math.cos(t), cy + rad * math.sin(t)))
    return pts


def rim_edge(canvas, mask, col=(255, 218, 102), w=7, side=-1, s=0.68):
    """luz de recorte forte: faixa colada ao contorno, só no lado da fonte (side=-1 esquerda)"""
    bb = mask.getbbox()
    if not bb:
        return
    band = np.asarray(mask, np.float32) - np.asarray(erode(mask, w * S), np.float32)
    X = np.arange(mask.size[0], dtype=np.float32)[None, :]
    Y = np.arange(mask.size[1], dtype=np.float32)[:, None]
    cx, cy = (bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2
    hw, hh = (bb[2] - bb[0]) / 2, (bb[3] - bb[1]) / 2
    wgt = np.clip(side * (X - cx) / hw * 1.4 - 0.15 - (Y - cy) / hh * 0.25, 0, 1)
    a = np.clip(band * wgt * s, 0, 255).astype(np.uint8)
    lay = Image.new("RGBA", canvas.size, col + (0,)); lay.putalpha(Image.fromarray(a)); canvas.alpha_composite(lay)


class Layer:
    """camada de detalhes desenhada com ImageDraw e recortada pela máscara de uma peça"""

    def __init__(self):
        self.im = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0)); self.d = ImageDraw.Draw(self.im)

    def line(self, pts, col, w, closed=False):
        p = [sc(q) for q in pts] + ([sc(pts[0])] if closed else [])
        self.d.line(p, fill=col + (255,), width=max(1, int(w * S)), joint="curve")

    def poly(self, pts, col, outline=None, w=0):
        self.d.polygon([sc(q) for q in pts], fill=col + (255,))
        if outline:
            self.line(pts, outline, w, closed=True)

    def circle(self, c, r, col, outline=None, w=0):
        self.d.ellipse(sc((c[0] - r, c[1] - r)) + sc((c[0] + r, c[1] + r)), fill=col + (255,),
                       outline=(outline + (255,)) if outline else None, width=int(w * S))

    def apply(self, canvas, clip=None):
        if clip is not None:
            a = np.asarray(self.im.getchannel("A"), np.float32) * np.asarray(clip, np.float32) / 255
            self.im.putalpha(Image.fromarray(a.astype(np.uint8)))
        canvas.alpha_composite(self.im)


# ---------------------------------------------------------------- tronco
class Torso:
    def __init__(self, c, w, h, tilt=0.0, bulge=0.10, n=0.82):
        self.c, self.w, self.h, self.a = c, w, h, tilt
        pts = []
        for i in range(160):
            t = 2 * math.pi * i / 160
            ct, st = math.cos(t), math.sin(t)
            x = math.copysign(abs(ct) ** n, ct) * w / 2 * (1 + bulge * st)
            y = math.copysign(abs(st) ** n, st) * h / 2
            pts.append(rot((c[0] + x, c[1] + y), c, tilt))
        self.pts = pts
        self.mask = poly_mask(pts)

    def T(self, u, v):
        """u,v em [-0.5, 0.5] no espaço do tronco (já com inclinação)"""
        return rot((self.c[0] + u * self.w, self.c[1] + v * self.h), self.c, self.a)

    def rect(self, u0, v0, u1, v1):
        return [self.T(u0, v0), self.T(u1, v0), self.T(u1, v1), self.T(u0, v1)]


BRIT_KHAKI = (218, 174, 62)
BRIT_SHADOW = (116, 84, 24)
BRIT_LINE = (58, 34, 8)
BRASS = (242, 204, 88)
GER_GRAY = (140, 148, 138)
GER_SHADOW = (68, 74, 70)
GER_LINE = (34, 38, 36)


def brit_uniform(cv, t: Torso):
    # túnica cáqui-mostarda com sombreamento cilíndrico 3D + textura de lã pintada
    part(cv, t.mask, BRIT_KHAKI, shadow_col=BRIT_SHADOW, dark=0.38, cyl=0.62, grad=0.14,
         hi=[(0.26, 0.28, 0.30, 0.45, 0.20)], grain=0.055,
         rim=((255, 232, 152), 0.35))
    L = Layer(); lw = 4.8
    PK = (198, 152, 46)
    PK_SH = (126, 92, 26)
    # leve sombra abaixo do cinto (dá volume ao cinto)
    L.poly(t.rect(-0.6, 0.27, 0.6, 0.325), (96, 68, 20))
    # gola / lapela em V no pescoço
    L.poly([t.T(-0.24, -0.52), t.T(0.24, -0.52), t.T(0.14, -0.41), t.T(0.0, -0.37), t.T(-0.14, -0.41)],
           (184, 138, 40), BRIT_LINE, 3.6)
    L.line([t.T(0.0, -0.38), t.T(0.0, 0.52)], (126, 88, 22), 3.6)                     # costura central
    # alças/webbing sutis nos ombros
    for sgn in (-1, 1):
        L.poly(t.rect(sgn * 0.20 - 0.045, -0.52, sgn * 0.20 + 0.045, 0.14), (176, 136, 48), BRIT_LINE, 2.6)
    # bolsos do peito com sombra suave e aba pontuda
    for u0 in (-0.37, 0.11):
        L.poly(t.rect(u0 + 0.015, -0.365, u0 + 0.255, -0.105), PK_SH)                 # sombra projetada
        L.poly(t.rect(u0, -0.38, u0 + 0.24, -0.12), PK, BRIT_LINE, lw)
        L.poly([t.T(u0, -0.38), t.T(u0 + 0.24, -0.38), t.T(u0 + 0.24, -0.30),
                t.T(u0 + 0.12, -0.24), t.T(u0, -0.30)], (214, 168, 56), BRIT_LINE, lw * 0.9)
        L.circle(t.T(u0 + 0.12, -0.31), 5.6, BRASS, BRIT_LINE, 2.4)
        L.circle(t.T(u0 + 0.105, -0.322), 2.0, (255, 250, 220))                       # brilho no botão
    # bolsos inferiores
    for u0 in (-0.34, 0.11):
        L.poly(t.rect(u0 + 0.012, 0.325, u0 + 0.232, 0.475), PK_SH)
        L.poly(t.rect(u0, 0.315, u0 + 0.22, 0.465), PK, BRIT_LINE, lw)
        L.poly(t.rect(u0, 0.315, u0 + 0.22, 0.365), (212, 166, 54), BRIT_LINE, lw * 0.85)
        L.circle(t.T(u0 + 0.11, 0.342), 5.2, BRASS, BRIT_LINE, 2.2)
    # botões centrais de latão com brilho
    for v in (-0.34, -0.17, 0.01, 0.38):
        L.circle(t.T(0.0, v), 8.2, BRASS, BRIT_LINE, 3.0)
        L.circle(t.T(-0.014, v - 0.012), 2.6, (255, 252, 228))
    # cinto de cartucheiras em webbing com volume 3D
    L.poly(t.rect(-0.6, 0.13, 0.6, 0.28), (118, 82, 28))
    L.line([t.T(-0.6, 0.13), t.T(0.6, 0.13)], BRIT_LINE, lw)
    L.line([t.T(-0.6, 0.28), t.T(0.6, 0.28)], BRIT_LINE, lw)
    for u in (-0.47, -0.33, -0.19, 0.11, 0.25, 0.39):
        L.poly(t.rect(u, 0.142, u + 0.112, 0.272), (194, 148, 48), BRIT_LINE, lw * 0.82)
        L.poly(t.rect(u + 0.008, 0.148, u + 0.104, 0.195), (222, 178, 70))            # aba iluminada
        L.circle(t.T(u + 0.056, 0.185), 4.0, BRASS, BRIT_LINE, 1.8)
    # fivela central de latão polido
    L.poly(t.rect(-0.070, 0.150, 0.070, 0.265), (244, 210, 108), BRIT_LINE, lw)
    L.line([t.T(-0.055, 0.165), t.T(0.055, 0.165)], (255, 246, 200), 2.6)
    L.line(t.rect(-0.032, 0.182, 0.032, 0.236), BRIT_LINE, 2.4, closed=True)
    L.apply(cv, erode(t.mask, 1.5 * S))


def ger_uniform(cv, t: Torso, rim=None):
    # túnica feldgrau com volume cilíndrico 3D (esquerda iluminada -> direita cinza-oliva escura) + grão de tecido
    base_rim = rim if rim else ((225, 232, 218), 0.30)
    part(cv, t.mask, GER_GRAY, shadow_col=GER_SHADOW, dark=0.38, cyl=0.65, grad=0.14,
         hi=[(0.24, 0.26, 0.28, 0.44, 0.22)], grain=0.055, rim=base_rim)
    L = Layer()
    # gola alta feldgrau escura com vinco central
    L.poly(t.rect(-0.32, -0.56, 0.32, -0.41), (90, 96, 88), GER_LINE, 3.8)
    L.line([t.T(-0.18, -0.49), t.T(-0.04, -0.44), t.T(0.04, -0.44), t.T(0.18, -0.49)], (62, 68, 62), 3.0)
    # carcela vertical central com botões metálicos sutis
    L.poly(t.rect(-0.038, -0.41, 0.038, 0.55), (124, 130, 122))
    L.line([t.T(-0.038, -0.41), t.T(-0.038, 0.55)], GER_LINE, 2.6)
    L.line([t.T(0.038, -0.41), t.T(0.038, 0.55)], GER_LINE, 3.4)
    for v in (-0.30, -0.14, 0.03, 0.38):
        L.circle(t.T(0.0, v), 5.2, (168, 174, 166), GER_LINE, 2.2)
        L.circle(t.T(-0.01, v - 0.008), 1.8, (230, 236, 228))
    # dobra/sombra abaixo do cinto
    L.poly(t.rect(-0.6, 0.27, 0.6, 0.325), (56, 62, 58))
    # cinto de couro preto
    L.poly(t.rect(-0.6, 0.165, 0.6, 0.280), (26, 25, 27))
    L.line([t.T(-0.6, 0.178), t.T(0.6, 0.178)], (68, 68, 72), 2.2)                    # brilho de borda do couro
    # 6 cartucheiras de couro 3D (3 à esquerda, 3 à direita da fivela)
    for u0 in (-0.45, -0.32, -0.19, 0.10, 0.23, 0.36):
        L.poly(t.rect(u0, 0.115, u0 + 0.112, 0.330), (24, 23, 25), (10, 10, 12), 2.4)
        # aba superior com brilho suave
        L.poly(t.rect(u0 + 0.008, 0.122, u0 + 0.104, 0.188), (52, 50, 54))
        L.line([t.T(u0 + 0.01, 0.188), t.T(u0 + 0.102, 0.188)], (12, 12, 14), 2.2)
        L.line([t.T(u0 + 0.012, 0.132), t.T(u0 + 0.100, 0.132)], (88, 86, 92), 1.8)
    # fivela metálica prateada com bisel 3D
    L.poly(t.rect(-0.082, 0.158, 0.082, 0.286), (212, 216, 216), (26, 28, 30), 3.2)
    L.line([t.T(-0.068, 0.172), t.T(0.068, 0.172)], (248, 250, 250), 2.6)
    L.poly(t.rect(-0.046, 0.192, 0.046, 0.256), (146, 152, 154), (48, 50, 52), 2.0)
    # bolsos inferiores com aba e botão
    for u0 in (-0.33, 0.12):
        L.poly(t.rect(u0, 0.355, u0 + 0.21, 0.435), (102, 108, 102), (34, 38, 36), 2.8)
        L.line([t.T(u0 + 0.01, 0.365), t.T(u0 + 0.20, 0.365)], (146, 152, 146), 1.8)
        L.circle(t.T(u0 + 0.105, 0.395), 4.4, (222, 226, 218), (34, 38, 36), 1.8)
    L.apply(cv, erode(t.mask, 1.5 * S))


# ---------------------------------------------------------------- cabeça, rosto, capacete
SKIN_B = (255, 250, 236)
SKIN_G = (255, 249, 236)
SKIN_SHADOW = (212, 180, 166)


class Head:
    def __init__(self, c, r, tilt=0.0, fx=0.0, fs=1.0, fy=0.0):
        self.c, self.r, self.a, self.fx, self.fs, self.fy = c, r, tilt, fx, fs, fy
        self.side = 0 if abs(fx) < 0.03 else (1 if fx > 0 else -1)      # lado para onde olha
        # cabeça bem arredondada e cheia (estilo Ricksclips)
        self.mask = poly_mask(ellipse_pts(c, r * 1.01, r * 1.00, tilt))

    def P(self, x, y):
        return rot((self.c[0] + x * self.r, self.c[1] + y * self.r), self.c, self.a)

    def E(self, x, y, rx, ry, a0=0, a1=360):
        return ellipse_pts(self.P(x, y), rx * self.r, ry * self.r, self.a, a0, a1, 40)


def draw_head(cv, hd: Head, skin, rim=None):
    # volume 3D luminoso: marfim quente iluminado + meia-lua pêssego/malva no canto inferior direito
    part(cv, hd.mask, skin, ol=OL, shadow_col=SKIN_SHADOW, dark=0.22, soft=0.20,
         grad=0.08, crescent=0.72, hi=[(0.30, 0.28, 0.44, 0.32)], rim=rim)
    # sombra projetada suave da aba do capacete na testa
    sh = poly_mask(ellipse_pts(hd.P(0.0, -0.96), hd.r * 1.28, hd.r * 0.56, hd.a)).filter(ImageFilter.GaussianBlur(7 * S))
    a = np.asarray(sh, np.float32) * np.asarray(hd.mask, np.float32) / 255 * 0.26
    lay = Image.new("RGBA", cv.size, (148, 108, 92, 0)); lay.putalpha(Image.fromarray(a.astype(np.uint8)))
    cv.alpha_composite(lay)


def face(cv, hd: Head, kind):
    L = Layer(); r = hd.r
    k = K
    P0 = hd.P
    hd.P = lambda x, y: P0(x * hd.fs + hd.fx, y * hd.fs + hd.fy)   # rosto deslocado (3/4) e escalado

    def brow(x0, y0, x1, y1, w):
        L.line([hd.P(x0, y0), hd.P(x1, y1)], k, w * r)
        for x, y in ((x0, y0), (x1, y1)):
            L.circle(hd.P(x, y), w * r / 2, k)

    def eye_half(x, y, rx=0.09, ry=0.095, lid=0.048, lidw=0.14, lid_tilt=0.0):
        pts = hd.E(x, y, rx, ry, 0, 180)                   # metade de baixo
        L.poly(pts, k)
        p0, p1 = hd.P(x - lidw, y - lid_tilt), hd.P(x + lidw, y + lid_tilt)
        L.line([p0, p1], k, lid * r)
        L.circle(p0, lid * r / 2, k); L.circle(p1, lid * r / 2, k)

    def eye_closed(x, y, w=0.14, curve=0.05):
        L.line(smooth([hd.P(x - w, y), hd.P(x, y + curve), hd.P(x + w, y)], 6), k, 0.044 * r)

    if kind in ("angry", "strain"):
        # sobrancelhas grossas em V (medidas no quadro 0,0 s)
        L.poly([hd.P(-0.56, -0.34), hd.P(-0.08, -0.15), hd.P(-0.10, -0.05), hd.P(-0.54, -0.20)], k)
        L.poly([hd.P(0.06, -0.16), hd.P(0.48, -0.37), hd.P(0.51, -0.23), hd.P(0.10, -0.05)], k)
        if kind == "angry":
            eye_half(-0.31, -0.01, 0.095, 0.088, 0.048, 0.13, -0.03)
            eye_half(0.28, -0.03, 0.095, 0.088, 0.048, 0.13, 0.03)
            mw, mh, my = 0.24, 0.145, 0.27
        else:  # esforço: olhos apertados
            eye_closed(-0.31, 0.02, 0.13, 0.06)
            eye_closed(0.28, 0.00, 0.13, 0.06)
            mw, mh, my = 0.21, 0.12, 0.29
        mx = -0.01
        box = rounded_rect_pts(hd.P, mx - mw, my - mh, mx + mw, my + mh, 0.065)
        L.poly(box, (255, 255, 255), k, 0.062 * r)
        for i in (1, 2, 3):
            x = mx - mw + 2 * mw * i / 4
            L.line([hd.P(x, my - mh), hd.P(x, my + mh)], k, 0.040 * r)
        L.line([hd.P(mx - mw, my), hd.P(mx + mw, my)], k, 0.040 * r)
    elif kind == "smug_brit":
        # expressão relaxada/convencida do quadro 3,2 s
        brow(-0.44, -0.26, -0.14, -0.22, 0.065)
        brow(0.10, -0.28, 0.42, -0.24, 0.065)
        eye_half(-0.28, -0.08, 0.088, 0.082, 0.048, 0.13)
        eye_half(0.26, -0.08, 0.088, 0.082, 0.048, 0.13)
        pts = smooth([hd.P(-0.11, 0.24), hd.P(0.01, 0.29), hd.P(0.15, 0.21)], 8)
        L.line(pts, k, 0.056 * r)
        L.circle(pts[0], 0.028 * r, k); L.circle(pts[-1], 0.028 * r, k)
    elif kind in ("smirk", "talk", "talk2", "smirk_blink"):
        # alemão da esquerda (ref_64.png): olhos cerrados/desconfiados + bocas expressivas de fala
        brow(-0.42, -0.26, -0.12, -0.24, 0.056)
        brow(0.08, -0.24, 0.38, -0.27, 0.056)
        if kind == "smirk_blink":
            eye_closed(-0.26, -0.14, 0.12, 0.03); eye_closed(0.24, -0.14, 0.12, 0.03)
        else:
            eye_half(-0.26, -0.14, 0.082, 0.085, 0.050, 0.13, -0.015)
            eye_half(0.24, -0.14, 0.082, 0.085, 0.050, 0.13, 0.015)
        if kind == "talk":
            # boca aberta média bem legível (sílaba "A/E") com língua sutil e contorno grosso
            m_pts = rounded_rect_pts(hd.P, -0.14, 0.13, 0.18, 0.32, 0.075)
            L.poly(m_pts, (62, 18, 22), k, 0.048 * r)
            L.poly(hd.E(0.02, 0.285, 0.105, 0.045, 180, 360) + hd.E(0.02, 0.285, 0.105, 0.025, 0, 180), (206, 86, 92))
            L.poly([hd.P(-0.09, 0.155), hd.P(0.13, 0.155), hd.P(0.11, 0.195), hd.P(-0.07, 0.195)], (255, 255, 250))
            L.line(m_pts, k, 0.048 * r, closed=True)
        elif kind == "talk2":
            # boca aberta mais larga / em "O" para ciclo de lip-sync bem vivo
            o_pts = hd.E(0.02, 0.24, 0.135, 0.145)
            L.poly(o_pts, (56, 16, 20), k, 0.050 * r)
            L.poly(hd.E(0.02, 0.31, 0.085, 0.055, 180, 360) + hd.E(0.02, 0.31, 0.085, 0.035, 0, 180), (206, 86, 92))
            L.line(o_pts, k, 0.050 * r, closed=True)
        else:
            pts = smooth([hd.P(-0.07, 0.19), hd.P(0.02, 0.21), hd.P(0.11, 0.25)], 6)
            L.line(pts, k, 0.054 * r)
            L.circle(pts[0], 0.027 * r, k); L.circle(pts[-1], 0.027 * r, k)
    elif kind in ("bored", "bored_blink", "bored_talk"):
        # alemão da direita (ref_64.png): olhar entediado/cético meio fechado + boquinha curta reta ou falando
        brow(-0.40, -0.25, -0.10, -0.24, 0.052)
        brow(0.10, -0.29, 0.38, -0.25, 0.052)
        if kind == "bored_blink":
            eye_closed(-0.25, -0.13, 0.12, 0.02); eye_closed(0.25, -0.13, 0.12, 0.02)
        else:
            eye_half(-0.25, -0.13, 0.082, 0.085, 0.052, 0.13)
            eye_half(0.25, -0.13, 0.082, 0.085, 0.052, 0.13)
        if kind == "bored_talk":
            o_pts = hd.E(0.00, 0.25, 0.115, 0.095)
            L.poly(o_pts, (60, 18, 22), k, 0.048 * r)
            L.poly(hd.E(0.00, 0.295, 0.072, 0.040, 180, 360) + hd.E(0.00, 0.295, 0.072, 0.025, 0, 180), (206, 86, 92))
            L.line(o_pts, k, 0.048 * r, closed=True)
        else:
            pts = smooth([hd.P(-0.08, 0.24), hd.P(0.00, 0.22), hd.P(0.08, 0.24)], 6)
            L.line(pts, k, 0.052 * r)
            L.circle(pts[0], 0.026 * r, k); L.circle(pts[-1], 0.026 * r, k)
    hd.P = P0
    L.apply(cv, hd.mask)


OLIVE = (156, 148, 72)
OLIVE_SH = (76, 70, 28)


def brodie(cv, hd: Head):
    """capacete britânico Brodie: volume metálico pintado, brilho superior-esquerdo, aba sombreada e grão"""
    a = hd.a - 0.08
    brim_c = hd.P(0.02, -0.76)
    brim = poly_mask(ellipse_pts(brim_c, hd.r * 1.44, hd.r * 0.36, a))
    part(cv, brim, (168, 160, 82), ol=13, shadow_col=OLIVE_SH, dark=0.38, soft=0.24,
         grad=0.16, grain=0.05, hi=[(0.24, 0.32, 0.40, 0.22, 0.26)])
    # parte de baixo da aba (sombra profunda visível na frente)
    under = poly_mask(ellipse_pts(rot((brim_c[0], brim_c[1] + hd.r * 0.065), brim_c, a), hd.r * 1.28, hd.r * 0.18, a, 0, 180))
    L = Layer()
    L.line(ellipse_pts(brim_c, hd.r * 1.37, hd.r * 0.32, a, 160, 320, 60), (226, 218, 146), 4.5)  # brilho da borda iluminada
    L.line(ellipse_pts(brim_c, hd.r * 1.27, hd.r * 0.21, a, 0, 360, 80), (74, 66, 24), 4.0)       # linha da aba/forro
    L.apply(cv, erode(brim, 2 * S))
    shaded(cv, erode(under, 1), (86, 78, 30), shadow_col=(48, 42, 16), dark=0.35, grain=0.04)
    crown_c = rot((brim_c[0], brim_c[1] - hd.r * 0.03), brim_c, a)
    crown = poly_mask(ellipse_pts(crown_c, hd.r * 0.86, hd.r * 0.54, a, 180, 360) + [rot((crown_c[0] - hd.r * 0.88, crown_c[1] + hd.r * 0.11), crown_c, a),
                                                                                    rot((crown_c[0] + hd.r * 0.88, crown_c[1] + hd.r * 0.11), crown_c, a)][::-1])
    part(cv, crown, OLIVE, ol=13, shadow_col=OLIVE_SH, dark=0.35, soft=0.22, crescent=0.55,
         grad=0.18, grain=0.055, hi=[(0.28, 0.28, 0.34, 0.24, 0.38), (0.22, 0.24, 0.16, 0.12, 0.35)])
    L = Layer()
    L.line(ellipse_pts(crown_c, hd.r * 0.64, hd.r * 0.46, a, 200, 262, 20), (236, 228, 162), 5.0)  # reflexo especular pintado
    L.circle(rot((crown_c[0] - hd.r * 0.54, crown_c[1] - hd.r * 0.10), crown_c, a), 5.8, (116, 108, 48), K, 2.6)
    L.circle(rot((crown_c[0] - hd.r * 0.56, crown_c[1] - hd.r * 0.12), crown_c, a), 2.0, (226, 218, 152))
    L.apply(cv, erode(crown, 2 * S))


STAHL = (146, 152, 144)
STAHL_SH = (66, 72, 68)


def speckle(cv, mask, dark=(72, 68, 62), light=(200, 196, 186), dens=1.0):
    """pintinhas de textura rugosa (tinta/metal) dentro da máscara"""
    bb = mask.getbbox()
    if not bb:
        return
    L = Layer()
    n = int((bb[2] - bb[0]) * (bb[3] - bb[1]) / (S * S) / 140 * dens)
    xs = _rng.uniform(bb[0] / S, bb[2] / S, n); ys = _rng.uniform(bb[1] / S, bb[3] / S, n)
    for i, (x, y) in enumerate(zip(xs, ys)):
        L.circle((x, y), _rng.uniform(0.8, 1.9), dark if i % 3 else light)
    L.im.putalpha(L.im.getchannel("A").point(lambda v: v * 0.55))
    L.apply(cv, erode(mask, 2 * S))


def stahlhelm(cv, hd: Head, face_dir=1, rim=None):
    """capacete alemão M1916: volume metálico feldgrau pintado, destaque superior-esquerdo, sombra sob a aba e grão"""
    f = face_dir
    P = lambda x, y: hd.P(x * f, y + 0.05)        # altura certa na testa (deixa a cabeça bem redonda)
    skirt = smooth([P(-1.26, -0.76), P(1.22, -0.76), P(1.26, -0.50), P(1.26, -0.30), P(1.18, -0.22), P(1.04, -0.32),
                    P(0.84, -0.40), P(0.32, -0.46), P(-0.36, -0.44), P(-0.84, -0.32), P(-1.02, -0.12),
                    P(-1.12, 0.14), P(-1.28, 0.28), P(-1.52, 0.30), P(-1.44, 0.04), P(-1.34, -0.36), P(-1.26, -0.76)], 6)
    sk = poly_mask(skirt)
    part(cv, sk, (124, 130, 122), ol=13, shadow_col=(54, 60, 56), dark=0.40, soft=0.24,
         grad=0.16, grain=0.055, rim=rim)
    # sombra escura interna sob a borda do visor
    L_sk = Layer()
    L_sk.line(smooth([P(1.16, -0.26), P(0.80, -0.39), P(0.20, -0.44), P(-0.42, -0.42), P(-0.88, -0.28)], 6),
              (34, 38, 36), 7.0)
    L_sk.apply(cv, erode(sk, 1.5 * S))
    dome = poly_mask(ellipse_pts(P(-0.02, -0.74), hd.r * 1.24, hd.r * 0.84, hd.a, 180, 360))
    part(cv, dome, STAHL, ol=13, shadow_col=STAHL_SH, dark=0.36, soft=0.22, crescent=0.55,
         grad=0.18, grain=0.055, hi=[(0.28, 0.26, 0.34, 0.24, 0.36), (0.24, 0.22, 0.15, 0.11, 0.32)], rim=rim)
    L = Layer()
    L.line(ellipse_pts(P(-0.14, -0.90), hd.r * 0.78, hd.r * 0.48, hd.a, 205 if f > 0 else 290, 252 if f > 0 else 335, 16),
           (224, 228, 220), 5.5)                                    # reflexo metálico pintado
    L.apply(cv, erode(dome, 2 * S))
    L = Layer()
    L.circle(P(0.76, -0.68), 9.0, (118, 124, 116), K, 3.6)          # rebite/respiro lateral
    L.circle(P(0.76, -0.68), 3.4, (42, 46, 44))
    L.circle(P(0.74, -0.70), 2.0, (214, 220, 212))                  # brilho no rebite
    L.apply(cv)
    if rim:
        rim_edge(cv, sk, w=5, s=0.50); rim_edge(cv, dome, w=6, s=0.50)


# ---------------------------------------------------------------- acessórios
def axe(cv, grip, tip, blade_side=1, head=True, head_at="tip"):
    """cabo de madeira com veio/brilho contornado + cabeça de aço forjado sombreada"""
    stroke(cv, [grip, tip], 15 + 2 * 6.5, K)
    stroke(cv, [grip, tip], 15, (232, 180, 72))
    dx, dy = tip[0] - grip[0], tip[1] - grip[1]
    Ln = math.hypot(dx, dy); ux, uy = dx / Ln, dy / Ln
    nx, ny = -uy * blade_side, ux * blade_side
    # lado sombreado do cabo + veio de madeira + brilho de borda
    stroke(cv, [(grip[0] + nx * 3.5, grip[1] + ny * 3.5), (tip[0] + nx * 3.5, tip[1] + ny * 3.5)], 4.5, (168, 118, 36))
    stroke(cv, [(grip[0] + nx * 0.8, grip[1] + ny * 0.8), (tip[0] + nx * 0.8, tip[1] + ny * 0.8)], 2.2, (192, 138, 46))
    stroke(cv, [(grip[0] - nx * 3.5, grip[1] - ny * 3.5), (tip[0] - nx * 3.5, tip[1] - ny * 3.5)], 4.0, (255, 228, 152))
    if not head:
        return
    hx, hy = tip if head_at == "tip" else grip
    sgn = 1 if head_at == "tip" else -1
    A = lambda t, n: (hx + ux * t * sgn + nx * n, hy + uy * t * sgn + ny * n)
    pts = [A(-6, -16), A(26, -16), A(28, 8), A(52, 60), A(-34, 64), A(-16, 8)]
    m = poly_mask(pts)
    part(cv, m, (132, 140, 150), ol=8, shadow_col=(62, 68, 76), dark=0.38, grain=0.05,
         hi=[(0.48, 0.72, 0.38, 0.34)])
    L = Layer()
    L.line([A(-30, 56), A(48, 53)], (236, 242, 248), 6.5)                            # fio polido
    L.line([A(-20, 44), A(38, 42)], (96, 104, 114), 3.0)                             # linha do bisel
    L.apply(cv, erode(m, 1 * S))


def lantern(cv, c, glow=True):
    x, y = c
    if glow:
        # halo radial dourado-âmbar amplo e luminoso (estilo REF)
        g = new_mask(); ImageDraw.Draw(g).ellipse(sc((x - 168, y - 172)) + sc((x + 168, y + 172)), fill=135)
        g = g.filter(ImageFilter.GaussianBlur(58 * S)); solid(cv, g, (255, 198, 64))
        g = new_mask(); ImageDraw.Draw(g).ellipse(sc((x - 98, y - 102)) + sc((x + 98, y + 102)), fill=195)
        g = g.filter(ImageFilter.GaussianBlur(30 * S)); solid(cv, g, (255, 222, 108))
        g = new_mask(); ImageDraw.Draw(g).ellipse(sc((x - 48, y - 54)) + sc((x + 48, y + 44)), fill=240)
        g = g.filter(ImageFilter.GaussianBlur(13 * S)); solid(cv, g, (255, 251, 224))
    L = Layer(); o = K
    L.line(ellipse_pts((x, y - 62), 16, 14, 0, 180, 360, 20), o, 6)                    # alça
    L.poly([(x - 22, y - 48), (x + 22, y - 48), (x + 16, y - 60), (x - 16, y - 60)], (196, 152, 62), o, 4.0)
    L.poly([(x - 24, y - 46), (x + 24, y - 46), (x + 24, y + 34), (x - 24, y + 34)], (255, 207, 84), o, 4.5)
    L.poly([(x - 16, y - 36), (x + 16, y - 36), (x + 16, y + 24), (x - 16, y + 24)], (255, 245, 178))
    L.circle((x, y - 6), 14, (255, 251, 224))                                          # núcleo luminoso #fffbe0
    L.circle((x, y - 6), 8, (255, 255, 250))
    L.line([(x - 18, y - 40), (x - 18, y + 26)], (255, 255, 246), 3.4)                 # reflexo do vidro
    for dx in (-24, 24):
        L.line([(x + dx, y - 46), (x + dx, y + 34)], (146, 104, 38), 5.5)
    L.line([(x, y - 46), (x, y + 34)], (192, 148, 62), 2.5)
    L.poly([(x - 30, y + 34), (x + 30, y + 34), (x + 26, y + 48), (x - 26, y + 48)], (188, 144, 58), o, 4.0)
    L.apply(cv)


# ---------------------------------------------------------------- personagens
def finish(cv, name):
    cv.resize((OUT_W, OUT_H), Image.LANCZOS).save(OUT / f"{name}.png")


BRIT = {  # tc, inclinação do tronco, centro/inclinação da cabeça, deslocamento do rosto (3/4)
    "chop_up":   dict(tc=(CX + 12, 765), tt=0.12, hc=(CX - 12, 506), ha=-0.20, fx=-0.10),
    "chop_up2":  dict(tc=(CX + 8, 768), tt=0.06, hc=(CX - 14, 508), ha=-0.14, fx=-0.10),
    "chop_mid":  dict(tc=(CX + 22, 774), tt=-0.24, hc=(CX - 44, 524), ha=-0.30, fx=-0.14),
    "chop_down": dict(tc=(CX + 30, 782), tt=-0.32, hc=(CX - 60, 540), ha=-0.36, fx=-0.16),
    "pole":      dict(tc=(CX + 4, 765), tt=0.03, hc=(CX - 2, 502), ha=0.10, fx=0.06),
    "impact":    dict(tc=(CX + 30, 800), tt=-0.36, hc=(CX - 66, 566), ha=-0.40, fx=-0.16, sq=1.07),
    "pole_up":   dict(tc=(CX + 6, 768), tt=0.06, hc=(CX + 4, 506), ha=0.04, fx=-0.06),
}


def brit(name, pose, face_kind="angry"):
    cv = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
    g = BRIT[pose]
    sq = g.get("sq", 1.0)
    t = Torso(g["tc"], 224 * sq, 294 / sq, g["tt"], bulge=0.07, n=0.70)
    hip_l, hip_r = t.T(-0.18, 0.44), t.T(0.20, 0.44)
    # pernas longas (~1,7x o tronco), finas, levemente curvas; passada aberta no golpe
    if pose == "impact":
        limb(cv, [hip_l, (CX - 140, 1160), (CX - 235, FOOT)])
        limb(cv, [hip_r, (CX + 112, 1140), (CX + 185, 1280), (CX + 210, FOOT)])
    elif pose in ("chop_up", "chop_up2"):
        limb(cv, [hip_l, (CX - 112, 1150), (CX - 205, FOOT)])
        limb(cv, [hip_r, (CX + 112, 1100), (CX + 190, 1260), (CX + 215, FOOT)])
    elif pose.startswith("chop"):
        limb(cv, [hip_l, (CX - 132, 1140), (CX - 225, FOOT)])
        limb(cv, [hip_r, (CX + 108, 1110), (CX + 178, 1262), (CX + 200, FOOT)])
    else:
        limb(cv, [hip_l, (CX - 52, 1150), (CX - 62, FOOT)])
        limb(cv, [hip_r, (CX + 50, 1150), (CX + 60, FOOT)])
    sh_l, sh_r = t.T(-0.40, -0.30), t.T(0.40, -0.30)
    front, front_arm = [], None
    if pose in ("chop_up", "chop_up2"):
        up = pose == "chop_up"
        h1 = (CX + 122, 392 if up else 440); h2 = (CX + 134, 458 if up else 505)
        tip = (CX + 60, 76) if up else (CX + 200, 92)
        limb(cv, [sh_r, (CX + 178, 560), h2])
        limb(cv, [sh_l, (CX + 56, 520), h1])
        axe(cv, (h2[0] + 8, h2[1] + 48), tip, blade_side=-1)
        front = [h1, h2]
    elif pose == "chop_mid":
        h1, h2 = (CX - 128, 690), (CX - 94, 706)
        axe(cv, (h2[0] + 44, h2[1] - 18), (44, 812), blade_side=1)
        limb(cv, [sh_l, (CX - 70, 740), h1])
        front_arm = [sh_r, (CX + 30, 742), h2]
        front = [h1, h2]
    elif pose == "chop_down":
        h1, h2 = (CX - 140, 744), (CX - 104, 762)
        axe(cv, (h2[0] + 44, h2[1] - 24), (52, 1010), blade_side=1)
        limb(cv, [sh_l, (CX - 80, 800), h1])
        front_arm = [sh_r, (CX + 20, 800), h2]
        front = [h1, h2]
    elif pose == "impact":   # fim do golpe: machado baixo, quase horizontal, cravado à esquerda
        h1, h2 = (CX - 150, 800), (CX - 114, 818)
        axe(cv, (h2[0] + 44, h2[1] - 20), (40, 930), blade_side=1)
        limb(cv, [sh_l, (CX - 90, 850), h1])
        front_arm = [sh_r, (CX + 10, 860), h2]
        front = [h1, h2]
    elif pose == "pole_up":  # ergue o cabo (cabeça do machado embaixo) para golpear a base
        h1, h2 = (CX - 132, 392), (CX - 126, 456)
        axe(cv, (CX - 124, 500), (CX - 150, 70), blade_side=1)
        limb(cv, [sh_r, (CX + 30, 480), h2])
        front_arm = [sh_l, (CX - 176, 560), h1]
        front = [h1, h2]
    else:  # pole: cabo vertical apoiado no chão (cabeça do machado embaixo), mão no topo
        top = (CX - 172, 716)
        axe(cv, top, (CX - 172, FOOT - 8), blade_side=-1)
        limb(cv, [sh_r, (CX + 152, 840), (CX + 146, 940)])
        front_arm = [sh_l, (CX - 132, 780), (top[0] + 4, top[1] + 6)]
        front = [(CX + 146, 942), (top[0] + 4, top[1] + 6)]
        hand(cv, (CX + 146, 942), ang=math.pi / 2, thumb=-1); front = [(top[0] + 4, top[1] + 6)]
    brit_uniform(cv, t)
    if front_arm:
        limb(cv, front_arm)
    hd = Head((g["hc"][0], g["hc"][1] + 6), 146, g["ha"], g["fx"], fy=0.0 if pose == "pole" else 0.05)
    draw_head(cv, hd, SKIN_B)
    face(cv, hd, face_kind)
    brodie(cv, hd)
    for p in front:
        hand(cv, p)
    finish(cv, name)


def german(name, pose, face_kind):
    cv = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
    lant = pose == "lantern"
    rim = ((255, 214, 96), 0.65) if lant else None
    t = Torso((CX, 776), 246, 308, -0.04 if lant else 0.03, bulge=0.06, n=0.70)
    limb(cv, [t.T(-0.17, 0.44), (CX - 50, 1150), (CX - 42, FOOT)])
    limb(cv, [t.T(0.17, 0.44), (CX + 46, 1150), (CX + 40, FOOT)])
    sh_l, sh_r = t.T(-0.42, -0.26), t.T(0.42, -0.26)
    ger_uniform(cv, t, rim)
    if lant:
        rim_edge(cv, t.mask, col=(255, 218, 102), w=8, s=0.72)
        hl = (CX - 262, 724)
        lantern(cv, (hl[0] + 34, hl[1] - 70))
        limb(cv, [sh_l, (CX - 160, 800), hl])
        # leve reflexo dourado na borda superior do braço da lanterna
        stroke(cv, smooth([(sh_l[0], sh_l[1] - 6), (CX - 160, 794), (hl[0], hl[1] - 6)], 10), 5.5, (255, 216, 102))
        limb(cv, [sh_r, (CX + 162, 790), (CX + 172, 906)])
        hands = [(hl, None), ((CX + 172, 908), math.pi / 2 - 0.1)]
        hd = Head((CX + 8, 500), 154, 0.06, 0.08, fs=1.12, fy=0.11)
    else:
        limb(cv, [sh_l, (CX - 170, 800), (CX - 168, 930)])
        limb(cv, [sh_r, (CX + 166, 800), (CX + 176, 925)])
        hands = [((CX - 168, 932), math.pi / 2 + 0.05), ((CX + 176, 927), math.pi / 2 - 0.1)]
        hd = Head((CX - 4, 498), 154, -0.07, -0.09, fs=1.12, fy=0.11)
    draw_head(cv, hd, SKIN_G, rim=rim)
    if lant:
        rim_edge(cv, hd.mask, col=(255, 222, 112), w=8, s=0.72)
    face(cv, hd, face_kind)
    stahlhelm(cv, hd, 1 if lant else -1, rim=rim)
    for p, ang in hands:
        hand(cv, p, ang=ang, thumb=1 if p[0] < CX else -1)
    finish(cv, name)


# nomes obrigatórios (carregados pela cena 3D)
brit("brit_chop_up", "chop_up", "angry")
brit("brit_chop_mid", "chop_mid", "angry")
brit("brit_chop_down", "chop_down", "strain")
brit("brit_pole", "pole", "smug_brit")
german("ger_lantern", "lantern", "smirk")
german("ger_bored", "idle", "bored")
# poses/expressões extras
brit("brit_chop_up2", "chop_up2", "angry")          # antecipação (machado subindo)
brit("brit_chop_up_blink", "chop_up", "strain")     # piscada/esforço no topo do golpe
brit("brit_chop_mid_strain", "chop_mid", "strain")
brit("brit_chop_impact", "impact", "strain")        # contato do machado (squash)
brit("brit_pole_swing_up", "pole_up", "angry")       # vara/machado erguido
german("ger_lantern_talk", "lantern", "talk")
german("ger_lantern_talk2", "lantern", "talk2")
german("ger_lantern_blink", "lantern", "smirk_blink")
german("ger_bored_blink", "idle", "bored_blink")
german("ger_bored_talk", "idle", "bored_talk")
print("ok", sorted(p.name for p in OUT.glob("*.png")))
