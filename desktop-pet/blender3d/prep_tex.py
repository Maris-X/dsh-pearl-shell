# -*- coding: utf-8 -*-
"""Prepare 2D texture crops for the textured 3D shell test.

Inputs : _design/closed_raw.png, open_raw.png
Outputs: blender3d/textures/{front_back,tray}.png + meta.json
Background is flood-filled with a shell-purple so the texture can wrap the mesh
without white fringes.
"""
import json
import math
import os
from collections import deque

from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DESIGN = os.path.join(ROOT, "_design")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "textures")
os.makedirs(OUT, exist_ok=True)

FILL = (128, 92, 176)


def clean_and_crop(img: Image.Image, keep=None, fill_circle=None, hole_color=None):
    img = img.convert("RGBA")
    w, h = img.size
    px = img.load()
    keep = keep or (lambda x, y: True)

    def near_white(c):
        r, g, b, a = c
        return a == 0 or (r > 235 and g > 235 and b > 235 and max(r, g, b) - min(r, g, b) < 14)

    # BFS from all border pixels through near-white background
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

    # foreground bbox (limited to keep region if given)
    xs, ys = [], []
    for y in range(h):
        for x in range(w):
            if (x, y) in bg or not keep(x, y):
                continue
            xs.append(x)
            ys.append(y)
    if not xs:
        raise RuntimeError("empty mask")
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    pad = 2
    x0, x1 = max(0, x0 - pad), min(w - 1, x1 + pad)
    y0, y1 = max(0, y0 - pad), min(h - 1, y1 + pad)
    crop = img.crop((x0, y0, x1 + 1, y1 + 1))
    cw, ch = crop.size
    cp = crop.load()
    for y in range(ch):
        for x in range(cw):
            ox, oy = x + x0, y + y0
            if (ox, oy) in bg or not keep(ox, oy):
                cp[x, y] = FILL + (255,)
    if fill_circle:
        cx, cy, rad = fill_circle
        lx, ly = cx - x0, cy - y0
        mirror = crop.copy()
        mp = mirror.load()
        for y in range(ch):
            for x in range(cw):
                if (x - lx) ** 2 + (y - ly) ** 2 > rad * rad:
                    continue
                mx = int(2 * lx - x)
                if 0 <= mx < cw and (mx - lx) ** 2 + (y - ly) ** 2 > rad * rad:
                    r, g, b, a = mp[mx, y]
                    if a > 0 and not (r == FILL[0] and g == FILL[1] and b == FILL[2]):
                        cp[x, y] = (r, g, b, 255)
                        continue
                cp[x, y] = (hole_color or FILL) + (255,)
    return crop, (x0, y0, x1 + 1, y1 + 1)


closed = Image.open(os.path.join(DESIGN, "closed_raw.png"))
open_img = Image.open(os.path.join(DESIGN, "open_raw.png"))

front, front_box = clean_and_crop(closed)
front.save(os.path.join(OUT, "front.png"))

# open back fan (upper part) and front tray (lower part)
back, back_box = clean_and_crop(open_img, keep=lambda x, y: y < 470, fill_circle=(250, 470, 78), hole_color=(188, 158, 228))
back.save(os.path.join(OUT, "back.png"))

# tray: lower part; pearl is around (250, 510); fill it with lavender
tray, tray_box = clean_and_crop(
    open_img, keep=lambda x, y: y > 410, fill_circle=(250, 505, 78), hole_color=(202, 174, 236)
)
tray.save(os.path.join(OUT, "tray.png"))

meta = {
    "front_box": front_box,
    "back_box": back_box,
    "tray_box": tray_box,
}
with open(os.path.join(OUT, "meta.json"), "w", encoding="utf-8") as fh:
    json.dump(meta, fh, ensure_ascii=False, indent=2)
print(OUT, meta)
