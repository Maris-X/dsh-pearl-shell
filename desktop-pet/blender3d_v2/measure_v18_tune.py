# -*- coding: utf-8 -*-
"""探针测量 + 拼图（用 bundled python 跑，不是 Blender）。

用法：python measure_v18_tune.py
"""
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

PROJ = r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"
sys.path.insert(0, PROJ)
import png16_probe as P

BLUE_DIR = os.path.join(PROJ, "frames_v18_blue")
TUNE = os.path.join(PROJ, "renders", "v18_tune")
BG = 235.0 / 255.0

NOTES = {
    "o5_glow_nob2": "orange GLOW→#EE9A00",
    "o6_glow_deep": "orange GLOW→#F09A00",
    "r4_glow_g0b": "red GLOW→#E83040",
    "r5_glow_deep": "red GLOW→#E02434",
    "g1_default": "green 默认",
    "g2_glow_norb": "green GLOW→#00BF6E",
}
ORDER = ["g1_default", "g2_glow_norb", "o5_glow_nob2",
         "o6_glow_deep", "r4_glow_g0b", "r5_glow_deep"]


def rd(path):
    a = P.read_png16(path).astype(np.float32) / 65535.0
    return a[..., :3], a[..., 3]


g_rgb, g_al = rd(os.path.join(BLUE_DIR, "B_breath_glowonly", "20.png"))
mm = g_al > 0.999
ys, xs = np.nonzero(mm)
cy, cx = ys.mean(), xs.mean()
rp = np.sqrt(mm.sum() / np.pi)
yy, xx = np.mgrid[0:512, 0:512]
r = np.hypot(xx - cx, yy - cy)
pearl = r < rp * 0.85
ring = (r >= rp * 1.05) & (r <= rp * 1.60)


def main():
    tiles = []
    for tag in ORDER:
        path = os.path.join(TUNE, tag + ".png")
        rgb, al = rd(path)
        c = np.clip(rgb * al[..., None] + BG * (1 - al[..., None]), 0, 1)
        pm = c[pearl].mean(0)
        rm = c[ring].mean(0)
        print("%-14s 珍珠 #%02X%02X%02X  rgb=%s  雾圈=%s"
              % (tag, *((pm * 255).round().astype(int)),
                 np.round(pm, 3), np.round(rm, 3)))
        tiles.append((tag, c))

    font = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 18)
    sheet = Image.new("RGB", (3 * 400 + 20, 2 * 430 + 20), (26, 26, 30))
    d = ImageDraw.Draw(sheet)
    for k, (tag, c) in enumerate(tiles):
        x = 10 + (k % 3) * 400
        y = 10 + (k // 3) * 430
        sheet.paste(Image.fromarray((c * 255).astype(np.uint8)).resize((390, 390)),
                    (x, y))
        d.text((x + 3, y + 394), NOTES[tag], fill=(232, 232, 238), font=font)
    out = os.path.join(TUNE, "sheet_tune.png")
    sheet.save(out)
    print("SHEET", out)


if __name__ == "__main__":
    main()
