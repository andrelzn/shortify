"""Começa uma réplica de estudo nova a partir de uma referência.

    python new_replica.py REF-0040 [--url https://youtube.com/shorts/...] [--dur 12] [--threshold 0.3]

1. Garante o vídeo em references/originals/<REF>/ref.webm (baixa com yt-dlp se --url e não existir).
2. Mede a referência quadro a quadro (measure_video.py) e acha os cortes (detecção de cena do ffmpeg).
3. Monta references/analysis/<REF>/shots_sheet.jpg (início/meio/fim de cada plano).
4. Cria production/study/<ref>-replica/ a partir de template/: scene.py, assemble.sh, captions.py, fontes,
   replica.json e camera_keys.json com um par de chaves por plano (posições provisórias; o horizonte
   da referência em cada chave já fica anotado em "ref_horizon" para o frame_solver).
Depois: modelar a cena e rodar `replica_loop.py run <pasta> --tag v1 --solve`.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import measure_video  # noqa: E402


def measured_horizon(tl: dict, t: float, win: float = 0.05):
    vals = sorted(r["horizon_y"] for r in tl["frames"] if abs(r["t"] - t) <= win + 1e-6 and r["horizon_y"] is not None)
    return vals[len(vals) // 2] if vals else None


def repo_root() -> Path:
    return Path(subprocess.run(["git", "-C", str(HERE), "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=True).stdout.strip())


def main_root() -> Path:
    out = subprocess.run(["git", "-C", str(HERE), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                         capture_output=True, text=True, check=True).stdout.strip()
    return Path(out).parent


VIDEO_EXT = {".webm", ".mp4", ".mkv", ".mov"}


def find_video(d: Path):
    if not d.exists():
        return None
    return next(iter(sorted(p for p in d.glob("ref.*") if p.suffix.lower() in VIDEO_EXT)), None)


def detect_cuts(video: Path, dur: float, thr: float) -> list[float]:
    p = subprocess.run(["ffmpeg", "-hide_banner", "-t", str(dur), "-i", str(video), "-vf",
                        f"scale=216:-2,select='gt(scene,{thr})',showinfo", "-f", "null", "-"],
                       capture_output=True, text=True)
    ts = [float(m) for m in re.findall(r"pts_time:([0-9.]+)", p.stderr)]
    cuts = []
    for t in ts:
        if t > 0.2 and t < dur - 0.2 and (not cuts or t - cuts[-1] > 0.3):
            cuts.append(round(t, 2))
    return cuts


def shots_sheet(video: Path, shots: list[tuple[float, float]], out: Path) -> None:
    from PIL import Image, ImageDraw
    w, h = 180, 320
    rows = []
    tmp = out.parent / "_tmp_sheet.png"
    for a, b in shots:
        row = Image.new("RGB", (3 * w + 16, h + 22), (16, 16, 16))
        for i, t in enumerate((a + 0.1, (a + b) / 2, b - 0.1)):
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{t:.2f}", "-i", str(video), "-frames:v", "1",
                            "-vf", f"scale={w}:{h}", str(tmp)], check=True)
            row.paste(Image.open(tmp).convert("RGB"), (i * (w + 8), 22))
        ImageDraw.Draw(row).text((4, 4), f"plano {a:.2f}–{b:.2f}s  (início | meio | fim)", fill=(255, 255, 255))
        rows.append(row)
    tmp.unlink(missing_ok=True)
    sheet = Image.new("RGB", (rows[0].width, sum(r.height + 6 for r in rows)), (0, 0, 0))
    y = 0
    for r in rows:
        sheet.paste(r, (0, y)); y += r.height + 6
    sheet.save(out, quality=88)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("ref_id")
    ap.add_argument("--url")
    ap.add_argument("--dur", type=float, help="trecho a replicar (padrão: vídeo inteiro)")
    ap.add_argument("--threshold", type=float, default=0.3)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--video", type=Path, help="usar este arquivo em vez de references/originals/<REF>/ref.*")
    ap.add_argument("--name", help="nome da pasta (padrão: <ref>-replica)")
    a = ap.parse_args()
    ref = a.ref_id.upper()
    main = main_root(); repo = repo_root()
    orig = main / "references" / "originals" / ref
    video = a.video.resolve() if a.video else find_video(orig)
    if video is None:
        if not a.url:
            sys.exit(f"vídeo não encontrado em {orig}; passe --url para baixar")
        orig.mkdir(parents=True, exist_ok=True)
        subprocess.run(["yt-dlp", "-f", "bv*+ba/b", "-o", str(orig / "ref.%(ext)s"), a.url], check=True)
        video = find_video(orig)
    dur = a.dur or float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
                                        capture_output=True, text=True, check=True).stdout.strip())

    dst = repo / "production" / "study" / (a.name or f"{ref.lower().replace('-', '')}-replica")
    if dst.exists() and not a.force:
        sys.exit(f"{dst} já existe (use --force para recriar os arquivos do modelo)")
    dst.mkdir(parents=True, exist_ok=True); (dst / "measure").mkdir(exist_ok=True)

    print("medindo a referência…")
    tl = measure_video.measure(video, dur=dur)
    (dst / "measure" / "ref.json").write_text(json.dumps(tl, separators=(",", ":")))
    cuts = detect_cuts(video, dur, a.threshold)
    bounds = [0.0] + cuts + [round(dur - 1 / 30, 2)]
    shots = list(zip(bounds[:-1], bounds[1:]))
    print(f"{len(shots)} plano(s); cortes em {cuts}")

    an = repo / "references" / "analysis" / ref; an.mkdir(parents=True, exist_ok=True)
    sheet_p = an / "shots_sheet.jpg"
    if sheet_p.exists() and not a.force:
        sheet_p = an / "shots_sheet_auto.jpg"      # nunca sobrescrever a análise feita à mão
    shots_sheet(video, shots, sheet_p)

    keys = []
    for i, (s0, s1) in enumerate(shots):
        x = i * 300.0   # cada plano num "set" separado (como a REF-0035: X2 = 300)
        for t, edge in ((s0, 0.1), (s1 - (1 / 30 if i < len(shots) - 1 else 0), -0.1)):
            hz = measured_horizon(tl, min(max(t + edge, 0.05), dur - 0.05))
            keys.append(dict(t=round(t, 2), cam=[x, -8.0, 1.7], tgt=[x, 0.0, 1.7], lens=24,
                             interp="CONST" if (t != s0 and i < len(shots) - 1) else "LIN", ref_horizon=hz))
    cam = dict(fps=30, res=[1080, 1920], cuts=cuts, keys=keys)
    head = {k: v for k, v in cam.items() if k != "keys"}
    (dst / "camera_keys.json").write_text(json.dumps(head)[:-1] + ', "keys": [\n' + ",\n".join(" " + json.dumps(k) for k in keys) + "\n]}\n")
    rel_ref = video.relative_to(main) if video.is_relative_to(main) else video
    (dst / "replica.json").write_text(json.dumps(dict(nome=ref.lower().replace("-", ""), ref=str(rel_ref), dur=round(dur, 2), sprites="sprites"),
                                                 ensure_ascii=False) + "\n")
    tpl = HERE / "template"
    for f in ("scene.py", "assemble.sh", "captions.py"):
        (dst / f).write_text((tpl / f).read_text().replace("__REF__", ref))
    (dst / "assemble.sh").chmod(0o755)
    shutil.copytree(tpl / "fonts", dst / "fonts", dirs_exist_ok=True)
    (dst / "sprites").mkdir(exist_ok=True)
    (dst / ".gitignore").write_text("assets/\nout/\nsprites/\nframes/\ncache/\nmeasure/*.log\n__pycache__/\n")
    print(f"""criado: {dst.relative_to(repo)}
- folha dos planos: {sheet_p.relative_to(repo)}
- próximos: modelar cena/personagens em scene.py, legendas (palavras próprias) em captions.py, posicionar as
  câmeras em camera_keys.json e rodar:
    python production/tools/replica/replica_loop.py run {dst.relative_to(repo)} --tag v1 --solve""")


if __name__ == "__main__":
    main()
