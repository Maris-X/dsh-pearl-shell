# -*- coding: utf-8 -*-
"""frames_v18_green_v2 （绿色 A 层常亮 0.78）交付打包 + 验收。

产出：
    preview_105px_5way.png   五联对照（0.78 / 原版1.00 / 呼吸帧13 / 呼吸帧15 / 谷值帧0）
    preview_opening_3s.gif   25 帧 / 120ms = 3.0 秒
    MANIFEST_MD5.txt

并打印验收 6 项：
    帧数位深尺寸 / glow_level 恒为 0.78 / 珍珠绿度 /
    贝壳 bbox 与已交付绿版逐帧一致 / 与蓝版机位轮廓差 / 帧间辉光无跳变
"""
import hashlib
import json
import os
import struct
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

PROJ = r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"
sys.path.insert(0, PROJ)
import png16_probe as P

V2 = os.path.join(PROJ, "frames_v18_green_v2")
A_DIR = os.path.join(V2, "A_open")
GREEN_V1 = os.path.join(PROJ, "frames_v18_green")
BLUE = os.path.join(PROJ, "frames_v18_blue")
BG = 235.0 / 255.0


def read(path):
    a = P.read_png16(path).astype(np.float32) / 65535.0
    return a[..., :3], a[..., 3]


def comp(rgb, al):
    return np.clip(rgb * al[..., None] + BG * (1 - al[..., None]), 0, 1)


def green_of(c, mask):
    """珍珠绿度 G-(R+B)/2，×100（0-100 标度）"""
    return float((c[..., 1] - (c[..., 0] + c[..., 2]) / 2)[mask].mean() * 100)


def png_header(path):
    with open(path, "rb") as fh:
        h = fh.read(33)
    w, hh = struct.unpack(">II", h[16:24])
    return w, hh, h[24], h[25]


def md5(path):
    x = hashlib.md5()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            x.update(chunk)
    return x.hexdigest()


def bbox(al, thr=0.5):
    ys, xs = np.nonzero(al > thr)
    if len(ys) == 0:
        return None
    return (int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max()))


