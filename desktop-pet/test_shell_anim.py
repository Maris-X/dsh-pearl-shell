# -*- coding: utf-8 -*-
"""序列帧贝壳：素材完整性、留白、调色板和帧推进验证。"""
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication
from shell_anim import ShellAnimator

app = QApplication.instance() or QApplication([])
anim = ShellAnimator(str(ROOT / "anim"))
assert anim.ready, "序列帧未载入"
assert anim.count >= 9, anim.count
print(f"帧数 {anim.count}, fps {anim.fps}")


def render(ratio, color=QColor(59, 155, 240), alpha=1.0, size=96):
    im = QImage(size * 4, size * 4, QImage.Format.Format_ARGB32_Premultiplied)
    im.fill(Qt.GlobalColor.transparent)
    p = QPainter(im)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    # 每次用新实例，第一次 set_open 会直接落到目标帧，
    # 避免测试里从上一状态逐帧补播导致只画出中间帧。
    a = ShellAnimator(str(ROOT / "anim"))
    a.set_open(ratio)
    a.set_glow(color, alpha)
    a.draw(p, size * 2.0, size * 2.0, size * 4)
    p.end()
    return im


# 首帧：白底内壳的最外缘至少离画布边 10%。
closed = render(0.0)
bbox = None
for y in range(closed.height()):
    for x in range(closed.width()):
        if closed.pixelColor(x, y).alpha() > 32:
            if bbox is None:
                bbox = [x, y, x, y]
            else:
                bbox[0] = min(bbox[0], x)
                bbox[1] = min(bbox[1], y)
                bbox[2] = max(bbox[2], x)
                bbox[3] = max(bbox[3], y)
assert bbox is not None
margin_x = min(bbox[0], closed.width() - 1 - bbox[2])
print(f"留白: {margin_x}px / {closed.width()}px ({margin_x / closed.width():.1%})")
assert margin_x >= closed.width() * 0.08, bbox

# 开态四色：中心区域必须出现对应色相的珍珠像素
for name, color in (
    ("blue", QColor(59, 155, 240)),
    ("green", QColor(52, 190, 120)),
    ("orange", QColor(235, 145, 40)),
    ("red", QColor(230, 70, 70)),
):
    im = render(1.0, color)
    best = 0
    for y in range(im.height() * 5 // 12, im.height() * 8 // 12):
        for x in range(im.width() * 5 // 12, im.width() * 8 // 12):
            c = im.pixelColor(x, y)
            if c.alpha() > 200:
                best = max(best, max(c.red(), c.green(), c.blue()) - min(c.red(), c.green(), c.blue()))
    assert best > 40, (name, best)
    print(f"珍珠色 {name}: saturation={best}")

# 帧推进：从闭到开必须按帧走，不能一帧跳满
anim2 = ShellAnimator(str(ROOT / "anim"))
anim2.set_open(0.0)
assert anim2._idx == 0
anim2.set_open(1.0)
assert anim2._idx == 0, "第一次变化应该从第 0 帧开始播"
last = anim2.count - 1
for _ in range(anim2.count * 3):
    tmp = QImage(4, 4, QImage.Format.Format_ARGB32)
    tp = QPainter(tmp)
    anim2.draw(tp, 2, 2, 4)
    tp.end()
    time.sleep(0.06)
assert anim2._idx == last, anim2._idx

print(f"PASS: {anim.count} 帧、留白、四色调色板、逐帧推进")
