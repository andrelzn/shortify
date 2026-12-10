"""Checagens automáticas da réplica contra a referência — reprovam sozinhas antes do crítico com IA.

    python qc_checks.py --ref <ref.json> --replica <replica.mp4|replica.json> [--solver solver.json]
                        [--cuts 5.87] [--out qc.json] [--sheet folha.jpg --ref-video ref.webm]

Checagens (limites em LIMITS, ajustáveis por --limits arquivo.json):
  cor       média por plano de magenta (R+B-2G), luminância e saturação vs referência (pega cast de cor)
  vazio     quadro preto, chapado ou sem detalhe
  borrão    trecho (>= blur_frames quadros seguidos, fora de cortes) com nitidez/ref < blur_ratio × a mediana do vídeo
  piscada   salto brusco de luminância entre quadros seguidos fora de um corte (objeto sumindo/aparecendo)
  horizonte erro do solver de enquadramento nas chaves estáveis (solver.json do frame_solver.py)
  cena      problemas do lint da cena (alvo de constraint vazio, textura sem arquivo…) vindos do solver.json
Saída: qc.json {"aprovado": bool, "falhas": [...], "avisos": [...], "por_plano": [...]}; código de saída 1 se reprovar.
--sheet monta a folha lado a lado (ref | réplica) nos tempos de amostra — entrada do crítico.
"""
from __future__ import annotations

import argparse
import json
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import measure_video  # noqa: E402

LIMITS = dict(magenta=12.0, luma=22.0, sat=0.10, flat_min=6.0, luma_min=10.0, flicker=16.0, horizon=0.05,
              blur_ratio=0.35, blur_frames=4)


def shots(cuts: list[float], end: float) -> list[tuple[float, float]]:
    b = [0.0] + sorted(cuts) + [end + 1e-3]
    return [(b[i], b[i + 1]) for i in range(len(b) - 1)]


def by_t(tl: dict) -> dict[int, dict]:
    return {r["f"]: r for r in tl["frames"]}


def near_cut(t: float, cuts: list[float], win: float = 0.1) -> bool:
    return any(abs(t - c) <= win for c in cuts)


def check(ref: dict, rep: dict, cuts: list[float], solver: list | dict | None, lim: dict) -> dict:
    fails, warns, per_shot = [], [], []
    R, P = by_t(ref), by_t(rep)
    common = sorted(set(R) & set(P))
    end = max(P[f]["t"] for f in common)
    for a, b in shots(cuts, end):
        fs = [f for f in common if a + 0.1 <= P[f]["t"] < b - 0.1]
        if not fs:
            continue
        d = {k: round(statistics.mean(P[f][k] for f in fs) - statistics.mean(R[f][k] for f in fs), 3)
             for k in ("magenta", "luma", "sat")}
        per_shot.append(dict(plano=[round(a, 2), round(b, 2)], **d))
        for k in ("magenta", "luma", "sat"):
            if abs(d[k]) > lim[k]:
                fails.append(dict(tipo="cor", plano=[round(a, 2), round(b, 2)], medida=k, diferenca=d[k], limite=lim[k]))
    for f in sorted(P):
        r = P[f]
        if r["flat"] < lim["flat_min"] or r["luma"] < lim["luma_min"]:
            fails.append(dict(tipo="vazio", t=r["t"], flat=r["flat"], luma=r["luma"]))
    # nitidez relativa à referência, normalizada pela mediana do próprio render (prévia × final, gradação e
    # compressão mudam o nível geral; o que importa é o trecho que fica muito mais borrado que o resto)
    ratios = {f: P[f]["sharp"] / max(R[f]["sharp"], 1.0) for f in common if "sharp" in P[f] and "sharp" in R[f]}
    med = statistics.median(ratios.values()) if ratios else 1.0
    run = []
    for f in sorted(P) + [None]:
        bad = (f in ratios and not near_cut(P[f]["t"], cuts, 0.15) and ratios[f] < lim["blur_ratio"] * med)
        if bad:
            run.append(f); continue
        if len(run) >= lim["blur_frames"]:
            ratio = statistics.mean(ratios[g] for g in run) / med
            fails.append(dict(tipo="borrão", de=P[run[0]]["t"], ate=P[run[-1]]["t"], nitidez_relativa=round(ratio, 2)))
        run = []
    ref_jumps = {f for f in R if f - 1 in R and abs(R[f]["luma"] - R[f - 1]["luma"]) > lim["flicker"]}
    for f in sorted(P):
        if f - 1 in P and f + 1 in P:
            j1 = P[f]["luma"] - P[f - 1]["luma"]; j2 = P[f + 1]["luma"] - P[f]["luma"]
            spike = abs(j1) > lim["flicker"] and abs(j2) > lim["flicker"] and j1 * j2 < 0   # sobe e volta (ou desce e volta)
            if spike and not near_cut(P[f]["t"], cuts) and f not in ref_jumps and f + 1 not in ref_jumps:
                fails.append(dict(tipo="piscada", t=P[f]["t"], salto=round(j1, 1)))
    if solver:
        rows = solver.get("chaves", []) if isinstance(solver, dict) else solver
        for r in rows:
            if r.get("erro") is not None and "nota" not in r and abs(r["erro"]) > lim["horizon"]:
                fails.append(dict(tipo="horizonte", t=r["t"], erro=r["erro"], ref=r["ref"], cena=r["cena"]))
            elif r.get("erro") is not None and abs(r["erro"]) > lim["horizon"]:
                warns.append(dict(tipo="horizonte", t=r["t"], erro=r["erro"], nota=r["nota"]))
        for item in (solver.get("lint", []) if isinstance(solver, dict) else []):
            (fails if item.get("grave") else warns).append(dict(tipo="cena", **item))
    return dict(aprovado=not fails, falhas=fails, avisos=warns, por_plano=per_shot, limites=lim)


