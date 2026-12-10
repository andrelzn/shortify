"""Ciclo automático de uma réplica: medir → (solver) → render com cache → montar → QC → pacote do crítico.

    python replica_loop.py run      <pasta_replica> --tag v14 [--final] [--solve] [--frames a:b]
    python replica_loop.py finalize <pasta_replica> --tag v14 --critic critico.json [--commit] [--note]
    python replica_loop.py status   <pasta_replica>

Configuração: <pasta_replica>/replica.json
    {"nome": "ref0035", "ref": "references/originals/REF-0035/ref.webm", "dur": 9.8,
     "sprites": "sprites", "limits": {...opcional, ver qc_checks.LIMITS}}
  (caminhos relativos à raiz do checkout principal; funciona dentro de worktree)

`run` faz tudo que não precisa de IA e termina com o pacote do crítico (out/critico_<tag>.md).
O agente (Claude/Antigravity) lê o pacote, chama o crítico, aplica as correções e roda `run` de novo.
Quando QC e crítico aprovam, `finalize` grava a rodada, faz o commit e escreve a nota no cofre.
Histórico de rodadas: <pasta_replica>/measure/rodadas.jsonl
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BLENDER = os.environ.get("PZ_BLENDER", "/Applications/Blender.app/Contents/MacOS/Blender")
VAULT_DIARY = Path(os.environ.get("PZ_VAULT_DIARY",
                   "/Users/andrel/Documents/Obsidian/Memoria/Compartilhada/Vídeos Pauzinhos/18_DIARIO_DAS_IAS"))
PASS_MEAN, PASS_MIN = 8.0, 7.0   # régua do crítico: média >= 8 e nenhum critério < 7
CRITERIA = ["enquadramento_camera", "movimento_timing", "cenario_texturas", "personagens", "cor_luz", "legendas", "acabamento"]


def sh(cmd, **kw):
    print("$", " ".join(map(str, cmd)), flush=True)
    return subprocess.run(list(map(str, cmd)), **kw)


def main_root(d: Path) -> Path:
    out = subprocess.run(["git", "-C", str(d), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                         capture_output=True, text=True, check=True).stdout.strip()
    return Path(out).parent


def load_cfg(rd: Path) -> dict:
    cfg = json.loads((rd / "replica.json").read_text())
    root = main_root(rd)
    cfg["_ref"] = (root / cfg["ref"]) if not Path(cfg["ref"]).is_absolute() else Path(cfg["ref"])
    cfg["_py"] = os.environ.get("PZ_PY", str(root / ".venv/bin/python"))
    return cfg


def blender(script: Path, *args, log: Path) -> int:
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "w") as fh:
        r = sh([BLENDER, "-b", "--factory-startup", "--python", script, "--", *args], stdout=fh, stderr=subprocess.STDOUT)
    tail = log.read_text().splitlines()
    for line in tail:
        if line.startswith(("SOLVER_OK", "LINT", "RENDER_OK", "BUILD_OK", "  ✗", "  !", "Traceback")) or "Error:" in line and "freed" not in line:
            print("   ", line)
    ok = any(l.startswith(("SOLVER_OK", "RENDER_OK", "BUILD_OK")) for l in tail)
    return 0 if ok and r.returncode == 0 else 1


def cmd_run(a) -> int:
    rd = a.dir.resolve(); cfg = load_cfg(rd); m = rd / "measure"; m.mkdir(exist_ok=True)
    py = cfg["_py"]; tag = a.tag
    keys = json.loads((rd / "camera_keys.json").read_text()); cuts = keys.get("cuts", [])

    ref_json = m / "ref.json"
    if not ref_json.exists() or ref_json.stat().st_mtime < cfg["_ref"].stat().st_mtime:
        sh([py, HERE / "measure_video.py", cfg["_ref"], ref_json, "--dur", cfg.get("dur", 60)], check=True)

    print("\n[1/4] solver de enquadramento + lint da cena")
    sargs = [rd, "--ref", ref_json, "--json", m / "solver.json"] + (["--apply"] if a.solve else [])
    if blender(HERE / "frame_solver.py", *sargs, log=m / "solver.log"):
        print("falhou: ver", m / "solver.log"); return 2

    print("\n[2/4] render (cache por quadro: só renderiza o que mudou)")
    frames_dir = rd / "frames" / tag
    rargs = [rd / cfg.get("sprites", "sprites"), frames_dir, "--cache", rd / "cache" / ("final" if a.final else "preview")]
    if not a.final:
        rargs.append("--preview")
    if a.frames:
        rargs += ["--frames", a.frames]
    if blender(rd / "scene.py", *rargs, log=m / f"render_{tag}.log"):
        print("falhou: ver", m / f"render_{tag}.log"); return 2

    print("\n[3/4] montagem")
    sh(["zsh", rd / "assemble.sh", frames_dir, tag], check=True,
       env=dict(os.environ, PZ_REF=str(cfg["_ref"]), PZ_PY=py, PZ_DUR=str(cfg.get("dur", 60))))

    print("\n[4/4] QC automático")
    mp4 = rd / "out" / f"replica_{tag}.mp4"
    times = sorted({round(min(max(k["t"], 0.1), cfg.get("dur", 60) - 0.1), 2) for k in keys["keys"]})
    qargs = [py, HERE / "qc_checks.py", "--ref", ref_json, "--replica", mp4, "--solver", m / "solver.json",
             "--out", m / f"qc_{tag}.json", "--sheet", rd / "out" / f"folha_{tag}.jpg", "--ref-video", cfg["_ref"],
             "--times", *times]
    if cuts:
        qargs += ["--cuts", *cuts]
    if cfg.get("limits"):
        lim = m / "limits.json"; lim.write_text(json.dumps(cfg["limits"])); qargs += ["--limits", lim]
    qc_ok = sh(qargs).returncode == 0
    qc = json.loads((m / f"qc_{tag}.json").read_text())
    write_packet(rd, cfg, tag, qc)
    record(rd, dict(tag=tag, etapa="run", qc_aprovado=qc_ok, falhas=len(qc["falhas"]), final=a.final, solve=a.solve))
    print(f"\nPRONTO {tag}: QC {'aprovado' if qc_ok else 'REPROVADO'} — pacote do crítico: out/critico_{tag}.md")
    return 0 if qc_ok else 1


def write_packet(rd: Path, cfg: dict, tag: str, qc: dict) -> None:
    hist = [json.loads(l) for l in (rd / "measure" / "rodadas.jsonl").read_text().splitlines()] if (rd / "measure" / "rodadas.jsonl").exists() else []
    last_critic = next((h for h in reversed(hist) if h.get("etapa") == "critico"), None)
    falhas = "\n".join(f"- {json.dumps(f, ensure_ascii=False)}" for f in qc["falhas"]) or "- nenhuma"
    avisos = "\n".join(f"- {json.dumps(w, ensure_ascii=False)}" for w in qc["avisos"]) or "- nenhum"
    planos = "\n".join(f"- plano {p['plano']}: Δmagenta {p['magenta']}, Δluma {p['luma']}, Δsat {p['sat']}" for p in qc["por_plano"])
    prev = ""
    if last_critic:
        prev = (f"\n## Rodada anterior ({last_critic['tag']})\nMédia {last_critic.get('media')}. Correções pedidas:\n"
                + "\n".join(f"- {c}" for c in last_critic.get("correcoes", [])) + "\nConfira se foram resolvidas.\n")
    txt = f"""# Pacote do crítico — {cfg.get('nome', rd.name)} {tag}

