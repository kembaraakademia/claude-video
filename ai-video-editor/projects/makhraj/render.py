"""MAKHARIJUL HURUF — merged 16:9 (1920x1080) edit with poster-themed motion graphics.

Pipeline: tight clips (pauses removed by tools/cut_pauses.py) + content.py timeline -> video only.
mix.py adds voice/music/SFX afterwards.

usage:
  python render.py --preview 12.5,80 [--guides]     # QC stills -> ../../export/qc/
  python render.py                                   # full render -> ../../export/_makhraj_video.mp4
"""
import argparse
import math
import multiprocessing as mp
import pathlib
import subprocess
from collections import deque
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import content as K

HERE = pathlib.Path(__file__).parent
ROOT = HERE.parent.parent
FONTS = ROOT / "assets" / "fonts"
ASSETS = HERE / "assets"
TIGHT = HERE / "tight"
EXPORT = ROOT / "export"

W, H, FPS = 1920, 1080, 30
SAFE = (96, 54, W - 96, H - 54)            # YouTube title-safe 90%

# palette taken from the posters
NAVY = (38, 43, 94)
NAVY_D = (24, 27, 62)
CREAM = (248, 238, 224)
PAPER = (252, 246, 236)
GOLD = (201, 162, 74)
GOLD_L = (236, 206, 140)
INK = (34, 36, 58)
WHITE = (255, 255, 255)
CAT = {1: (156, 208, 160), 2: (241, 168, 104), 3: (150, 192, 230), 4: (246, 212, 96), 5: (243, 166, 186)}

F_TITLE = FONTS / "cinzel-latin-900-normal.woff"
F_TITLE7 = FONTS / "cinzel-latin-700-normal.woff"
F_SANS = FONTS / "poppins-latin-500-normal.woff"
F_SANS_SB = FONTS / "poppins-latin-600-normal.woff"
F_SANS_B = FONTS / "poppins-latin-700-normal.woff"
F_SERIF_I = FONTS / "playfair-display-latin-700-italic.woff"
F_AR = FONTS / "noto-naskh-arabic-arabic-700-normal.woff"
F_AR_BIG = FONTS / "amiri-arabic-700-normal.woff"

TL = K.timeline()


# ---------------------------------------------------------------- helpers
def clamp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x


def ease(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


def eout(x):
    x = clamp(x)
    return 1 - (1 - x) ** 3


def back(x, s=1.5):
    x = clamp(x) - 1
    return 1 + (s + 1) * x ** 3 + s * x ** 2


def win(t, a, b, fi=0.35, fo=0.3):
    return 0.0 if t < a or t > b else ease((t - a) / fi) * ease((b - t) / fo)


def is_ar(s):
    return any("؀" <= c <= "ۿ" for c in s)


@lru_cache(None)
def font(p, s):
    return ImageFont.truetype(str(p), s, layout_engine=ImageFont.Layout.RAQM)


def amul(im, a):
    if a >= 0.999:
        return im
    arr = np.asarray(im).copy()
    arr[..., 3] = (arr[..., 3] * a).astype(np.uint8)
    return Image.fromarray(arr, "RGBA")


def paste(cv, im, cx, cy, a=1.0, sc=1.0, rot=0.0):
    if a <= 0.004 or sc <= 0.01:
        return
    if abs(sc - 1) > 1e-3:
        im = im.resize((max(1, round(im.width * sc)), max(1, round(im.height * sc))), Image.BICUBIC)
    if abs(rot) > 0.05:
        im = im.rotate(rot, Image.BICUBIC, expand=True)
    im = amul(im, a)
    x, y = round(cx - im.width / 2), round(cy - im.height / 2)
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + im.width), min(H, y + im.height)
    if x1 > x0 and y1 > y0:
        cv.alpha_composite(im.crop((x0 - x, y0 - y, x1 - x, y1 - y)), (x0, y0))


