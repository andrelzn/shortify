"""Medidas objetivas de um quadro (referência ou réplica), sem IA.

- horizon_y: altura da linha do horizonte (0 = topo, 1 = base), achada pela fronteira céu/chão.
- color: média RGB, "magenta" (R+B-2G) e saturação média — pegam cast de cor.
- black / flat: quadro preto ou sem detalhe.
- sharp: nitidez (variância do laplaciano) — pega borrão de movimento exagerado.

Usado por measure_ref.py e qc_checks.py. Só depende de numpy + Pillow.
"""
from __future__ import annotations

import numpy as np
from PIL import Image

W_ANALYSIS = 216  # largura de análise (rápido e estável)


def load(path_or_img) -> np.ndarray:
    im = path_or_img if isinstance(path_or_img, Image.Image) else Image.open(path_or_img)
    im = im.convert("RGB")
    h = round(im.height * W_ANALYSIS / im.width)
    return np.asarray(im.resize((W_ANALYSIS, h), Image.BILINEAR), dtype=np.float32)


def ground_mask(a: np.ndarray) -> np.ndarray:
    """Pixel "de chão": quente (R bem acima de B) ou escuro. Céu = azul, branco ou lilás."""
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    warm = (r - b) > 12
    dark = (r + g + b) / 3 < 55
    return warm | dark


def sky_mask(a: np.ndarray) -> np.ndarray:
    """Pixel "de céu": azul, branco/cinza-claro ou lilás (B >= R - 6), não muito escuro."""
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    return (((b - r) >= -6) & ((r + g + b) / 3 > 45)) | ((b - r) > 15)


def horizon_y(a: np.ndarray, pct: float = 70, min_sky_cols: float = 0.25) -> float | None:
    """Fronteira céu/chão: em cada coluna, desce do topo até o 1º trecho que deixa de ser céu
    (3 px seguidos). Objetos que sobem acima do horizonte (árvore, soldado, dirigível) só
    encurtam algumas colunas, por isso usamos um percentil alto (pct) em vez da média.
    None quando menos de min_sky_cols das colunas começam em céu (plano sem céu)."""
    sky = sky_mask(a)
    H, W = sky.shape
    if sky[:max(2, H // 50)].mean() < min_sky_cols:
        return None
    # por coluna: o 1º trecho de não-céu (3 px) abaixo do qual a coluna é majoritariamente chão
    # (>= 45%). Um objeto no céu (dirigível) é pulado porque abaixo dele ainda há muito céu.
    not_sky = ~sky
    run = np.zeros_like(sky); run[:-2] = not_sky[:-2] & not_sky[1:-1] & not_sky[2:]
    below = np.cumsum(not_sky[::-1], axis=0)[::-1] / np.arange(H, 0, -1)[:, None]   # fração de chão de y até a base
    good = run & (below >= 0.45)
    cols = sky[0] & good.any(axis=0)             # colunas que começam em céu e têm chão
    if cols.mean() < min_sky_cols:
        return None
    first = good.argmax(axis=0)[cols]
    return round(float(np.percentile(first, pct)) / H, 3)


def color_stats(a: np.ndarray) -> dict:
    r, g, b = (a[..., i].mean() for i in range(3))
    mx, mn = a.max(axis=2), a.min(axis=2)
    sat = float(np.where(mx > 0, (mx - mn) / np.maximum(mx, 1), 0).mean())
    return dict(rgb=[round(float(r), 1), round(float(g), 1), round(float(b), 1)],
                magenta=round(float(r + b - 2 * g), 1), sat=round(sat, 3),
                luma=round(float(0.2126 * r + 0.7152 * g + 0.0722 * b), 1))


def flatness(a: np.ndarray) -> float:
    """Desvio padrão da luminância: ~0 em quadro chapado/vazio."""
    l = a @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    return round(float(l.std()), 2)


def sharpness(a: np.ndarray) -> float:
    """Nitidez: variância do laplaciano da luminância (cai muito com borrão de movimento/desfoque)."""
    l = a @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    lap = -4 * l[1:-1, 1:-1] + l[:-2, 1:-1] + l[2:, 1:-1] + l[1:-1, :-2] + l[1:-1, 2:]
    return round(float(lap.var()), 1)


def measure(path_or_img) -> dict:
    a = load(path_or_img)
    return dict(horizon_y=horizon_y(a), flat=flatness(a), sharp=sharpness(a), **color_stats(a))
