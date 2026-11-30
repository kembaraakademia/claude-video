"""Crop the poster materials (raw_footage/ain_alyaa/BAHAN_*.jpg) into reusable panels -> assets/*.png.

usage: python assets.py
"""
import pathlib

from PIL import Image

HERE = pathlib.Path(__file__).parent
SRC = HERE.parent.parent / "raw_footage" / "ain_alyaa"
OUT = HERE / "assets"

ROWS = dict(letter=(0.10, 0.25), makhraj=(0.253, 0.49), sebutan=(0.485, 0.655), contoh=(0.66, 0.80),
            tips=(0.805, 0.955))
COLS = dict(L=(0.033, 0.495), R=(0.517, 0.972))


def main():
    OUT.mkdir(exist_ok=True)
    for poster, names in [("BAHAN_hamzah_ha.jpg", dict(L="ha", R="hamzah")),
                          ("BAHAN_dad_zha.jpg", dict(L="zha", R="dad"))]:
        im = Image.open(SRC / poster).convert("RGB")
        w, h = im.size
        for c, (x0, x1) in COLS.items():
            for r, (y0, y1) in ROWS.items():
                im.crop((int(x0 * w), int(y0 * h), int(x1 * w), int(y1 * h))).save(OUT / f"{names[c]}_{r}.png")
        im.save(OUT / poster.replace("BAHAN_", "poster_").replace(".jpg", ".png"))
    im = Image.open(SRC / "BAHAN_PENGENALAN.jpg").convert("RGB")
    w, h = im.size
    im.crop((0, int(0.13 * h), w, int(0.53 * h))).save(OUT / "intro_diagram.png")
    im.crop((int(0.03 * w), int(0.54 * h), int(0.97 * w), int(0.98 * h))).save(OUT / "intro_categories.png")
    im.save(OUT / "intro_full.png")
    print("assets ->", OUT)


if __name__ == "__main__":
    main()
