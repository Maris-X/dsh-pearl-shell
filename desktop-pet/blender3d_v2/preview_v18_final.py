# -*- coding: utf-8 -*-
"""v18 预览产物生成：联系表 + 105px 小图 + 105px 放大对照 + 呼吸曲线图。

输出（都在 frames_v18_blue/ 下，与任务书第九节的交付结构一致）：
    preview_sheet.png      A 层抽 5 帧 + B 层抽 5 帧的联系表
    preview_105px/         105×105 缩略图（A 抽 5 + B 抽 5 + B2 抽 5）
    preview_105px_zoom.png 上面这批 105px 图 4× 最近邻放大，深灰棋盘底
    preview_breath_curve.png  逐帧亮度（辉光增量）+ 理论 level 曲线对照
"""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

PROJ = r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"
ROOT = os.path.join(PROJ, "frames_v18_blue")
V17 = os.path.join(PROJ, "frames_v17_16bit")
RENDERS = os.path.join(PROJ, "renders")
BG = (235, 235, 238, 255)
DARK = (46, 46, 50, 255)

sys.path.insert(0, PROJ)
import png16_probe as P16


def font(sz, bold=False):
    for p in ((r"C:\Windows\Fonts\msyhbd.ttc" if bold
               else r"C:\Windows\Fonts\msyh.ttc"),
              r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf"):
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, sz)
            except Exception:
                pass
    return ImageFont.load_default()


def read_rgba(path, on_bg=BG):
    a = P16.read_png16(path).astype(np.float32) / 65535.0
    rgb, al = a[..., :3], a[..., 3]
    b = np.array(on_bg, np.float32) / 255.0
    comp = rgb * al[..., None] + b[:3] * (1 - al[..., None])
    return Image.fromarray((np.clip(comp, 0, 1) * 255).astype(np.uint8)).convert("RGB")


