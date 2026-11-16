# -*- coding: utf-8 -*-
"""v18 蓝色完整版：生成动效预览（GIF）+ 最终交付联系表。

只读 frames_v18_blue 的成片，不改任何帧数据。产出：
  preview_opening.gif    A 层 25 帧开合（20fps = 1.25s）
  preview_breath.gif     B 层 40 帧呼吸（20fps = 2.0s，无缝循环）
  preview_glowonly.gif   B2 层纯辉光（同上）
  preview_final_sheet.png  最终交付联系表（A/B 各取代表帧）
"""
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import png16_probe as P

PROJ = r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"
ROOT = os.path.join(PROJ, "frames_v18_blue")
BG = 235.0 / 255.0
CHECKER = (238, 238, 241)


def read(path):
    a = P.read_png16(path).astype(np.float32) / 65535.0
    return a[..., :3], a[..., 3]


def comp(rgb, al, bg=BG):
    return np.clip(rgb * al[..., None] + bg * (1 - al[..., None]), 0, 1)


def flatten(path, size=None):
    rgb, al = read(path)
    im = Image.fromarray((comp(rgb, al) * 255).astype(np.uint8))
    if size:
        im = im.resize((size, size), Image.LANCZOS)
    return im


def make_gif(frames, out, duration_ms=50, loop=0):
    """frames: list of PIL Images。

    ⚠ 不能拿第一帧的调色板套全部帧——呼吸序列第 0 帧是暖白珍珠，
    那套调色板里几乎没有蓝，峰值帧会被量化成灰紫（实测过，整段动画发灰）。
    必须逐帧独立量化。
    """
    pframes = [f.convert("RGB").quantize(colors=255, method=Image.MEDIANCUT,
                                         dither=Image.NONE) for f in frames]
    pframes[0].save(out, save_all=True, append_images=pframes[1:],
                    duration=duration_ms, loop=loop, optimize=False,
                    disposal=2)
    print("GIF", os.path.basename(out), "%d frames" % len(frames))


def main():
    # ---- A 层开合 ----
    a_frames = [flatten(os.path.join(ROOT, "A_open", "%02d.png" % i))
                for i in range(25)]
    make_gif(a_frames, os.path.join(ROOT, "preview_opening.gif"), 50)

    # ---- B 层呼吸（循环）----
    b_frames = [flatten(os.path.join(ROOT, "B_breath_full", "%02d.png" % i))
                for i in range(40)]
    make_gif(b_frames, os.path.join(ROOT, "preview_breath.gif"), 50)

    # ---- B2 层纯辉光 ----
    g_frames = [flatten(os.path.join(ROOT, "B_breath_glowonly", "%02d.png" % i))
                for i in range(40)]
    make_gif(g_frames, os.path.join(ROOT, "preview_glowonly.gif"), 50)

    # ---- 最终交付联系表 ----
    font = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 17)
    rows = [
        [("A_open", "%02d" % i, "开合 %d/24" % i) for i in (0, 6, 12, 18, 24)],
        [("B_breath_full", "%02d" % i, "呼吸 %d/39" % i)
         for i in (0, 10, 20, 30, 39)],
        [("B_breath_glowonly", "%02d" % i, "纯辉光 %d/39" % i)
         for i in (0, 10, 20, 30, 39)],
    ]
    cell = 296
    pad = 8
    head = 44
    sheet = Image.new("RGB",
                      (5 * (cell + pad) + pad,
                       head + 3 * (cell + 26 + pad) + pad), (26, 26, 30))
    d = ImageDraw.Draw(sheet)
    d.text((pad + 2, 9),
           "v18 蓝色辉光 · 最终交付（A 开合 25 帧 / B 呼吸 40 帧 / B2 纯辉光 40 帧）",
           fill=(255, 255, 255), font=ImageFont.truetype(
               r"C:\Windows\Fonts\msyh.ttc", 19))
    for r, row in enumerate(rows):
        y = head + r * (cell + 26 + pad)
        for c, (layer, idx, label) in enumerate(row):
            x = pad + c * (cell + pad)
            im = flatten(os.path.join(ROOT, layer, idx + ".png")).resize(
                (cell, cell), Image.LANCZOS)
            sheet.paste(im, (x, y))
            d.text((x + 2, y + cell + 4), label, fill=(206, 206, 214), font=font)
    out = os.path.join(ROOT, "preview_final_sheet.png")
    sheet.save(out)
    print("PNG", os.path.basename(out), sheet.size)


if __name__ == "__main__":
    main()