Olhe (nesta ordem): `out/folha_{tag}.jpg` (ref | réplica nos tempos das chaves de câmera) e, se precisar,
`out/lado_a_lado_{tag}.mp4`. Compare com a referência; não avalie em abstrato.

## Checagens automáticas (já feitas — não repita)
QC: {'APROVADO' if qc['aprovado'] else 'REPROVADO'}
Falhas:
{falhas}
Avisos:
{avisos}
Cor por plano (réplica − ref):
{planos}
{prev}
## O que o crítico entrega
Um JSON em `measure/critico_{tag}.json`:
```json
{{"notas": {{{", ".join(f'"{c}": 0' for c in CRITERIA)}}},
  "correcoes": [{{"area": "camera|personagem|cenario|cor|animacao|legenda",
                  "t": 3.6, "problema": "…", "como_corrigir": "…", "arquivo": "scene.py|hq.py|sprites.py|camera_keys.json"}}]}}
```
Notas de 0 a 10. Aprovado = média >= {PASS_MEAN} e nenhuma nota < {PASS_MIN}. Correções concretas, com tempo e arquivo,
em ordem de impacto (no máximo 8). Enquadramento/horizonte já é medido pelo solver: só comente se a folha mostrar erro.
"""
    (rd / "out" / f"critico_{tag}.md").write_text(txt)


def record(rd: Path, row: dict) -> None:
    row = dict(quando=dt.datetime.now().isoformat(timespec="seconds"), **row)
    with open(rd / "measure" / "rodadas.jsonl", "a") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def cmd_finalize(a) -> int:
    rd = a.dir.resolve(); cfg = load_cfg(rd); tag = a.tag
    crit = json.loads(a.critic.read_text())
    notas = crit["notas"]; media = round(sum(notas.values()) / len(notas), 2)
    crit_ok = media >= PASS_MEAN and min(notas.values()) >= PASS_MIN
    qc = json.loads((rd / "measure" / f"qc_{tag}.json").read_text())
    record(rd, dict(tag=tag, etapa="critico", media=media, minimo=min(notas.values()), aprovado=crit_ok and qc["aprovado"],
                    notas=notas, correcoes=[c.get("problema", str(c)) for c in crit.get("correcoes", [])]))
    approved = crit_ok and qc["aprovado"]
    print(f"crítico: média {media}, mínimo {min(notas.values())} → {'APROVADO' if crit_ok else 'reprovado'}; "
          f"QC {'aprovado' if qc['aprovado'] else 'reprovado'}")
    if not approved:
        print("Não aprovado: aplique as correções do crítico e rode `run` de novo.")
        return 1
    if a.commit:
        root = Path(subprocess.run(["git", "-C", str(rd), "rev-parse", "--show-toplevel"], capture_output=True, text=True).stdout.strip())
        paths = [rd, HERE]
        sh(["git", "-C", root, "add", "--", *paths], check=True)
        msg = (f"replica({cfg.get('nome', rd.name)}): {tag} aprovada — crítico {media}, QC ok\n\n"
               f"Notas: {json.dumps(notas, ensure_ascii=False)}\n")
        r = sh(["git", "-C", root, "commit", "-m", msg])
        if r.returncode:
            print("nada novo para commitar")
    if a.note:
        write_note(rd, cfg, tag, media, notas, crit, qc)
    return 0


def write_note(rd, cfg, tag, media, notas, crit, qc) -> None:
    if not VAULT_DIARY.exists():
        print("cofre não encontrado:", VAULT_DIARY); return
    hist = [json.loads(l) for l in (rd / "measure" / "rodadas.jsonl").read_text().splitlines()]
    rounds = sum(h.get("etapa") == "run" for h in hist)
    day = dt.date.today().isoformat()
    p = VAULT_DIARY / f"{day}-replica-{cfg.get('nome', rd.name)}-{tag}.md"
    p.write_text(f"""# Réplica {cfg.get('nome', rd.name)} — {tag} aprovada ({day})