def sheet(ref_video: Path, rep_video: Path, times: list[float], out: Path, h: int = 480) -> None:
    from PIL import Image, ImageDraw
    w = h * 9 // 16
    tiles = []
    with tempfile.TemporaryDirectory() as td:
        for i, t in enumerate(times):
            pair = []
            for src, tag in ((ref_video, "ref"), (rep_video, "rep")):
                p = Path(td) / f"{tag}_{i}.png"
                if Path(src).is_dir():
                    f = round(t * 30)
                    cand = Path(src) / f"f_{f:04d}.png"
                    im = Image.open(cand).convert("RGB").resize((w, h)) if cand.exists() else Image.new("RGB", (w, h), "gray")
                else:
                    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{t:.3f}", "-i", str(src), "-frames:v", "1",
                                    "-vf", f"scale={w}:{h}", str(p)], check=True)
                    im = Image.open(p).convert("RGB")
                pair.append(im)
            tile = Image.new("RGB", (w * 2 + 4, h + 26), (20, 20, 20))
            tile.paste(pair[0], (0, 26)); tile.paste(pair[1], (w + 4, 26))
            ImageDraw.Draw(tile).text((6, 6), f"{t:.2f}s   ref | réplica", fill=(255, 255, 255))
            tiles.append(tile)
    cols = min(4, len(tiles)); rows = (len(tiles) + cols - 1) // cols
    tw, th = tiles[0].size
    o = Image.new("RGB", (cols * tw + (cols - 1) * 8, rows * th + (rows - 1) * 8), (0, 0, 0))
    for i, t in enumerate(tiles):
        o.paste(t, ((i % cols) * (tw + 8), (i // cols) * (th + 8)))
    out.parent.mkdir(parents=True, exist_ok=True)
    o.save(out, quality=88)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", type=Path, required=True, help="measure_video.py da referência")
    ap.add_argument("--replica", type=Path, required=True, help="vídeo montado, pasta de quadros ou json já medido")
    ap.add_argument("--solver", type=Path)
    ap.add_argument("--cuts", type=float, nargs="*", default=[])
    ap.add_argument("--limits", type=Path)
    ap.add_argument("--out", type=Path, default=Path("qc.json"))
    ap.add_argument("--sheet", type=Path)
    ap.add_argument("--ref-video", type=Path)
    ap.add_argument("--times", type=float, nargs="*")
    a = ap.parse_args()
    ref = json.loads(a.ref.read_text())
    if a.replica.suffix == ".json":
        rep = json.loads(a.replica.read_text())
    else:
        rep = measure_video.measure(a.replica, dur=ref["frames"][-1]["t"] + 1e-3)
    lim = dict(LIMITS, **(json.loads(a.limits.read_text()) if a.limits else {}))
    solver = json.loads(a.solver.read_text()) if a.solver and a.solver.exists() else None
    res = check(ref, rep, a.cuts, solver, lim)
    a.out.write_text(json.dumps(res, indent=1, ensure_ascii=False))
    if a.sheet and a.ref_video and a.replica.suffix != ".json":
        sheet(a.ref_video, a.replica, a.times or [0.3, 2.0, 3.2, 4.8, 6.4, 8.8], a.sheet)
    print(("QC APROVADO" if res["aprovado"] else f"QC REPROVADO: {len(res['falhas'])} falha(s)") + f" — {a.out}")
    for f in res["falhas"][:12]:
        print("  ✗", json.dumps(f, ensure_ascii=False))
    for w in res["avisos"][:6]:
        print("  !", json.dumps(w, ensure_ascii=False))
    sys.exit(0 if res["aprovado"] else 1)


if __name__ == "__main__":
    main()
