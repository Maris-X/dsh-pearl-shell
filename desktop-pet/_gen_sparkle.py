# -*- coding: utf-8 -*-
r"""生成运行时随机星辉用的 sprite（预烘焙，避免运行时算高斯）。

为什么要 sprite 而不是运行时算：
  打包环境没有 numpy，逐像素算高斯柔光在每帧 × 每颗星上开销不可接受。
  预烘焙一张 48x48 的星辉贴图，运行时只需 QPainter.drawImage 缩放 + setOpacity，
  纯 GPU 合成，几乎零成本。

sprite 设计（与 v18 已交付的星辉同族外形）：
  - 中心高斯柔光核心
  - 横竖十字星芒（细长、衰减快）
  - 四象限斜向短芒（可选，给一点"星星"的感觉）
  - RGB 直接用目标色，Alpha 控制形状；运行时用 CompositionMode_Plus 叠加，
    加法混合即"发光"效果，不需要额外染色

输出：anim/sparkle/sparkle_<色名>.png（48x48 RGBA）
用法：E:\University\Python\Environments\Common\Scripts\python.exe _gen_sparkle.py
"""
import math
import os

import numpy as np

ANIM = r"E:\DSH_Chat\DSH_Common\dsh-shell-floatingball\desktop-pet\anim"
OUT_DIR = os.path.join(ANIM, "sparkle")
SIZE = 48
C = (SIZE - 1) / 2.0

# 每个状态色一份 sprite：状态色向白混合 58%，即「淡淡的状态色」。
# 之前用固定的淡蓝白 (205,230,255)（相当于混白 75%），在蓝色状态下看着发白，
# 现在按状态色逐色生成，星辉会带上当前状态的味道。
WHITE_MIX = 0.58
SPARKLE_BASE = {
    "blue": (59, 155, 240),     # #3B9BF0 WORKING / THINKING
    "green": (58, 191, 124),    # #3ABF7C IDLE / SUCCESS
    "orange": (242, 165, 46),   # #F2A52E WAITING
    "red": (232, 75, 85),       # #E84B55 ERROR
    "white": (255, 255, 255),   # 关掉状态色时退化为纯白
}


def mix_white(rgb):
    m = WHITE_MIX
    return tuple(int(round(v * (1.0 - m) + 255.0 * m)) for v in rgb)


def build_alpha():
    ys, xs = np.mgrid[0:SIZE, 0:SIZE]
    dx = xs - C
    dy = ys - C
    d = np.hypot(dx, dy)

    # 核心柔光：高斯
    core = np.exp(-(d ** 2) / (2.0 * 2.6 ** 2))

    # 十字星芒：竖向/横向细长条，衰减比核心慢
    arm_w = 0.95          # 星芒半宽
    arm_l = 14.0          # 星芒长度尺度
    vx = np.exp(-(dx ** 2) / (2.0 * arm_w ** 2)) * np.exp(-np.abs(dy) / arm_l)
    hy = np.exp(-(dy ** 2) / (2.0 * arm_w ** 2)) * np.exp(-np.abs(dx) / arm_l)
    cross = np.maximum(vx, hy) * 0.62

    # 斜向短芒（45°），比十字弱、短
    u = (dx + dy) / math.sqrt(2.0)
    v = (dx - dy) / math.sqrt(2.0)
    d1 = np.exp(-(u ** 2) / (2.0 * 0.75 ** 2)) * np.exp(-np.abs(v) / 8.0)
    d2 = np.exp(-(v ** 2) / (2.0 * 0.75 ** 2)) * np.exp(-np.abs(u) / 8.0)
    diag = np.maximum(d1, d2) * 0.28

    a = np.clip(core + cross + diag, 0.0, 1.0)
    # 外圈裁掉，避免方形边界
    mask = np.clip((SIZE * 0.5 - d) / 3.0, 0.0, 1.0)
    a = a * mask
    # 轻微提对比，让小尺寸下更"点"一点
    return np.clip(a ** 0.85, 0.0, 1.0)


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    alpha = build_alpha()

    from PIL import Image

    made = {}
    for name, base in SPARKLE_BASE.items():
        color = mix_white(base)
        made[name] = color
        rgba = np.zeros((SIZE, SIZE, 4), dtype=np.uint8)
        rgba[:, :, 0] = color[0]
        rgba[:, :, 1] = color[1]
        rgba[:, :, 2] = color[2]
        rgba[:, :, 3] = (alpha * 255.0 + 0.5).astype(np.uint8)
        p = os.path.join(OUT_DIR, "sparkle_%s.png" % name)
        Image.fromarray(rgba).save(p)
        print("sprite %-6s RGB%s  -> %s" % (name, color, os.path.basename(p)))

    # 8x 放大预览（叠深灰底，四色并排）
    Z = 8
    a8 = np.repeat(np.repeat(alpha, Z, 0), Z, 1)
    names = ["blue", "green", "orange", "red"]
    pad = 8
    W = len(names) * (SIZE * Z) + pad * (len(names) + 1)
    H = SIZE * Z + pad * 2
    sheet = np.zeros((H, W, 3), dtype=np.float64)
    sheet[:, :] = 40
    for i, nm in enumerate(names):
        c = made[nm]
        x0 = pad + i * (SIZE * Z + pad)
        for ch in range(3):
            sheet[pad:pad + SIZE * Z, x0:x0 + SIZE * Z, ch] = (
                40.0 + a8 * (c[ch] - 40.0))
    prev = os.path.join(r"E:\DSH_Chat\DSH_Common\dsh-shell-floatingball\_design",
                        "_STAR_sprite预览_四色_8x.png")
    Image.fromarray(np.clip(sheet, 0, 255).astype(np.uint8)).save(prev)
    print("  四色预览:", prev)


if __name__ == "__main__":
    main()
