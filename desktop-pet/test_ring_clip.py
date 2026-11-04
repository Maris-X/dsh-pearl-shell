# -*- coding: utf-8 -*-
"""用真实 WhaleBall 窗口离屏渲染，验证进度环没有被窗口裁掉。

不启动桌面球、不抢单实例互斥量、不连网络：
把 StateClient.start 打桩掉，构造窗口后直接 render 到 QPixmap，
再逐边检查「环的彩色像素」离窗口边界的最小距离。
"""
from __future__ import annotations

import sys

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter

# 打桩：别起轮询线程
import core

core.StateClient.start = lambda self: None  # type: ignore[assignment]
core.StateClient.stop = lambda self: None   # type: ignore[assignment]

import pet  # noqa: E402


class FakeClient:
    def __init__(self, progress=(5, 5), state="WORKING"):
        self.latest = {}
        self.state = state
        self.online = True
        self.port = 0
        self.progress = progress

    def bubble_title(self):
        return ""


def check(size: int) -> bool:
    cfg = core.PetConfig()
    cfg.ball_size = size
    cfg.show_progress = True
    cfg.show_lamp = True
    cfg.x = 100
    cfg.y = 100

    ball = pet.WhaleBall(cfg, FakeClient())
    ball._anim.stop()          # 别让 timer 抖动状态
    w, h = ball.width(), ball.height()

    img = QImage(w, h, QImage.Format.Format_ARGB32)
    img.fill(QColor(0, 0, 0, 0))
    ball.render(img)

    # 环的颜色是亮蓝（灯色 WORKING≈#4f9dea 系），找「彩色且够鲜艳」的像素边界
    min_x, min_y, max_x, max_y = w, h, -1, -1
    for y in range(h):
        for x in range(w):
            c = img.pixelColor(x, y)
            if c.alpha() < 40:
                continue
            r, g, b = c.red(), c.green(), c.blue()
            # 环是高饱和蓝：蓝明显大于红，且不是灰
            if b > 120 and b - r > 40 and g > 80:
                min_x = min(min_x, x)
                max_x = max(max_x, x)
                min_y = min(min_y, y)
                max_y = max(max_y, y)

    ok = max_x >= 0
    margins = (min_x, min_y, w - 1 - max_x, h - 1 - max_y) if ok else None
    print(f"球{size:>4} 窗口={w}x{h} " + (
        f"环包围盒 x[{min_x},{max_x}] y[{min_y},{max_y}] "
        f"四边余量 L{margins[0]} T{margins[1]} R{margins[2]} B{margins[3]}"
        if ok else "未找到环像素"))
    ball._tray = None
    ball.deleteLater()
    return ok and all(m >= 0 for m in margins)


def main() -> int:
    # offscreen：不弹真窗口，纯离屏渲染
    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication(sys.argv)
    bad = []
    for size in (28, 32, 40, 50, 64, 96, 128, 200, 256):
        if not check(size):
            bad.append(size)
    print("结果：", "全部通过" if not bad else f"失败尺寸 {bad}")
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
