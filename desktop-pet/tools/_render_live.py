# -*- coding: utf-8 -*-
"""用真实 WhaleBall 窗口渲染带进度的静态图（验证环的实际外观）。

用法：python _render_live.py <输出png> [ball_size] [done] [total]
离屏渲染，不弹窗口、不抢互斥量、不连网络。
"""
from __future__ import annotations

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

# 这个文件放在 tools/ 下，源码在上一级：把它加进 sys.path 才能 import pet/core。
_SRC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from PySide6.QtGui import QColor, QImage  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import core  # noqa: E402

core.StateClient.start = lambda self: None  # type: ignore[assignment]
core.StateClient.stop = lambda self: None   # type: ignore[assignment]

import pet  # noqa: E402


class FakeClient:
    def __init__(self, progress, state="WORKING"):
        self.latest = {}
        self.state = state
        self.online = True
        self.port = 0
        self.progress = progress

    def bubble_title(self):
        return ""


def main() -> int:
    out = sys.argv[1] if len(sys.argv) > 1 else "_render_live.png"
    size = int(sys.argv[2]) if len(sys.argv) > 2 else 50
    done = int(sys.argv[3]) if len(sys.argv) > 3 else 5
    total = int(sys.argv[4]) if len(sys.argv) > 4 else 5

    app = QApplication.instance() or QApplication(sys.argv)

    cfg = core.PetConfig()
    cfg.ball_size = size
    cfg.show_progress = True
    cfg.show_lamp = True
    cfg.x, cfg.y = 200, 200

    ball = pet.WhaleBall(cfg, FakeClient((done, total)))
    ball._anim.stop()
    w, h = ball.width(), ball.height()

    img = QImage(w, h, QImage.Format.Format_ARGB32)
    img.fill(QColor(0, 0, 0, 0))
    ball.render(img)
    img.save(out)

    # 缩放到 4x 便于肉眼看清细节（最近邻，不糊）
    big = img.scaled(w * 4, h * 4)
    big.save(out.replace(".png", "_x4.png"))

    print(f"窗口 {w}x{h} 球={size} 进度={done}/{total} -> {out}")
    ball._tray = None
    ball.deleteLater()
    return 0


if __name__ == "__main__":
    sys.exit(main())
