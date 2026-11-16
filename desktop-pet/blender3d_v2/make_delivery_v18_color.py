# -*- coding: utf-8 -*-
"""v18 多色交付打包：GIF 动效 + 联系表 + 105px 对照。

用法：
    python make_delivery_v18_color.py green

只读 frames_v18_<色名> 的成片，不改帧数据。产出（照蓝色版结构）：
    preview_opening.gif / preview_breath.gif
    preview_final_sheet.png / preview_105px_compare.png
    MANIFEST_MD5.txt
"""
import hashlib
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import png16_probe as P

PROJ = r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"
V17 = os.path.join(PROJ, "frames_v17_16bit")
BG = 235.0 / 255.0

LABEL = {"green": "绿色 · 空闲/完成", "orange": "橙色 · 等你确认",
         "red": "红色 · 出错了"}


def read(path):
    a = P.read_png16(path).astype(np.float32) / 65535.0
    return a[..., :3], a[..., 3]


def comp(rgb, al):
    return np.clip(rgb * al[..., None] + BG * (1 - al[..., None]), 0, 1)


def flatten(path, size=None):
    rgb, al = read(path)
    im = Image.fromarray((comp(rgb, al) * 255).astype(np.uint8))
    if size:
        im = im.resize((size, size), Image.LANCZOS)
    return im


def make_gif(frames, out, duration_ms=50):
    """逐帧独立量化 —— 不能共用第一帧的调色板（谷值是暖白、峰值是主色，
    共用调色板会把峰值量化成灰紫，蓝色版踩过这个坑）。"""
    pframes = [f.convert("RGB").quantize(colors=255, method=Image.MEDIANCUT,
                                         dither=Image.NONE) for f in frames]
    pframes[0].save(out, save_all=True, append_images=pframes[1:],
                    duration=duration_ms, loop=0, optimize=False, disposal=2)
    print("GIF", os.path.basename(out), "%d frames" % len(frames))


def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main(color):
    root = os.path.join(PROJ, "frames_v18_%s" % color)
    if not os.path.isdir(root):
        raise SystemExit("no such dir: " + root)

    a_frames = [flatten(os.path.join(root, "A_open", "%02d.png" % i))
                for i in range(25)]
    make_gif(a_frames, os.path.join(root, "preview_opening.gif"))

    b_frames = [flatten(os.path.join(root, "B_breath_full", "%02d.png" % i))
                for i in range(40)]
    make_gif(b_frames, os.path.join(root, "preview_breath.gif"))

    # ---- 最终联系表 ----
    font = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 17)
    rows = [
        [("A_open", "%02d" % i, "开合 %d/24" % i) for i in (0, 6, 12, 18, 24)],
        [("B_breath_full", "%02d" % i, "呼吸 %d/39" % i)
         for i in (0, 10, 20, 30, 39)],
        [("B_breath_glowonly", "%02d" % i, "纯辉光 %d/39" % i)
         for i in (0, 10, 20, 30, 39)],
    ]
    cell, pad, head = 296, 8, 44
    sheet = Image.new("RGB", (5 * (cell + pad) + pad,
                              head + 3 * (cell + 26 + pad) + pad), (26, 26, 30))
    d = ImageDraw.Draw(sheet)
    d.text((pad + 2, 9),
           "v18 %s · 交付联系表（A 25 帧 / B 40 帧 / B2 40 帧）" % LABEL[color],
           fill=(255, 255, 255),
           font=ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 19))
    for r, row in enumerate(rows):
        y = head + r * (cell + 26 + pad)
        for c, (layer, idx, label) in enumerate(row):
            x = pad + c * (cell + pad)
            im = flatten(os.path.join(root, layer, idx + ".png")).resize(
                (cell, cell), Image.LANCZOS)
            sheet.paste(im, (x, y))
            d.text((x + 2, y + cell + 4), label, fill=(206, 206, 214), font=font)
    sheet.save(os.path.join(root, "preview_final_sheet.png"))
    print("PNG preview_final_sheet.png", sheet.size)

    # ---- 105px 对照（v17 / 峰值 / 谷值） ----
    def at105(path):
        rgb, al = read(path)
        c = comp(rgb, al)
        return np.asarray(Image.fromarray((c * 255).astype(np.uint8))
                          .resize((105, 105), Image.LANCZOS)).astype(np.float32) / 255.0

    items = [(os.path.join(V17, "shell_24.png"), "v17 原版（暖白）"),
             (os.path.join(root, "B_breath_full", "20.png"), "%s 峰值" % color),
             (os.path.join(root, "B_breath_full", "00.png"), "%s 谷值（暖白）" % color)]
    f2 = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 18)
    cmp_sheet = Image.new("RGB", (3 * 420, 450), (30, 30, 34))
    dc = ImageDraw.Draw(cmp_sheet)
    for i, (p, label) in enumerate(items):
        a = at105(p)
        im = Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8)).resize(
            (410, 410), Image.NEAREST)
        cmp_sheet.paste(im, (i * 420 + 5, 5))
        dc.text((i * 420 + 8, 420), label, fill=(255, 255, 255), font=f2)
    cmp_sheet.save(os.path.join(root, "preview_105px_compare.png"))
    print("PNG preview_105px_compare.png", cmp_sheet.size)

    # ---- MD5 清单（无 BOM，三列：md5  相对路径  字节数） ----
    rows_out = []
    for dirpath, _, files in os.walk(root):
        for fn in files:
            if fn == "MANIFEST_MD5.txt":
                continue
            full = os.path.join(dirpath, fn)
            rel = os.path.relpath(full, PROJ)
            rows_out.append((rel, md5(full), os.path.getsize(full)))
    rows_out.sort()
    with open(os.path.join(root, "MANIFEST_MD5.txt"), "w",
              encoding="utf-8", newline="\n") as fh:
        for rel, h, sz in rows_out:
            fh.write("%s  %s  %d\n" % (h, rel, sz))
    print("MANIFEST_MD5.txt", len(rows_out), "entries")


if __name__ == "__main__":
    main((sys.argv[1] if len(sys.argv) > 1 else "green").lower())
