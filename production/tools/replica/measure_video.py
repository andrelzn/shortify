"""Linha do tempo de medidas objetivas de um vídeo (referência ou réplica), quadro a quadro.

    python measure_video.py <video_ou_pasta_de_frames> <saida.json> [--dur 9.8] [--fps 30]

Saída: {"fps":30, "frames":[{"f":0,"t":0.0,"horizon_y":0.61,"rgb":[...],"magenta":..,"sat":..,"luma":..,"flat":..}, ...]}
Aceita um vídeo (extrai com ffmpeg em baixa resolução) ou uma pasta com f_XXXX.png já renderizados.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import imgmeasure  # noqa: E402


def frames_from_video(video: Path, dur: float | None, fps: int, tmp: Path) -> list[tuple[int, Path]]:
    cmd = ["ffmpeg", "-loglevel", "error", "-y", "-i", str(video)]
    if dur:
        cmd[4:4] = ["-t", str(dur)]
    cmd += ["-vf", f"fps={fps},scale={imgmeasure.W_ANALYSIS}:-2", str(tmp / "f_%04d.png")]
    subprocess.run(cmd, check=True)
    return [(i, p) for i, p in enumerate(sorted(tmp.glob("f_*.png")))]


def frames_from_dir(d: Path) -> list[tuple[int, Path]]:
    return [(int(p.stem.split("_")[1]), p) for p in sorted(d.glob("f_*.png"))]


def measure(src: Path, dur: float | None = None, fps: int = 30) -> dict:
    with tempfile.TemporaryDirectory() as td:
        items = frames_from_dir(src) if src.is_dir() else frames_from_video(src, dur, fps, Path(td))
        out = []
        for f, p in items:
            if dur and f / fps > dur:
                break
            out.append(dict(f=f, t=round(f / fps, 3), **imgmeasure.measure(p)))
    return dict(fps=fps, source=str(src), frames=out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("src", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--dur", type=float)
    ap.add_argument("--fps", type=int, default=30)
    a = ap.parse_args()
    d = measure(a.src, a.dur, a.fps)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(d, separators=(",", ":")))
    hz = [r["horizon_y"] for r in d["frames"] if r["horizon_y"] is not None]
    print(f"{len(d['frames'])} quadros medidos; horizonte achado em {len(hz)}")


if __name__ == "__main__":
    main()
