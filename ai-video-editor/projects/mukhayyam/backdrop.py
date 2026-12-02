"""Replace the LED-screen title behind each group with the group's own name ("مجموعة <name>").

Per clip:
  1. reference frame = first frame of the trimmed clip; the old title (inside BOX) is detected by colour,
     inpainted away, and the new name is drawn in a similar style -> clean background patch.
  2. every frame: camera motion vs the reference is estimated (ECC affine on the screen area above the
     people); the clean patch is warped onto the frame, but ONLY where the frame still matches the warped
     original screen — anything in front of it (a raised hand, a head) is kept.
Also trims each clip to its cheer window (WINDOWS) with a little lead-in/out.

usage: python backdrop.py [key ...]        -> clean/<key>.mp4
"""
import pathlib
import subprocess
import sys

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = pathlib.Path(__file__).parent
NORM = HERE / "norm"
CLEAN = HERE / "clean"
FONT = HERE.parent.parent / "assets" / "fonts" / "lalezar-arabic-400-normal.woff"
W, H, FPS = 1920, 1080, 30

NAMES = {"aqrab": "أقرب", "aula": "أولى", "afdal": "أفضل", "arwa": "أروع", "aqwa": "أقوى", "anfa": "أنفع",
         "ashja": "أشجع", "amhar": "أمهر"}
# cheer windows (seconds in norm clip) found from the loudness envelope: name + "mumtaz"
WINDOWS = {"aqrab": (1.0, 4.4), "aula": (0.15, 2.6), "afdal": (1.0, 4.0), "arwa": (0.6, 4.2),
           "aqwa": (1.4, 4.4), "anfa": (1.35, 4.2), "ashja": (2.0, 5.0), "amhar": (0.8, 3.9)}
LEAD, TAIL = 0.5, 1.2
# old title box in the reference frame (x0, y0, x1, y1) — stops above the people's heads
BOX = {"aqrab": (570, 228, 1262, 363), "aula": (575, 172, 1262, 286), "afdal": (575, 118, 1255, 254),
       "arwa": (568, 192, 1222, 312), "aqwa": (538, 178, 1212, 298), "anfa": (568, 222, 1252, 342),
       "ashja": (615, 168, 1292, 293), "amhar": (578, 232, 1268, 347)}


def window(key, dur):
    a, b = WINDOWS[key]
    return max(0.0, a - LEAD), min(dur, b + TAIL)


def duration(p):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                                capture_output=True, text=True).stdout)


