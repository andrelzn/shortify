# Sistema Central PAUZINHOS — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fábrica local que analisa referências, guarda conhecimento/assets/movimentos num catálogo único, e produz o piloto "fábula" modelado da REF-0001 no estilo pauzinhos-2d-em-3d com QA.

**Architecture:** Pacote Python `pz/` + CLI única `tools/pz.py`; catálogo SQLite `library/catalog.sqlite` lido pela CLI, pelos agentes e pelo dashboard (stdlib http.server). Produção: Blender 5.3 headless renderiza planos (personagens 2D procedurais em cenário 3D toon) → compositor PIL desenha HUD/números/legendas → ffmpeg monta. Cérebro em Markdown (`brain/`), agentes em `agents/` + `.claude/agents/`, skills em `skills/` sincronizadas.

**Tech Stack:** Python 3.12 (uv venv `.venv`), numpy, opencv-python-headless, pillow, imageio-ffmpeg, pytest, kokoro-onnx, faster-whisper; Blender 5.3 (`/Applications/Blender.app/Contents/MacOS/Blender`); yt-dlp (`~/.local/bin/yt-dlp`, `--js-runtimes node`).

**Spec:** `docs/superpowers/specs/2026-12-06-sistema-central-pauzinhos-design.md`

## Global Constraints

- Raiz: `/Users/andrel/Documents/Projeto - Videos PAUZINHOS` (caminho com espaços: sempre aspas).
- Saída final 1080×1920, 30 fps, H.264 + AAC; preview 540×960, 15 fps.
- Piloto: duração-alvo = duração da REF-0001 ±10% (81–99 s) porque o usuário pediu "praticamente igual"; estrutura e ritmo por plano medidos da REF-0001.
- Não copiar frames, texto, nomes, personagens, marcas ("VESGO BEATS", "Dona Cida", "Granja do Seu Tonho", "Banco do Vale") nem trocar só sinônimos: produto ≠ galinha/ovo.
- Sem gasto pago, sem publicação, sem credenciais em arquivos.
- Aprendizados sempre com nível: `hipotese | padrao_recorrente | validado_interno | validado_resultados`.
- Toda etapa de produção grava `checkpoint.json` `{stage, status, outputs[], sha256s{}, finished_at}`.
- ffmpeg sempre via `pz.paths.ffmpeg_bin()` (imageio-ffmpeg); nunca assumir PATH.
- Memória Obsidian: nota curta em `Compartilhada/` ao final (via MCP `memoria_compartilhada`).

## Review Focus

1. Vídeo de entrada sem faixa de áudio ou com VFR → análise não quebra; `audio: null`, fps de `avg_frame_rate`.
2. Mesmo arquivo adicionado duas vezes com nomes diferentes → catálogo devolve o mesmo id (dedupe por sha256).
3. Etapa de produção interrompida no meio → `pz prod run` retoma do primeiro checkpoint não-`done`, sem refazer planos já renderizados.
4. Legenda palavra-a-palavra com palavra longa ("antecipação") → quebra/encaixe sem sair da área segura (margem 6% lateral).
5. QA com média ≥ 8 mas um crítico < 7 → reprovado.

---

### Task 1: Fundação (git, venv, paths, CLI esqueleto)

**Files:** Create `.gitignore`, `pyproject.toml`, `pz/__init__.py`, `pz/paths.py`, `tools/pz.py`, `tests/test_paths.py`

**Interfaces — Produces:** `pz.paths.ROOT: Path`, `ffmpeg_bin() -> str`, `ffprobe_like(path) -> dict` (duration, fps, width, height, has_audio via `ffmpeg -i` parse), `BLENDER: str`; `tools/pz.py` com subcomandos registrados por módulo (`doctor` agora).

