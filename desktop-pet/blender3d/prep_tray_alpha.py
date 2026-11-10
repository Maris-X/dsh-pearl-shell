# -*- coding: utf-8 -*-
"""Tray cutout with real alpha: background and pearl hole transparent."""
import os
from collections import deque

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(ROOT, "_design", "open_raw.png")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "textures", "tray_alpha.png")

img = Image.open(SRC).convert("RGBA")
w, h = img.size
px = img.load()


def near_white(c):
    r, g, b, a = c
    return a == 0 or (r > 232 and g > 232 and b > 232 and max(r, g, b) - min(r, g, b) < 16)


bg = set()
q = deque()
for x in range(w):
    for y in (0, h - 1):
        if near_white(px[x, y]):
            q.append((x, y))
for y in range(h):
    for x in (0, w - 1):
        if near_white(px[x, y]):
            q.append((x, y))
while q:
    x, y = q.popleft()
    if (x, y) in bg or not (0 <= x < w and 0 <= y < h):
        continue
    if not near_white(px[x, y]):
        continue
    bg.add((x, y))
    q.extend(((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)))

# lower tray region only
xs, ys = [], []
for y in range(h):
    for x in range(w):
        if y < 405:
            continue
        if (x, y) in bg:
            continue
        xs.append(x)
        ys.append(y)
x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
pad = 2
x0, x1 = max(0, x0 - pad), min(w - 1, x1 + pad)
y0, y1 = max(0, y0 - pad), min(h - 1, y1 + pad)
crop = img.crop((x0, y0, x1 + 1, y1 + 1))
cw, ch = crop.size
cp = crop.load()
cx, cy, rad = 250 - x0, 505 - y0, 80
for y in range(ch):
    for x in range(cw):
        ox, oy = x + x0, y + y0
        if (ox, oy) in bg or (x - cx) ** 2 + (y - cy) ** 2 <= rad * rad:
            cp[x, y] = (0, 0, 0, 0)
        else:
            # keep original colors, force full alpha
            r, g, b, a = cp[x, y]
            cp[x, y] = (r, g, b, 255)
crop.save(OUT)
print(OUT, crop.size, "bbox", (x0, y0, x1 + 1, y1 + 1))
