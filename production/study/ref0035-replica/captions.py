"""Legenda palavra-a-palavra no estilo da REF-0035 (mesmos instantes; texto reescrito).
python captions.py <frames_dir> <out_dir> <font.ttf>"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

SRC, OUT, FONT = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
OUT.mkdir(parents=True, exist_ok=True)
FPS = 30
# (início em s, texto) — tempos medidos na REF-0035, palavras próprias
CAPS = [(0.0, "A soldier"), (0.4, "chopped"), (0.6, "a trunk"), (1.0, "in no"), (1.1, "man's land,"),
        (2.1, "then swapped"), (2.3, "it for"), (2.8, "a hollow"), (3.1, "copy."),
        (3.7, "Picture this:"), (4.1, "two"), (4.5, "armies dug"), (4.8, "in,"), (5.2, "facing off,"),
        (6.0, "and"), (6.1, "between them"), (6.6, "lies mud"), (7.0, "where"), (7.1, "nothing"),
        (7.6, "survives"), (8.0, "but"), (8.4, "a single"), (8.7, "lifeless"), (9.0, "trunk."),
        (9.5, "And"), (9.6, "whoever")]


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
