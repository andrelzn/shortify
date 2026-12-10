"""Legenda palavra-a-palavra no estilo da referência (mesmos instantes; texto reescrito).
python captions.py <frames_dir> <out_dir> <font.ttf>"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

SRC, OUT, FONT = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
OUT.mkdir(parents=True, exist_ok=True)
FPS = 30
# (início em s, texto) — tempos medidos na referência, PALAVRAS PRÓPRIAS (nunca copiar a narração)
CAPS = []


def cap_at(t):
    cur = ""
    for t0, txt in CAPS:
        if t >= t0: cur = txt
    return cur


for p in sorted(SRC.glob("f_*.png")):
    fr = int(p.stem[2:]); im = Image.open(p).convert("RGB")
    W, H = im.size; d = ImageDraw.Draw(im)
    font = ImageFont.truetype(FONT, int(W * 0.064))
    txt = cap_at(fr / FPS)
    if txt:
        d.text((W / 2, H * 0.705), txt, font=font, fill="white", anchor="mm",
               stroke_width=max(2, int(W * 0.0065)), stroke_fill="black")
    im.save(OUT / p.name)
print("ok")