- [ ] `git init`; `.gitignore` ignora `.venv/`, `**/renders/`, `references/originals/**/*.webm|mp4`, `*.sqlite-wal`.
- [ ] `uv venv --python 3.12 .venv` + `uv pip install` da stack.
- [ ] Teste `test_ffmpeg_bin_exists` (arquivo executável) e `test_probe_reference` (REF-0001: duration≈90.2, 1080×1920, has_audio True).
- [ ] Implementar; `pz doctor` imprime versões de python/ffmpeg/blender/yt-dlp. Rodar testes → PASS. Commit.

### Task 2: Cérebro, agentes e entradas multi-IA

**Files:** Create `AGENTS.md`, `CLAUDE.md`, `GROK.md`, `brain/{PROJECT_CONTEXT,MEMORY,LEARNINGS,ERRORS,DECISIONS,WORKFLOW,QUALITY_RULES,COST_RULES}.md`, `brain/STATE.json`, `agents/NN_nome/AGENTE.md` (11), `.claude/agents/pz-NN-nome.md` (11)

- [ ] Entradas finas (≤40 linhas) apontando para `brain/PROJECT_CONTEXT.md`, regra de leitura seletiva e comandos `pz`.
- [ ] Conteúdo do brain a partir do spec (seções 3–10c); DECISIONS registra abordagem A vs B/C, 30 fps, piloto modelado; QUALITY_RULES = 14 critérios + 5 críticos + checagens binárias; COST_RULES = cache, preview antes de final, modelo barato p/ tarefas simples.
- [ ] Cada AGENTE.md: missão, entradas, saídas (caminhos), arquivos que possui, quando chamar, IA preferencial. Subagentes nativos leem o AGENTE.md correspondente.
- [ ] Commit.

### Task 3: Catálogo SQLite

**Files:** Create `pz/catalog.py`, `tests/test_catalog.py`

**Interfaces — Produces:** `Catalog(db: Path)`; `.add_asset(path, *, category, name, description="", source, license, tags=[], style=None, usage="", deps=[], restrictions="") -> str` (id `AST-<sha8>`; mesmo sha → mesmo id, nova versão só se metadados mudam); `.search(q="", category=None, style=None, tag=None) -> list[dict]`; `.get(id) -> dict` (inclui `versions`, `history`); `.record_usage(id, project)`; `.top_used(n) -> list`; `.add_learning(text, level, evidence, scope) -> int` (valida level); `.add_reference(ref_id, url, meta: dict)`; `.add_motion(name, kind, params, code_ref, preview)`; `.queue_set(slug, stage, status)`; `.queue() -> list`. Miniatura: `thumb_for(path) -> Path` (PIL p/ imagem, frame 1 p/ vídeo, waveform p/ áudio) em `library/thumbs/`.

- [ ] Testes: `test_dedupe_same_bytes_different_names` (Review 2), `test_search_by_tag_and_style`, `test_learning_level_rejected` (level "regra" → ValueError), `test_usage_counts`.
- [ ] Implementar; `pz lib add|search|show|top`. PASS. Commit.

### Task 4: Biblioteca de movimentos e câmera

**Files:** Create `pz/motion.py`, `library/animations/presets.json`, `library/cameras/presets.json`, `tests/test_motion.py`

**Interfaces — Produces:** curvas `f(t:float, **p)->float` com t∈[0,1]: `linear, ease_in(p=2), ease_out(p=2), ease_in_out(p=2), cubic_bezier(x1,y1,x2,y2), overshoot(s=1.70158), bounce(), elastic(amp=1, period=0.3), anticipation(amount=0.15), follow_through(amount=0.12, cycles=1.5)`; `CURVES: dict[str, callable]`; `sample(name, n=60, **p)->list[float]`; `to_svg(name, **p)->str`; câmera `camera_track(preset, frames, **p)->list[dict(pos,zoom,rot)]` com presets `push_in, pull_out, pan_lr, tilt_up, orbit, impact_shake(intensity, decay, seed)`; `blender_keys(name, start, end, v0, v1, **p)->list[(frame,value)]`.
- [ ] Testes: todas as curvas f(0)=0 e f(1)=1 (±1e-6); `overshoot` máximo > 1; `cubic_bezier(0.25,0.1,0.25,1)` ≈ CSS ease em t=0.5 (0.8024 ±0.01); `impact_shake` determinístico por seed e decai a ~0 no fim.
- [ ] `pz motion preview` grava SVG por curva em `library/animations/previews/` e registra no catálogo. PASS. Commit.

