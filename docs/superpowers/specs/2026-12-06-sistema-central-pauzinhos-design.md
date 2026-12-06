# Sistema Central de Aprendizado e Produção — Projeto PAUZINHOS

Data: 2026-12-06 · Autor: Claude Code (Opus 5.5) · Status: rascunho para aprovação

## 1. Intenção (o porquê)

O usuário quer parar de "ensinar de novo" a cada sessão. Hoje cada vídeo nasce de conversa; o objetivo é um sistema local que **estuda referências validadas, guarda o que aprendeu e os elementos reutilizáveis, produz com esse conhecimento e se avalia contra a referência**, legível por Claude, Codex e Grok. No futuro, basta entregar um vídeo de referência ou uma ideia.

Decisão do usuário (2026-12-06): **projeto novo e independente nesta pasta** (`/Users/andrel/Documents/Projeto - Videos PAUZINHOS`), não uma extensão do `central_system` da fábrica OpenArt.

## 2. Referência raiz inicial (evidência observada)

- `REF-0001` — YouTube Shorts `60hBZff0geY`, "Por que algumas famílias enriquecem… e outras nunca saem do lugar? 📈🐔", canal VESGO BEATS, publicado 2026-12-02.
- Métricas públicas no momento da coleta (yt-dlp, 2026-12-06): 317.127 views, 11.372 likes, 101 comentários, canal com 27 inscritos → **outlier forte em relação ao canal** (desempenho validado relativo). Não temos retenção (sem acesso ao Analytics do canal).
- Técnico: 90,2 s, 1080×1920 @ 60 fps no stream baixado (fonte declara 1440×2560), áudio opus estéreo.
- Ritmo: 20 cortes com limiar de cena 0,25 (~4,5 s/plano); 72 mudanças visuais com limiar 0,08 (~1,25 s por mudança — câmera, texto, contador). Compatível com a hipótese "mudança a cada 1–1,5 s".
- Visual (contact sheet 1 frame/3 s): personagens "pauzinho" — corpo oval colorido com número, cabeça circular grande, membros de traço fino preto, contorno preto grosso, olhos simples/expressões exageradas (olhos fechados de alegria, suor); cenários 3D cartoon com materiais toon, bandeirinhas, cerca, granja, banco; desfoque de fundo; HUD persistente (rótulo "O MAIS VELHO / FILHO 1" + barras, contador 🐔 no canto superior direito); números grandes no terço superior com destaque verde/amarelo; legenda palavra-a-palavra em caixa alta no terço inferior com palavra-chave colorida; nota "*fábula, números redondos".
- Roteiro (legenda automática): pergunta-gancho → personagem e premissa (R$100 a 4 filhos) → resultado-surpresa antecipado (R$365 vs R$204 mil) → 4 exemplos em escalada, cada um nomeando um conceito (crescimento orgânico, arrendamento, antecipação de recebíveis, alavancagem) → virada (sociedade + banco) → moral ("foi a mentalidade") → fecho que retoma a pergunta (loop).
- O link do "segundo vídeo" veio duplicado. O artifact enviado (`H2ECMZMyxy2qruahwcCGYR`) é um **Editor de Curvas** de keyframes (presets, Easy Ease, velocidade/influência, 24/25/30/60 fps) → referência funcional da biblioteca de movimentos, não referência de estilo.

## 3. Objetivos

1. Cérebro central em arquivos (Markdown + JSON + SQLite) com ponto de entrada único para Claude (`CLAUDE.md`), Codex (`AGENTS.md`) e Grok (`AGENTS.md`/`GROK.md` apontando ao mesmo cérebro).
2. 11 papéis de agente definidos (orquestrador … analytics) como arquivos de especialização + subagentes nativos do Claude (`.claude/agents/`), trocando informações por arquivos estruturados.
3. Skills portáveis (formato `SKILL.md` com frontmatter, espelhadas em `.claude/skills/` e `.agents/skills/`) para os 14 processos pedidos.
4. Pipeline de engenharia reversa local e incremental (yt-dlp, ffmpeg, OpenCV, Whisper/legenda), com cache por hash e evidências por referência.
5. Biblioteca de assets com catálogo SQLite único (id, hash, licença, tags, versão, histórico, miniatura, dependências, restrições) e busca.
6. Biblioteca de movimentos: curvas (linear, ease, bézier, overshoot, bounce, elastic, antecipação, follow-through), presets de câmera e reações — cada um com código (Python, usável no Blender), parâmetros, duração, contexto e preview visual.
7. Perfis de estilo independentes; o primeiro, `pauzinhos-2d-em-3d`, com regras, referência raiz, presets e critérios de aprovação próprios.
8. Dashboard web local funcional lendo **o mesmo** SQLite/JSON dos agentes.
9. QA: checagens técnicas automáticas (resolução, duração, fps, áudio, frames pretos/congelados, arquivos faltantes) + ficha de nota 0–10 nos 14 critérios com "falhas críticas" que bloqueiam independentemente da média; mínimo inicial 8/10.
10. Pipeline de produção com etapas e checkpoints retomáveis: pesquisa → validação → roteiro → storyboard → consulta à biblioteca → assets → plano de animação → narração → produção → render → QA → aprovação → resultados → memória.
11. Um piloto original no estilo `pauzinhos-2d-em-3d` (formato fábula, ~60 s); três em paralelo (um por formato) só após aprovação do usuário; capacidade-alvo de 3 vídeos/dia.

