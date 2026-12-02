"""MUKHAYYAM LUGHAWI II 2026 — 8 kumpulan (ism tafdhil names). 16:9 1920x1080 hype edit.

Structure: fast montage + title -> for each group: name reveal card (Arabic name, transliteration, meaning,
programme title from their banner) -> their cheer clip with lower-third -> outro grid of all 8 groups.
Original music (synth, 120 bpm) + SFX, clip cheers kept, mixed to -14 LUFS stereo.

usage:
  python edit.py prep                 # normalise clips (1920x1080 30fps) -> norm/
  python edit.py preview 3.5,9,60     # QC stills (+ title-safe guides) -> export/qc/
  python edit.py render               # full video + audio -> export/mukhayyam_8_kumpulan*.mp4
"""
import math
import multiprocessing as mp
import pathlib
import subprocess
import sys
from collections import deque
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = pathlib.Path(__file__).parent
ROOT = HERE.parent.parent
RAW = ROOT / "raw_footage" / "ism_tafdhil"
NORM = HERE / "norm"
CLEAN = HERE / "clean"          # backdrop.py output: screen title replaced, trimmed to the cheer
EXPORT = ROOT / "export"
FONTS = ROOT / "assets" / "fonts"

W, H, FPS = 1920, 1080, 30
SAFE = (96, 54, W - 96, H - 54)

# ---------------------------------------------------------------- groups (order as given by the user)
# key, arabic (with harakat), latin, meaning (ism tafdhil), shirt colour, programme title on their banner, file
GROUPS = [
    ("aqrab", "أَقْرَب", "AQRAB", "Paling Dekat", (178, 146, 100), "كَنْزُ العَرَبِيَّة", "v_609530626281888410.mp4"),
    ("aula", "أَوْلَى", "AULA", "Paling Utama", (132, 170, 96), "اِكْتَشِفِ الكَلِمَات، أَتْقِنِ اللُّغَة", "v_m3980708272576170773.mp4"),
    ("afdal", "أَفْضَل", "AFḌAL", "Paling Baik", (24, 120, 76), "رِحْلَةٌ لُغَوِيَّة", "v_4824650984795601468.mp4"),
    ("arwa", "أَرْوَع", "ARWA‘", "Paling Hebat", (44, 76, 132), "هَيَّا نُحِبُّ العَرَبِيَّة", "v_m5395880770159310489.mp4"),
    ("aqwa", "أَقْوَى", "AQWĀ", "Paling Kuat", (96, 162, 206), "عِشْ بِالعَرَبِيَّة", "v_995859766795444819.mp4"),
    ("anfa", "أَنْفَع", "ANFA‘", "Paling Bermanfaat", (78, 84, 92), "نَبْضُ العَرَبِيَّة", "v_m857592937069983329.mp4"),
    ("ashja", "أَشْجَع", "ASHJA‘", "Paling Berani", (226, 128, 160), "إِحْيَاءُ اللُّغَة", "IMG_5863.MOV"),
    ("amhar", "أَمْهَر", "AMHAR", "Paling Mahir", (146, 104, 204), "فُرْسَانُ اللُّغَة", "v_7234956159248006988.mp4"),
]
EVENT = "MUKHAYYAM LUGHAWI II"
EVENT_AR = "المُخَيَّمُ اللُّغَوِيُّ ٢"
YEAR = "2026"

GOLD = (255, 205, 80)
WHITE = (255, 255, 255)
INK = (14, 16, 28)

F_AR = FONTS / "noto-naskh-arabic-arabic-700-normal.woff"
F_M9 = FONTS / "montserrat-latin-900-normal.woff"
F_M9X = FONTS / "montserrat-latin-ext-900-normal.woff"
F_M8 = FONTS / "montserrat-latin-800-normal.woff"
F_P6 = FONTS / "poppins-latin-600-normal.woff"

INTRO_MONTAGE, INTRO_TITLE, CARD, OUTRO = 4.0, 4.2, 2.6, 8.0


# ---------------------------------------------------------------- helpers
def clamp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x


