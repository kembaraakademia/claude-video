"""Audio for the MAKHARIJUL HURUF edit: voice (from tight clips, per-clip loudness matched) + original music
bed (oud / pad / soft daf, maqam Hijaz on D, ducked under speech) + SFX on the graphics, -14 LUFS stereo,
true peak <= -1 dBTP. Muxes with export/_makhraj_video.mp4.

usage: python mix.py
"""
import pathlib
import subprocess

import numpy as np
import pyloudnorm as pyln
from scipy.io import wavfile
from scipy.signal import butter, fftconvolve, lfilter, sosfilt

import content as K

HERE = pathlib.Path(__file__).parent
EXPORT = HERE.parent.parent / "export"
SR = 48000
TL = K.timeline()
N = int(TL["duration"] * SR) + SR
rng = np.random.default_rng(12)
TARGET = -14.0


def sos(kind, f):
    return butter(2, f, btype=kind, fs=SR, output="sos")


def db(x):
    return 10 ** (x / 20)


# ---------------------------------------------------------------- voice
def voice_track():
    meter = pyln.Meter(SR)
    v = np.zeros(N)
    af = ("highpass=f=85,afftdn=nf=-30,equalizer=f=250:t=q:w=1:g=-2,equalizer=f=3200:t=q:w=1.2:g=2,"
          "acompressor=threshold=-22dB:ratio=2.5:attack=8:release=150:makeup=2,aresample=48000")
    cache = {}
    for s in TL["clips"]:
        if s["stem"] not in cache:          # loudness per source clip, measured once on the whole tight clip
            tmp = EXPORT / f"_v_{s['stem']}.wav"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(s["path"]), "-af", af, "-ac", "1", str(tmp)],
                           check=True)
            _, x = wavfile.read(tmp)
            tmp.unlink()
            x = x.astype(np.float64) / 32768
            cache[s["stem"]] = x * db(-16 - meter.integrated_loudness(x))
        x = cache[s["stem"]][int(s["inp"] * SR):int((s["inp"] + s["dur"]) * SR)].copy()
        f = int(SR * 0.03)
        x[:f] *= np.linspace(0, 1, f)
        x[-f:] *= np.linspace(1, 0, f)
        i = int(s["start"] * SR)
        v[i:i + len(x)] += x[: max(0, min(len(x), N - i))]
    return v


# ---------------------------------------------------------------- music (original)
def hz(m):
    return 440 * 2 ** ((m - 69) / 12)


def oud(m, d=1.6, vel=1.0):
    f = hz(m)
    p = int(round(SR / f))
    n = int(SR * d)
    exc = np.zeros(n)
    exc[:p] = lfilter([0.6, 0.4], [1], rng.uniform(-1, 1, p)) * vel
    a = np.zeros(p + 2)
    a[0] = 1
    a[p] -= 0.4965
    a[p + 1] -= 0.4965
    y = lfilter([1], a, exc)
    y = y * 0.7 + sosfilt(sos("band", [150, 320]), y) * 0.6 + sosfilt(sos("band", [1800, 3200]), y) * 0.25
    return y * np.minimum(1, (n - np.arange(n)) / (SR * 0.05)) * 0.3


