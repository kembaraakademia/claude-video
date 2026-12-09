"""TERJAH I'RAB — vertical (1080x1920) motion-graphic edit, TikTok/IG safe zones.

Style cue: reference/terjah_beradab_rujukan.mp4 (tilted bold yellow title that stays on top, short punchy
captions with a yellow keyword). Here pushed further: Arabic i'rab "chips" that pop in exactly when each
term is spoken, أَحْسَنْتِ bursts, and a recap card. Only words actually spoken are shown.

usage:
  python edit.py timeline
  python edit.py preview 3.5,10,20     # QC stills (output time) -> export/qc/
  python edit.py render                # -> export/terjah_irab.mp4 (+ _tanpa_muzik)
"""
import math
import pathlib
import subprocess
import sys
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = pathlib.Path(__file__).parent
ROOT = HERE.parent.parent
RAW = ROOT / "raw_footage" / "terjah_irab" / "irab_raw.mp4"
EXPORT = ROOT / "export"
FONTS = ROOT / "assets" / "fonts"
W, H, FPS = 1080, 1920, 30
CX = 500                                   # content centre (TikTok: right 150 px UI, left 60 px)

F_TITLE = FONTS / "lilita-one-latin-400-normal.woff"
F_CAP = FONTS / "lilita-one-latin-400-normal.woff"
F_AR_BIG = FONTS / "lalezar-arabic-400-normal.woff"
F_AR_CHIP = FONTS / "reem-kufi-arabic-700-normal.woff"
F_RUQAA = FONTS / "aref-ruqaa-arabic-700-normal.woff"

YEL = (255, 212, 0)
PURP = (43, 10, 61)
MAG = (196, 32, 120)
WHITE = (255, 255, 255)

# ---------------------------------------------------------------- edit decision list (source seconds)
KEEP = [(0.50, 6.60), (8.70, 18.10), (21.75, 37.55), (40.45, 67.20)]
OUTRO = 4.2


def to_out(ts):
    """source time -> output time"""
    o = 0.0
    for a, b in KEEP:
        if ts < a:
            return o
        if ts <= b:
            return o + ts - a
        o += b - a
    return o


BODY = sum(b - a for a, b in KEEP)
TOTAL = BODY + OUTRO
CUTS = [to_out(a) for a, _ in KEEP[1:]]

# Malay captions (source times); *word* = yellow keyword
CAPS = [
    (0.90, 1.88, "ASSALAMUALAIKUM *SEMUA*"),
    (1.90, 2.98, "HARI INI KITA *AKAN*"),
    (4.40, 5.90, "JOM *BERSAMA-SAMA!*"),
    (9.00, 10.60, "TENTUKAN *I'RAB* PERKATAAN"),
    (11.88, 13.62, "DARI *AYAT*"),
    (14.82, 16.65, "CUBA *I'RAB* PERKATAAN"),
    (27.45, 28.70, "*MANAKALA*"),
    (40.70, 42.62, "TENTUKAN *I'RAB* PERKATAAN"),
    (43.70, 44.95, "DARI *AYAT*"),
    (45.86, 47.10, "APA *I'RAB* BAGI"),
]
TITLE_SLAM = 2.98          # "...terjah I'rab"
TITLE_FLY = 4.25

QUESTIONS = [  # badge, sentence card (words right->left), card on/off, word highlight times
    dict(n=1, badge=8.70, card=(13.68, 18.10), words=["هٰذِهِ", "سَيَّارَةٌ"], hl=[(16.70, 0), (17.20, 1)]),
    dict(n=2, badge=40.45, card=(44.98, 48.30), words=["أَنَا", "طَالِبٌ"], hl=[(47.16, 0), (47.72, 1)]),
]
# answer panels: header word, chips (text, time, is_role), panel on/off
PANELS = [
    dict(word="هٰذِهِ", on=21.80, off=27.40, chips=[
        ("اِسْمُ إِشَارَةٍ", 22.30, False), ("مَبْنِيٌّ عَلَى الْكَسْرِ", 23.74, False),
        ("فِي مَحَلِّ رَفْعٍ", 24.98, False), ("مُبْتَدَأٌ", 26.28, True)]),
    dict(word="سَيَّارَةٌ", on=28.10, off=36.00, chips=[
        ("خَبَرٌ", 28.82, True), ("مَرْفُوعٌ", 30.08, False), ("وَعَلَامَةُ رَفْعِهِ", 30.60, False),
        ("الضَّمَّةُ الظَّاهِرَةُ", 31.82, False), ("عَلَى آخِرِهِ", 33.40, False),
        ("لِأَنَّهُ اسْمٌ مُفْرَدٌ", 34.58, False)]),
    dict(word="أَنَا", on=48.35, off=55.95, chips=[
        ("ضَمِيرٌ مُنْفَصِلٌ", 50.30, False), ("مَبْنِيٌّ عَلَى السُّكُونِ", 52.32, False),
        ("فِي مَحَلِّ رَفْعٍ", 54.02, False), ("مُبْتَدَأٌ", 55.52, True)]),
    dict(word="طَالِبٌ", on=56.00, off=65.30, chips=[
        ("خَبَرٌ", 58.08, True), ("مَرْفُوعٌ", 59.66, False), ("وَعَلَامَةُ رَفْعِهِ", 60.12, False),
        ("الضَّمَّةُ الظَّاهِرَةُ", 61.20, False), ("عَلَى آخِرِهِ", 62.60, False),
        ("لِأَنَّهُ اسْمٌ مُفْرَدٌ", 63.52, False)]),
]
AHSANT = [36.08, 65.38]    # host: أَحْسَنْتِ


