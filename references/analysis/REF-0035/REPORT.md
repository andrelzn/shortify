# REF-0035 — "The Strangest Tree of World War I" (Ricks Clips)

Coleta 2026-12-10 · Agente 04 (Claude) · Fonte: `references/originals/REF-0035/ref.webm` (checkout principal) · foco: **câmera e posicionamento**

## Cobertura real
- Vídeo 66,7 s · 1080×1920 · **30 fps** → resolução temporal máxima = 1 quadro a cada 0,033 s (análise "a cada 0,01 s" é impossível: não existem quadros entre esses). **Medidos 100% dos 2.000 quadros.**
- Por quadro (`camera_frames.json`): transformação afim da câmera (s = escala/dolly, tx/ty = pan em % do quadro, rot = roll em graus), fração de pontos rastreados (`inl`), salto de histograma (`hd`). Script: `tools/cam.py`.
- Planos (`shotlist_camera.json`, `tools/shots2.py`): 21 segmentos detectados, duração média 3,1 s, com curva de velocidade em 5 fatias e easing.
- Olhado pelo modelo: `shots_sheet.jpg` (início/meio/fim de cada segmento), `trans_crane_3.6s.jpg` e `trans_fusao_12.3s.jpg` (10 fps).
- **Limitações**: a detecção perde cortes dentro de fusões e entre cenas de mesma paleta. Pela folha, há ~30–35 planos reais (≈ 1 a cada 2 s), não 21. Órbitas 3D com paralaxe inflam o "zoom %": trate como intensidade, não valor literal. Áudio não analisado aqui (ver `analysis.json` no checkout principal: 228 ppm).

## Achados de câmera (o "segredo")
1. **Movimento grande e curto + deriva lenta.** Padrão dominante: ~0,8–1,2 s de movimento forte (grua, recuo ou órbita) com **ease-out**, seguido de quase parada com micro-push. Ex.: 3,6–4,8 s, close da árvore + soldado → grua subindo e recuando até o plano geral da terra de ninguém, depois push lentíssimo até o corte (5,87 s).
2. **Nunca parado**: a velocidade dentro de um plano nunca chega a zero (deriva de 0,1–0,3 %/quadro).
3. **Transições**: mistura de corte seco (~40%) e **fusão curta de 0,1–0,3 s** (~60%, campo `transicao_s`). A fusão usa cenas com horizonte e paleta parecidos, então parece contínua.
4. **Motion blur forte** nos movimentos rápidos (quadros borrados em 0,6 s, 6,3 s, 7,8 s). Isso é o que deixa "liso" e cinematográfico.
5. **Variedade de lente/enquadramento** a cada plano:
   - plano geral alto (estabelece mundo) → plano médio dos soldados na altura do olho → **close extremo de objeto** (casca da árvore 22,9 s, buraco 49,5 s) → **close extremo de rosto** (olho do sniper 41,5 s).
   - **POV / através de abertura** (vista de dentro da árvore oca, 37–39 s; janela 27 s).
   - **Câmera-projétil** (43,0–43,7 s): segue a bala rente à lama, com borrão e linhas de velocidade.
   - **Loop de ação repetido** (12,6–15,8 s): o mesmo movimento do canhão disparando, repetido ~3× no ritmo da fala para ilustrar "todas as noites".
6. **Montagem rápida no clímax** (39,3–43,8 s): 8 planos em 4,5 s (0,3–0,8 s cada), com flash do disparo, rachaduras na tela e tremor (jitter até 25, contra 0,5–2 no normal).
7. **Luz como narrativa**: dia azul → noite tempestuosa azul-escura com lampiões → pôr do sol dourado. Cada bloco da história tem a sua hora do dia.
8. **Fecho**: recuo grande revelando o campo de batalha (62–65 s) + personagem gritando em close (66 s).

## Identidade visual
Cenário 3D estilizado (texturas pintadas, nuvens volumétricas cartunescas, lama com reflexo especular) + personagens 2D (cabeça branca redonda, olhos-ponto, capacete, corpo de palito/uniforme simples) com leve sombreamento, sempre de frente para a câmera. Legenda de 1–2 palavras, branca com contorno, centro da tela.

## Receita replicável (Blender, estilo `pauzinhos-2d-em-3d`)
| Preset | Duração | Movimento | Curva |
|---|---|---|---|
| `crane_reveal` | 1,0 s + hold | sobe 3–6 m e recua, tilt para baixo | Bezier ease-out forte (handle de entrada ~70%) |
| `drift_push` | 2–4 s | dolly-in 3–8% da distância | linear com ease-in-out suave |
| `orbit_subject` | 2–3 s | órbita 15–30° em volta do objeto-tema | ease-in-out |
| `macro_detail` | 1–2 s | lente 85–135 mm, dolly lateral a 20–40 cm do objeto, DoF raso | linear |
| `pov_aperture` | 1,5–2 s | câmera atrás de moldura (buraco/janela) com primeiro plano escuro | ease-out |
| `projectile_follow` | 0,5–0,8 s | câmera parentada ao objeto voando, rente ao chão, lente 18–24 mm | linear + motion blur alto |
| `impact_shake` | 0,2–0,4 s | ruído de posição/rotação, amplitude alta, decai | noise modifier com fade-out |
| `action_loop` | 0,8–1 s × 3 | mesmo movimento repetido no ritmo da fala | ciclo |

Regras globais: motion blur ligado (shutter 0,5); trocar de plano a cada ~2 s (0,3–0,8 s no clímax); ~60% das trocas com fusão de 4–8 quadros; nunca dois planos seguidos com a mesma escala de enquadramento; personagem 2D sempre em *track-to* para a câmera.

## Aprendizados (nível `hipotese` até ≥3 refs)
- Movimento forte curto com ease-out + deriva lenta = assinatura de câmera do Ricks Clips.
- Fusões curtas (≈0,2 s) entre cenas de horizonte parecido no lugar de corte seco.
- Close extremo de objeto e câmera-projétil como "recompensa visual" a cada ~10 s.
