# Ferramentas de réplica (estudo 2D-em-3D)

Automatiza o que antes pedia intervenção humana: enquadramento, checagens técnicas, render incremental,
ciclo de rodadas, commit e nota no cofre. O crítico com IA só avalia o que precisa de olho.

## Começar uma réplica nova

```bash
python production/tools/replica/new_replica.py REF-0040 --url <link do short> --dur 12
```

Ele baixa a referência (se faltar), mede quadro a quadro, acha os cortes e monta a folha dos planos. Também cria
`production/study/ref0040-replica/` com `scene.py` (modelo), `camera_keys.json` (um par de chaves por plano),
`replica.json`, `assemble.sh`, `captions.py` e fontes.

## Ciclo de rodadas (o agente repete até aprovar)

```bash
python production/tools/replica/replica_loop.py run production/study/ref0040-replica --tag v1 --solve
```

| Etapa | Ferramenta | Faz |
|---|---|---|
| medir | `measure_video.py` | horizonte, cor, nitidez e detalhe por quadro da referência (`measure/ref.json`) |
| enquadrar | `frame_solver.py` (Blender) | mede o horizonte visível da cena por raios; `--solve` corrige a inclinação de cada chave em `camera_keys.json` (não mexe em chaves com movimento rápido na ref, nem nas marcadas com `"lock_tilt": true`) |
| lint | `scene_lint.py` | acha alvo de constraint vazio, textura sem arquivo, sombra sem personagem, visibilidade animada que nunca aparece ou nunca some |
| render | `render_driver.py` | cache por quadro: só renderiza o que mudou (`cache/`) |
| montar | `assemble.sh` | legendas, gradação em RGB, lado a lado |
| QC | `qc_checks.py` | reprova sozinho: cor por plano, quadro vazio, piscada, borrão, horizonte e lint |
| pacote | `out/critico_<tag>.md` | instruções do crítico com as falhas do QC e as correções da rodada anterior |

Depois de cada `run`:

1. O agente chama o crítico (no Claude, o agente `pz-09-qualidade`) com `out/critico_<tag>.md`. O crítico grava `measure/critico_<tag>.json` com as notas e as correções.
2. Os especialistas aplicam as correções em paralelo, cada um nos seus arquivos: câmera e animação ficam com `pz-06`; personagens e cenário, com `pz-05`.
3. Rodar `run` de novo com a próxima tag. O cache reaproveita os quadros que não mudaram.
4. Quando o QC e o crítico aprovarem (média ≥ 8 e nenhuma nota < 7):

```bash
python production/tools/replica/replica_loop.py finalize <pasta> --tag v7 --critic <pasta>/measure/critico_v7.json --commit --note
```

O `finalize` registra a rodada, faz o commit da pasta da réplica e das ferramentas e escreve a nota em
`Compartilhada/Vídeos Pauzinhos/18_DIARIO_DAS_IAS/`. Para ver o histórico: `replica_loop.py status <pasta>`.

## Regras para o scene.py

- Toda aleatoriedade passa por `random.Random(semente)`.
- Não use `mathutils.noise.noise_vector`: no Blender 5.3 ele muda a cada execução, mesmo com `noise.seed_set`. Use `hq._noise_vec`. Era isso que deixava o tronco diferente em todo render e impedia o cache.
- Sprites se chamam `spr_<nome>`. Sombras de contato levam `shadow` no nome.
- Termine com `render_driver.run(argv, OUT)`. É o que dá `--build-only`, `--frame-list` e `--cache` a todas as ferramentas.

## Limites conhecidos

- O detector de horizonte por imagem funciona bem em referências de chão quente (terra, lama, areia). Ele falha em chão escuro ou com água refletindo o céu. Por isso o horizonte da réplica é medido pela cena, nunca pela imagem.
- O crítico com IA não roda de dentro do script, porque não há CLI do Claude nesta máquina. O `run` prepara tudo e o agente da sessão chama o crítico.
