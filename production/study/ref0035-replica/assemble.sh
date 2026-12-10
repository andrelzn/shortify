#!/bin/zsh
# Uso: assemble.sh <frames_dir> <tag>   → out/replica_<tag>.mp4 e out/lado_a_lado_<tag>.mp4
# Variáveis opcionais: PZ_PY (python com Pillow), PZ_REF (vídeo de referência), PZ_DUR (duração do lado a lado).
set -e
HERE=${0:A:h}; FR=${1:A}; TAG=$2
[[ -d "$FR" && -n "$TAG" ]] || { echo "uso: assemble.sh <frames_dir> <tag>" >&2; exit 2; }
# raiz do checkout principal (vale também dentro de um worktree): é lá que ficam .venv e references/originals
MAIN=${$(git -C "$HERE" rev-parse --path-format=absolute --git-common-dir):h}
PY=${PZ_PY:-$MAIN/.venv/bin/python}; [[ -x "$PY" ]] || PY=python3
REF=${PZ_REF:-$MAIN/references/originals/REF-0035/ref.webm}
FONT="$HERE/fonts/Poppins-Bold.ttf"

# a sequência precisa ser contínua (f_0000, f_0001, …): um render com --step deixa buracos e o ffmpeg pararia no 1º
FRAMES=("$FR"/f_*.png(N)); N=${#FRAMES}
(( N > 0 )) || { echo "nenhum quadro f_*.png em $FR" >&2; exit 1; }
FIRST=${${FRAMES[1]:t:r}#f_}; LAST=${${FRAMES[-1]:t:r}#f_}
(( 10#$LAST - 10#$FIRST + 1 == N )) || { echo "quadros não contínuos em $FR ($N arquivos, $FIRST…$LAST): renderize sem --step" >&2; exit 1; }

CAP=$FR/../${TAG}_cap
rm -rf "$CAP"                                    # nunca reaproveitar legendas de uma montagem anterior
"$PY" "$HERE/captions.py" "$FR" "$CAP" "$FONT"
mkdir -p "$HERE/out"
# gradação REF-0035: curva S limpa, desaturação seletiva de laranja (lama terracota-rosada),
# céu azul-cerúleo, sombras lavanda-azuladas, altas luzes cremosas, bloom só nos brilhos e vinheta sutil.
# Tudo em RGB (gbrp): blend/vinheta em YUV somam croma e geram cast magenta.
ffmpeg -loglevel error -y -framerate 30 -start_number $((10#$FIRST)) -i "$CAP/f_%04d.png" -filter_complex \
 "[0:v]format=gbrp,curves=all='0/0 0.26/0.17 0.54/0.53 0.76/0.87 1/1',selectivecolor=correction_method=relative:reds='0.14 0.00 -0.10 0.06':yellows='0.06 0.00 -0.06 0.02':blues='0.06 -0.04 -0.10 -0.02',colorbalance=rs=0.025:gs=-0.025:bs=0.065:rm=0.005:gm=-0.012:bm=0.028:rh=0.018:gh=0.012:bh=0.00,split[a][b];[b]curves=all='0/0 0.68/0 0.86/0.25 1/0.75',gblur=sigma=14[g];[a][g]blend=all_mode=screen:all_opacity=0.22,format=rgb24,vignette=PI/14,scale=out_color_matrix=bt709:out_range=tv,format=yuv420p[v]" \
 -map "[v]" -c:v libx264 -pix_fmt yuv420p -colorspace bt709 -color_primaries bt709 -color_trc bt709 -crf 18 "$HERE/out/replica_$TAG.mp4"
if [[ -f "$REF" ]]; then
  ffmpeg -loglevel error -y -t ${PZ_DUR:-9.8} -i "$REF" -i "$HERE/out/replica_$TAG.mp4" -filter_complex \
   "[0:v]scale=540:960,fps=30[a];[1:v]scale=540:960[b];[a][b]hstack" -an -c:v libx264 -pix_fmt yuv420p -colorspace bt709 -color_primaries bt709 -color_trc bt709 -crf 20 "$HERE/out/lado_a_lado_$TAG.mp4"
else
  echo "aviso: referência não encontrada ($REF); lado a lado não gerado" >&2
fi
echo "ok $TAG"
