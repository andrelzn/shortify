"""Testes das partes sem Blender:  .venv/bin/python -m pytest production/tools/replica -q"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import imgmeasure  # noqa: E402
import qc_checks  # noqa: E402


def sky_ground(h_frac: float, blob=False) -> Image.Image:
    a = np.zeros((384, 216, 3), np.uint8)
    y = int(h_frac * 384)
    a[:y] = (110, 150, 220)                        # céu azul
    a[y:] = (150, 95, 60)                          # lama quente
    a[:y:7] = (235, 238, 245)                      # faixas de nuvem branca
    if blob:
        a[40:90, 60:150] = (170, 120, 70)          # dirigível no céu (quente, mas acima do horizonte)
    return Image.fromarray(a)


def test_horizon_found_and_ignores_object_in_sky():
    assert abs(imgmeasure.horizon_y(imgmeasure.load(sky_ground(0.55))) - 0.55) < 0.02
    assert abs(imgmeasure.horizon_y(imgmeasure.load(sky_ground(0.40, blob=True))) - 0.40) < 0.02


def test_no_horizon_when_no_sky():
    a = np.full((384, 216, 3), (150, 95, 60), np.uint8)
    assert imgmeasure.horizon_y(imgmeasure.load(Image.fromarray(a))) is None


def tl(n, over=None):
    over = over or {}
    fr = []
    for f in range(n):
        r = dict(f=f, t=round(f / 30, 3), horizon_y=0.5, flat=40.0, sharp=1000.0, rgb=[120, 110, 120],
                 magenta=20.0, sat=0.3, luma=115.0)
        r.update(over.get(f, {}))
        fr.append(r)
    return dict(fps=30, frames=fr)


def test_clean_replica_passes():
    assert qc_checks.check(tl(90), tl(90), [], None, qc_checks.LIMITS)["aprovado"]


def test_color_cast_fails():
    rep = tl(90); [r.update(magenta=40.0) for r in rep["frames"]]
    res = qc_checks.check(tl(90), rep, [], None, qc_checks.LIMITS)
    assert any(f["tipo"] == "cor" and f["medida"] == "magenta" for f in res["falhas"])


def test_blur_run_fails_but_not_at_cut():
    rep = tl(90, {f: dict(sharp=100.0) for f in range(40, 46)})
    res = qc_checks.check(tl(90), rep, [], None, qc_checks.LIMITS)
    assert any(f["tipo"] == "borrão" for f in res["falhas"])
    res = qc_checks.check(tl(90), rep, [1.43], None, qc_checks.LIMITS)   # dentro da janela do corte
    assert not any(f["tipo"] == "borrão" for f in res["falhas"])


def test_single_frame_flicker_fails():
    rep = tl(90, {50: dict(luma=160.0)})
    res = qc_checks.check(tl(90), rep, [], None, qc_checks.LIMITS)
    assert any(f["tipo"] == "piscada" for f in res["falhas"])


def test_solver_and_lint_feed_qc():
    solver = dict(chaves=[dict(t=1.0, erro=0.12, ref=0.5, cena=0.62), dict(t=2.0, erro=0.2, ref=0.5, cena=0.7, nota="rápido")],
                  lint=[dict(grave=True, regra="alvo_vazio", objeto="haze", detalhe="LOCKED_TRACK sem alvo")])
    res = qc_checks.check(tl(90), tl(90), [], solver, qc_checks.LIMITS)
    tipos = sorted(f["tipo"] for f in res["falhas"])
    assert tipos == ["cena", "horizonte"]
    assert res["avisos"][0]["tipo"] == "horizonte"