def text_mask(frame, box):
    """Old title pixels: warm/bright (cream + orange glow) on the blue screen, inside the box."""
    x0, y0, x1, y1 = box
    f = frame.astype(int)
    R, G, B = f[..., 0], f[..., 1], f[..., 2]
    warm = (R > 150) & (R > B + 20) & (G > 95)                # orange / peach edges
    white = (R > 195) & (G > 185) & (B > 175)                 # white letter body
    m = (warm | white).astype(np.uint8)
    out = np.zeros((H, W), np.uint8)
    out[y0:y1, x0:x1] = m[y0:y1, x0:x1]
    out = cv2.dilate(out, np.ones((3, 3), np.uint8), iterations=1)
    out = cv2.morphologyEx(out, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    return out


def new_title(name, box_w, box_h):
    """'مجموعة <name>' in a screen-title style: cream fill, warm orange edge + glow."""
    s = f"مجموعة {name}"
    size = 200
    f = ImageFont.truetype(str(FONT), size, layout_engine=ImageFont.Layout.RAQM)
    bb = f.getbbox(s, direction="rtl", language="ar")
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    sc = min(box_w * 0.92 / tw, box_h * 0.95 / th)
    size = int(size * sc)
    f = ImageFont.truetype(str(FONT), size, layout_engine=ImageFont.Layout.RAQM)
    bb = f.getbbox(s, direction="rtl", language="ar")
    pad = 40
    w, h = bb[2] - bb[0] + 2 * pad, bb[3] - bb[1] + 2 * pad
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).text((pad - bb[0], pad - bb[1]), s, font=f, fill=255, direction="rtl", language="ar")
    edge = Image.new("L", (w, h), 0)
    ImageDraw.Draw(edge).text((pad - bb[0], pad - bb[1]), s, font=f, fill=255, stroke_width=max(2, size // 34),
                              direction="rtl", language="ar")
    yy = np.linspace(0, 1, h)[:, None]
    fill = np.zeros((h, w, 3), np.float32)
    fill[..., 0] = 255
    fill[..., 1] = 252 - 22 * yy
    fill[..., 2] = 246 - 40 * yy
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    glow = Image.new("RGBA", (w, h), (255, 150, 100, 0))
    glow.putalpha(edge.filter(ImageFilter.GaussianBlur(size / 12)).point(lambda v: int(v * 0.3)))
    im.alpha_composite(glow)
    stroke = Image.new("RGBA", (w, h), (240, 150, 112, 0))
    stroke.putalpha(edge)
    im.alpha_composite(stroke)
    body = Image.fromarray(fill.astype(np.uint8)).convert("RGBA")
    body.putalpha(mask)
    im.alpha_composite(body)
    return im.filter(ImageFilter.GaussianBlur(0.8))            # soften like an LED screen


def build_clean_ref(ref, key):
    box = BOX[key]
    m = text_mask(ref, box)
    m = cv2.dilate(m, np.ones((7, 7), np.uint8), iterations=1)
    bgr = cv2.cvtColor(ref, cv2.COLOR_RGB2BGR)
    x0, y0, x1, y1 = box
    mx = 40
    crop = bgr[max(0, y0 - mx):y1 + mx, max(0, x0 - mx):x1 + mx]
    mc = m[max(0, y0 - mx):y1 + mx, max(0, x0 - mx):x1 + mx]
    fixed = cv2.inpaint(crop, mc, 9, cv2.INPAINT_TELEA)
    clean = bgr.copy()
    clean[max(0, y0 - mx):y1 + mx, max(0, x0 - mx):x1 + mx] = fixed
    clean = cv2.cvtColor(clean, cv2.COLOR_BGR2RGB)
    # draw new title centred on the old one
    ys, xs = np.nonzero(text_mask(ref, box))
    cx, cy = (xs.min() + xs.max()) / 2, (ys.min() + ys.max()) / 2
    x0, y0, x1, y1 = box
    avail_h = (y1 - 8) - max(y0, ys.min() - 6)                  # the whole new title must sit inside the box
    tt = new_title(NAMES[key], xs.max() - xs.min(), min(ys.max() - ys.min(), avail_h))
    ink = tt.getchannel("A").point(lambda v: 255 if v > 40 else 0).getbbox()
    ih = ink[3] - ink[1]
    top = int(cy - ih / 2)
    top = min(top, (y1 - 8) - ih)                               # never below the box (people)
    pil = Image.fromarray(clean).convert("RGBA")
    pil.alpha_composite(tt, (int(cx - tt.width / 2), top - ink[1]))
    clean = np.asarray(pil.convert("RGB"))
    # region that we will replace in every frame (box + margin, feathered)
    region = np.zeros((H, W), np.float32)
    region[max(0, y0 - mx):y1 + 8, max(0, x0 - mx):x1 + mx] = 1
    region = cv2.GaussianBlur(region, (0, 0), 6)
    region[y1 + 8:] = 0                                      # never below the box (people)
    return clean, region


def track_mask(box):
    m = np.zeros((H // 4, W // 4), np.uint8)
    m[: box[3] // 4, :] = 255                                # screen area above the heads
    return m


def process(key):
    src = NORM / f"{key}.mp4"
    vs, ve = window(key, duration(src))
    dec = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", f"{vs:.3f}", "-i", str(src), "-t", f"{ve - vs:.3f}",
                            "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    CLEAN.mkdir(exist_ok=True)
    tmpv = CLEAN / f"{key}.v.mp4"
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                            "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "16",
                            "-pix_fmt", "yuv420p", str(tmpv)], stdin=subprocess.PIPE)
    ref = clean = region = refg = None
    tm = track_mask(BOX[key])
    warp = np.eye(2, 3, dtype=np.float32)
    n = 0
    while True:
        b = dec.stdout.read(W * H * 3)
        if len(b) < W * H * 3:
            break
        fr = np.frombuffer(b, np.uint8).reshape(H, W, 3)
        g = cv2.resize(cv2.cvtColor(fr, cv2.COLOR_RGB2GRAY), (W // 4, H // 4), interpolation=cv2.INTER_AREA)
        g = cv2.GaussianBlur(g, (0, 0), 1.0).astype(np.float32)
        if ref is None:
            ref, refg = fr.copy(), g
            clean, region = build_clean_ref(ref, key)
            x0, y0, x1, y1 = BOX[key]
            band = np.zeros((H, W), np.float32)                  # lower 35 % of the title box
            band[int(y1 - 0.35 * (y1 - y0)):, :] = 1
            M = np.eye(2, 3, dtype=np.float32)
        else:
            try:
                _, warp = cv2.findTransformECC(refg, g, warp, cv2.MOTION_AFFINE,
                                               (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 60, 1e-5), tm, 5)
            except cv2.error:
                pass                                         # keep the previous estimate
            M = warp.copy()
            M[:, 2] *= 4                                     # quarter-res -> full-res translation
        wc = cv2.warpAffine(clean, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        wr = cv2.warpAffine(ref, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        wreg = cv2.warpAffine(region, M, (W, H), flags=cv2.INTER_LINEAR)
        wband = cv2.warpAffine(band, M, (W, H), flags=cv2.INTER_LINEAR)
        # occluders: where the current frame no longer looks like the (warped) original screen. Only checked in
        # the lower band of the title (where heads / raised hands can come in front); the upper part is always
        # replaced. The region's median difference is removed so exposure changes don't count as occluders.
        diff = cv2.GaussianBlur(np.abs(fr.astype(np.int16) - wr.astype(np.int16)).max(axis=2).astype(np.float32),
                                (0, 0), 2)
        inreg = wreg > 0.5
        if inreg.any():
            diff -= np.median(diff[inreg])
        occ = ((diff > 45) & (wband > 0.5)).astype(np.uint8)
        occ = cv2.dilate(cv2.morphologyEx(occ, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8)), np.ones((9, 9), np.uint8))
        keep = cv2.GaussianBlur(occ.astype(np.float32), (0, 0), 3)
        a = (wreg * (1 - np.clip(keep, 0, 1)))[..., None]
        out = (fr * (1 - a) + wc * a).astype(np.uint8)
        enc.stdin.write(out.tobytes())
        n += 1
    enc.stdin.close()
    enc.wait()
    dec.wait()
    dst = CLEAN / f"{key}.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(tmpv), "-ss", f"{vs:.3f}", "-t", f"{ve - vs:.3f}",
                    "-i", str(src), "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                    "-shortest", str(dst)], check=True)
    tmpv.unlink()
    print(f"{key}: {n} frames, window {vs:.2f}-{ve:.2f}s")


if __name__ == "__main__":
    keys = sys.argv[1:] or list(NAMES)
    for k in keys:
        process(k)