def ease(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


def eout(x):
    x = clamp(x)
    return 1 - (1 - x) ** 3


def back(x, s=1.7):
    x = clamp(x) - 1
    return 1 + (s + 1) * x ** 3 + s * x ** 2


def win(t, a, b, fi=0.25, fo=0.25):
    return 0.0 if t < a or t > b else ease((t - a) / fi) * ease((b - t) / fo)


@lru_cache(None)
def font(p, s):
    return ImageFont.truetype(str(p), s, layout_engine=ImageFont.Layout.RAQM)


@lru_cache(None)
def cmap(p):
    from fontTools.ttLib import TTFont
    return set(TTFont(str(p)).getBestCmap())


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
def txt(s, size, color, fp=F_M9, tracking=0):
    """Latin text with per-character fallback (latin / latin-ext subsets) and optional tracking."""
    if any("؀" <= c <= "ۿ" for c in s):
        f = font(F_AR, size)
        bb = f.getbbox(s, direction="rtl", language="ar")
        asc, desc = f.getmetrics()
        p = int(size * 0.35)
        im = Image.new("RGBA", (bb[2] - bb[0] + 2 * p, asc + desc + 2 * p), (0, 0, 0, 0))
        ImageDraw.Draw(im).text((p - bb[0], p), s, font=f, fill=color, direction="rtl", language="ar")
        return im.crop(im.getbbox()) if im.getbbox() else im
    alt = {F_M9: F_M9X, F_M8: FONTS / "montserrat-latin-ext-800-normal.woff"}.get(fp)
    runs = []
    for ch in s:
        f = fp if (ord(ch) in cmap(fp) or alt is None or ch == " ") else alt
        runs.append((ch, font(f, size)))
    asc = max(f.getmetrics()[0] for _, f in runs)
    desc = max(f.getmetrics()[1] for _, f in runs)
    wsum = sum(f.getlength(ch) + tracking for ch, f in runs) + 12
    im = Image.new("RGBA", (int(wsum), asc + desc + 12), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    x = 6
    for ch, f in runs:
        d.text((x, 6 + asc - f.getmetrics()[0]), ch, font=f, fill=color)
        x += f.getlength(ch) + tracking
    return im.crop(im.getbbox()) if im.getbbox() else im


def glow(im, color, blur=22, strength=0.9):
    pad = blur * 3
    out = Image.new("RGBA", (im.width + 2 * pad, im.height + 2 * pad), (0, 0, 0, 0))
    g = Image.new("RGBA", im.size, color + (255,))
    g.putalpha(im.getchannel("A").point(lambda v: int(v * strength)))
    out.alpha_composite(g, (pad, pad))
    out = out.filter(ImageFilter.GaussianBlur(blur))
    out.alpha_composite(im, (pad, pad))
    return out


def shadow(im, blur=12, alpha=0.6, dy=8):
    return glow_dark(im, blur, alpha, dy)


def glow_dark(im, blur, alpha, dy):
    pad = blur * 3
    out = Image.new("RGBA", (im.width + 2 * pad, im.height + 2 * pad + dy), (0, 0, 0, 0))
    g = Image.new("RGBA", im.size, (0, 0, 0, 255))
    g.putalpha(im.getchannel("A").point(lambda v: int(v * alpha)))
    out.alpha_composite(g, (pad, pad + dy))
    out = out.filter(ImageFilter.GaussianBlur(blur))
    out.alpha_composite(im, (pad, pad))
    return out


def rrect(w, h, r, fill, outline=None, width=0):
    s = 2
    im = Image.new("RGBA", (w * s, h * s), (0, 0, 0, 0))
    ImageDraw.Draw(im).rounded_rectangle((0, 0, w * s - 1, h * s - 1), r * s, fill=fill, outline=outline,
                                         width=width * s)
    return im.resize((w, h), Image.LANCZOS)


def lighten(c, k):
    return tuple(int(v + (255 - v) * k) for v in c)


def darken(c, k):
    return tuple(int(v * (1 - k)) for v in c)


def star_pts(cx, cy, r1, r2, n=8, rot=-90):
    return [(cx + (r1 if i % 2 == 0 else r2) * math.cos(math.radians(rot + i * 180 / n)),
             cy + (r1 if i % 2 == 0 else r2) * math.sin(math.radians(rot + i * 180 / n))) for i in range(2 * n)]


# ---------------------------------------------------------------- backgrounds
@lru_cache(None)
def grid_xy():
    yy, xx = np.mgrid[0:H // 4, 0:W // 4].astype(np.float32)
    return xx / (W / 4), yy / (H / 4)


def color_bg(color, t, seed=0):
    """Animated radial gradient in the group colour + moving diagonal light streaks + star pattern."""
    xx, yy = grid_xy()
    c0 = np.array(lighten(color, 0.25), np.float32)
    c1 = np.array(darken(color, 0.65), np.float32)
    cx = 0.5 + 0.12 * math.sin(t * 0.9 + seed)
    r = np.hypot((xx - cx) * 1.6, (yy - 0.45) * 0.9)
    k = np.clip(r, 0, 1)[..., None]
    img = c0[None, None] * (1 - k) + c1[None, None] * k
    streak = np.clip(np.sin((xx * 2.2 - yy * 1.2 - t * 0.7) * 4.0), 0, 1) ** 30 * 16
    img += streak[..., None]
    out = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).resize((W, H), Image.BICUBIC).convert("RGBA")
    out.alpha_composite(star_layer(seed % 2), (0, 0))
    return out


@lru_cache(None)
def star_layer(v):
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    step = 150
    for y in range(-75, H + 150, step):
        for x in range(-75, W + 150, step):
            ox = step // 2 if ((y // step) + v) % 2 else 0
            d.polygon(star_pts(x + ox, y, 34, 15), outline=(255, 255, 255, 26), width=2)
    return im


@lru_cache(None)
def dark_bg():
    xx, yy = np.mgrid[0:H, 0:W].astype(np.float32)
    r = np.hypot((yy - W / 2) / W, (xx - H / 2) / H)
    a = np.clip(r * 1.3, 0, 1)[..., None]
    img = np.array((28, 22, 60), np.float32) * (1 - a) + np.array((6, 6, 16), np.float32) * a
    return Image.fromarray(img.astype(np.uint8)).convert("RGBA")


@lru_cache(None)
def vignette():
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    r = np.hypot((xx - W / 2) / (W * 0.62), (yy - H / 2) / (H * 0.62))
    a = (np.clip(r - 0.6, 0, 1) ** 1.4 * 180).astype(np.uint8)
    bot = (np.clip((yy - H * 0.7) / (H * 0.3), 0, 1) ** 1.8 * 150).astype(np.uint8)
    arr = np.zeros((H, W, 4), np.uint8)
    arr[..., 3] = np.maximum(a, bot)
    return Image.fromarray(arr, "RGBA")


def particles(cv, t, color=(255, 255, 255), n=40, seed=3):
    rng = np.random.default_rng(seed)
    xs, ys, sp, rs, ph = (rng.uniform(0, W, n), rng.uniform(0, H, n), rng.uniform(40, 160, n),
                          rng.uniform(2, 6, n), rng.uniform(0, 6.3, n))
    d = ImageDraw.Draw(cv)
    for i in range(n):
        y = (ys[i] - t * sp[i]) % (H + 40) - 20
        x = xs[i] + 30 * math.sin(t + ph[i])
        a = int(140 * (0.5 + 0.5 * math.sin(t * 3 + ph[i])))
        d.ellipse((x - rs[i], y - rs[i], x + rs[i], y + rs[i]), fill=color + (a,))


# ---------------------------------------------------------------- timeline
def durations():
    return {g[0]: float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                                         "csv=p=0", str(CLEAN / f"{g[0]}.mp4")], capture_output=True,
                                        text=True).stdout) for g in GROUPS}