### Task 5: Pipeline de análise de referência

**Files:** Create `pz/refanalysis.py`, `pz/framebyframe.py`, `tests/test_refanalysis.py`

**Interfaces — Produces:** `ingest(url_or_path, ref_id=None) -> str` (copia/baixa para `references/originals/<REF>/`, sha256, info.json, legendas); `analyze(ref_id, force=False) -> dict` salvo em `references/analysis/<REF>/analysis.json` com `probe, cuts_coarse(0.25), cuts_fine(0.08), shot_stats{mean,median,min,max}, changes_per_sec, palette[8 hex], saturation_mean, contrast_mean, audio{rms_env, peaks_s} | null, words, wpm, transcript[]`, artefatos `contact.jpg`, `shots/NN.jpg`; cache: pula se `sha256+CONFIG_VERSION` iguais. `frame_sheets(ref_id, start_s, end_s, fps=None) -> list[Path]` (folhas 4×4 em fps nativo); `motion_profile(ref_id) -> list[dict(t, mag, dx, dy, zoom)]` via Farneback a 180px de largura, classificando `hold|pan|zoom_in|zoom_out|shake|cut`.
- [ ] Testes com vídeo sintético gerado por ffmpeg (testsrc 3 s + corte + sem áudio): detecta 1 corte; `audio is None` (Review 1); segunda chamada usa cache (mtime inalterado).
- [ ] `pz ref add <url>` / `pz ref analyze <REF>` / `pz ref sheets <REF> --from --to`. PASS. Commit.

### Task 6: Análise frame a frame da REF-0001 + estudo

**Files:** Create `references/analysis/REF-0001/{analysis.json, REPORT.md, shotlist.json, motion.json}`, `library/storytelling/fabula/TEMPLATE.md`, `library/styles/pauzinhos-2d-em-3d/STYLE.md`

- [ ] Ingerir mídia já baixada (scratchpad) como REF-0001; `analyze`; `motion_profile`.
- [ ] Gerar folhas em fps nativo para os 90 s (≈5400 frames → folhas 4×4 a 60fps em trechos; visão do modelo só nas folhas de 1 s por plano + trechos de movimento alto). Registrar cobertura real em REPORT.md.
- [ ] `shotlist.json`: por plano `{idx, t0, t1, cenario, enquadramento, camera(preset+curva), personagens[{id, pose, expressao, acao}], hud, texto_topo, legenda, sfx}`.
- [ ] REPORT.md cobre identidade visual, animação, câmera, áudio, roteiro/retenção (seções do pedido), cada item marcado observado/hipótese. Learnings no catálogo com nível. Commit.

### Task 7: Estilo — rig 2D, kit de cenário, compositor

**Files:** Create `library/styles/pauzinhos-2d-em-3d/{style.json, blender/rig2d.py, blender/envkit.py, blender/render_shot.py, compositor.py}`, `tests/test_compositor.py`, `tests/test_blender_smoke.py`

