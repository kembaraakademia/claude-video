"""SUARA FBK teaser — one guest per run (settings in guests.py: firdaus, salwa, ...).

Follows the existing Suara FBK teaser (raw_footage/suara_fbk/firdaus_raw.mp4 = template from an earlier
episode): its own logo / "MEMPERSEMBAHKAN · SUARA KEPIMPINAN · BERSAMA" opening and its
"logo · AKAN DATANG · DIBAWAKAN OLEH" ending are reused as-is (brand animation); the guest card and the
soundbites are new. Original music + SFX. 1920x1080, 30 fps, -14 LUFS.

usage:
  python teaser.py <guest> preview 6,9,15   # QC stills -> export/qc/
  python teaser.py <guest> render           # -> export/suara_fbk_teaser_<guest>.mp4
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
TEMPLATE = ROOT / "raw_footage" / "suara_fbk" / "firdaus_raw.mp4"
EXPORT = ROOT / "export"
FONTS = ROOT / "assets" / "fonts"
W, H, FPS = 1920, 1080, 30

RED = (159, 16, 18)
CREAM = (255, 242, 212)
WHITE = (255, 255, 255)
F_XB = FONTS / "montserrat-latin-800-normal.woff"
F_BL = FONTS / "montserrat-latin-900-normal.woff"
F_SUB = FONTS / "poppins-latin-600-normal.woff"

from guests import GUESTS   # noqa: E402

GUEST_ID = sys.argv.pop(1) if len(sys.argv) > 1 and sys.argv[1] in GUESTS else "firdaus"
G = GUESTS[GUEST_ID]
INTERVIEW = ROOT / G["interview"]
SOUNDBITES = G["bites"]           # (start, end, [(l0, l1, subtitle line), ...]) in interview seconds
# card text: name line(s) in cream 64px, then role lines in white 38px, typed one after another
CARD_LINES = []
_y, _d = 0, 0.15
for _s in G["name"]:
    CARD_LINES.append((_s, _d, _y, F_BL, 64, CREAM))
    _y, _d = _y + 76, _d + 0.08 + len(_s) / 26
_y += 8
for _s in G["roles"]:
    CARD_LINES.append((_s, _d, _y, F_XB, 38, WHITE))
    _y, _d = _y + 56, _d + 0.06 + len(_s) / 40
CARD_Y0 = 540 - (_y - 56 + 46) // 2

CARD_DUR = G.get("card_dur", 3.3)
DIP = 0.35
TPL_OPEN = (0.0, 5.25)          # logo + MEMPERSEMBAHKAN + SUARA KEPIMPINAN + BERSAMA
TPL_END = (19.7, 23.866)        # logo+tagline -> AKAN DATANG -> DIBAWAKAN OLEH


def clamp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x


def ease(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


def eout(x):
    x = clamp(x)
    return 1 - (1 - x) ** 3


@lru_cache(None)
def font(p, s):
    return ImageFont.truetype(str(p), s)


@lru_cache(None)
def txt(s, fp, size, color):
    f = font(fp, size)
    bb = f.getbbox(s)
    im = Image.new("RGBA", (bb[2] - bb[0] + 16, bb[3] - bb[1] + 16), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((8 - bb[0], 8 - bb[1]), s, font=f, fill=color)
    return im


def shadow(im, blur=8, a=0.5, dy=4):
    pad = blur * 3
    out = Image.new("RGBA", (im.width + 2 * pad, im.height + 2 * pad + dy), (0, 0, 0, 0))
    sh = Image.new("RGBA", im.size, (0, 0, 0, 255))
    sh.putalpha(im.getchannel("A").point(lambda v: int(v * a)))
    out.alpha_composite(sh, (pad, pad + dy))
    out = out.filter(ImageFilter.GaussianBlur(blur))
    out.alpha_composite(im, (pad, pad))
    return out


# ---------------------------------------------------------------- timeline
def timeline():
    segs, t = [], 0.0
    segs.append(dict(kind="tpl", src=TPL_OPEN[0], start=t, end=t + TPL_OPEN[1] - TPL_OPEN[0]))
    t = segs[-1]["end"]
    segs.append(dict(kind="card", start=t, end=t + CARD_DUR))
    t += CARD_DUR
    for i, (a, b, sub) in enumerate(SOUNDBITES):
        segs.append(dict(kind="bite", i=i, src=a, start=t, end=t + (b - a), sub=sub))
        t += b - a
    segs.append(dict(kind="tpl", src=TPL_END[0], start=t, end=t + TPL_END[1] - TPL_END[0]))
    t = segs[-1]["end"]
    return segs, t


SEGS, TOTAL = timeline()


def seg_at(t):
    for s in SEGS:
        if s["start"] <= t < s["end"]:
            return s
    return SEGS[-1]


# ---------------------------------------------------------------- frames
def grab(path, t, w=W, h=H):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0, t):.3f}", "-i", str(path), "-frames:v", "1",
                          "-vf", f"scale={w}:{h}:flags=lanczos,format=rgb24", "-f", "rawvideo", "-"],
                         capture_output=True).stdout
    return Image.frombuffer("RGB", (w, h), raw[: w * h * 3])


@lru_cache(None)
def cutout():
    im = Image.open(HERE / "assets" / G["cutout"]).convert("RGBA")
    hh = int(H * 0.9)
    return im.resize((int(im.width * hh / im.height), hh), Image.LANCZOS)


def sparkles(cv, t, cx, cy, seed=4):
    rng = np.random.default_rng(seed)
    d = ImageDraw.Draw(cv)
    for i in range(14):
        st = rng.uniform(0.15, 1.2)
        life = (t - st) / 0.7
        if not 0 < life < 1:
            continue
        x, y = cx + rng.uniform(-330, 330), cy + rng.uniform(-420, 300)
        r = 26 * math.sin(math.pi * life) * rng.uniform(0.6, 1.2)
        a = int(255 * math.sin(math.pi * life))
        for ang in range(0, 360, 45):
            L = r if ang % 90 == 0 else r * 0.45
            d.line((x, y, x + L * math.cos(math.radians(ang)), y + L * math.sin(math.radians(ang))),
                   fill=CREAM + (a,), width=3)


def typed(s, t, cps=26):
    n = int(clamp(t) * 1 + t * cps) if t > 0 else 0
    return s[:max(0, min(len(s), n))]


def guest_card(t):
    """Red card: cut-out photo fades in on the right with sparkles, name/role typed on the left."""
    img = Image.new("RGBA", (W, H), RED + (255,))
    ph = cutout()
    a = ease(t / 0.45)
    px = int(W * G["photo_cx"] - ph.width / 2 + (1 - eout(t / 0.6)) * 40)
    py = H - ph.height
    p = ph.copy()
    if a < 1:
        p.putalpha(p.getchannel("A").point(lambda v: int(v * a)))
    img.alpha_composite(p, (px, py))
    sparkles(img, t, px + ph.width / 2, py + ph.height * 0.38)
    x0 = 150
    for line, d0, dy, fp, size, col in CARD_LINES:
        s_ = typed(line, t - d0, 26 if fp == F_BL else 40)
        if s_:
            img.alpha_composite(shadow(txt(s_, fp, size, col)), (x0 - 24, CARD_Y0 + dy - 24))
    rgb = img.convert("RGB")
    fade = ease((t - (CARD_DUR - 0.45)) / 0.45)              # dip to black like the template
    if fade > 0:
        rgb = Image.blend(rgb, Image.new("RGB", (W, H), (0, 0, 0)), fade * 0.85)
    return rgb


@lru_cache(None)
def sub_sprite(line):
    t = txt(line, F_SUB, 46, WHITE)
    return shadow(t, 6, 0.9, 3)


def bite(t, s):
    fr = grab(INTERVIEW, s["src"] + t)
    img = fr.convert("RGBA")
    # closer framing on the guest + slow push-in
    z0, z1 = G["zoom"]
    z = z0 + (z1 - z0) * clamp(t / max(0.1, s["end"] - s["start"]))
    fx, fy = G["focus"][0] * W, G["focus"][1] * H            # guest's position in the wide shot
    cw, ch = W / z, H / z
    x0 = clamp(fx - cw / 2, 0, W - cw)
    y0 = clamp(fy - ch / 2, 0, H - ch)
    img = img.transform((W, H), Image.EXTENT, (x0, y0, x0 + cw, y0 + ch), Image.BICUBIC)
    for (l0, l1, line) in s["sub"]:                          # one line at a time, timed to the words
        if l0 <= t < l1:
            sp = sub_sprite(line)
            img.alpha_composite(sp, (int(W / 2 - sp.width / 2), int(H - 140 - sp.height / 2)))
    rgb = img.convert("RGB")
    d = s["end"] - s["start"]
    k = min(1, t / 0.18, (d - t) / 0.18)                    # quick dip between soundbites
    if k < 1:
        rgb = Image.blend(Image.new("RGB", (W, H), (0, 0, 0)), rgb, max(0, k))
    return rgb


def render(t):
    s = seg_at(t)
    local = t - s["start"]
    if s["kind"] == "tpl":
        return grab(TEMPLATE, s["src"] + local)
    if s["kind"] == "card":
        return guest_card(local)
    return bite(local, s)


# ---------------------------------------------------------------- audio
SR = 48000


def build_audio():
    import pyloudnorm as pyln
    from scipy.io import wavfile
    from scipy.signal import butter, fftconvolve, sosfilt
    rng = np.random.default_rng(3)
    n = int((TOTAL + 0.3) * SR)
    meter = pyln.Meter(SR)

    def sos(k, f):
        return butter(2, f, btype=k, fs=SR, output="sos")

    # voice: soundbites from the interview (light EQ + compression)
    voice = np.zeros(n)
    for s in SEGS:
        if s["kind"] != "bite":
            continue
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{s['src']:.3f}", "-t", f"{s['end'] - s['start']:.3f}",
                              "-i", str(INTERVIEW), "-af", "highpass=f=80,afftdn=nf=-28,equalizer=f=3000:t=q:w=1.2:g=2,"
                              "acompressor=threshold=-20dB:ratio=3:attack=6:release=120:makeup=3",
                              "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True).stdout
        x = np.frombuffer(raw, np.float32).astype(np.float64)
        f = int(0.06 * SR)
        x[:f] *= np.linspace(0, 1, f)
        x[-f:] *= np.linspace(1, 0, f)
        i0 = int(s["start"] * SR)
        voice[i0:i0 + len(x)] += x[: n - i0]

    # music: cinematic-corporate, 100 bpm, D major; soft pulse -> lift on the guest card -> ending hit
    t = np.arange(n) / SR
    hz = lambda m: 440 * 2 ** ((m - 69) / 12)
    beat = 0.6
    prog = [(50, 54, 57), (47, 50, 54), (43, 47, 50), (45, 49, 52)]          # D Bm G A
    mus = np.zeros(n)
    for b in range(int(TOTAL / (4 * beat)) + 2):
        ch = prog[b % 4]
        i0, i1 = int(b * 4 * beat * SR), min(n, int((b + 1) * 4 * beat * SR))
        if i0 >= n:
            break
        tt = t[i0:i1] - b * 4 * beat
        env = np.minimum(1, tt / 0.3) * np.minimum(1, (4 * beat - tt) / 0.3)
        for m in ch:
            for det in (-0.08, 0.08):
                ph = 2 * np.pi * hz(m + 12 + det) * tt
                mus[i0:i1] += (np.sin(ph) + 0.35 * np.sin(2 * ph) + 0.15 * np.sin(3 * ph)) * env * 0.03
        for e in range(8):                                          # piano-ish 8ths
            st = int((b * 4 * beat + e * beat / 2) * SR)
            ln = int(0.5 * SR)
            if st + ln >= n:
                continue
            bt = np.arange(ln) / SR
            m = ch[[0, 1, 2, 1, 2, 1, 0, 1][e]] + 24
            mus[st:st + ln] += (np.sin(2 * np.pi * hz(m) * bt) + 0.3 * np.sin(4 * np.pi * hz(m) * bt)) * np.exp(-bt * 6) * 0.06
        st = i0                                                     # low pulse on beats 1 & 3
        for q in (0, 2):
            s0 = int((b * 4 * beat + q * beat) * SR)
            ln = int(0.35 * SR)
            if s0 + ln < n:
                bt = np.arange(ln) / SR
                mus[s0:s0 + ln] += np.sin(2 * np.pi * np.cumsum(70 * np.exp(-bt * 12) + 45) / SR) * np.exp(-bt * 8) * 0.25
    ir = rng.standard_normal(int(1.6 * SR)) * np.exp(-np.arange(int(1.6 * SR)) / SR * 3.5)
    ir /= np.sqrt((ir ** 2).sum())
    mus = mus * 0.8 + fftconvolve(mus, ir)[:n] * 0.2
    mus = sosfilt(sos("high", 50), mus)
    duck = np.ones(n)
    for s in SEGS:
        if s["kind"] == "bite":
            duck[int(s["start"] * SR):int(s["end"] * SR)] = 10 ** (-13 / 20)
    k = int(0.2 * SR)
    duck = np.convolve(duck, np.ones(k) / k, mode="same")
    mus *= duck * np.clip(t / 0.4, 0, 1) * np.clip((TOTAL - t) / 1.2, 0, 1)

    # SFX
    def whoosh(d=0.5):
        tt = np.arange(int(d * SR)) / SR
        nz = rng.standard_normal(len(tt))
        pos = np.sin(np.pi * tt / d)
        x = sum(sosfilt(sos("band", [lo, hi]), nz) * np.exp(-((pos * 3 - kk) ** 2))
                for kk, (lo, hi) in enumerate([(300, 900), (800, 2400), (2000, 6000), (4000, 11000)]))
        return x * np.sin(np.pi * tt / d) ** 2 * 0.7

    def key_click():
        tt = np.arange(int(0.035 * SR)) / SR
        return (sosfilt(sos("band", [1500, 6000]), rng.standard_normal(len(tt))) * 0.6
                + np.sin(2 * np.pi * 180 * tt) * 0.3) * np.exp(-tt * 140)

    def shimmer(d=1.6):
        tt = np.arange(int(d * SR)) / SR
        return sum(np.sin(2 * np.pi * f * tt) * np.exp(-tt * r) * 0.13
                   for f, r in [(1760, 2.2), (2349, 2.8), (2960, 3.2), (3520, 3.8)])

    def impact(d=1.4):
        tt = np.arange(int(d * SR)) / SR
        return (np.sin(2 * np.pi * np.cumsum(50 + 80 * np.exp(-tt * 9)) / SR) * np.exp(-tt * 3.2)
                + sosfilt(sos("band", [700, 5000]), rng.standard_normal(len(tt))) * np.exp(-tt * 16) * 0.5) * 0.8

    def riser(d=1.2):
        tt = np.arange(int(d * SR)) / SR
        return (np.sin(2 * np.pi * np.cumsum(300 + 1500 * (tt / d) ** 2) / SR) * 0.25
                + sosfilt(sos("band", [1000, 8000]), rng.standard_normal(len(tt))) * 0.5) * (tt / d) ** 2

    ev = [(0.0, whoosh(0.8), -6), (0.35, shimmer(), -10)]
    # typing ticks on the template's text reveals (MEMPERSEMBAHKAN, SUARA KEPIMPINAN, BERSAMA)
    for a, b in [(2.0, 2.55), (3.0, 3.5), (4.2, 4.55)]:
        for x in np.arange(a, b, 0.045):
            ev.append((x, key_click(), -12))
    card = next(s for s in SEGS if s["kind"] == "card")
    ev += [(card["start"] - 0.1, impact(), -4), (card["start"] + 0.15, shimmer(2.0), -8)]
    for s_, line_start, _dy, fp, _sz, _c in CARD_LINES:
        cps = 26 if fp == F_BL else 40
        for j in range(len(s_)):
            ev.append((card["start"] + line_start + j / cps, key_click(), -16))
    for s in SEGS:
        if s["kind"] == "bite":
            ev.append((s["start"] - 0.15, whoosh(0.35), -14))
    end = SEGS[-1]
    ev += [(end["start"] - 1.2, riser(1.2), -10), (end["start"], impact(), -3), (end["start"] + 1.9, impact(1.0), -6),
           (end["start"] + 2.9, shimmer(1.5), -9)]
    sfx = np.zeros(n)
    for at, x, g in ev:
        i0 = int(max(0, at) * SR)
        e = min(n, i0 + len(x))
        sfx[i0:e] += x[: e - i0] * 10 ** (g / 20)

    def norm(x, target):
        return x * 10 ** ((target - meter.integrated_loudness(x)) / 20)

    voice = norm(voice, -16)
    mus = norm(mus, -19)
    sfx = norm(sfx, -21)
    out = {}
    for tag, mono in [("", voice + mus + sfx), ("_tanpa_muzik", voice + sfx)]:
        st = np.stack([mono, mono], 1)
        st = norm(st, -14)
        p = EXPORT / f"_fbk_{GUEST_ID}{tag}.wav"
        wavfile.write(p, SR, st.astype(np.float32))
        lim = EXPORT / f"_fbk_{GUEST_ID}{tag}_l.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(p), "-af",
                        "aresample=192000,alimiter=limit=0.84:attack=3:release=60:level=disabled,aresample=48000",
                        "-c:a", "pcm_s24le", str(lim)], check=True)
        p.unlink()
        out[tag] = lim
    return out


# ---------------------------------------------------------------- main
def frames():
    """Sequential decoding per segment (fast), card frames drawn."""
    for s in SEGS:
        nfr = int(round((s["end"] - s["start"]) * FPS))
        if s["kind"] == "card":
            for k in range(nfr):
                yield guest_card(k / FPS)
            continue
        path = TEMPLATE if s["kind"] == "tpl" else INTERVIEW
        p = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", f"{s['src']:.3f}", "-i", str(path), "-frames:v", str(nfr),
                              "-vf", f"fps={FPS},scale={W}:{H}:flags=lanczos,format=rgb24", "-f", "rawvideo", "-"],
                             stdout=subprocess.PIPE)
        last = None
        for k in range(nfr):
            b = p.stdout.read(W * H * 3)
            fr = Image.frombuffer("RGB", (W, H), b) if len(b) == W * H * 3 else last
            last = fr
            if s["kind"] == "tpl":
                yield fr
            else:
                yield bite_from(fr, k / FPS, s)
        p.stdout.close()
        p.wait()


def bite_from(fr, t, s):
    global grab
    orig = grab
    grab = lambda *_a, **_k: fr          # reuse the bite() drawing with the already-decoded frame
    try:
        return bite(t, s)
    finally:
        grab = orig


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "render"
    EXPORT.mkdir(exist_ok=True)
    if cmd == "timeline":
        for s in SEGS:
            print(f'{s["kind"]:5s} {s["start"]:6.2f}-{s["end"]:6.2f}', s.get("sub", ""))
        print("total", round(TOTAL, 2))
        return
    if cmd == "preview":
        (EXPORT / "qc").mkdir(exist_ok=True)
        for ts in sys.argv[2].split(","):
            render(float(ts)).save(EXPORT / "qc" / f"fbk_{GUEST_ID}_{float(ts):05.2f}.jpg", quality=90)
            print("still", ts, seg_at(float(ts))["kind"])
        return
    vid = EXPORT / f"_fbk_{GUEST_ID}_video.mp4"
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                            "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "slow", "-crf", "17",
                            "-pix_fmt", "yuv420p", str(vid)], stdin=subprocess.PIPE)
    for fr in frames():
        enc.stdin.write(fr.tobytes())
    enc.stdin.close()
    enc.wait()
    for tag, wav in build_audio().items():
        out = EXPORT / f"suara_fbk_teaser_{GUEST_ID}{tag}.mp4"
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