@lru_cache(None)
def timeline():
    dur = durations()
    segs, t = [], 0.0
    segs.append(dict(kind="montage", start=t, end=t + INTRO_MONTAGE))
    t += INTRO_MONTAGE
    segs.append(dict(kind="title", start=t, end=t + INTRO_TITLE))
    t += INTRO_TITLE
    for i, g in enumerate(GROUPS):
        segs.append(dict(kind="card", i=i, start=t, end=t + CARD))
        t += CARD
        d = dur[g[0]] - 0.05
        segs.append(dict(kind="clip", i=i, start=t, end=t + d))
        t += d
    segs.append(dict(kind="outro", start=t, end=t + OUTRO))
    t += OUTRO
    return segs, t


def seg_at(t):
    segs, _ = timeline()
    for s in segs:
        if s["start"] <= t < s["end"]:
            return s
    return segs[-1]


# ---------------------------------------------------------------- frame sources
def clip_frame(key, t):
    """Frame of a normalised clip at time t (sequential access is cached per worker)."""
    return _reader(key).get(t)


class Reader:
    def __init__(self, key, w=W, h=H):
        self.key, self.w, self.h = key, w, h
        self.p, self.n, self.last = None, -1, None

    def _open(self, n):
        if self.p:
            self.p.kill()
        self.p = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", f"{n / FPS:.3f}", "-i", str(CLEAN / f"{self.key}.mp4"),
                                   "-vf", f"scale={self.w}:{self.h},format=rgb24", "-f", "rawvideo", "-"],
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.n = n - 1
        self.last = self.last if self.last is not None else None

    def get(self, t):
        n = max(0, int(round(t * FPS)))
        if self.p is None or n < self.n or n > self.n + 30:
            self._open(n)
        while self.n < n or self.last is None:
            b = self.p.stdout.read(self.w * self.h * 3)
            if len(b) < self.w * self.h * 3:
                break                          # past the end: keep the last frame
            self.last = Image.frombuffer("RGB", (self.w, self.h), b)
            self.n += 1
        return self.last


_READERS = {}


def _reader(key, w=W, h=H):
    k = (key, w, h)
    if k not in _READERS:
        _READERS[k] = Reader(key, w, h)
    return _READERS[k]


# ---------------------------------------------------------------- scenes
def cheer(key):
    """(start, end) of the group's cheer inside its clean clip."""
    import backdrop as B
    a, b = B.WINDOWS[key]
    vs = max(0.0, a - B.LEAD)
    return a - vs, b - vs


MONTAGE_SRC = [cheer(g[0])[0] + 0.05 for g in GROUPS]       # montage shot = start of each cheer


