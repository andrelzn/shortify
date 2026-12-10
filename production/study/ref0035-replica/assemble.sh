#!/bin/zsh
# Uso: assemble.sh <frames_dir> <tag>   → out/replica_<tag>.mp4 e out/lado_a_lado_<tag>.mp4
set -e
HERE=${0:A:h}; FR=$1; TAG=$2
PY="/Users/andrel/Documents/Projeto - Videos PAUZINHOS/.venv/bin/python"
REF="/Users/andrel/Documents/Projeto - Videos PAUZINHOS/references/originals/REF-0035/ref.webm"
FONT="/Users/andrel/OpenArt - Shorts Virais/blocky-studio/public/fonts/Poppins-Bold.ttf"
CAP=$FR/../${TAG}_cap
"$PY" "$HERE/captions.py" "$FR" "$CAP" "$FONT"
mkdir -p "$HERE/out"
# gradação REF-0035: curva S limpa, desaturação seletiva de laranja (lama terracota-rosada),
# céu azul-cerúleo, sombras lavanda-azuladas, altas luzes cremosas, bloom só nos brilhos e vinheta sutil
ffmpeg -loglevel error -y -framerate 30 -i "$CAP/f_%04d.png" -filter_complex \
 "[0:v]format=gbrp,curves=all='0/0 0.26/0.17 0.54/0.53 0.76/0.87 1/1',selectivecolor=correction_method=relative:reds='0.14 0.00 -0.10 0.06':yellows='0.06 0.00 -0.06 0.02':blues='0.06 -0.04 -0.10 -0.02',colorbalance=rs=0.025:gs=-0.025:bs=0.065:rm=0.005:gm=-0.012:bm=0.028:rh=0.018:gh=0.012:bh=0.00,split[a][b];[b]curves=all='0/0 0.68/0 0.86/0.25 1/0.75',gblur=sigma=14[g];[a][g]blend=all_mode=screen:all_opacity=0.22,format=rgb24,vignette=PI/14,scale=out_color_matrix=bt709:out_range=tv,format=yuv420p[v]" \
 -map "[v]" -c:v libx264 -pix_fmt yuv420p -colorspace bt709 -color_primaries bt709 -color_trc bt709 -crf 18 "$HERE/out/replica_$TAG.mp4"
ffmpeg -loglevel error -y -t 9.8 -i "$REF" -i "$HERE/out/replica_$TAG.mp4" -filter_complex \
 "[0:v]scale=540:960,fps=30[a];[1:v]scale=540:960[b];[a][b]hstack" -an -c:v libx264 -pix_fmt yuv420p -colorspace bt709 -color_primaries bt709 -color_trc bt709 -crf 20 "$HERE/out/lado_a_lado_$TAG.mp4"
echo "ok $TAG"
