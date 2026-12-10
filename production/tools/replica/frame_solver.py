"""Solver de enquadramento: ajusta a inclinação da câmera para o horizonte VISÍVEL cair onde está na referência.

    Blender -b --factory-startup --python frame_solver.py -- <pasta_da_replica> --ref <ref.json>
            [--apply] [--tol 0.02] [--max-spread 0.06] [--json relatorio.json]

- <pasta_da_replica>/scene.py precisa aceitar `-- <sprites> <out> --preview --build-only` (monta a cena sem renderizar).
- <pasta_da_replica>/camera_keys.json: {"fps", "res":[w,h], "cuts":[...], "keys":[{t,cam,tgt,lens,interp[,lock_tilt]}]}
- <ref.json>: saída de measure_video.py para a referência.
  (Não use o detector de imagem no render da réplica: lama escura e água refletindo céu o enganam; a cena é exata.)

Como mede: no quadro de cada chave, lança raios pela cena em 9 colunas da imagem e acha, em cada uma,
a 1ª linha (de cima) que bate no chão. Ignora o que não é chão: sprites (spr_*), cartões de fumaça/névoa/nuvem,
objetos ocultos no render naquele quadro e qualquer ponto acima de GROUND_MAX_Z (árvores, dirigível).
O horizonte é a mediana das colunas — a mesma definição de imgmeasure.horizon_y.
Ajuste: bissecção em tgt.z (mantém posição, alvo xy e lente) até o horizonte bater com a referência.
Na mesma montagem roda o lint da cena (scene_lint.py); --json grava {"chaves": [...], "lint": [...]} para o qc_checks.py.
"""
from __future__ import annotations

import argparse
import json
import math
import runpy
import statistics
import sys
import tempfile
from pathlib import Path

import bpy
from mathutils import Vector

SENSOR = 36.0
GROUND_MAX_Z = 2.6
SKIP_PREFIX = ("spr_", "smoke", "haze", "cloud", "nuvem", "fog", "sky", "ceu")
COLS = [i / 10 for i in range(1, 10)]
ROW_STEP = 2  # px na resolução de análise (240 px de altura)
H_AN = 240


def frame_of(t: float, fps: int) -> int:
    return int(round(t * fps))


def look_basis(cam: Vector, tgt: Vector):
    fwd = (tgt - cam).normalized()
    q = fwd.to_track_quat("-Z", "Y")
    m = q.to_matrix()
    return m.col[0], m.col[1], -m.col[2]  # right, up, forward


def ray_dirs(cam, tgt, lens, res):
    w, h = res
    right, up, fwd = look_basis(Vector(cam), Vector(tgt))
    half_long = (SENSOR / 2) / lens
    half_h = half_long if h >= w else half_long * h / w
    half_w = half_h * w / h
    def d(u, v):  # u,v em 0..1 a partir do canto superior esquerdo
        return (fwd + right * ((2 * u - 1) * half_w) + up * ((1 - 2 * v) * half_h)).normalized()
    return d


def is_ground_hit(obj, loc) -> bool:
    if obj is None:
        return False
    name = obj.name.lower()
    if name.startswith(SKIP_PREFIX) or obj.hide_render:
        return False
    return loc.z <= GROUND_MAX_Z


def cast_ground(sc, dg, origin, direction, max_hops=12) -> bool:
    o = origin.copy()
    for _ in range(max_hops):
        hit, loc, _n, _i, obj, _m = sc.ray_cast(dg, o, direction, distance=5000)
        if not hit:
            return False
        if is_ground_hit(obj.original if obj else None, loc):
            return True
        if loc.z > GROUND_MAX_Z and direction.z >= 0:
            return False  # subindo e já acima do chão: não volta a bater no chão
        o = loc + direction * 0.01
    return False


def visible_horizon(sc, dg, key, res) -> float | None:
    d = ray_dirs(key["cam"], key["tgt"], key["lens"], res)
    origin = Vector(key["cam"])
    firsts = []
    for u in COLS:
        for row in range(0, H_AN, ROW_STEP):
            if cast_ground(sc, dg, origin, d(u, row / H_AN)):
                firsts.append(row / H_AN)
                break
    if len(firsts) < len(COLS) // 2:
        return None
    return round(statistics.median(firsts), 3)


def sample_time(t: float, cuts: list[float], end: float, eps: float = 0.1) -> float:
    """Chave encostada num corte mede dentro do próprio plano (evita o quadro de transição)."""
    for c in cuts:
        if abs(t - c) < eps:
            return c + eps if t >= c - 1e-6 else c - eps
    return min(max(t, eps), end - eps)


def measured_horizon(tl: dict, t: float, win: float = 0.05) -> float | None:
    vals = [r["horizon_y"] for r in tl["frames"] if abs(r["t"] - t) <= win + 1e-6 and r["horizon_y"] is not None]
    return round(statistics.median(vals), 3) if vals else None


def horizon_spread(tl: dict, t: float, win: float = 0.12) -> float:
    """Quanto o horizonte da referência varia em ±win s: alto = câmera em movimento rápido (não corrigir)."""
    vals = [r["horizon_y"] for r in tl["frames"] if abs(r["t"] - t) <= win + 1e-6 and r["horizon_y"] is not None]
    return round(max(vals) - min(vals), 3) if len(vals) >= 3 else 1.0