# ---------------------------------------------------------------- helpers
def clamp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x


def ease(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


def eout(x):
    x = clamp(x)
    return 1 - (1 - x) ** 3


def eback(x, s=2.2):
    x = clamp(x) - 1
    return 1 + x * x * ((s + 1) * x + s)


@lru_cache(None)
def font(p, s):
    return ImageFont.truetype(str(p), s)


def is_ar(s):
    return any("؀" <= c <= "ۿ" for c in s)


@lru_cache(None)
def text(s, fp, size, fill, stroke=0, sfill=PURP):
    f = font(fp, size)
    kw = dict(direction="rtl", language="ar") if is_ar(s) else {}
    bb = ImageDraw.Draw(Image.new("L", (1, 1))).textbbox((0, 0), s, font=f, stroke_width=stroke, **kw)
    pad = 12
    im = Image.new("RGBA", (bb[2] - bb[0] + 2 * pad, bb[3] - bb[1] + 2 * pad), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((pad - bb[0], pad - bb[1]), s, font=f, fill=fill, stroke_width=stroke,
                            stroke_fill=sfill, **kw)
    return im


def drop(im, blur=10, a=0.55, dy=8, dx=0):
    pad = blur * 3
    out = Image.new("RGBA", (im.width + 2 * pad + abs(dx), im.height + 2 * pad + dy), (0, 0, 0, 0))
    sh = Image.new("RGBA", im.size, (0, 0, 0, 255))
    sh.putalpha(im.getchannel("A").point(lambda v: int(v * a)))
    out.alpha_composite(sh, (pad + max(0, dx), pad + dy))
    out = out.filter(ImageFilter.GaussianBlur(blur))
    out.alpha_composite(im, (pad, pad))
    return out


def extrude(im, depth=9, col=PURP):
    """chunky 3D block shadow (down-right)"""
    a = im.getchannel("A")
    out = Image.new("RGBA", (im.width + depth, im.height + depth), (0, 0, 0, 0))
    solid = Image.new("RGBA", im.size, col + (255,))
    solid.putalpha(a)
    for k in range(depth, 0, -1):
        out.alpha_composite(solid, (k, k))
    out.alpha_composite(im, (0, 0))
    return out


def fade(im, a):
    if a >= 1:
        return im
    im = im.copy()
    im.putalpha(im.getchannel("A").point(lambda v: int(v * max(0, a))))
    return im


def put(cv, im, cx, cy, scale=1.0, alpha=1.0, rot=0.0):
    """composite sprite centred at (cx, cy)"""
    if alpha <= 0.01 or scale <= 0.01:
        return
    if rot:
        im = im.rotate(rot, Image.BICUBIC, expand=True)
    if abs(scale - 1) > 1e-3:
        im = im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))), Image.BICUBIC)
    im = fade(im, alpha)
    cv.alpha_composite(im, (int(cx - im.width / 2), int(cy - im.height / 2))) if (
        0 <= int(cx - im.width / 2) and 0 <= int(cy - im.height / 2)
        and int(cx - im.width / 2) + im.width <= cv.width and int(cy - im.height / 2) + im.height <= cv.height
    ) else _put_clip(cv, im, int(cx - im.width / 2), int(cy - im.height / 2))


def _put_clip(cv, im, x, y):
    tmp = Image.new("RGBA", cv.size, (0, 0, 0, 0))
    tmp.paste(im, (x, y))
    cv.alpha_composite(tmp)


def pill(w, h, fill, border=None, bw=4, r=None):
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(im).rounded_rectangle((0, 0, w - 1, h - 1), r or h // 2, fill=fill,
                                         outline=border, width=bw if border else 0)
    return im