## 4. Não-objetivos (nesta rodada)

- Publicar em qualquer canal, agendar, ou mexer em contas.
- Gastar créditos pagos (ElevenLabs, OpenArt, Apify pago, etc.) sem autorização específica.
- Migrar ou alterar a fábrica OpenArt ou a fila Neste Mundo.
- Coletar tendências em massa (Agente 03/Grok) — a skill e o formato existem, a coleta ampla fica para quando houver fonte autorizada.

## 5. Anti-objetivos (fracasso mesmo que "funcione")

- Copiar a história, os personagens (família de Dona Cida, filhos numerados com essas cores) ou a identidade do VESGO BEATS. Aprendemos estrutura e técnica; o piloto terá tema, elenco, paleta-chave e marcas próprias.
- Uma segunda base de dados para o dashboard desconectada da dos agentes.
- Dados de retenção/desempenho inventados; "hipótese" apresentada como regra.
- Dizer que um vídeo foi assistido/ouvido integralmente quando só houve amostragem.
- Documentação grande e ferramentas que não rodam.

## 6. Restrições

- Mac (Apple Silicon), Blender 5.3 em `/Applications/Blender.app`, Python 3, node, yt-dlp. **ffmpeg não está no PATH**; existe binário em `~/OpenArt - Shorts Virais/.venv/.../imageio_ffmpeg` — o projeto terá venv própria com `imageio-ffmpeg` (gratuito) e um resolvedor de binário.
- Memória Obsidian (`Compartilhada/`) é o registro entre negócios; o projeto registra lá notas curtas de decisão, sem misturar com Zayko/BloxShorts/Roblox.
- Pasta não era repositório Git: inicializar Git, uma branch por agente/ferramenta quando houver trabalho concorrente, e arquivo de travas (`ops/locks/`) para etapas de produção.
- Sem credenciais em arquivos do projeto.

## 7. Abordagens consideradas (motor de produção)

| Abordagem | Prós | Contras |
|---|---|---|
| **A. Blender: personagens 2D procedurais (curvas/malhas planas com contorno) em cenários 3D toon; HUD/legendas compostos depois em Python+ffmpeg** | Mais próxima da referência (luz, DOF, contorno); tudo por código → automável e reutilizável; corrigir texto sem re-render 3D; Blender já instalado | Construir o rig 2D paramétrico dá trabalho inicial |
| B. Grease Pencil para personagens | Traço mais "desenhado" | API instável entre versões, automação de expressões frágil, render mais lento |
| C. Three.js + Remotion | Iteração rápida, reaproveita web | Luz/DOF abaixo do Eevee, mais longe da referência |

**Escolha: A** (decisão técnica do Claude, delegada pelo usuário). B e C ficam registradas em `brain/DECISIONS.md` como alternativas; o teste de estilo (spike) valida A contra a referência antes do piloto.

## 8. Arquitetura

