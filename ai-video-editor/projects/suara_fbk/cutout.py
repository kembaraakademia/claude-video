"""Cut a portrait out of its smooth studio background (GrabCut seeded by the background gradient).

usage: python cutout.py <photo> <out.png> <face_cx,face_cy,face_rx,face_ry> <body_top_frac>
       face values are fractions of the image size.
"""
import sys

import cv2
import numpy as np
from PIL import Image


def cut(src, dst, face, body_top):
    img = cv2.imread(src)
    if img.shape[2] == 4:
        img = img[..., :3]
    h, w = img.shape[:2]
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB).astype(np.float32)
    rowbg = (lab[:, :25].mean(1) + lab[:, -25:].mean(1)) / 2        # per-row background colour (gradient)
    d = np.linalg.norm(lab - rowbg[:, None, :], axis=2)
    mask = np.full((h, w), cv2.GC_PR_BGD, np.uint8)
    mask[d > 30] = cv2.GC_PR_FGD
    mask[d < 5] = cv2.GC_BGD
    fx, fy, rx, ry = face
    cv2.ellipse(mask, (int(w * fx), int(h * fy)), (int(w * rx), int(h * ry)), 0, 0, 360, cv2.GC_FGD, -1)
    mask[int(h * body_top):, int(w * 0.15):int(w * 0.85)] = cv2.GC_FGD
    bgd, fgd = np.zeros((1, 65)), np.zeros((1, 65))
    cv2.grabCut(img, mask, None, bgd, fgd, 8, cv2.GC_INIT_WITH_MASK)
    m = np.where((mask == 1) | (mask == 3), 255, 0).astype(np.uint8)
    outer = np.zeros((h, w), bool)
    outer[:, :int(w * 0.30)] = True
    outer[:, int(w * 0.72):] = True
    m[(d < 18) & outer] = 0
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))
    n, lab_, st, _ = cv2.connectedComponentsWithStats(m)
    big = 1 + np.argmax(st[1:, cv2.CC_STAT_AREA])
    m = np.where(lab_ == big, 255, 0).astype(np.uint8)
    ff = m.copy()
    cv2.floodFill(ff, None, (0, 0), 128)
    m[ff == 0] = 255
    m = cv2.GaussianBlur(m, (0, 0), 1.4)
    rgba = np.dstack([cv2.cvtColor(img, cv2.COLOR_BGR2RGB), m])
    Image.fromarray(rgba).save(dst)


if __name__ == "__main__":
    cut(sys.argv[1], sys.argv[2], tuple(float(v) for v in sys.argv[3].split(",")), float(sys.argv[4]))