# ---------------------------------------------------------------- sprites
@lru_cache(None)
def title_sprite():
    t1 = extrude(text("TERJAH", F_TITLE, 150, YEL, 8, PURP), 10)
    t2 = extrude(text("I'RAB", F_TITLE, 150, WHITE, 8, PURP), 10)
    ar = text("إِعْرَاب", F_RUQAA, 92, WHITE, 0)
    tag = pill(ar.width + 50, 128, MAG + (255,), YEL, 5, 30)
    tag.alpha_composite(ar, ((tag.width - ar.width) // 2, (tag.height - ar.height) // 2 - 6))
    gap = 26
    row_w = t1.width + gap + t2.width
    im = Image.new("RGBA", (max(row_w, tag.width) + 40, t1.height + tag.height + 10), (0, 0, 0, 0))
    x0 = (im.width - row_w) // 2
    im.alpha_composite(t1, (x0, 0))
    im.alpha_composite(t2, (x0 + t1.width + gap, 0))
    im.alpha_composite(tag.rotate(3, Image.BICUBIC, expand=True), ((im.width - tag.width) // 2 + 40, t1.height - 22))
    return drop(im, 12, 0.6, 10)


@lru_cache(None)
def caption_sprite(s):
    words = s.split()
    parts = [text(w.strip("*"), F_CAP, 86, YEL if w.startswith("*") else WHITE, 9, (20, 6, 28)) for w in words]
    sp = 6
    w = sum(p.width for p in parts) + sp * (len(parts) - 1)
    if w > 860:                                           # two lines if too wide
        k = len(parts) // 2
        a, b = " ".join(words[:k]), " ".join(words[k:])
        A, B = caption_sprite(a), caption_sprite(b)
        im = Image.new("RGBA", (max(A.width, B.width), A.height + B.height - 40), (0, 0, 0, 0))
        im.alpha_composite(A, ((im.width - A.width) // 2, 0))
        im.alpha_composite(B, ((im.width - B.width) // 2, A.height - 40))
        return im
    im = Image.new("RGBA", (w, max(p.height for p in parts)), (0, 0, 0, 0))
    x = 0
    for p in parts:
        im.alpha_composite(p, (x, im.height - p.height))
        x += p.width + sp
    return drop(im, 8, 0.7, 6)


@lru_cache(None)
def badge_sprite(n):
    t = text(f"SOALAN {n}", F_TITLE, 66, PURP, 0)
    b = pill(t.width + 70, 104, YEL + (255,), PURP, 6)
    b.alpha_composite(t, ((b.width - t.width) // 2, (b.height - t.height) // 2 - 2))
    return drop(b.rotate(-4, Image.BICUBIC, expand=True), 8, 0.5, 6)


@lru_cache(None)
def word_sprite(s, col):
    return text(s, F_AR_BIG, 128, col, 7, PURP)


@lru_cache(None)
def card_bg(w, h):
    im = pill(w, h, PURP + (215,), YEL, 6, 46)
    return drop(im, 14, 0.5, 10)


@lru_cache(None)
def chip_sprite(s, role):
    t = text(s, F_AR_CHIP, 54, PURP if role else WHITE, 0)
    fill = YEL + (255,) if role else MAG + (240,)
    b = pill(t.width + 44, 96, fill, WHITE if not role else PURP, 4, 30)
    b.alpha_composite(t, ((b.width - t.width) // 2, (b.height - t.height) // 2 - 4))
    return b


@lru_cache(None)
def ahsant_sprite():
    t = extrude(text("أَحْسَنْتِ", F_AR_BIG, 200, YEL, 10, PURP), 12)
    return drop(t, 16, 0.6, 12)


# ---------------------------------------------------------------- panel layout (fixed per panel)
PANEL_W = 860
CHIP_GAP, ROW_H = 16, 112


@lru_cache(None)
def panel_layout(i):
    p = PANELS[i]
    hdr = word_sprite(p["word"], YEL)
    rows, cur, cw = [], [], 0
    for j, (s, _, role) in enumerate(p["chips"]):
        c = chip_sprite(s, role)
        if cur and cw + CHIP_GAP + c.width > PANEL_W - 60:
            rows.append(cur)
            cur, cw = [], 0
        cur.append(j)
        cw += (CHIP_GAP if len(cur) > 1 else 0) + c.width
    rows.append(cur)
    pos = {}
    y = hdr.height + 18
    for r in rows:                                          # right-to-left, each row centred
        widths = [chip_sprite(*p["chips"][j][::2]).width for j in r]
        tot = sum(widths) + CHIP_GAP * (len(r) - 1)
        x = PANEL_W / 2 + tot / 2
        for j, wj in zip(r, widths):
            pos[j] = (x - wj / 2, y + ROW_H / 2)
            x -= wj + CHIP_GAP
        y += ROW_H
    return hdr, pos, y + 26


PANEL_TOP = 870


def draw_panel(cv, i, ts):
    p = PANELS[i]
    if not (p["on"] - 0.05 <= ts <= p["off"] + 0.3):
        return
    hdr, pos, ph_full = panel_layout(i)
    k_in = eback((ts - p["on"]) / 0.35)
    k_out = 1 - ease((ts - p["off"]) / 0.25)
    a = clamp(min((ts - p["on"]) / 0.15, k_out))
    if a <= 0:
        return
    # panel grows row by row as the chips arrive
    base = hdr.height + 18 + 26
    ph = base + 0.0
    for j, (_, t0, _) in enumerate(p["chips"]):
        row_bottom = pos[j][1] + ROW_H / 2 + 26
        g = eout((ts - t0 + 0.05) / 0.22)
        if g > 0:
            ph = max(ph, base + (row_bottom - base) * g) if row_bottom > ph else ph
    ph = int(ph)
    bg = card_bg(PANEL_W, ph)
    panel = bg.copy()
    pad = 42                                                # drop() padding (blur 14 * 3)
    hb = 1 + 0.12 * math.exp(-max(0, ts - p["on"]) * 6) * math.sin(max(0, ts - p["on"]) * 18)
    put(panel, hdr, pad + PANEL_W / 2, pad + hdr.height / 2 + 8, hb)
    for j, (s, t0, role) in enumerate(p["chips"]):
        if ts < t0 - 0.02:
            continue
        x, y = pos[j]
        k = eback((ts - t0) / 0.28, 2.6)
        put(panel, chip_sprite(s, role), pad + x, pad + y, 0.4 + 0.6 * k, clamp((ts - t0) / 0.1))
        if role and ts - t0 < 0.6:                          # glow ring on the role chip
            g = 1 + (ts - t0) * 0.9
            ring = pill(chip_sprite(s, role).width + 20, 116, None, YEL, 5, 40)
            put(panel, ring, pad + x, pad + y, g, 1 - (ts - t0) / 0.6)
    sc = (0.7 + 0.3 * k_in) * (0.96 + 0.04 * k_out)
    put(cv, panel, CX, PANEL_TOP + panel.height / 2 * sc, sc, a)


def draw_question(cv, q, ts):
    # badge (stays until the answer finishes)
    end_ans = PANELS[1]["off"] if q["n"] == 1 else PANELS[3]["off"]
    if q["badge"] <= ts <= end_ans + 0.5:
        k = eout((ts - q["badge"]) / 0.35)
        a = 1 - ease((ts - end_ans) / 0.3)
        put(cv, badge_sprite(q["n"]), CX - 600 * (1 - k), 590, 1.0, a)
    a0, a1 = q["card"]
    if not (a0 - 0.05 <= ts <= a1 + 0.3):
        return
    kin = eback((ts - a0) / 0.4)
    kout = 1 - ease((ts - a1) / 0.25)
    ws = []
    for j, w in enumerate(q["words"]):
        lit = any(t <= ts for t, jj in q["hl"] if jj == j)
        ws.append(word_sprite(w, YEL if lit else WHITE))
    gap = 46
    tot = sum(x.width for x in ws) + gap
    cw, ch = max(620, tot + 120), 250
    card = Image.new("RGBA", (cw + 80, ch + 80), (0, 0, 0, 0))
    bg = card_bg(cw, ch)
    card.alpha_composite(bg, (0, 0))
    x = (bg.width + tot) / 2                                # right-to-left
    for j, x_ in enumerate(ws):
        pulse = 1.0
        for t, jj in q["hl"]:
            if jj == j and 0 <= ts - t < 0.4:
                pulse = 1 + 0.18 * math.sin(math.pi * (ts - t) / 0.4)
        put(card, x_, x - x_.width / 2, bg.height / 2 - 6, pulse)
        x -= x_.width + gap
    put(cv, card, CX, 1330, (0.6 + 0.4 * kin) * (0.9 + 0.1 * kout), clamp(min((ts - a0) / 0.12, kout)))


def draw_title(cv, t_out):
    ts = TITLE_SLAM_O
    if t_out < ts:
        return
    sp = title_sprite()
    k = eback((t_out - ts) / 0.32, 1.8)
    fly = ease((t_out - TITLE_FLY_O) / 0.5)
    big, small = 1.0, 0.62
    sc = (0.3 + 0.7 * k) * (big + (small - big) * fly)
    y = 1000 + (400 - 1000) * fly
    bob = math.sin(t_out * 2.2) * 6 * fly
    put(cv, sp, CX, y + bob, sc, clamp((t_out - ts) / 0.08), rot=6 - 2 * fly)


def draw_caption(cv, ts):
    for a, b, s in CAPS:
        if a <= ts < b:
            k = eback((ts - a) / 0.18, 2.5)
            y = 1250 if not any(q["card"][0] <= ts <= q["card"][1] + 0.3 for q in QUESTIONS) else 1080
            if any(p["on"] - 0.4 <= ts <= p["off"] + 0.3 for p in PANELS):
                y = PANEL_TOP - 85
            put(cv, caption_sprite(s), CX, y, 0.75 + 0.25 * k)


@lru_cache(None)
def star(r, col=YEL):
    im = Image.new("RGBA", (2 * r + 4, 2 * r + 4), (0, 0, 0, 0))
    pts = []
    for k in range(10):
        rr = r if k % 2 == 0 else r * 0.45
        a = -math.pi / 2 + k * math.pi / 5
        pts.append((r + 2 + rr * math.cos(a), r + 2 + rr * math.sin(a)))
    ImageDraw.Draw(im).polygon(pts, fill=col + (255,), outline=PURP + (255,))
    return im


def draw_ahsant(cv, ts):
    for t0 in AHSANT:
        d = ts - t0
        if not -0.02 <= d <= 1.6:
            continue
        k = eback(d / 0.3, 3)
        a = 1 - ease((d - 1.2) / 0.35)
        rng = np.random.default_rng(int(t0 * 10))
        for i in range(16):                                 # star burst
            ang = rng.uniform(0, 2 * math.pi)
            dist = eout(d / 0.8) * rng.uniform(220, 470)
            col = [YEL, WHITE, (255, 120, 190)][i % 3]
            put(cv, star(int(rng.uniform(16, 32)), col), CX + math.cos(ang) * dist,
                1120 + math.sin(ang) * dist * 0.8 + d * d * 160, 1.0, a * clamp(d / 0.08), rot=d * 200 * (1 if i % 2 else -1))
        put(cv, ahsant_sprite(), CX, 1120, 0.3 + 0.7 * k, a, rot=-4 + 4 * k)


# ---------------------------------------------------------------- outro (recap)
RECAP = [(["هٰذِهِ", "سَيَّارَةٌ"]), (["أَنَا", "طَالِبٌ"])]


def outro(t):
    """dark purple card: title + both sentences with مبتدأ / خبر labels"""
    y = np.linspace(0, 1, H)[:, None, None]
    top, bot = np.array([70, 14, 92]), np.array([24, 4, 36])
    bg = (top * (1 - y) + bot * y).astype(np.uint8).repeat(W, 1)
    cv = Image.fromarray(bg, "RGB").convert("RGBA")
    d = ImageDraw.Draw(cv)                                  # soft rotating 8-point star motif
    for cx, cy, R, sp in [(150, 1650, 260, 8), (930, 420, 220, -10), (880, 1500, 120, 14)]:
        for kk in range(2):
            ang0 = math.radians(t * sp + kk * 45)
            pts = [(cx + R * math.cos(ang0 + m * math.pi / 2), cy + R * math.sin(ang0 + m * math.pi / 2)) for m in range(4)]
            d.polygon(pts, outline=(255, 212, 0, 60), width=4)
    put(cv, title_sprite(), CX, 400 + math.sin(t * 2) * 6, 0.62 * eback(t / 0.4), clamp(t / 0.1), rot=4)
    for r, words in enumerate(RECAP):
        t0 = 0.45 + r * 0.7
        k = eback((t - t0) / 0.35)
        if t < t0:
            continue
        cy = 820 + r * 420
        bgc = card_bg(860, 320)
        put(cv, bgc, CX, cy, 0.7 + 0.3 * k, clamp((t - t0) / 0.12))
        xs = [CX + 210, CX - 210]                           # right word first (RTL)
        for j, (w, lab) in enumerate(zip(words, ["مُبْتَدَأٌ", "خَبَرٌ"])):
            put(cv, word_sprite(w, WHITE), xs[j], cy - 50, 0.7 + 0.3 * k, clamp((t - t0) / 0.12))
            tl = t0 + 0.3 + j * 0.25
            if t >= tl:
                put(cv, chip_sprite(lab, True), xs[j], cy + 80, 0.4 + 0.6 * eback((t - tl) / 0.3, 2.6))
    a = 1 - ease((t - (OUTRO - 0.5)) / 0.5)
    rgb = cv.convert("RGB")
    if a < 1:
        rgb = Image.blend(Image.new("RGB", (W, H), (0, 0, 0)), rgb, a)
    return rgb


# ---------------------------------------------------------------- compose
TITLE_SLAM_O = to_out(TITLE_SLAM)
TITLE_FLY_O = to_out(TITLE_FLY)


def src_time(t_out):
    o = 0.0
    for a, b in KEEP:
        if t_out < o + (b - a):
            return a + (t_out - o), (a, b, o)
        o += b - a
    return None, None


def overlay(fr, t_out):
    ts, (a, b, o) = src_time(t_out)
    # framing: slow push-in per shot, alternating punch so the jump cuts feel intentional
    seg_i = [k[0] for k in KEEP].index(a)
    z0 = [1.0, 1.06, 1.0, 1.05][seg_i]
    z = z0 + 0.04 * (t_out - o) / (b - a)
    for t0 in AHSANT:                                       # zoom pulse on أحسنتِ
        d = ts - t0
        if 0 <= d < 1.2:
            z += 0.05 * math.sin(math.pi * d / 1.2)
    if abs(z - 1) > 1e-3:
        cw, ch = W / z, H / z
        x0, y0 = (W - cw) / 2, (H - ch) * 0.35
        fr = fr.transform((W, H), Image.EXTENT, (x0, y0, x0 + cw, y0 + ch), Image.BICUBIC)
    cv = fr.convert("RGBA")
    draw_title(cv, t_out)
    for q in QUESTIONS:
        draw_question(cv, q, ts)
    for i in range(len(PANELS)):
        draw_panel(cv, i, ts)
    draw_caption(cv, ts)
    draw_ahsant(cv, ts)
    rgb = cv.convert("RGB")
    for c in CUTS:                                          # white flash frame on cuts
        if 0 <= t_out - c < 0.1:
            rgb = Image.blend(rgb, Image.new("RGB", (W, H), WHITE), 0.35 * (1 - (t_out - c) / 0.1))
    if t_out < 0.25:
        rgb = Image.blend(Image.new("RGB", (W, H), (0, 0, 0)), rgb, t_out / 0.25)
    return rgb


VF = (f"fps={FPS},scale={W}:{H}:flags=lanczos,unsharp=5:5:0.7:5:5:0,"
      "eq=contrast=1.06:saturation=1.15:brightness=0.015,format=rgb24")


def grab(ts):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{ts:.3f}", "-i", str(RAW), "-frames:v", "1",
                          "-vf", VF, "-f", "rawvideo", "-"], capture_output=True).stdout
    return Image.frombuffer("RGB", (W, H), raw[: W * H * 3])


def render_still(t):
    if t >= BODY:
        return outro(t - BODY)
    ts, _ = src_time(t)
    return overlay(grab(ts), t)


def frames():
    n_out = 0
    for a, b in KEEP:
        nfr = int(round((b - a) * FPS))
        p = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", f"{a:.3f}", "-i", str(RAW), "-frames:v", str(nfr),
                              "-vf", VF, "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
        last = None
        for k in range(nfr):
            buf = p.stdout.read(W * H * 3)
            fr = Image.frombuffer("RGB", (W, H), buf) if len(buf) == W * H * 3 else last
            last = fr
            yield overlay(fr, n_out / FPS)
            n_out += 1
        p.stdout.close()
        p.wait()
    for k in range(int(round(OUTRO * FPS))):
        yield outro(k / FPS)


# ---------------------------------------------------------------- audio
SR = 48000


def build_audio():
    import pyloudnorm as pyln
    from scipy.io import wavfile
    from scipy.signal import butter, fftconvolve, sosfilt
    rng = np.random.default_rng(7)
    n = int((TOTAL + 0.2) * SR)
    meter = pyln.Meter(SR)
    t = np.arange(n) / SR

    def sos(k, f):
        return butter(2, f, btype=k, fs=SR, output="sos")

    # voice: each kept shot denoised and levelled on its own (phone mic distance changes a lot)
    voice = np.zeros(n)
    o = 0.0
    for a, b in KEEP:
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", str(RAW),
                              "-af", "highpass=f=90,lowpass=f=11000,afftdn=nf=-30:nr=14,"
                              "equalizer=f=250:t=q:w=1:g=-2,equalizer=f=3200:t=q:w=1.2:g=3",
                              "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True).stdout
        x = np.frombuffer(raw, np.float32).astype(np.float64)
        x = x * 10 ** ((-20 - meter.integrated_loudness(x)) / 20)
        f = int(0.03 * SR)
        x[:f] *= np.linspace(0, 1, f)
        x[-f:] *= np.linspace(1, 0, f)
        i0 = int(o * SR)
        voice[i0:i0 + len(x)] += x[: n - i0]
        o += b - a
    vw = voice.copy()                                        # gentle compressor
    env = np.sqrt(np.convolve(vw ** 2, np.ones(int(0.02 * SR)) / int(0.02 * SR), mode="same")) + 1e-9
    lvl = 20 * np.log10(env)
    gain = np.where(lvl > -26, -(lvl + 26) * (1 - 1 / 3), 0)
    gain = np.convolve(gain, np.ones(int(0.05 * SR)) / int(0.05 * SR), mode="same")
    voice = vw * 10 ** (gain / 20)

    # music: playful 118 bpm, F major — marimba plucks, bass, kick/clap, shaker
    bpm = 118
    beat = 60 / bpm
    hz = lambda m: 440 * 2 ** ((m - 69) / 12)
    prog = [(53, 57, 60), (50, 53, 57), (46, 50, 53), (48, 52, 55)]    # F Dm Bb C
    mus = np.zeros(n)
    bars = int(TOTAL / (4 * beat)) + 2
    patt = [0, 2, 1, 2, 0, 2, 1, 3]
    for bi in range(bars):
        ch = prog[bi % 4]
        bt0 = bi * 4 * beat
        for e in range(8):                                   # marimba 8ths
            st = int((bt0 + e * beat / 2) * SR)
            ln = int(0.35 * SR)
            if st + ln >= n:
                continue
            tt = np.arange(ln) / SR
            m = (list(ch) + [ch[0] + 12])[patt[e]] + 12
            mus[st:st + ln] += (np.sin(2 * np.pi * hz(m) * tt) + 0.25 * np.sin(2 * np.pi * 4 * hz(m) * tt) * np.exp(-tt * 40)) \
                * np.exp(-tt * 9) * 0.10
        for q in range(4):
            s0 = int((bt0 + q * beat) * SR)
            if s0 + int(0.4 * SR) >= n:
                continue
            tt = np.arange(int(0.4 * SR)) / SR
            # bass on 1 and 3 (+ octave pop on the off-beat)
            if q in (0, 2):
                mus[s0:s0 + len(tt)] += np.sin(2 * np.pi * hz(ch[0] - 12) * tt) * np.exp(-tt * 5) * 0.22
                kick = np.sin(2 * np.pi * np.cumsum(55 + 110 * np.exp(-tt * 30)) / SR) * np.exp(-tt * 12)
                mus[s0:s0 + len(tt)] += kick * 0.35
            else:                                            # clap on 2 and 4
                nz = sosfilt(sos("band", [900, 4000]), rng.standard_normal(len(tt)))
                env_c = np.exp(-tt * 30) + 0.6 * np.exp(-np.maximum(0, tt - 0.012) * 30) * (tt > 0.012)
                mus[s0:s0 + len(tt)] += nz * env_c * 0.18
            for hh in (0.0, 0.5):                            # shaker
                s1 = int((bt0 + (q + hh) * beat) * SR)
                ln = int(0.06 * SR)
                if s1 + ln < n:
                    mus[s1:s1 + ln] += sosfilt(sos("high", 6000), rng.standard_normal(ln)) * np.exp(-np.arange(ln) / SR * 60) * (0.05 if hh else 0.035)
    ir = rng.standard_normal(int(1.0 * SR)) * np.exp(-np.arange(int(1.0 * SR)) / SR * 6)
    ir /= np.sqrt((ir ** 2).sum())
    mus = mus * 0.85 + fftconvolve(mus, ir)[:n] * 0.15
    # ducking under speech (envelope follower on the voice)
    venv = np.convolve(np.abs(voice), np.ones(int(0.25 * SR)) / int(0.25 * SR), mode="same")
    speaking = venv > np.percentile(venv[venv > 0], 30) * 0.8
    duck = np.where(speaking, 10 ** (-11 / 20), 1.0)
    k = int(0.3 * SR)
    duck = np.convolve(duck, np.ones(k) / k, mode="same")
    mus *= duck * np.clip(t / 0.3, 0, 1) * np.clip((TOTAL - t) / 0.8, 0, 1)

    # SFX
    def whoosh(d=0.45):
        tt = np.arange(int(d * SR)) / SR
        nz = rng.standard_normal(len(tt))
        pos = np.sin(np.pi * tt / d)
        x = sum(sosfilt(sos("band", [lo, hi]), nz) * np.exp(-((pos * 3 - kk) ** 2))
                for kk, (lo, hi) in enumerate([(300, 900), (800, 2400), (2000, 6000), (4000, 11000)]))
        return x * np.sin(np.pi * tt / d) ** 2 * 0.7

    def pop(f0=600, d=0.12):
        tt = np.arange(int(d * SR)) / SR
        return np.sin(2 * np.pi * np.cumsum(f0 * (1 + 1.5 * np.exp(-tt * 60))) / SR) * np.exp(-tt * 38) * 0.9

    def ding(f0=1568, d=1.2):
        tt = np.arange(int(d * SR)) / SR
        return sum(np.sin(2 * np.pi * f0 * r * tt) * np.exp(-tt * (3 + 2 * i)) * g
                   for i, (r, g) in enumerate([(1, 0.5), (2.01, 0.2), (3.0, 0.1)]))

    def chime(d=1.6):                                        # correct-answer arpeggio
        x = np.zeros(int(d * SR))
        for i, m in enumerate([72, 76, 79, 84]):
            s = int(i * 0.07 * SR)
            y = ding(hz(m), d - i * 0.07)
            x[s:s + len(y)] += y[: len(x) - s] * 0.8
        return x

    def impact(d=1.0):
        tt = np.arange(int(d * SR)) / SR
        return (np.sin(2 * np.pi * np.cumsum(45 + 90 * np.exp(-tt * 10)) / SR) * np.exp(-tt * 4)
                + sosfilt(sos("band", [600, 5000]), rng.standard_normal(len(tt))) * np.exp(-tt * 18) * 0.5) * 0.8

    def shimmer(d=1.4):
        tt = np.arange(int(d * SR)) / SR
        return sum(np.sin(2 * np.pi * f * tt) * np.exp(-tt * r) * 0.12
                   for f, r in [(2093, 2.4), (2637, 3.0), (3136, 3.4), (4186, 4.0)])

    def riser(d=1.0):
        tt = np.arange(int(d * SR)) / SR
        return (np.sin(2 * np.pi * np.cumsum(300 + 1400 * (tt / d) ** 2) / SR) * 0.25
                + sosfilt(sos("band", [1000, 8000]), rng.standard_normal(len(tt))) * 0.5) * (tt / d) ** 2

    O = to_out
    ev = [(O(TITLE_SLAM) - 0.35, whoosh(0.4), -8), (O(TITLE_SLAM), impact(), -3), (O(TITLE_SLAM) + 0.05, shimmer(), -8),
          (O(TITLE_FLY), whoosh(0.5), -12)]
    for c in CUTS:
        ev.append((c - 0.12, whoosh(0.25), -18))
    for a, b, s in CAPS:
        ev.append((O(a), pop(520), -22))
    for q in QUESTIONS:
        ev += [(O(q["badge"]) - 0.1, whoosh(0.3), -12), (O(q["badge"]) + 0.15, impact(0.6), -10),
               (O(q["card"][0]) - 0.15, whoosh(0.3), -14), (O(q["card"][0]) + 0.05, pop(700), -12)]
        for th, _ in q["hl"]:
            ev.append((O(th), pop(900), -16))
    for p in PANELS:
        ev += [(O(p["on"]) - 0.12, whoosh(0.3), -14), (O(p["on"]), pop(450), -12)]
        for j, (_, tc, role) in enumerate(p["chips"]):
            ev.append((O(tc), pop(600 + 90 * j), -15))
            if role:
                ev.append((O(tc) + 0.02, ding(1760, 0.9), -14))
    for ta in AHSANT:
        ev += [(O(ta), chime(), -8), (O(ta) + 0.1, shimmer(1.6), -10)]
    ev += [(BODY - 0.9, riser(0.9), -12), (BODY, impact(), -5), (BODY + 0.05, shimmer(1.8), -9)]
    for r in range(2):
        ev.append((BODY + 0.45 + r * 0.7, pop(500), -12))
        for j in range(2):
            ev.append((BODY + 0.75 + r * 0.7 + j * 0.25, pop(800 + 120 * j), -15))
    sfx = np.zeros(n)
    for at, x, g in ev:
        i0 = int(max(0, at) * SR)
        e = min(n, i0 + len(x))
        sfx[i0:e] += x[: e - i0] * 10 ** (g / 20)

    def norm(x, target):
        return x * 10 ** ((target - meter.integrated_loudness(x)) / 20)

    voice = norm(voice, -16)
    mus = norm(mus, -21)
    sfx = norm(sfx, -21)
    out = {}
    for tag, mono in [("", voice + mus + sfx), ("_tanpa_muzik", voice + sfx)]:
        st = norm(np.stack([mono, mono], 1), -14)
        p = EXPORT / f"_irab{tag}.wav"
        wavfile.write(p, SR, st.astype(np.float32))
        lim = EXPORT / f"_irab{tag}_l.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(p), "-af",
                        "aresample=192000,alimiter=limit=0.84:attack=3:release=60:level=disabled,aresample=48000",
                        "-c:a", "pcm_s24le", str(lim)], check=True)
        p.unlink()
        out[tag] = lim
    return out


# ---------------------------------------------------------------- main
def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "render"
    EXPORT.mkdir(exist_ok=True)
    if cmd == "timeline":
        for a, b in KEEP:
            print(f"src {a:6.2f}-{b:6.2f} -> out {to_out(a):6.2f}")
        print("body", round(BODY, 2), "total", round(TOTAL, 2))
        return
    if cmd == "preview":
        (EXPORT / "qc").mkdir(exist_ok=True)
        for x in sys.argv[2].split(","):
            render_still(float(x)).save(EXPORT / "qc" / f"irab_{float(x):05.2f}.jpg", quality=90)
            print("still", x)
        return
    vid = EXPORT / "_irab_video.mp4"
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                            "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "slow", "-crf", "18",
                            "-pix_fmt", "yuv420p", str(vid)], stdin=subprocess.PIPE)
    for k, fr in enumerate(frames()):
        enc.stdin.write(fr.tobytes())
        if k % 300 == 0:
            print("frame", k, flush=True)
    enc.stdin.close()
    enc.wait()
    for tag, wav in build_audio().items():
        out = EXPORT / f"terjah_irab{tag}.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(vid), "-i", str(wav), "-map", "0:v", "-map", "1:a",
                        "-c:v", "copy", "-c:a", "aac", "-b:a", "256k", "-shortest", "-movflags", "+faststart",
                        str(out)], check=True)
        wav.unlink()
        r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(out), "-af", "ebur128=peak=true", "-f", "null", "-"],
                           capture_output=True, text=True).stderr
        s = " ".join(r[r.rfind("Summary:"):].split())
        print(out.name, s[s.find("I:"):s.find("LUFS") + 4], " Peak:", s[s.rfind("Peak:") + 5:].strip())
    vid.unlink()


if __name__ == "__main__":
    main()