def checker(size, cell=8, c1=(238, 238, 240), c2=(222, 222, 226)):
    im = Image.new("RGB", (size, size), c1)
    d = ImageDraw.Draw(im)
    for yy in range(0, size, cell):
        for xx in range(0, size, cell):
            if ((xx // cell) + (yy // cell)) % 2:
                d.rectangle([xx, yy, xx + cell - 1, yy + cell - 1], fill=c2)
    return im


def main():
    A = [0, 6, 12, 18, 24]
    # B 层 40 帧 = 2.0s @20fps（v1.1：主人要求 2 秒一个呼吸周期）
    B = [0, 10, 20, 30, 39]
    G = [0, 10, 20, 30, 39]

    # ------------------------- preview_sheet.png -------------------------
    tw, th = 300, 300
    pad, cap = 8, 26
    cols = 5
    W = cols * (tw + pad) + pad
    H = pad + 2 * (th + cap + pad) + 44
    sheet = Image.new("RGB", (W, H), (28, 28, 32))
    d = ImageDraw.Draw(sheet)
    fcap = font(18)
    ftitle = font(22, True)
    d.text((pad, 8), "v18 蓝色辉光 · 联系表（A 层：开合 / B 层：呼吸）",
           fill=(255, 255, 255), font=ftitle)
    y0 = 44
    for r, (layer, idxs, label) in enumerate((
            ("A_open", A, "A_open  θ=%s"),
            ("B_breath_full", B, "B_breath_full  level=%s"))):
        y = y0 + r * (th + cap + pad)
        for c, i in enumerate(idxs):
            x = pad + c * (tw + pad)
            im = read_rgba(os.path.join(ROOT, layer, "%02d.png" % i))
            sheet.paste(im.resize((tw, th), Image.LANCZOS), (x, y))
            if layer == "A_open":
                theta = 90.0 * (i / 24.0) ** 2 * (3 - 2 * i / 24.0)
                txt = "θ=%.0f°" % theta
            else:
                meta = json.load(open(os.path.join(ROOT, "B_breath_full",
                                                   "meta.json"), encoding="utf-8"))
                txt = "level=%.2f" % meta["levels"][i]
            d.text((x + 2, y + th + 3), "%s #%02d  %s" % (layer.split("_")[0], i, txt),
                   fill=(220, 220, 226), font=fcap)
    sheet.save(os.path.join(ROOT, "preview_sheet.png"))
    print("preview_sheet.png", sheet.size)

    # ------------------------- preview_105px -------------------------
    out105 = os.path.join(ROOT, "preview_105px")
    os.makedirs(out105, exist_ok=True)
    entries = []
    for layer, idxs in (("A_open", A), ("B_breath_full", B),
                        ("B_breath_glowonly", G)):
        for i in idxs:
            src = os.path.join(ROOT, layer, "%02d.png" % i)
            im = read_rgba(src)
            small = im.resize((105, 105), Image.LANCZOS)
            name = "%s_%02d.png" % (layer.replace("B_breath_", "B_"), i)
            small.save(os.path.join(out105, name))
            entries.append((name, small))
    # 参考：v17 同帧
    im17 = read_rgba(os.path.join(V17, "shell_24.png")).resize((105, 105), Image.LANCZOS)
    im17.save(os.path.join(out105, "v17_ref_24.png"))
    entries.append(("v17_ref_24.png", im17))
    print("preview_105px/  %d 张" % (len(entries) + 1))

    # -------------------- preview_105px_zoom.png --------------------
    cols = 4
    cw = 105 * 4 + 16
    rows = (len(entries) + cols - 1) // cols
    zsheet = Image.new("RGB", (cols * cw, rows * (cw + 26)), (40, 40, 44))
    dz = ImageDraw.Draw(zsheet)
    fz = font(15)
    for k, (name, small) in enumerate(entries):
        x = (k % cols) * cw + 8
        y = (k // cols) * (cw + 26) + 8
        base = checker(105 * 4)
        base.paste(small.resize((105 * 4, 105 * 4), Image.NEAREST), (0, 0))
        zsheet.paste(base, (x, y))
        dz.text((x, y + 105 * 4 + 4), name, fill=(210, 210, 216), font=fz)
    zsheet.save(os.path.join(ROOT, "preview_105px_zoom.png"))
    print("preview_105px_zoom.png", zsheet.size)

    # -------------------- preview_breath_curve.png --------------------
    qa = json.load(open(os.path.join(PROJ, "frames_v18_blue_qa_final.json"),
                        encoding="utf-8"))
    ser = qa.get("series", {})
    glow = np.asarray(ser.get("ring_blue_delta", []))
    if glow.size == 0:
        print("WARN: no qa series, skip curve")
        return
    levels = [0.19 + 0.81 * 0.5 * (1 - np.cos(2 * np.pi * i / 40)) for i in range(40)]
    cw2, ch2 = 900, 480
    px0, py0, pw, ph = 90, 40, 760, 370
    img = Image.new("RGB", (cw2, ch2), (24, 24, 28))
    dc = ImageDraw.Draw(img)
    fc = font(16)
    ft = font(20, True)
    dc.text((px0, 6), "v18 呼吸循环：逐帧实测蓝偏 B−R（柔光环带）vs 理论 level 曲线",
            fill=(255, 255, 255), font=ft)
    # axes
    dc.line([px0, py0, px0, py0 + ph], fill=(140, 140, 150), width=1)
    dc.line([px0, py0 + ph, px0 + pw, py0 + ph], fill=(140, 140, 150), width=1)
    gmax = float(np.max(glow)) if float(np.max(glow)) > 0 else 1.0
    gmin = float(np.min(glow))
    pts_l, pts_g = [], []
    for i in range(40):
        x = px0 + pw * i / 39.0
        y = py0 + ph * (1 - levels[i])
        pts_l.append((x, y))
        yg = py0 + ph * (1 - glow[i] / gmax)
        pts_g.append((x, yg))
    dc.line(pts_l, fill=(255, 170, 60), width=2)
    dc.line(pts_g, fill=(70, 170, 255), width=2)
    for i in range(0, 40, 5):
        x = px0 + pw * i / 39.0
        dc.line([x, py0 + ph, x, py0 + ph + 5], fill=(140, 140, 150))
        dc.text((x - 8, py0 + ph + 8), "%d" % i, fill=(190, 190, 200), font=fc)
    dc.text((px0 - 8, py0 - 6), "1.0", fill=(190, 190, 200), font=fc)
    dc.text((px0 - 20, py0 + ph - 8), "谷", fill=(190, 190, 200), font=fc)
    dc.text((px0 + pw - 40, py0 + ph + 8), "frame", fill=(190, 190, 200), font=fc)
    # legend inside the empty lower-left corner
    lx, ly = px0 + 24, py0 + ph - 74
    dc.rectangle([lx - 10, ly - 8, lx + 430, ly + 56], fill=(24, 24, 28))
    dc.line([lx, ly, lx + 40, ly], fill=(255, 170, 60), width=2)
    dc.text((lx + 46, ly - 9), "理论 level = 0.19 + 0.81·amp（余弦，40 帧 = 2.0s@20fps）",
            fill=(255, 200, 130), font=fc)
    dc.line([lx, ly + 30, lx + 40, ly + 30], fill=(70, 170, 255), width=2)
    dc.text((lx + 46, ly + 21), "实测环带 B−R 蓝偏（已归一化）",
            fill=(150, 205, 255), font=fc)
    # 峰值 / 谷值标注
    pk = int(np.argmax(glow))
    dc.text((px0 + pw * pk / 39.0 - 26, py0 + 18), "peak #%d" % pk,
            fill=(255, 255, 120), font=fc)
    img.save(os.path.join(ROOT, "preview_breath_curve.png"))
    print("preview_breath_curve.png", img.size)


if __name__ == "__main__":
    main()
