# -*- coding: utf-8 -*-
"""闭合态居中校验（2026-12-06）。

主人反馈：壳体合上时图案偏上，不在悬浮球圆心。
实测原素材：闭合帧 alpha 质心 y=39.4（画布中心 52.5）→ 高了 13.1px；
全开帧 52.0 本来就居中。修法是运行时逐帧按质心补偿（shell_anim._frame_offset）。

本文件直接走真实的 draw() 路径，检查渲染结果的重心是否落在中心。
用法：python test_center_frames.py
"""
from __future__ import annotations

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QColor, QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from shell_anim import ShellAnimator  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ANIM = os.path.join(HERE, "anim")
SIZE = 105          # 105px 高清帧，dpr=1 时正好 1:1
TOL = 1.5           # 允许误差（px）

fails: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  {name:<40} {'OK' if ok else 'FAIL'}{('  ' + detail) if detail else ''}")
    if not ok:
        fails.append(name + (": " + detail if detail else ""))


def centroid(img: QImage) -> tuple[float, float, float]:
    w, h = img.width(), img.height()
    stride = img.bytesPerLine()
    data = bytes(img.constBits())
    sx = sy = sw = 0.0
    for y in range(h):
        base = y * stride
        for x in range(w):
            a = data[base + x * 4 + 3]
            if a > 8:
                sx += x * a
                sy += y * a
                sw += a
    if sw <= 0:
        return (0.0, 0.0, 0.0)
    return (sx / sw, sy / sw, sw)


def render(anim: ShellAnimator, idx: int, palette: str = "white") -> QImage:
    anim.set_glow(QColor(0xF2, 0xEE, 0xFA), 1.0)     # white 调色板
    anim.set_steady(True)
    anim._palette = palette
    anim._variant = "normal"
    anim._idx = idx
    img = QImage(SIZE, SIZE, QImage.Format.Format_ARGB32)
    img.fill(QColor(0, 0, 0, 0))
    p = QPainter(img)
    anim.draw(p, SIZE / 2.0, SIZE / 2.0, float(SIZE))
    p.end()
    return img


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)  # noqa: F841
    anim = ShellAnimator(ANIM)
    if not anim.ready:
        print("素材未就绪:", ANIM)
        return 1

    print("── 各帧渲染后的重心（画布中心 52.5）──")
    for idx in (0, 6, 12, 18, 24):
        img = render(anim, idx)
        cx, cy, mass = centroid(img)
        ok = abs(cy - (SIZE - 1) / 2.0) <= TOL and mass > 0
        check("帧%d 重心居中" % idx, ok,
              "cx=%.2f cy=%.2f (Δy=%+.2f)" % (cx, cy, cy - (SIZE - 1) / 2.0))

    print("── 不同调色板一致性 ──")
    for pal in ("green", "blue"):
        img = render(anim, 0, palette=pal)
        _cx, cy, _m = centroid(img)
        check("%s 闭合帧也居中" % pal, abs(cy - (SIZE - 1) / 2.0) <= TOL,
              "cy=%.2f" % cy)

    print()
    if fails:
        print(f"结果：{len(fails)} 项失败")
        for f in fails:
            print("  -", f)
        return 1
    print("结果：全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