def solve_tilt(sc, dg, key, target, res, iters=16):
    cx, cy, cz = key["cam"]; tx, ty, _ = key["tgt"]
    horiz = max(math.hypot(tx - cx, ty - cy), 1e-3)
    lo, hi = -1.4, 1.4  # pitch em rad (±80°)
    best = None
    for _ in range(iters):
        mid = (lo + hi) / 2
        k = dict(key, tgt=[tx, ty, cz + horiz * math.tan(mid)])
        h = visible_horizon(sc, dg, k, res)
        if h is None:          # só céu: precisa olhar mais para baixo
            hi = mid; continue
        best = (k["tgt"][2], h)
        if h < target: lo = mid  # horizonte alto demais na tela → inclina para cima
        else: hi = mid
    return best


def write_keys(p: Path, cfg: dict) -> None:
    head = {k: v for k, v in cfg.items() if k != "keys"}
    body = ",\n".join(" " + json.dumps(k) for k in cfg["keys"])
    p.write_text(json.dumps(head)[:-1] + ', "keys": [\n' + body + "\n]}\n")


def main() -> None:
    argv = sys.argv[sys.argv.index("--") + 1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("replica_dir", type=Path)
    ap.add_argument("--ref", type=Path, required=True)
    ap.add_argument("--max-spread", type=float, default=0.06, help="não corrige se o horizonte da ref oscila mais que isso")
    ap.add_argument("--tol", type=float, default=0.02)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--json", type=Path)
    ap.add_argument("--no-lint", action="store_true", help="pula o lint da cena (scene_lint.py)")
    a = ap.parse_args(argv)
    rd = a.replica_dir.resolve()
    ref = json.loads(a.ref.read_text())

    with tempfile.TemporaryDirectory() as td:
        sys.argv = [sys.argv[0], "--", str(rd / "sprites"), td, "--preview", "--build-only"]
        runpy.run_path(str(rd / "scene.py"), run_name="__main__")
    sc = bpy.context.scene
    p = rd / "camera_keys.json"
    cfg = json.loads(p.read_text())
    res = tuple(cfg.get("res", (1080, 1920))); fps = cfg.get("fps", 30)
    cuts = cfg.get("cuts", []); end = ref["frames"][-1]["t"]

    rows = []
    for key in cfg["keys"]:
        ts = sample_time(key["t"], cuts, end)
        sc.frame_set(frame_of(ts, fps))
        dg = bpy.context.evaluated_depsgraph_get()
        h_ref = measured_horizon(ref, ts)
        h_now = visible_horizon(sc, dg, key, res)
        row = dict(t=key["t"], amostra=round(ts, 2), ref=h_ref, cena=h_now)
        row["oscila"] = horizon_spread(ref, ts)
        if h_ref is not None and h_now is not None and not key.get("lock_tilt"):
            row["erro"] = round(h_now - h_ref, 3)
            if abs(row["erro"]) > a.tol and row["oscila"] > a.max_spread:
                row["nota"] = "ref em movimento rápido: só reporta"
            elif abs(row["erro"]) > a.tol:
                sol = solve_tilt(sc, dg, key, h_ref, res)
                if sol:
                    row["tgt_z"] = [key["tgt"][2], round(sol[0], 3)]; row["depois"] = sol[1]
                    if a.apply:
                        key["tgt"][2] = round(sol[0], 3)
                        # o QC lê "erro": depois de aplicar, vale o horizonte corrigido
                        row["erro_antes"] = row["erro"]; row["erro"] = round(sol[1] - h_ref, 3); row["aplicado"] = True
        rows.append(row)
    if a.apply:
        write_keys(p, cfg)
    lint = []
    if not a.no_lint:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import scene_lint
        lint = scene_lint.lint(sc)

    f = lambda v: "  —  " if v is None else f"{v:6.3f}"
    print(f"\n{'t':>5} {'ref':>6} {'cena':>6} {'oscila':>6} {'erro':>6}  ajuste tgt.z (horizonte depois)")
    for r in rows:
        adj = f"{r['tgt_z'][0]} → {r['tgt_z'][1]} ({r['depois']})" if "tgt_z" in r else r.get("nota", "")
        print(f"{r['t']:5.2f} {f(r['ref'])} {f(r['cena'])} {f(r['oscila'])} {f(r.get('erro'))}  {adj}")
    n = sum("tgt_z" in r for r in rows)
    print(f"SOLVER_OK {n} chave(s) fora da tolerância {a.tol}" + (" — corrigidas em camera_keys.json" if a.apply and n else ""))
    for it in lint:
        print(("  ✗ " if it["grave"] else "  ! ") + f"{it['regra']}: {it['objeto']} — {it['detalhe']}")
    print(f"LINT {sum(i['grave'] for i in lint)} grave(s), {sum(not i['grave'] for i in lint)} aviso(s)")
    if a.json:
        a.json.write_text(json.dumps(dict(chaves=rows, lint=lint), indent=1, ensure_ascii=False))


main()
