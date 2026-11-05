# -*- coding: utf-8 -*-
"""描边进度环 + 状态光晕的离屏校验（BUG-008 / 2026-11-04 新需求）。

检查三件事：
1. **不被窗口裁切**：所有尺寸下，环/光晕的像素都离窗口边界留有余量；
2. **描边在方块外侧**：环的路径矩形必须比白底方块更大（贴外沿，不压图案）；
3. **灯色联动**：不同状态（蓝/绿/橙/红）下，光晕与描边的主色必须真的跟着变。

用法：QT_QPA_PLATFORM=offscreen python test_outline_ring.py
"""
from __future__ import annotations

import math
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QColor, QImage  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import art  # noqa: E402
import core  # noqa: E402

core.StateClient.start = lambda self: None  # type: ignore[assignment]
core.StateClient.stop = lambda self: None   # type: ignore[assignment]

import pet  # noqa: E402

SIZES = (28, 32, 40, 50, 64, 96, 128, 200, 256)


class FakeClient:
    def __init__(self, progress, state="WORKING"):
        self.latest = {}
        self.state = state
        self.online = True
        self.port = 0
        self.progress = progress

    def bubble_title(self):
        return ""


def render(size: int, progress, state: str = "WORKING", phase: float = 0.0) -> QImage:
    cfg = core.PetConfig()
    cfg.ball_size = size
    cfg.show_progress = True
    cfg.show_lamp = True
    cfg.x, cfg.y = 200, 200

    ball = pet.WhaleBall(cfg, FakeClient(progress, state))
    ball._anim.stop()
    rgb, _ = core.LAMP_RULES[state]
    ball._shell._lamp_cur = [float(v) for v in rgb]
    ball._shell._shimmer_phase = phase

    w, h = ball.width(), ball.height()
    img = QImage(w, h, QImage.Format.Format_ARGB32)
    img.fill(QColor(0, 0, 0, 0))
    ball.render(img)
    ball._tray = None
    ball.deleteLater()
    return img


def opaque_bounds(img: QImage, min_alpha: int = 8):
    """所有不透明像素的包围盒。"""
    w, h = img.width(), img.height()
    min_x, min_y, max_x, max_y = w, h, -1, -1
    for y in range(h):
        for x in range(w):
            if img.pixelColor(x, y).alpha() >= min_alpha:
                min_x = min(min_x, x)
                max_x = max(max_x, x)
                min_y = min(min_y, y)
                max_y = max(max_y, y)
    return min_x, min_y, max_x, max_y


def ring_bounds(img: QImage):
    """只找「环」的像素：饱和度高、且明显不是白底/灰光晕。"""
    w, h = img.width(), img.height()
    min_x, min_y, max_x, max_y = w, h, -1, -1
    for y in range(h):
        for x in range(w):
            c = img.pixelColor(x, y)
            if c.alpha() < 90:
                continue
            r, g, b = c.red(), c.green(), c.blue()
            hi, lo = max(r, g, b), min(r, g, b)
            if hi - lo < 28:          # 灰度/白色跳过
                continue
            if hi > 245 and lo > 200:  # 近白跳过
                continue
            min_x = min(min_x, x)
            max_x = max(max_x, x)
            min_y = min(min_y, y)
            max_y = max(max_y, y)
    return min_x, min_y, max_x, max_y


def glow_mean_color(img: QImage) -> tuple[int, int, int]:
    """光晕区域（低 alpha 的彩色像素）的平均色，用来验状态联动。"""
    w, h = img.width(), img.height()
    sr = sg = sb = n = 0
    for y in range(h):
        for x in range(w):
            c = img.pixelColor(x, y)
            a = c.alpha()
            if 6 <= a < 70:            # 光晕那圈是低 alpha
                sr += c.red()
                sg += c.green()
                sb += c.blue()
                n += 1
    if not n:
        return (0, 0, 0)
    return (sr // n, sg // n, sb // n)


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    fails: list[str] = []

    print("── 1) 逐尺寸：环不被窗口裁切、且在方块外侧 ──")
    for size in SIZES:
        img = render(size, (3, 5))
        w, h = img.width(), img.height()
        bx0, by0, bx1, by1 = ring_bounds(img)
        if bx1 < 0:
            fails.append(f"{size}: 找不到环像素")
            print(f"  球{size:>4} 窗口={w}x{h}  找不到环像素")
            continue
        margins = (bx0, by0, w - 1 - bx1, h - 1 - by1)
        # 环外沿必须离窗口边 ≥1px
        ok_clip = min(margins) >= 1
        # 方块半对角线：环的包围盒半宽应该大于「方块边的一半」
        ring_half = (bx1 - bx0 + 1) / 2.0
        face_half = size / 2.0
        ok_outside = ring_half > face_half
        status = "OK" if (ok_clip and ok_outside) else "FAIL"
        if status == "FAIL":
            fails.append(f"{size}: clip={ok_clip} outside={ok_outside}")
        print(f"  球{size:>4} 窗口={w}x{h} 环半宽={ring_half:6.1f} 方半边={face_half:5.1f} "
              f"四边余量 L{margins[0]} T{margins[1]} R{margins[2]} B{margins[3]}  {status}")

    print("── 2) 全窗口像素不越界（光晕也不能贴边硬切）──")
    for size in SIZES:
        img = render(size, (3, 5))
        w, h = img.width(), img.height()
        x0, y0, x1, y1 = opaque_bounds(img, min_alpha=8)
        m = min(x0, y0, w - 1 - x1, h - 1 - y1)
        ok = m >= 1
        if not ok:
            fails.append(f"{size}: 不透明像素贴边 m={m}")
        print(f"  球{size:>4} 最小边距={m}  {'OK' if ok else 'FAIL'}")

    print("── 3) 灯色联动：光晕平均色必须跟着状态变 ──")
    seen = {}
    for state in ("WORKING", "SUCCESS", "WAITING", "ERROR", "DISCONNECTED"):
        rgb = glow_mean_color(render(50, (5, 5), state, 0.3))
        seen[state] = rgb
        print(f"  {state:<13} 光晕均值 RGB={rgb}")
    # 蓝(蓝>红) / 绿(绿最大) / 橙(红>绿>蓝) / 红(红最大) 四条断言
    checks = {
        "WORKING": seen["WORKING"][2] > seen["WORKING"][0],
        "SUCCESS": seen["SUCCESS"][1] > seen["SUCCESS"][0] and seen["SUCCESS"][1] > seen["SUCCESS"][2],
        "WAITING": seen["WAITING"][0] > seen["WAITING"][1] > seen["WAITING"][2],
        "ERROR": seen["ERROR"][0] > seen["ERROR"][1],
    }
    for k, v in checks.items():
        print(f"  断言 {k:<9} 颜色方向正确: {'OK' if v else 'FAIL'}")
        if not v:
            fails.append(f"灯色联动 {k} 不符合预期")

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