**Interfaces — Produces:** `style.json` (paleta, contorno px, proporções cabeça:corpo:perna, fontes, HUD layout). Blender (rodado por `pz.paths.BLENDER -b --python render_shot.py -- <shot.json> <out_dir> --preview`): `rig2d.make_character(name, body_color, number, head="round", hair=None, accessory=None) -> Object` (malhas planas + contorno via solidify invertido/linha), controles `set_expression(obj, name)` ∈ {neutro, feliz, olhos_fechados_riso, preocupado, convencido, surpreso, suor}, `set_pose(obj, name)` ∈ {parado, bracos_cima, apontar, segurar, andar_ciclo, pular}, membros como curvas bézier com bevel; `envkit.build(scene_name)` ∈ {cozinha, quintal_feira, banca, escritorio_banco, campo_aberto} com material toon + contorno + DOF; `render_shot(shot) ` grava PNGs. `compositor.compose(frames_dir, overlays: list[dict], out_dir)` desenha HUD (rótulo+barras, contador com ícone), `big_number`, `word_caption` (palavra atual em destaque, Review 4), `price_tag`, `speech_bubble`, com animações de entrada usando `pz.motion`.
- [ ] Teste compositor: legenda "ANTECIPAÇÃO" a 1080px não excede 6% de margem; HUD presente em pixels esperados.
- [ ] Smoke Blender: render de 1 frame preview de 1 personagem em `campo_aberto` gera PNG não-vazio (desvio padrão de pixels > 5).
- [ ] **Spike de estilo**: frame lado a lado com REF-0001 (mesmo enquadramento) → `tests/style_spike/compare.jpg`; ajustar até passar inspeção visual. Registrar assets no catálogo. Commit.

### Task 8: Produção do piloto (modelagem da REF-0001)

**Files:** Create `pz/production.py`, `pz/voice.py`, `pz/qa.py`, `tests/test_production.py`, `tests/test_qa.py`, `production/projects/pilot-001-fabula/{script.md, storyboard.json, voice/, shots/, renders/, final/, qa_report.json}`

**Interfaces — Produces:** `Project(slug).run(until=None)` com estágios `script, storyboard, assets, animation_plan, voice, render_preview, compose, assemble, qa` e retomada (Review 3); `voice.tts(text, out_wav, voice="pm_alex"|"pf_dora") ` (Kokoro), `voice.align(wav, text) -> list[(word, t0, t1)]` (faster-whisper word_timestamps); `qa.technical(video) -> list[Check]`, `qa.verdict(scores: dict[str,float]) -> dict(approved, mean, failed_critical[])` (Review 5).
- [ ] Áudio próprio: `pz/sfx.py` sintetiza com numpy `pop, whoosh, ding, coin, impact, riser` (licença: própria) e uma trilha leve de fundo em loop; tudo registrado no catálogo em `library/audio/`.
- [ ] Testes: retomada pula estágios `done`; `verdict` com média 8.5 e `originalidade=6` → reprovado; `technical` acusa 25 fps/720p.
- [ ] Roteiro modelado: mesmos beats/tempos do `shotlist.json`, produto novo, conceitos iguais (crescimento orgânico, arrendamento, antecipação de recebíveis, alavancagem), números recalculados de forma consistente, nomes próprios novos; checar que nenhuma frase ≥6 palavras coincide com a transcrição (teste automático n-gram).
- [ ] Storyboard = shotlist re-mapeado. Voz → alinhamento → render preview → compose → assemble → QA técnico → contact sheet piloto × referência → notas QA. Corrigir só planos reprovados. Render final 1080×1920 30fps. Commit.

### Task 9: Skills, dashboard, memória

**Files:** Create `skills/<14>/SKILL.md`, `pz/skills_sync.py`, `dashboard/server.py`, `dashboard/static/{index.html,app.js,style.css}`, `tests/test_dashboard.py`

- [ ] 14 skills (nomes do spec 10b) com objetivo, ferramentas, entradas, saídas, regras, exemplos, critérios; `pz skills sync` copia para `.claude/skills/` e `.agents/skills/`.
- [ ] Dashboard: `pz dash --port 8765`; endpoints JSON `/api/assets?q&category&style&tag`, `/api/asset/<id>`, `/api/motions`, `/api/references`, `/api/queue` (GET/POST status via Catalog), `/api/learnings`, `/api/top`, `/files/<rel>` (só dentro da raiz). UI com abas e previews (img/svg/audio/video, curva animada em canvas).
- [ ] Teste: servidor em thread, `/api/assets` 200 com asset do catálogo; `/files/../..` → 403.
- [ ] `analytics/experiments.jsonl` + `pz exp add|list` (via Catalog `experiments`), aba no dashboard; sem métricas inventadas.
- [ ] Registrar ERRORS/LEARNINGS/STATE; nota Obsidian; relatório final. Commit.