def music_track():
    out = np.zeros(N)
    t = np.arange(N) / SR
    bpm = 92
    beat = 60 / bpm
    bar = beat * 4
    D, Eb, Fs, G, A, Bb, C = 62, 63, 66, 67, 69, 70, 72          # Hijaz on D
    scale = [D, Eb, Fs, G, A, Bb, C, D + 12]
    chords = [(50, 54, 57), (55, 58, 62), (48, 51, 55), (50, 54, 57)]
    for k in range(int(N / SR / bar) + 1):                       # pad
        ch = chords[(k // 2) % 4]
        i0, i1 = int(k * bar * SR), min(N, int((k + 1) * bar * SR))
        tt = t[i0:i1] - k * bar
        env = np.minimum(1, tt / 0.4) * np.minimum(1, (bar - tt) / 0.4)
        for m in ch:
            ph = 2 * np.pi * hz(m) * tt
            out[i0:i1] += (np.sin(ph) + 0.3 * np.sin(2 * ph)) * env * 0.05
    pats = [[0, 2, 4, 2, 3, 2, 1, 2], [3, 5, 7, 5, 4, 3, 2, 3], [6, 1, 3, 1, 2, 1, 0, 1], [0, 4, 2, 4, 3, 2, 1, 0]]
    for k in range(int(N / SR / bar)):                           # oud 8ths
        pat = pats[(k // 2) % 4]
        for j, deg in enumerate(pat):
            st = int((k * bar + j * beat / 2) * SR)
            x = oud(scale[deg] - 12, vel=(1.0 if j % 2 == 0 else 0.7))
            e = min(N, st + len(x))
            out[st:e] += x[: e - st]
    for b in range(int(N / SR / beat)):                           # soft daf: dum on 1&3, tek on offbeats
        st = int(b * beat * SR)
        n = int(SR * 0.3)
        s_ = np.arange(n) / SR
        if b % 2 == 0:
            x = np.sin(2 * np.pi * np.cumsum(90 * np.exp(-s_ * 6) + 60) / SR) * np.exp(-s_ * 9) * 0.35
        else:
            x = sosfilt(sos("band", [1500, 5000]), rng.standard_normal(n)) * np.exp(-s_ * 50) * 0.12
        e = min(N, st + n)
        out[st:e] += x[: e - st]
    # small room reverb
    n = int(SR * 1.8)
    ir = rng.standard_normal(n) * np.exp(-6.9 * np.arange(n) / SR / 1.8)
    ir = sosfilt(sos("low", 5000), ir)
    ir /= np.sqrt((ir ** 2).sum())
    out = out * 0.75 + fftconvolve(out, ir)[:N] * 0.25
    out = sosfilt(sos("high", 70), out)
    out *= np.minimum(1, t / 1.0) * np.clip((TL["duration"] - t) / 2.0, 0, 1)
    return out


def duck(v):
    hop = int(SR * 0.02)
    fr = len(v) // hop
    lvl = 20 * np.log10(np.sqrt(np.mean(v[: fr * hop].reshape(fr, hop) ** 2, axis=1)) + 1e-9)
    act = lvl > -42
    held = act.copy()
    for k in range(1, 18):
        held[k:] |= act[:-k]
    target = np.where(held, -24.0, -15.0)                    # music under speech / in short gaps
    tt = np.arange(fr) * 0.02
    for s in TL["segments"]:
        if s["kind"] == "card":
            target[(tt >= s["start"] + 0.2) & (tt <= s["end"] - 0.2)] = -7.0   # full on title cards
    g = np.empty(fr)
    cur = target[0]
    for i, tg in enumerate(target):
        c = np.exp(-20 / 160) if tg < cur else np.exp(-20 / 700)
        cur = c * cur + (1 - c) * tg
        g[i] = cur
    return np.interp(np.arange(N) / SR, tt, g)


# ---------------------------------------------------------------- SFX
def whoosh(d=0.6):
    t = np.arange(int(SR * d)) / SR
    nz = rng.standard_normal(len(t))
    pos = np.sin(np.pi * t / d)
    x = sum(sosfilt(sos("band", [lo, hi]), nz) * np.exp(-((pos * 3 - k) ** 2))
            for k, (lo, hi) in enumerate([(300, 900), (800, 2400), (2000, 6000), (4000, 11000)]))
    return x * np.sin(np.pi * t / d) ** 2 * 0.6


def pop(f=900, d=0.1):
    t = np.arange(int(SR * d)) / SR
    return np.sin(2 * np.pi * np.cumsum(f * np.exp(-t * 18) + 200) / SR) * np.exp(-t * 35) * 0.6


def chime(f=1174.7, d=1.6):
    t = np.arange(int(SR * d)) / SR
    return sum(a * np.sin(2 * np.pi * f * k * t) * np.exp(-t * dc) for k, a, dc in
               [(1, 1, 2), (2.76, .4, 3.5), (5.4, .15, 6)]) * 0.3


def page(d=0.35):
    t = np.arange(int(SR * d)) / SR
    return sosfilt(sos("band", [1200, 7000]), rng.standard_normal(len(t))) * np.sin(np.pi * t / d) ** 3 * 0.5


def sfx_track():
    ev = []
    for s in TL["segments"]:
        if s["kind"] == "card":
            ev += [(s["start"] - 0.2, whoosh(0.7), -6), (s["start"] + 0.5, chime(), -9)]
            if s["card"].get("letters"):
                for i in range(len(s["card"]["letters"])):
                    ev.append((s["start"] + 0.25 + 0.35 * i, pop(700 + 200 * i), -8))
    for tc in TL["cuts"]:
        ev.append((tc - 0.15, whoosh(0.35), -14))
    for p in TL["panels"]:
        ev += [(p["t0"] - 0.1, page(), -9)]
        for it in p.get("items", []) + p.get("words", []) + p.get("points", []):
            if it[0] is not None:
                ev.append((it[0], pop(1000, 0.08), -13))
    for l in TL["lowers"]:
        ev.append((l["t0"], whoosh(0.4), -12))
    for b in TL["badges"]:
        ev.append((b["t0"], pop(800), -11))
    out = np.zeros(N)
    for at, x, g in ev:
        i = int(max(0, at) * SR)
        e = min(N, i + len(x))
        out[i:e] += x[: e - i] * db(g)
    return out


def main():
    meter = pyln.Meter(SR)
    v = voice_track()
    mus = music_track()
    mus *= db(TARGET - meter.integrated_loudness(mus)) * db(duck(v))
    sfx = sfx_track()
    sfx *= db(TARGET - 12 - meter.integrated_loudness(sfx))
    video = EXPORT / "_makhraj_video.mp4"
    for tag, mono in [("", v + mus + sfx), ("_nomusic", v + sfx)]:
        st = np.stack([mono, mono], 1)
        st *= db(TARGET - meter.integrated_loudness(st))
        raw = EXPORT / f"_mx{tag}.wav"
        wavfile.write(raw, SR, st.astype(np.float32))
        lim = EXPORT / f"_mx{tag}_l.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(raw), "-af",
                        "aresample=192000,alimiter=limit=0.84:attack=3:release=60:level=disabled,aresample=48000",
                        "-c:a", "pcm_s24le", str(lim)], check=True)
        raw.unlink()
        out = EXPORT / f"makhraj_huruf_16x9{tag}.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-i", str(lim), "-map", "0:v", "-map", "1:a",
                        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart",
                        str(out)], check=True)
        lim.unlink()
        r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(out), "-af", "ebur128=peak=true", "-f", "null", "-"],
                           capture_output=True, text=True).stderr
        s = " ".join(r[r.rfind("Summary:"):].split())
        print(out.name, s[s.find("I:"):s.find("I:") + 14], s[s.find("Peak:"):s.find("Peak:") + 18])


if __name__ == "__main__":
    main()