- Agente: ciclo automático `production/tools/replica/replica_loop.py` (finalize)
- Pasta: `{rd.relative_to(main_root(rd)) if str(rd).startswith(str(main_root(rd))) else rd}`
- Crítico: média {media}; notas {json.dumps(notas, ensure_ascii=False)}
- QC automático: aprovado ({len(qc['avisos'])} aviso(s))
- Rodadas até aprovar: {rounds}
- Pendências apontadas pelo crítico mesmo aprovando:
""" + ("\n".join(f"  - {c.get('problema', c)}" for c in crit.get("correcoes", [])) or "  - nenhuma") + "\n")
    print("nota no cofre:", p)


def cmd_status(a) -> int:
    rd = a.dir.resolve(); f = rd / "measure" / "rodadas.jsonl"
    if not f.exists():
        print("nenhuma rodada ainda"); return 0
    for l in f.read_text().splitlines()[-15:]:
        h = json.loads(l)
        if h["etapa"] == "run":
            print(f"{h['quando']}  {h['tag']:>6}  run      QC {'ok' if h['qc_aprovado'] else 'REPROVADO'} ({h['falhas']} falhas)")
        else:
            print(f"{h['quando']}  {h['tag']:>6}  crítico  média {h['media']} mín {h['minimo']} {'APROVADO' if h['aprovado'] else ''}")
    return 0


def main() -> None:
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    r = sp.add_parser("run"); r.add_argument("dir", type=Path); r.add_argument("--tag", required=True)
    r.add_argument("--final", action="store_true", help="resolução e amostras finais (padrão: prévia)")
    r.add_argument("--solve", action="store_true", help="deixa o solver corrigir a inclinação em camera_keys.json")
    r.add_argument("--frames")
    f = sp.add_parser("finalize"); f.add_argument("dir", type=Path); f.add_argument("--tag", required=True)
    f.add_argument("--critic", type=Path, required=True); f.add_argument("--commit", action="store_true"); f.add_argument("--note", action="store_true")
    s = sp.add_parser("status"); s.add_argument("dir", type=Path)
    a = ap.parse_args()
    sys.exit({"run": cmd_run, "finalize": cmd_finalize, "status": cmd_status}[a.cmd](a))


if __name__ == "__main__":
    main()