def scene_montage(t):
    k = int(t / (INTRO_MONTAGE / 8))
    local = t - k * INTRO_MONTAGE / 8
    g = GROUPS[min(7, k)]
    fr = clip_frame(g[0], MONTAGE_SRC[min(7, k)] + local)
    img = fr.convert("RGBA")
    # punch zoom per shot
    z = 1.12 - 0.12 * eout(local / 0.5)
    img = img.resize((int(W * z), int(H * z)), Image.BILINEAR).crop(
        (int((W * z - W) / 2), int((H * z - H) / 2), int((W * z - W) / 2) + W, int((H * z - H) / 2) + H))
    tint = Image.new("RGBA", (W, H), g[4] + (70,))
    img.alpha_composite(tint)
    img.alpha_composite(vignette())
    # big group name flashing on each shot
    w = txt(g[1], 260, WHITE)
    paste(img, shadow(w, 18, 0.7, 10), W / 2, H / 2, ease(local / 0.12) * (1 - ease((local - 0.38) / 0.12)),
          1.25 - 0.25 * eout(local / 0.3))
    # counter
    c = txt(f"{k + 1:02d}/08", 44, WHITE, F_M9)
    paste(img, c, SAFE[2] - c.width / 2 - 10, SAFE[1] + 40)
    if local < 0.06:
        img.alpha_composite(Image.new("RGBA", (W, H), (255, 255, 255, 160)))
    return glitch(img.convert("RGB"), local)


def glitch(img, local, dur=0.09):
    k = 1 - clamp(local / dur)
    if k <= 0:
        return img
    r, g, b = img.split()
    off = int(30 * k)
    r = r.transform(img.size, Image.AFFINE, (1, 0, off, 0, 1, 0))
    b = b.transform(img.size, Image.AFFINE, (1, 0, -off, 0, 1, 0))
    return Image.merge("RGB", (r, g, b))


def scene_title(t):
    img = dark_bg().copy()
    particles(img, t, GOLD, 50)
    # rotating ornament ring
    ring = ornament_ring()
    paste(img, ring, W / 2, H / 2 - 20, 0.5 * ease(t / 0.6), 1.0, t * 12)
    a = win(t, 0, INTRO_TITLE, 0.3, 0.35)
    ar = glow(txt(EVENT_AR, 110, GOLD), (255, 150, 40), 26, 0.7)
    paste(img, ar, W / 2, 330, a * ease(t / 0.4), 0.85 + 0.15 * back(t / 0.6))
    tr = 30 - 22 * eout((t - 0.3) / 0.9)                     # tracking tightens in
    title = txt(EVENT, 100, WHITE, F_M9, tracking=int(tr))
    paste(img, shadow(title, 14, 0.7, 8), W / 2, 545, a * ease((t - 0.3) / 0.4))
    if t > 0.9:
        p = back((t - 0.9) / 0.5, 2.0)
        y = pill(YEAR, 64)
        paste(img, y, W / 2, 690, a, 0.5 + 0.5 * p)
    if t > 1.4:
        sub = txt("8 KUMPULAN", 40, (230, 230, 245), F_M8, tracking=14)
        paste(img, sub, W / 2, 800, a * ease((t - 1.4) / 0.4))
    return img.convert("RGB")


@lru_cache(None)
def ornament_ring():
    s = 900
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for r, n, a in [(430, 48, 70), (380, 32, 50)]:
        for i in range(n):
            ang = 2 * math.pi * i / n
            x, y = s / 2 + r * math.cos(ang), s / 2 + r * math.sin(ang)
            d.polygon(star_pts(x, y, 14, 6), fill=GOLD + (a,))
    d.ellipse((40, 40, s - 40, s - 40), outline=GOLD + (60,), width=3)
    return im