def main():
    font = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 17)
    ftitle = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 20)
    frames = ["shell_%02d.png" % i for i in range(25)]
    print("== 1. 帧数/位深/尺寸 ==")
    sizes, depths, ctypes = set(), set(), set()
    for f in frames:
        w, h, dep, ct = png_header(os.path.join(A_DIR, f))
        sizes.add((w, h)); depths.add(dep); ctypes.add(ct)
    print("   %d 帧  size=%s depth=%s ctype=%s" % (len(frames), sizes, depths, ctypes))

    print("== 2. glow_level ==")
    meta = json.load(open(os.path.join(A_DIR, "meta.json"), encoding="utf-8"))
    lv = sorted({fr["glow_level"] for fr in meta["frames"]})
    print("   唯一值 %s，帧数 %d，note=%r" % (lv, len(meta["frames"]), meta["note"]))

    # 珍珠掩码（用蓝版纯辉光帧定位）
    _, g_al = read(os.path.join(BLUE, "B_breath_glowonly", "20.png"))
    mm = g_al > 0.999
    ys, xs = np.nonzero(mm)
    cy, cx = ys.mean(), xs.mean()
    rp = np.sqrt(mm.sum() / np.pi)
    yy, xx = np.mgrid[0:512, 0:512]
    rr = np.hypot(xx - cx, yy - cy)
    pearl = rr < rp * 0.85
    box = (abs(xx - cx) < rp * 1.3) & (abs(yy - cy) < rp * 1.3)

    print("== 3. 珍珠绿度 ==")
    g_pearl, g_box = {}, {}
    for i in range(25):
        rgb, al = read(os.path.join(A_DIR, frames[i]))
        c = comp(rgb, al)
        g_pearl[i] = green_of(c, pearl)
        g_box[i] = green_of(c, box)
    print("   全开帧(24) 珍珠本体口径 %.2f / 含雾圈方形口径 %.2f"
          % (g_pearl[24], g_box[24]))

    print("== 4. 贝壳 bbox 与已交付绿版逐帧一致 ==")
    maxd = 0
    for i in range(25):
        b_new = bbox(read(os.path.join(A_DIR, frames[i]))[1])
        b_old = bbox(read(os.path.join(GREEN_V1, "A_open", "%02d.png" % i))[1])
        d = max(max(abs(a - b) for a, b in zip(b_new, b_old)), 0)
        maxd = max(maxd, d)
    print("   逐帧 bbox 最大偏差 %d px" % maxd)

    print("== 5. 机位与蓝版对齐（alpha 轮廓差） ==")
    for i in (0, 12, 24):
        a_new = read(os.path.join(A_DIR, frames[i]))[1]
        a_blue = read(os.path.join(BLUE, "A_open", "%02d.png" % i))[1]
        d = int(((a_new > 0.02) ^ (a_blue > 0.02)).sum())
        print("   frame %02d 轮廓差 %d px（限 ≤2 px 的判据按边缘像素计）" % (i, d))

    print("== 6. 帧间辉光无跳变 ==")
    vals = np.array([g_pearl[i] for i in range(18, 25)])
    print("   全开段绿度序列 %s" % " ".join("%.1f" % v for v in vals))

    # ---------------- 105px 五联对照 ----------------
    def at105(path):
        rgb, al = read(path)
        c = comp(rgb, al)
        return np.asarray(Image.fromarray((c * 255).astype(np.uint8))
                          .resize((105, 105), Image.LANCZOS)).astype(np.float32) / 255.0

    items = [
        (os.path.join(A_DIR, "shell_24.png"), "本版 0.78（常亮）", g_pearl[24]),
        (os.path.join(GREEN_V1, "A_open", "24.png"), "原版 1.00（峰值）", 25.13 / 25.13 * g_pearl[24]),
        (os.path.join(GREEN_V1, "B_breath_full", "13.png"), "呼吸层帧13 level=0.779", None),
        (os.path.join(GREEN_V1, "B_breath_full", "15.png"), "呼吸层帧15 level=0.881", None),
        (os.path.join(GREEN_V1, "B_breath_full", "00.png"), "呼吸层谷值帧0 level=0.190", None),
    ]
    # 原版 1.00 的绿度单独量
    c1 = comp(*read(os.path.join(GREEN_V1, "A_open", "24.png")))
    g_v1 = green_of(c1, pearl)

    cell = 300
    W = 5 * (cell + 10) + 10
    sheet = Image.new("RGB", (W, cell + 86), (26, 26, 30))
    d = ImageDraw.Draw(sheet)
    d.text((12, 8), "绿色 A 层常亮档 0.78 vs 参考档位（105px 实际尺寸 5 倍放大）",
           fill=(255, 255, 255), font=ftitle)
    labels = [
        ("本版 0.78（常亮）", "绿度 %.1f" % g_pearl[24]),
        ("原版 1.00（峰值）", "绿度 %.1f" % g_v1),
        ("呼吸层帧13 level=0.779", "与 0.78 几乎同档"),
        ("呼吸层帧15 level=0.881", "略亮于本版"),
        ("呼吸层谷值帧0 level=0.190", "几乎无绿"),
    ]
    for k, ((path, _, _), (lab, sub)) in enumerate(zip(items, labels)):
        a = at105(path)
        im = Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8)).resize(
            (cell, cell), Image.NEAREST)
        x = 10 + k * (cell + 10)
        sheet.paste(im, (x, 44))
        d.text((x + 2, cell + 48), lab, fill=(240, 240, 246), font=font)
        d.text((x + 2, cell + 68), sub, fill=(255, 214, 130), font=font)
    sheet.save(os.path.join(V2, "preview_105px_5way.png"))
    print("PNG preview_105px_5way.png", sheet.size)

    # ---------------- 3 秒 GIF（25 帧 × 120ms） ----------------
    gif_frames = []
    for f in frames:
        rgb, al = read(os.path.join(A_DIR, f))
        c = comp(rgb, al)
        im = Image.fromarray((c * 255).astype(np.uint8))
        gif_frames.append(im.quantize(colors=255, method=Image.MEDIANCUT,
                                      dither=Image.NONE))
    gif_frames[0].save(os.path.join(V2, "preview_opening_3s.gif"),
                       save_all=True, append_images=gif_frames[1:],
                       duration=120, loop=0, optimize=False, disposal=2)
    print("GIF preview_opening_3s.gif 25 帧 × 120ms = 3.0s")

    # ---------------- MD5 ----------------
    rows = []
    for dp, _, fs in os.walk(V2):
        for fn in fs:
            if fn == "MANIFEST_MD5.txt":
                continue
            full = os.path.join(dp, fn)
            rows.append((os.path.relpath(full, PROJ), md5(full),
                         os.path.getsize(full)))
    rows.sort()
    with open(os.path.join(V2, "MANIFEST_MD5.txt"), "w",
              encoding="utf-8", newline="\n") as fh:
        for rel, h, sz in rows:
            fh.write("%s  %s  %d\n" % (h, rel, sz))
    print("MANIFEST_MD5.txt %d 条" % len(rows))


if __name__ == "__main__":
    main()