```
AGENTS.md  CLAUDE.md  GROK.md          ← entradas finas que apontam para brain/
brain/      PROJECT_CONTEXT MEMORY LEARNINGS ERRORS DECISIONS WORKFLOW QUALITY_RULES COST_RULES STATE.json
agents/     01_orquestrador … 11_analytics (AGENTE.md: missão, entradas, saídas, arquivos que possui)
.claude/agents/  subagentes nativos que leem agents/NN/AGENTE.md
skills/     <nome>/SKILL.md (fonte)  → espelhos .claude/skills e .agents/skills (symlink)
library/    catalog.sqlite  assets/ animations/ cameras/ audio/ styles/ scripts/ storytelling/
references/ originals/<REF-id>/ (mídia + meta)   analysis/<REF-id>/ (evidência)
production/ queue/ (fila JSON)  projects/<slug>/ (etapas + checkpoints)
analytics/  experiments.jsonl
dashboard/  server.py (stdlib) + static/ (HTML/JS) → lê library/catalog.sqlite e JSONs
tools/      pz.py (CLI única: doctor, ref add/analyze, lib add/search/index, motion preview, qa, prod new/run/status)
tests/      pytest
docs/superpowers/ specs e planos
```

Princípios: uma CLI (`tools/pz.py`) que todo agente usa; um catálogo SQLite; cada etapa grava artefato + `checkpoint.json`; análises por hash nunca refeitas; aprendizados com nível (hipótese / padrão recorrente / validado interno / validado por resultados reais) e link para evidência.

## 9. Componentes

- **Análise de referência (`pz ref`)**: baixa (se autorizado), calcula sha256, extrai meta, legenda/transcrição, detecção de cenas em dois limiares, contact sheet, frames-chave por cena, estatísticas (duração dos planos, mudanças/s, palavras/min, paleta dominante, saturação/contraste médios, energia de áudio por janela para picos de SFX) → `references/analysis/<id>/analysis.json` + `REPORT.md`. Análise qualitativa (animação, câmera, roteiro) é escrita pelo agente a partir das folhas, marcando o que foi observado e com qual cobertura.
- **Catálogo (`pz lib`)**: tabelas `assets`, `asset_versions`, `tags`, `usage`, `references`, `learnings`, `motions`, `styles`, `experiments`; dedupe por sha256; miniatura gerada.
- **Movimentos (`library/animations/curves.py`)**: funções puras `t→valor` + exportação para keyframes do Blender (handles) + presets JSON; `pz motion preview` gera SVG/GIF de cada curva para o dashboard.
- **Estilo `pauzinhos-2d-em-3d`**: `library/styles/pauzinhos-2d-em-3d/STYLE.md` (regras), `style.json` (paleta, espessura de contorno, proporções, tipografia, HUD), `character_rig.py` (Blender: corpo/cabeça/membros/olhos/boca parametrizados, expressões como presets), `environment_kit.py` (materiais toon + contorno, presets de luz/DOF), `compositor.py` (HUD, números, legendas palavra-a-palavra).
- **Dashboard**: abas Assets, Personagens/Expressões, Cenários, Movimentos (curvas animadas), Câmera, Áudio (player), Referências (contact sheets + análise), Estilos, Fila de produção, Experimentos, Mais usados; busca por tag e filtro por estilo; mostra código associado e versões.
- **QA (`pz qa`)**: checagens técnicas automáticas + ficha de notas preenchida pelo agente QA com comparação lado a lado (frames do piloto × referência) → `qa_report.json`; bloqueia se qualquer crítico < limite.
- **Produção (`pz prod`)**: projeto com `script.md`, `storyboard.json` (planos com duração, câmera, personagens, expressão, texto, SFX), `animation_plan.json`, narração, cenas `.blend`, render baixo (preview) → aprovação → render final; retomável por etapa.

## 10. Narração e áudio (decisão aberta)

Voz e música locais/gratuitas por padrão (ex.: Kokoro/edge-tts já usados pelo usuário em outra fábrica; trilha/SFX próprios ou de licença livre registrada). ElevenLabs só com autorização para este projeto.

## 10b. Listas fixadas pelo pedido do usuário