@lru_cache(None)
def pill(s, size, fg=INK, bg=GOLD):
    t = txt(s, size, fg, F_M9)
    w, h = t.width + size, t.height + int(size * 0.55)
    p = rrect(w, h, h // 2, bg + (255,))
    p.alpha_composite(t, ((w - t.width) // 2, (h - t.height) // 2))
    return p


def scene_card(t, i):
    key, ar, lat, mean, col, prog, _ = GROUPS[i]
    img = color_bg(col, t, i)
    particles(img, t, WHITE, 30, seed=i + 7)
    # giant outlined number in the back
    num = number_outline(i + 1)
    paste(img, num, W / 2 + 520, H / 2 + 40 - 60 * eout(t / 1.5), 0.9 * ease(t / 0.3))
    # "KUMPULAN 0x"
    k = txt(f"KUMPULAN {i + 1:02d}", 40, WHITE, F_M8, tracking=10)
    paste(img, shadow(k, 8, 0.5, 4), W / 2, 220, ease((t - 0.05) / 0.25))
    # Arabic name: slam in
    p = (t - 0.12) / 0.45
    word = glow(txt(ar, 250, WHITE), lighten(col, 0.5), 34, 0.9)
    shake = 8 * math.sin(t * 60) * math.exp(-max(0, t - 0.45) * 12) if t > 0.45 else 0
    paste(img, shadow(word, 20, 0.5, 14), W / 2 + shake, 430, clamp(p * 2.5), 1.7 - 0.7 * eout(p))
    # transliteration with tracking
    if t > 0.55:
        q = (t - 0.55) / 0.5
        lt = txt(lat, 96, WHITE, F_M9, tracking=int(40 - 26 * eout(q)))
        paste(img, shadow(lt, 10, 0.5, 6), W / 2, 680, ease(q * 1.5))
    if t > 0.85:
        q = (t - 0.85) / 0.4
        paste(img, pill(mean.upper(), 40, INK, WHITE), W / 2, 790, 1.0, 0.6 + 0.4 * back(q, 2.2))
    if t > 1.15:
        pr = txt(prog, 46, (255, 255, 255))
        paste(img, shadow(pr, 8, 0.5, 4), W / 2, 895, 0.9 * ease((t - 1.15) / 0.35))
    # exit: zoom through
    out = ease((t - (CARD - 0.28)) / 0.28)
    rgb = img.convert("RGB")
    if out > 0:
        z = 1 + 0.6 * out
        rgb = rgb.resize((int(W * z), int(H * z)), Image.BILINEAR).crop(
            (int((W * z - W) / 2), int((H * z - H) / 2), int((W * z - W) / 2) + W, int((H * z - H) / 2) + H))
        rgb = Image.blend(rgb, Image.new("RGB", (W, H), WHITE), 0.5 * out)
    if t < 0.08:
        rgb = Image.blend(rgb, Image.new("RGB", (W, H), WHITE), 0.6 * (1 - t / 0.08))
    return rgb


@lru_cache(None)
def number_outline(n):
    f = font(F_M9, 560)
    s = f"{n:02d}"
    bb = f.getbbox(s)
    im = Image.new("RGBA", (bb[2] - bb[0] + 40, bb[3] - bb[1] + 40), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((20 - bb[0], 20 - bb[1]), s, font=f, fill=(0, 0, 0, 0), stroke_width=6,
                            stroke_fill=(255, 255, 255, 60))
    return im


def scene_clip(t, i, dur):
    key, ar, lat, mean, col, prog, _ = GROUPS[i]
    fr = clip_frame(key, t)
    img = fr.convert("RGBA")
    # land from the card's zoom: start slightly zoomed, settle
    z = 1.08 - 0.08 * eout(t / 0.6)
    if z > 1.001:
        img = img.resize((int(W * z), int(H * z)), Image.BILINEAR).crop(
            (int((W * z - W) / 2), int((H * z - H) / 2), int((W * z - W) / 2) + W, int((H * z - H) / 2) + H))
    img.alpha_composite(vignette())
    # lower third badge
    a = win(t, 0.25, dur, 0.35, 0.3)
    p = eout((t - 0.25) / 0.5)
    badge = lower_badge(i)
    paste(img, badge, SAFE[0] + badge.width / 2 - (1 - p) * 120, SAFE[3] - badge.height / 2 - 10, a)
    # top-right event tag
    tag = event_tag()
    paste(img, tag, SAFE[2] - tag.width / 2, SAFE[1] + tag.height / 2 + 6, ease(t / 0.4) * ease((dur - t) / 0.3))
    rgb = img.convert("RGB")
    if t < 0.12:
        rgb = Image.blend(rgb, Image.new("RGB", (W, H), WHITE), 0.5 * (1 - t / 0.12))
    return rgb


@lru_cache(None)
def lower_badge(i):
    key, ar, lat, mean, col, prog, _ = GROUPS[i]
    a = txt(ar, 92, WHITE)
    l1 = txt(lat, 46, WHITE, F_M9, tracking=4)
    l2 = txt(f"KUMPULAN {i + 1:02d}  ·  {mean.upper()}", 24, (240, 240, 240), F_M8, tracking=3)
    w = a.width + max(l1.width, l2.width) + 110
    h = 170
    im = Image.new("RGBA", (w + 40, h + 40), (0, 0, 0, 0))
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle((20, 30, 20 + w, 30 + h), 28, fill=(0, 0, 0, 150))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(14)))
    body = rrect(w, h, 28, darken(col, 0.25) + (235,))
    d = ImageDraw.Draw(body)
    d.rounded_rectangle((0, 0, 14, h - 1), 7, fill=GOLD)
    body.alpha_composite(a, (40, (h - a.height) // 2))
    x = 40 + a.width + 36
    d.line((x - 18, 30, x - 18, h - 30), fill=(255, 255, 255, 120), width=3)
    body.alpha_composite(l1, (x, 36))
    body.alpha_composite(l2, (x, 36 + l1.height + 16))
    im.alpha_composite(body, (20, 20))
    return im


@lru_cache(None)
def event_tag():
    t = txt(f"{EVENT} · {YEAR}", 24, WHITE, F_M8, tracking=4)
    p = rrect(t.width + 44, t.height + 24, (t.height + 24) // 2, (0, 0, 0, 140), GOLD + (200,), 2)
    p.alpha_composite(t, (22, 12))
    return p


def scene_outro(t):
    img = dark_bg().copy()
    particles(img, t, GOLD, 50, seed=11)
    cw, ch = 400, 225
    gx, gy = 40, 34
    x0 = (W - 4 * cw - 3 * gx) / 2
    y0 = 250
    for i, g in enumerate(GROUPS):
        r, c = divmod(i, 4)
        st = 0.08 * i
        p = (t - st) / 0.5
        if p <= 0:
            continue
        fr = _reader(g[0], cw, ch).get((t % 3.0) + 0.5)
        cell = fr.convert("RGBA")
        cell.putalpha(rrect(cw, ch, 18, (255, 255, 255, 255)).getchannel("A"))
        frame = rrect(cw + 12, ch + 12, 22, g[4] + (255,))
        frame.alpha_composite(cell, (6, 6))
        cx = x0 + c * (cw + gx) + cw / 2
        cy = y0 + r * (ch + gy + 70) + ch / 2
        paste(img, shadow(frame, 14, 0.6, 8), cx, cy, clamp(p * 2), 0.6 + 0.4 * back(p, 1.8))
        name = txt(g[1], 54, WHITE)
        paste(img, name, cx, cy + ch / 2 + 46, clamp((p - 0.4) * 2))
    a = ease((t - 1.0) / 0.5)
    title = txt(EVENT, 64, WHITE, F_M9, tracking=6)
    paste(img, shadow(title, 10, 0.6, 6), W / 2, 120, a)
    if t > 1.4:
        paste(img, pill(YEAR, 40), W / 2, 960, 1.0, 0.5 + 0.5 * back((t - 1.4) / 0.5, 2))
    fade = ease((t - (OUTRO - 1.0)) / 1.0)
    rgb = img.convert("RGB")
    if fade > 0:
        rgb = Image.blend(rgb, Image.new("RGB", (W, H), (0, 0, 0)), fade)
    return rgb


def render(t, guides=False):
    s = seg_at(t)
    local = t - s["start"]
    k = s["kind"]
    if k == "montage":
        img = scene_montage(local)
    elif k == "title":
        img = scene_title(local)
    elif k == "card":
        img = scene_card(local, s["i"])
    elif k == "clip":
        img = scene_clip(local, s["i"], s["end"] - s["start"])
    else:
        img = scene_outro(local)
    if t < 0.3:
        img = Image.blend(img, Image.new("RGB", (W, H), (0, 0, 0)), 1 - t / 0.3)
    if guides:
        d = ImageDraw.Draw(img)
        d.rectangle(SAFE, outline=(0, 255, 0), width=3)
    return img


# ---------------------------------------------------------------- audio
SR = 48000


def build_audio():
    import pyloudnorm as pyln
    from scipy.io import wavfile
    from scipy.signal import butter, fftconvolve, sosfilt
    rng = np.random.default_rng(7)
    segs, total = timeline()
    n = int((total + 0.5) * SR)
    meter = pyln.Meter(SR)

    def sos(kind, f):
        return butter(2, f, btype=kind, fs=SR, output="sos")

    # --- cheers (original clip audio)
    voice = np.zeros((n, 2))
    for s in segs:
        if s["kind"] != "clip":
            continue
        key = GROUPS[s["i"]][0]
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(CLEAN / f"{key}.mp4"), "-af", "highpass=f=70",
                              "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True).stdout
        x = np.frombuffer(raw, np.float32).reshape(-1, 2).astype(np.float64)
        x = x[: int((s["end"] - s["start"]) * SR)].copy()
        # keep only the cheer (group name + "mumtaz"); everything else is muted with short fades
        ca, cb = cheer(key)
        gate = np.zeros(len(x))
        gate[int(max(0, ca - 0.05) * SR):int((cb + 0.25) * SR)] = 1
        k_ = int(0.08 * SR)
        gate = np.convolve(gate, np.ones(k_) / k_, mode="same")
        x *= gate[:, None]
        on = x[gate > 0.9]
        lv = meter.integrated_loudness(on) if len(on) > SR * 0.5 else -30
        x *= 10 ** ((-15 - lv) / 20)
        f = int(0.03 * SR)
        x[:f] *= np.linspace(0, 1, f)[:, None]
        x[-f:] *= np.linspace(1, 0, f)[:, None]
        i0 = int(s["start"] * SR)
        voice[i0:i0 + len(x)] += x[: n - i0]

    # --- music: 120 bpm, A minor (Am F C G), kick/clap/hats, bass, pluck, pad
    bpm = 120
    beat = 60 / bpm
    t = np.arange(n) / SR
    hz = lambda m: 440 * 2 ** ((m - 69) / 12)
    prog = [(57, 60, 64), (53, 57, 60), (48, 52, 55), (55, 59, 62)]
    mus = np.zeros(n)
    bars = int(total / (4 * beat)) + 2
    for b in range(bars):
        ch = prog[b % 4]
        i0, i1 = int(b * 4 * beat * SR), min(n, int((b + 1) * 4 * beat * SR))
        if i0 >= n:
            break
        tt = t[i0:i1] - b * 4 * beat
        env = np.minimum(1, tt / 0.05) * np.minimum(1, (4 * beat - tt) / 0.1)
        for m in ch:                                                    # supersaw-ish pad
            for det in (-0.12, 0.0, 0.12):
                ph = 2 * np.pi * hz(m + 12 + det) * tt
                mus[i0:i1] += (2 * ((ph / (2 * np.pi)) % 1) - 1) * env * 0.012
        root = ch[0] - 12                                               # bass on 8ths
        for e in range(8):
            st = int((b * 4 * beat + e * beat / 2) * SR)
            ln = int(beat / 2 * SR * 0.9)
            if st + ln >= n:
                continue
            bt = np.arange(ln) / SR
            mus[st:st + ln] += np.sin(2 * np.pi * hz(root) * bt) * np.exp(-bt * 6) * 0.22
        for e in range(16):                                             # pluck arpeggio 16ths
            st = int((b * 4 * beat + e * beat / 4) * SR)
            ln = int(0.18 * SR)
            if st + ln >= n:
                continue
            m = ch[[0, 1, 2, 1][e % 4]] + 24
            bt = np.arange(ln) / SR
            mus[st:st + ln] += np.sin(2 * np.pi * hz(m) * bt) * np.exp(-bt * 22) * 0.05
    mus = sosfilt(sos("low", 6000), mus)
    drums = np.zeros(n)
    for q in range(int(total / beat) + 2):
        st = int(q * beat * SR)
        if st >= n:
            break
        kl = min(int(0.25 * SR), n - st)
        kt = np.arange(kl) / SR
        drums[st:st + kl] += np.sin(2 * np.pi * np.cumsum(150 * np.exp(-kt * 30) + 50) / SR) * np.exp(-kt * 12) * 0.6
        if q % 2 == 1:                                                  # clap
            cl = min(int(0.2 * SR), n - st)
            drums[st:st + cl] += sosfilt(sos("band", [900, 4000]), rng.standard_normal(cl)) * np.exp(-np.arange(cl) / SR * 25) * 0.35
        for hh in (0.5,):                                               # offbeat hat
            hs = int((q + hh) * beat * SR)
            hl = min(int(0.05 * SR), n - hs)
            if hl > 0:
                drums[hs:hs + hl] += sosfilt(sos("high", 7000), rng.standard_normal(hl)) * np.exp(-np.arange(hl) / SR * 80) * 0.15
    # arrangement: drums cut on cards' first 0.45 s (impact space) and during the title build
    auto = np.ones(n)
    for s in segs:
        if s["kind"] == "title":
            a, b = int(s["start"] * SR), int((s["start"] + 1.0) * SR)
            auto[a:b] = 0.25
    music = mus * 0.9 + drums * auto
    music = np.stack([music, music], 1)
    ir = rng.standard_normal(int(1.2 * SR)) * np.exp(-np.arange(int(1.2 * SR)) / SR * 5)
    ir /= np.sqrt((ir ** 2).sum())
    for c in range(2):
        music[:, c] = music[:, c] * 0.85 + fftconvolve(music[:, c], ir)[:n] * 0.15
    # ducking under the cheers
    duck = np.ones(n)
    for s in segs:
        if s["kind"] == "clip":
            a, b = int(s["start"] * SR), int(s["end"] * SR)
            duck[a:b] = 10 ** (-9 / 20)
    k = int(0.15 * SR)
    duck = np.convolve(duck, np.ones(k) / k, mode="same")
    music *= duck[:, None]
    music *= np.clip((total - t) / 1.5, 0, 1)[:, None] * np.clip(t / 0.3, 0, 1)[:, None]

    # --- SFX
    def whoosh(d=0.5):
        tt = np.arange(int(d * SR)) / SR
        nz = rng.standard_normal(len(tt))
        pos = np.sin(np.pi * tt / d)
        x = sum(sosfilt(sos("band", [lo, hi]), nz) * np.exp(-((pos * 3 - kk) ** 2))
                for kk, (lo, hi) in enumerate([(300, 900), (800, 2400), (2000, 6000), (4000, 11000)]))
        return x * np.sin(np.pi * tt / d) ** 2 * 0.7

    def impact(d=1.4):
        tt = np.arange(int(d * SR)) / SR
        body = np.sin(2 * np.pi * np.cumsum(55 + 90 * np.exp(-tt * 9)) / SR) * np.exp(-tt * 3.5)
        crack = sosfilt(sos("band", [800, 6000]), rng.standard_normal(len(tt))) * np.exp(-tt * 18) * 0.6
        return (body + crack) * 0.8

    def riser(d=1.2):
        tt = np.arange(int(d * SR)) / SR
        f = 300 + 1800 * (tt / d) ** 2
        tone = np.sin(2 * np.pi * np.cumsum(f) / SR) * 0.25
        nz = sosfilt(sos("band", [1000, 8000]), rng.standard_normal(len(tt))) * 0.5
        return (tone + nz) * (tt / d) ** 2

    def tick():
        tt = np.arange(int(0.04 * SR)) / SR
        return np.sin(2 * np.pi * 2500 * tt) * np.exp(-tt * 120) * 0.6

    def shine(d=1.5):
        tt = np.arange(int(d * SR)) / SR
        return sum(np.sin(2 * np.pi * f * tt) * np.exp(-tt * r) * 0.15
                   for f, r in [(1568, 2.5), (2093, 3), (2637, 3.5), (3136, 4)])

    def glitch_s(d=0.12):
        tt = np.arange(int(d * SR)) / SR
        return sosfilt(sos("band", [600, 7000]), rng.standard_normal(len(tt))) * (np.sin(2 * np.pi * 40 * tt) > 0) * 0.5

    ev = []
    for s in segs:
        if s["kind"] == "montage":
            for k_ in range(8):
                ev += [(s["start"] + k_ * INTRO_MONTAGE / 8, glitch_s(), -6), (s["start"] + k_ * INTRO_MONTAGE / 8, impact(0.5), -12)]
        if s["kind"] == "title":
            ev += [(s["start"] - 0.05, impact(), -2), (s["start"] + 0.3, shine(), -10), (s["start"] + 0.9, tick(), -8)]
        if s["kind"] == "card":
            ev += [(s["start"] - 1.2, riser(1.2), -12), (s["start"] + 0.42, impact(), -3), (s["start"] + 0.05, whoosh(0.4), -8),
                   (s["start"] + 0.85, tick(), -10), (s["start"] + CARD - 0.3, whoosh(0.4), -6)]
        if s["kind"] == "outro":
            ev += [(s["start"] + 0.08 * i, tick(), -12) for i in range(8)]
            ev += [(s["start"] - 0.05, impact(), -4), (s["start"] + 1.0, shine(2.0), -8)]
    sfx = np.zeros(n)
    for at, x, g in ev:
        i0 = int(max(0, at) * SR)
        e = min(n, i0 + len(x))
        sfx[i0:e] += x[: e - i0] * 10 ** (g / 20)
    sfx = np.stack([sfx, sfx], 1)

    def norm(x, target):
        lv = meter.integrated_loudness(x)
        return x * 10 ** ((target - lv) / 20)

    music = norm(music, -17)
    sfx = norm(sfx, -21)
    out = {}
    for tag, mix in [("", voice + music + sfx), ("_tanpa_muzik", voice + sfx)]:
        mix = norm(mix, -14)
        p = EXPORT / f"_mk{tag}.wav"
        wavfile.write(p, SR, mix.astype(np.float32))
        lim = EXPORT / f"_mk{tag}_l.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(p), "-af",
                        "aresample=192000,alimiter=limit=0.84:attack=3:release=60:level=disabled,aresample=48000",
                        "-c:a", "pcm_s24le", str(lim)], check=True)
        p.unlink()
        out[tag] = lim
    return out


# ---------------------------------------------------------------- main
def prep():
    NORM.mkdir(exist_ok=True)
    for g in GROUPS:
        dst = NORM / f"{g[0]}.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(RAW / g[6]), "-map", "0:v:0", "-map", "0:a:0",
                        "-vf", f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},"
                        "eq=contrast=1.05:saturation=1.12", "-c:v", "libx264", "-preset", "medium", "-crf", "17",
                        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", str(dst)], check=True)
        print("prep", g[0])


def _work(t):
    return render(t).tobytes()


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "render"
    EXPORT.mkdir(exist_ok=True)
    if cmd == "prep":
        return prep()
    segs, total = timeline()
    if cmd == "preview":
        (EXPORT / "qc").mkdir(exist_ok=True)
        for ts in sys.argv[2].split(","):
            render(float(ts), guides=True).save(EXPORT / "qc" / f"mukhayyam_{float(ts):05.1f}.jpg", quality=88)
            print("still", ts, seg_at(float(ts))["kind"])
        return
    if cmd == "timeline":
        for s in segs:
            print(f'{s["kind"]:8s} {s["start"]:6.2f}-{s["end"]:6.2f} {GROUPS[s["i"]][2] if "i" in s else ""}')
        print("total", round(total, 2))
        return
    vid = EXPORT / "_mk_video.mp4"
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                            "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "slow", "-crf", "18",
                            "-pix_fmt", "yuv420p", str(vid)], stdin=subprocess.PIPE)
    times = [i / FPS for i in range(int(total * FPS))]
    # contiguous chunks per worker keep each worker's clip readers sequential (fast)
    with mp.Pool(3) as pool:
        for fr in pool.imap(_work, times, chunksize=30):
            enc.stdin.write(fr)
    enc.stdin.close()
    enc.wait()
    for tag, wav in build_audio().items():
        out = EXPORT / f"mukhayyam_8_kumpulan{tag}.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(vid), "-i", str(wav), "-map", "0:v", "-map", "1:a",
                        "-c:v", "copy", "-c:a", "aac", "-b:a", "256k", "-shortest", "-movflags", "+faststart",
                        str(out)], check=True)
        wav.unlink()
        r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(out), "-af", "ebur128=peak=true", "-f", "null", "-"],
                           capture_output=True, text=True).stderr
        s = " ".join(r[r.rfind("Summary:"):].split())
        print(out.name, s[s.find("I:"):s.find("I:") + 14], s[s.find("Peak:"):s.find("Peak:") + 18])
    vid.unlink()


if __name__ == "__main__":
    main()