@lru_cache(None)
def txt(s, fp, size, color, pad=6):
    if is_ar(s) and fp not in (F_AR, F_AR_BIG):
        fp = F_AR
    f = font(fp, size)
    kw = dict(direction="rtl", language="ar") if fp in (F_AR, F_AR_BIG) else {}
    bb = f.getbbox(s, **kw)
    asc, desc = f.getmetrics()
    p = int(size * 0.3) if kw else pad
    im = Image.new("RGBA", (bb[2] - bb[0] + 2 * p, asc + desc + 2 * p), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((p - bb[0], p), s, font=f, fill=color, **kw)
    return im


def shadowed(im, blur=12, alpha=0.45, dy=8, color=(0, 0, 0)):
    pad = blur * 3
    out = Image.new("RGBA", (im.width + 2 * pad, im.height + 2 * pad + dy), (0, 0, 0, 0))
    sh = Image.new("RGBA", im.size, color + (255,))
    sh.putalpha(im.getchannel("A").point(lambda v: int(v * alpha)))
    out.alpha_composite(sh, (pad, pad + dy))
    out = out.filter(ImageFilter.GaussianBlur(blur))
    out.alpha_composite(im, (pad, pad))
    return out


@lru_cache(None)
def sh_txt(s, fp, size, color, blur=8, alpha=0.6):
    return shadowed(txt(s, fp, size, color), blur, alpha, 4)


def rrect(w, h, r, fill, outline=None, width=0):
    s = 2
    im = Image.new("RGBA", (w * s, h * s), (0, 0, 0, 0))
    ImageDraw.Draw(im).rounded_rectangle((0, 0, w * s - 1, h * s - 1), r * s, fill=fill, outline=outline,
                                         width=width * s)
    return im.resize((w, h), Image.LANCZOS)


@lru_cache(None)
def asset(name, w=None, h=None):
    im = Image.open(ASSETS / f"{name}.png").convert("RGBA")
    if w and h:
        sc = min(w / im.width, h / im.height)
        im = im.resize((round(im.width * sc), round(im.height * sc)), Image.LANCZOS)
    elif w:
        im = im.resize((w, round(im.height * w / im.width)), Image.LANCZOS)
    return im


def wrap(s, n):
    out, cur = [], ""
    for w in s.split():
        if cur and len(cur) + 1 + len(w) > n:
            out.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    if cur:
        out.append(cur)
    return out


# ---------------------------------------------------------------- ornaments / backgrounds
def star_pts(cx, cy, r1, r2, n=8, rot=-90):
    return [(cx + (r1 if i % 2 == 0 else r2) * math.cos(math.radians(rot + i * 180 / n)),
             cy + (r1 if i % 2 == 0 else r2) * math.sin(math.radians(rot + i * 180 / n))) for i in range(2 * n)]


@lru_cache(None)
def paper_bg():
    """Cream paper with faint geometric pattern + corner ornaments (poster look)."""
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    r = np.hypot((xx - W / 2) / W, (yy - H / 2) / H)
    base = np.array(PAPER, np.float32)[None, None] * (1 - 0.10 * r[..., None]) + \
        np.array(CREAM, np.float32)[None, None] * 0.10 * r[..., None]
    img = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8)).convert("RGBA")
    pat = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(pat)
    for y in range(-60, H + 120, 120):
        for x in range(-60, W + 120, 120):
            ox = 60 if (y // 120) % 2 else 0
            d.polygon(star_pts(x + ox, y, 30, 13), outline=GOLD + (40,), width=2)
    img.alpha_composite(pat)
    border = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(border)
    d.rectangle((24, 24, W - 25, H - 25), outline=NAVY + (200,), width=4)
    d.rectangle((36, 36, W - 37, H - 37), outline=GOLD + (220,), width=2)
    for cx, cy in [(36, 36), (W - 37, 36), (36, H - 37), (W - 37, H - 37)]:
        d.polygon(star_pts(cx, cy, 22, 9), fill=GOLD + (255,))
    img.alpha_composite(border)
    return img


@lru_cache(None)
def ribbon(s, size=40, fg=WHITE, bg=NAVY, edge=GOLD):
    t = txt(s, F_SERIF_I, size, fg, pad=4)
    w, h = t.width + 90, t.height + 18
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.polygon([(0, h / 2), (22, 0), (w - 22, 0), (w, h / 2), (w - 22, h), (22, h)], fill=bg + (255,),
              outline=edge + (255,))
    d.polygon([(6, h / 2), (25, 5), (w - 25, 5), (w - 6, h / 2), (w - 25, h - 5), (25, h - 5)],
              outline=edge + (160,))
    im.alpha_composite(t, ((w - t.width) // 2, (h - t.height) // 2))
    return im


@lru_cache(None)
def vignette():
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    r = np.hypot((xx - W / 2) / (W * 0.62), (yy - H / 2) / (H * 0.62))
    a = (np.clip(r - 0.55, 0, 1) ** 1.5 * 170).astype(np.uint8)
    bot = (np.clip((yy - H * 0.72) / (H * 0.28), 0, 1) ** 1.6 * 150).astype(np.uint8)    # caption contrast
    arr = np.zeros((H, W, 4), np.uint8)
    arr[..., :3] = NAVY_D
    arr[..., 3] = np.maximum(a, bot)
    return Image.fromarray(arr, "RGBA")


# ---------------------------------------------------------------- video layer
def fit_cover(fr):
    """Scale source frame to fill 1920x1080 (all sources are ~16:9)."""
    w, h = fr.size
    sc = max(W / w, H / h)
    nw, nh = round(w * sc), round(h * sc)
    im = fr.resize((nw, nh), Image.BICUBIC)
    x0, y0 = (nw - W) // 2, (nh - H) // 2
    im = im.crop((x0, y0, x0 + W, y0 + H))
    if sc > 1.6:
        im = im.filter(ImageFilter.UnsharpMask(2, 70, 2))
    return im


@lru_cache(None)
def card_mask(w, h, r):
    return rrect(w, h, r, (255, 255, 255, 255)).getchannel("A")


def video_in_frame(canvas, frame, cx, cy, sc, r=26):
    """Video as a framed card (navy + gold border) at scale sc of full frame."""
    w, h = round(W * sc), round(H * sc)
    im = frame.resize((w, h), Image.BICUBIC).convert("RGBA")
    im.putalpha(card_mask(w, h, r))
    fr = Image.new("RGBA", (w + 24, h + 24), (0, 0, 0, 0))
    d = ImageDraw.Draw(fr)
    d.rounded_rectangle((0, 0, w + 23, h + 23), r + 10, fill=NAVY + (255,))
    d.rounded_rectangle((5, 5, w + 18, h + 18), r + 6, outline=GOLD + (255,), width=3)
    fr.alpha_composite(im, (12, 12))
    paste(canvas, shadowed(fr, 22, 0.35, 14), cx, cy)


# ---------------------------------------------------------------- overlays
def split_amount(t):
    k = 0.0
    for ev in TL["panels"]:
        k = max(k, win(t, ev["t0"], ev["t1"], 0.6, 0.6))
    return k


PANEL_X0, PANEL_X1 = 1100, 1824
PANEL_W = PANEL_X1 - PANEL_X0
PANEL_MAXH = 888


def panel_content(ev, t):
    """Draw a panel's content on a transparent layer; returns (layer, used_height)."""
    pw = PANEL_W
    layer = Image.new("RGBA", (pw, PANEL_MAXH), (0, 0, 0, 0))
    cx = pw / 2
    top = 26
    if ev.get("title"):
        rb = ribbon(ev["title"], 38)
        layer.alpha_composite(rb, (int(cx - rb.width / 2), top))
        top += rb.height + 18
    local = t - ev["t0"]
    kind = ev["kind"]
    y = top
    if kind == "image":
        im = asset(ev["asset"], pw - 60, PANEL_MAXH - top - 40)
        kb = 1.0 + 0.04 * clamp(local / max(1.0, ev["t1"] - ev["t0"]))
        im2 = im.resize((round(im.width * kb), round(im.height * kb)), Image.BICUBIC) if kb > 1.001 else im
        ox = int(cx - im2.width / 2)
        layer.alpha_composite(amul(im2, ease(local / 0.6)), (ox, y))
        if ev.get("dot"):
            fx, fy = ev["dot"]
            dx, dy = ox + fx * im2.width, y + fy * im2.height
            ph_ = (local * 1.4) % 1
            d = ImageDraw.Draw(layer)
            rr = 16 + 40 * ph_
            d.ellipse((dx - rr, dy - rr, dx + rr, dy + rr), outline=(230, 60, 120, int(230 * (1 - ph_))), width=5)
            d.ellipse((dx - 10, dy - 10, dx + 10, dy + 10), fill=(230, 60, 120, 255))
        y += im2.height
    elif kind == "list":
        for (ts, num, name, sub, letters) in ev["items"]:
            row = list_row(num, name, sub, letters, pw - 60)
            if ts is not None and t >= ts:
                p = eout((t - ts) / 0.45)
                layer.alpha_composite(amul(row, p), (int(30 + (1 - p) * 60), y))
            y += row.height + 12
    elif kind == "words":
        n = len(ev["words"])
        cols = min(n, 2)
        cw = (pw - 60 - (cols - 1) * 20) // cols
        for i, (ts, ar, lat, mean) in enumerate(ev["words"]):
            wc = word_card(ar, lat, mean, cw)
            col, row_ = i % cols, i // cols
            wy = top + 10 + row_ * (wc.height - 20)
            if ts is not None and t >= ts:
                p = (t - ts) / 0.45
                sc = 0.8 + 0.2 * back(p, 2)
                w2 = wc.resize((round(wc.width * sc), round(wc.height * sc)), Image.BICUBIC)
                wx = 30 + col * (cw + 20) + cw / 2
                layer.alpha_composite(amul(w2, clamp(p * 2)), (int(wx - w2.width / 2 - 10), int(wy + (wc.height - w2.height) / 2)))
            y = max(y, wy + wc.height)
    elif kind == "points":
        y += 6
        for (ts, s_) in ev["points"]:
            pt = point_row(s_, pw - 70)
            if ts is not None and t >= ts:
                p = eout((t - ts) / 0.4)
                layer.alpha_composite(amul(pt, p), (int(35 + (1 - p) * 50), y))
            y += pt.height + 14
        if ev.get("asset"):
            im = asset(ev["asset"], pw - 80, PANEL_MAXH - y - 30)
            if im.height > 120:
                layer.alpha_composite(amul(im, ease((local - 0.4) / 0.6)), (int(cx - im.width / 2), y + 4))
                y += im.height + 4
    return layer, y + 26


@lru_cache(None)
def panel_height(i):
    ev = TL["panels"][i]
    _, h = panel_content(ev, ev["t1"] - 0.01)
    return min(PANEL_MAXH, max(240, h))


def draw_panel(canvas, t):
    """Right-hand paper panel sized to its content, centred vertically."""
    for i, ev in enumerate(TL["panels"]):
        a = win(t, ev["t0"], ev["t1"], 0.5, 0.4)
        if a <= 0:
            continue
        ph = panel_height(i)
        cx = (PANEL_X0 + PANEL_X1) / 2 + (1 - eout((t - ev["t0"]) / 0.7)) * 120
        cy = H / 2
        card = rrect(PANEL_W, ph, 30, PAPER + (250,), GOLD + (255,), 3)
        paste(canvas, shadowed(card, 20, 0.3, 12), cx, cy, a)
        layer, _ = panel_content(ev, t)
        paste(canvas, layer.crop((0, 0, PANEL_W, ph)), cx, cy, a)


@lru_cache(None)
def list_row(num, name, sub, letters, w):
    h = 104
    im = rrect(w, h, 20, CAT[num] + (255,), NAVY + (90,), 2)
    d = ImageDraw.Draw(im)
    d.ellipse((16, 22, 76, 82), fill=NAVY)
    n = txt(str(num), F_TITLE, 34, WHITE, pad=2)
    im.alpha_composite(n, (46 - n.width // 2, 52 - n.height // 2))
    im.alpha_composite(txt(name, F_SANS_B, 32, INK, pad=2), (94, 10))
    im.alpha_composite(txt(sub, F_SANS, 24, INK, pad=2), (96, 56))
    if letters:
        L = txt(letters, F_AR, 40, NAVY)
        im.alpha_composite(L, (w - L.width - 14, (h - L.height) // 2))
    return im


@lru_cache(None)
def word_card(ar, lat, mean, w):
    h = 210
    im = rrect(w, h, 22, WHITE + (255,), GOLD + (255,), 3)
    A = txt(ar, F_AR, 70, NAVY)
    im.alpha_composite(A, ((w - A.width) // 2, -6))
    L = txt(lat, F_SANS_SB, 28, INK, pad=2)
    im.alpha_composite(L, ((w - L.width) // 2, 128))
    M = txt(mean, F_SANS, 24, (110, 100, 90), pad=2)
    im.alpha_composite(M, ((w - M.width) // 2, 166))
    return shadowed(im, 10, 0.15, 6)


@lru_cache(None)
def point_row(s, w):
    lines = wrap(s, 34)
    ts = [txt(l, F_SANS_SB, 31, INK, pad=2) for l in lines]
    h = 24 + sum(x.height for x in ts)
    im = rrect(w, h, 18, (255, 252, 246, 255), GOLD + (140,), 2)
    d = ImageDraw.Draw(im)
    d.ellipse((16, 16, 52, 52), fill=NAVY)
    d.line([(25, 34), (32, 42), (44, 26)], fill=WHITE, width=4, joint="curve")
    y = 12
    for x in ts:
        im.alpha_composite(x, (66, y))
        y += x.height
    return im


def draw_lower_third(canvas, t):
    for ev in TL["lowers"]:
        a = win(t, ev["t0"], ev["t1"], 0.4, 0.4)
        if a <= 0:
            continue
        p = eout((t - ev["t0"]) / 0.6)
        n = txt(ev["name"], F_SANS_B, 38, WHITE, pad=2)
        r = txt(ev["role"], F_SANS, 26, GOLD_L, pad=2)
        w = max(n.width, r.width) + 70
        im = Image.new("RGBA", (w, 112), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle((0, 0, w - 1, 111), 16, fill=NAVY + (235,))
        d.rectangle((0, 0, 8, 111), fill=GOLD)
        im.alpha_composite(n, (34, 14))
        im.alpha_composite(r, (36, 64))
        x = SAFE[0] + w / 2 - (1 - p) * 80
        paste(canvas, shadowed(im, 12, 0.35, 8), x, 760, a)


def draw_chapter_chip(canvas, t):
    seg = TL["at"](t)
    if seg["kind"] != "clip":
        return
    a = win(t, seg["chap_start"] + 0.4, seg["chap_start"] + 5.5, 0.5, 0.5)
    if a <= 0:
        return
    rb = ribbon(seg["chapter"], 32)
    p = eout((t - seg["chap_start"] - 0.4) / 0.6)
    paste(canvas, rb, SAFE[0] + rb.width / 2 + (1 - p) * -60, SAFE[1] + 40, a)


def draw_badge(canvas, t):
    """Small badge for drill readings (instead of garbled captions)."""
    for ev in TL["badges"]:
        a = win(t, ev["t0"], ev["t1"], 0.3, 0.3)
        if a <= 0:
            continue
        b = ribbon(ev["text"], 36)
        p = back((t - ev["t0"]) / 0.5)
        paste(canvas, shadowed(b, 10, 0.3, 6), W / 2, 905, a, 0.8 + 0.2 * p)


def draw_captions(canvas, t):
    k = split_amount(t)
    cx = W / 2 + (560 - W / 2) * k
    cy = 965 + (905 - 965) * k
    for g in TL["captions"]:
        if not (g["start"] <= t <= g["end"]):
            continue
        sprites = []
        for (w, ws, we) in g["words"]:
            col = GOLD_L if ws - 0.04 <= t <= we + 0.04 else WHITE
            sprites.append((txt(w, F_SANS_SB, 40, col, pad=3), ws))
        sp = 11
        total = sum(sp_.width for sp_, _ in sprites) + sp * (len(sprites) - 1)
        ph = sprites[0][0].height + 16
        a = ease((t - g["start"]) / 0.12) * ease((g["end"] - t) / 0.12)
        pill = rrect(int(total + 48), ph, ph // 2, NAVY_D + (205,))
        paste(canvas, pill, cx, cy, a)
        x = cx - total / 2
        for s_, ws in sprites:
            paste(canvas, s_, x + s_.width / 2, cy, a * (1.0 if t >= ws - 0.05 else 0.4))
            x += s_.width + sp


# ---------------------------------------------------------------- interstitials
def draw_title(canvas, t, seg):
    """Intro / chapter cards / outro on the paper background."""
    a = win(t, seg["start"], seg["end"], 0.45, 0.45)
    local = t - seg["start"]
    k = seg["card"]
    cx = W / 2
    if k.get("kicker"):
        paste(canvas, txt(k["kicker"], F_SANS_SB, 30, GOLD, pad=2), cx, 250, a * ease(local / 0.5))
    if k.get("letters"):                    # big letters, drawn in one after another
        letters = k["letters"]
        n = len(letters)
        for i, (ch, name) in enumerate(letters):
            p = (local - 0.25 - 0.35 * i) / 0.6
            if p <= 0:
                continue
            lx = cx + (i - (n - 1) / 2) * 470
            box = letter_box(ch, name)
            paste(canvas, shadowed(box, 16, 0.25, 10), lx, 560, a * clamp(p * 1.6), 0.85 + 0.15 * back(p, 1.8))
        if k.get("title"):
            tt = txt(k["title"], F_TITLE, 58, NAVY)
            paste(canvas, tt, cx, 880, a * ease((local - 0.9) / 0.5))
    else:
        tt = txt(k["title"], F_TITLE, k.get("size", 104), NAVY)
        p = eout((local - 0.15) / 0.8)
        paste(canvas, tt, cx, 470, a * clamp(p * 1.5), 1.06 - 0.06 * p)
        lw = 760 * eout((local - 0.4) / 0.8)
        if lw > 4:
            d = ImageDraw.Draw(canvas)
            d.rectangle((cx - lw / 2, 552, cx + lw / 2, 556), fill=GOLD + (int(255 * a),))
            d.polygon(star_pts(cx, 554, 16, 7), fill=GOLD + (int(255 * a),))
        if k.get("sub"):
            paste(canvas, txt(k["sub"], F_SERIF_I, 46, INK), cx, 630, a * ease((local - 0.6) / 0.5))
        if k.get("asset"):
            im = asset(k["asset"], 900, 330)
            paste(canvas, im, cx, 860, a * ease((local - 0.9) / 0.6), 0.96 + 0.04 * eout((local - 0.9) / 1.5))


@lru_cache(None)
def glyph(ch, size, color):
    """Arabic letter cropped to its real ink bounds (Amiri has very tall line metrics)."""
    f = font(F_AR_BIG, size)
    im = Image.new("RGBA", (size * 3, size * 3), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((size, size // 2), ch, font=f, fill=color, direction="rtl", language="ar")
    return im.crop(im.getbbox())


@lru_cache(None)
def letter_box(ch, name):
    w, h = 400, 470
    im = rrect(w, h, 60, WHITE + (255,), GOLD + (255,), 4)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((12, 12, w - 13, h - 13), 50, outline=GOLD + (120,), width=2)
    L = glyph(ch, 230, NAVY)
    sc = min(250 / L.height, 290 / L.width)            # every letter fills the box the same way
    L = L.resize((round(L.width * sc), round(L.height * sc)), Image.LANCZOS)
    im.alpha_composite(L, ((w - L.width) // 2, max(20, (h - 110 - L.height) // 2 + 10)))
    rb = ribbon(name, 34)
    im.alpha_composite(rb, ((w - rb.width) // 2, h - rb.height - 30))
    return im


# ---------------------------------------------------------------- frame
def render(t, frame, guides=False):
    seg = TL["at"](t)
    if seg["kind"] == "clip":
        vid = fit_cover(frame)
        k = split_amount(t)
        if k > 0.001:
            canvas = paper_bg().copy()
            sc = 1 - 0.47 * k
            cx = W / 2 + (560 - W / 2) * k
            if k > 0.999:
                video_in_frame(canvas, vid, cx, H / 2, sc)
            else:
                full = vid.convert("RGBA")
                full.alpha_composite(vignette())
                canvas.alpha_composite(amul(full, 1 - ease(k * 1.6)))
                video_in_frame(canvas, vid, cx, H / 2, sc) if k > 0.05 else None
        else:
            canvas = vid.convert("RGBA")
            canvas.alpha_composite(vignette())
        draw_panel(canvas, t)
        draw_chapter_chip(canvas, t)
        draw_lower_third(canvas, t)
        draw_badge(canvas, t)
        draw_captions(canvas, t)
    else:
        canvas = paper_bg().copy()
        draw_title(canvas, t, seg)
    # light leak flash on cuts between clips
    for tc in TL["cuts"]:
        k = 1 - abs(t - tc) / 0.2
        if k > 0:
            canvas.alpha_composite(Image.new("RGBA", (W, H), (255, 244, 220, int(110 * k * k))))
    if t < 0.5:
        canvas.alpha_composite(Image.new("RGBA", (W, H), (0, 0, 0, int(255 * (1 - t / 0.5)))))
    if t > TL["duration"] - 0.8:
        canvas.alpha_composite(Image.new("RGBA", (W, H), (0, 0, 0, int(255 * clamp((t - TL["duration"] + 0.8) / 0.8)))))
    if guides:
        d = ImageDraw.Draw(canvas)
        d.rectangle(SAFE, outline=(0, 255, 0, 255), width=3)
    return canvas.convert("RGB")


# ---------------------------------------------------------------- driver
def decode(path, inp=0.0, dur=None):
    w, h = K.size_of(path)
    cmd = ["ffmpeg", "-v", "error", "-ss", f"{inp:.3f}", "-i", str(path)]
    if dur:
        cmd += ["-t", f"{dur:.3f}"]
    p = subprocess.Popen(cmd + ["-vf", f"fps={FPS},format=rgb24", "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
    n = w * h * 3
    while True:
        b = p.stdout.read(n)
        if len(b) < n:
            break
        yield (w, h, b)
    p.wait()


def still(path, t):
    w, h = K.size_of(path)
    for back_off in (0, 0.1, 0.3, 0.6):          # near a clip's end there may be no frame at t
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0, t - back_off):.3f}", "-i", str(path),
                              "-frames:v", "1", "-vf", "format=rgb24", "-f", "rawvideo", "-"], capture_output=True).stdout
        if len(raw) >= w * h * 3:
            return (w, h, raw[: w * h * 3])
    raise RuntimeError(f"no frame at {t} in {path}")


def jobs():
    n_total = int(round(TL["duration"] * FPS))
    cur, gen, last = None, None, None
    for n in range(n_total):
        t = n / FPS
        seg = TL["at"](t)
        if seg["kind"] == "clip":
            if cur is not seg:
                cur, gen = seg, decode(seg["path"], seg["inp"], seg["dur"] + 0.5)
            fr = next(gen, None) or last
            last = fr
            yield t, fr
        else:
            yield t, None


def _img(fr):
    if fr is None:
        return None
    w, h, b = fr
    return Image.frombuffer("RGB", (w, h), b)


def _work(job):
    t, fr = job
    return render(t, _img(fr)).tobytes()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--preview", default="")
    ap.add_argument("--guides", action="store_true")
    ap.add_argument("--workers", type=int, default=3)
    a = ap.parse_args()
    EXPORT.mkdir(exist_ok=True)
    if a.preview:
        (EXPORT / "qc").mkdir(exist_ok=True)
        for ts in a.preview.split(","):
            t = float(ts)
            seg = TL["at"](t)
            fr = still(seg["path"], seg["inp"] + t - seg["start"]) if seg["kind"] == "clip" else None
            render(t, _img(fr), a.guides).save(EXPORT / "qc" / f"makhraj_{t:06.1f}.jpg", quality=88)
            print("still", t, seg["kind"], seg.get("chapter", ""))
        return
    out = EXPORT / "_makhraj_video.mp4"
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                            "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "19",
                            "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)], stdin=subprocess.PIPE)
    with mp.Pool(a.workers) as pool:
        pend, i = deque(), 0
        for job in jobs():
            pend.append(pool.apply_async(_work, (job,)))
            while len(pend) > a.workers * 3:
                enc.stdin.write(pend.popleft().get())
                i += 1
                if i % 900 == 0:
                    print(f"frame {i} t={i / FPS:.0f}s / {TL['duration']:.0f}s", flush=True)
        while pend:
            enc.stdin.write(pend.popleft().get())
    enc.stdin.close()
    enc.wait()
    print("done", out)


if __name__ == "__main__":
    main()