- **Agentes (11)**: 01 Orquestrador · 02 Concorrentes · 03 Tendências · 04 Engenharia reversa · 05 Visual e assets · 06 Animação (corpo, expressões, curvas, câmera) · 07 Roteirista · 08 Produção · 09 Controle de qualidade · 10 Memória e conhecimento · 11 Analytics. Distribuição preferencial: Claude = direção criativa/visual/animação/produção; Codex = arquitetura/scripts/testes; Grok = tendências/concorrentes.
- **Skills (14)**: pesquisa de tendências · análise de concorrentes · engenharia reversa · análise frame a frame · seleção de assets · animação profissional · movimentos de câmera · criação de roteiros · geração de storyboard · produção no Blender · controle de qualidade · otimização de retenção · economia de créditos · atualização de memória. Cada uma com objetivo, ferramentas, entradas, saídas, regras, exemplos e critérios de aprovação.
- **Critérios de QA (14, nota 0–10)**: consistência visual · personagens · cenários · animação · câmera · expressões · iluminação · texturas · áudio · ritmo · hook · clareza narrativa · originalidade · qualidade técnica. **Críticos** (bloqueiam abaixo de 7 mesmo com média ≥ 8): consistência visual, áudio (sincronia/inteligibilidade), clareza narrativa, originalidade, qualidade técnica. Média mínima inicial 8,0. Checagens binárias (resolução, duração, fps, faixas de áudio, frames pretos/congelados, arquivos faltantes, sincronia legenda×voz) também bloqueiam.
- **Formatos (decisão do usuário, 2026-12-06)**: três formatos no mesmo estilo visual, meta de **3 vídeos/dia, um de cada**: (1) fábula explicativa (conceito ensinado por personagens, como a REF-0001), (2) história real animada (fato verificado: absurdo → contexto/lugar/época → problema → tensão → virada → recompensa; fontes obrigatórias em `sources.json`), (3) curiosidade/explicador (pergunta cotidiana respondida em escalada). Cada formato tem template próprio em `library/storytelling/<formato>/` (estrutura, contagem de palavras, ritmo, regras de checagem). O estilo visual `pauzinhos-2d-em-3d` é compartilhado.
- **Piloto = modelagem próxima da REF-0001 (pedido do usuário, 2026-12-06)**: mesma estrutura de beats, mesma duração/ritmo por plano (medidos frame a frame), mesmos tipos de animação/câmera/HUD/legenda e mesma lógica (4 irmãos, R$100, 4 conceitos em escalada, virada, moral). Modelado: produto/cenário trocado (não galinhas/ovos), nomes e números recalculados, narração reescrita, personagens no gênero pauzinho com desenho próprio (cores, rostos, acessórios). Não se copiam frames, texto, personagens nem marcas do canal original.
- **Sequência de pilotos**: 1 piloto do formato **fábula** primeiro (o mais próximo da referência validada) → aprovação do usuário → 3 em paralelo, um de cada formato → depois a cadência diária de 3. A fila (`production/queue/`) agenda por formato para garantir a rotação.
- **Quem aprova**: o agente QA dá a nota e propõe; **a aprovação final do piloto é do usuário**. Três pilotos paralelos só depois dessa aprovação.

## 10c. Decisões do construtor (Claude), registradas

- **Saída**: 1080×1920, **30 fps** final (referência é 60; 30 corta o render pela metade e é padrão do usuário em outras fábricas; reavaliar após o piloto). Preview a 540×960, 15 fps, Eevee com amostragem baixa. Render por plano, com cache, para refazer só o que falhou.
- **Idioma/voz**: pt-BR. Kokoro local (voz pt-BR) como padrão, edge-tts como reserva gratuita; legenda palavra-a-palavra alinhada por faster-whisper (já disponível localmente) sobre o áudio final.
- **Mídia da REF-0001**: já baixada para estudo (yt-dlp, 2026-12-06); será movida para `references/originals/REF-0001/` com sha256; a análise reproduzível parte do arquivo local, sem novo download.
- **Dashboard**: leitura de tudo + escrita mínima (status da fila, aprovação de etapa, tags de asset) passando pelo mesmo módulo de catálogo da CLI, nunca SQL próprio.
- **Skills**: fonte em `skills/`; `pz skills sync` copia para `.claude/skills/` e `.agents/skills/` (cópia, não symlink, para portabilidade entre ferramentas).
- **Ferramentas**: venv do projeto via `uv` (Python 3.12) com numpy, opencv-python-headless, pillow, imageio-ffmpeg, pytest — todas gratuitas.

## 11. O que fica para o construtor

Esquema exato das tabelas, layout visual do dashboard, nomes internos de funções, escolha de detector de cena (ffmpeg `scene` vs PySceneDetect), formato das previews.

## 12. Critério de pronto desta rodada

Ferramentas rodam e têm testes passando; REF-0001 analisada com evidências; catálogo com os assets/movimentos/estilo criados; dashboard abre e mostra dados reais; spike de estilo comparado à referência; piloto produzido e avaliado pelo QA — ou bloqueio real registrado. Relatório final com o que existe e o que falta.
