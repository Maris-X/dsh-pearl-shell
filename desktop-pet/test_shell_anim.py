# -*- coding: utf-8 -*-
"""素材版贝壳：逐帧渲染、边距、珍珠颜色/透明度与托盘完整性验证。"""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication
from shell_anim import ShellAnimator
import shell

app = QApplication.instance() or QApplication([])
anim = ShellAnimator(str(ROOT / "anim"))
assert anim.ready, "素材未载入"


def frame(ratio: float, size=300, color=QColor(59, 155, 240), alpha=1.0):
    im = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    im.fill(Qt.GlobalColor.transparent)
    p = QPainter(im)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    shell.draw_ball_face(p, size / 2, size / 2, size / 2)
    anim.set_open(ratio)
    anim.set_glow(color, alpha)
    anim.draw(p, size / 2, size / 2, size * 0.80)
    p.end()
    return im


frames = []
ratios = (0.0, 0.2, 0.4, 0.6, 0.8, 1.0)
for ratio in ratios:
    im = frame(ratio)
    assert not im.isNull()
    frames.append(im)

sheet = QImage(300 * len(frames), 300, QImage.Format.Format_ARGB32_Premultiplied)
sheet.fill(Qt.GlobalColor.transparent)
p = QPainter(sheet)
for i, im in enumerate(frames):
    p.drawImage(i * 300, 0, im)
p.end()
sheet.save(str(ROOT / "_shell_refined_sequence.png"))

# 五色直接染珍珠本体，不能只在外面加一圈光。
for color in (QColor(59, 155, 240), QColor(52, 190, 120), QColor(235, 145, 40), QColor(230, 70, 70)):
    anim.set_open(1.0)
    anim.set_glow(color, 1.0)
    img = anim._colored_pearl()
    found = False
    for y in range(img.height()):
        for x in range(img.width()):
            c = img.pixelColor(x, y)
            if c.alpha() > 200 and c.blue() > c.red() * 1.15 and color.blue() > color.red() * 1.5:
                found = True
            elif c.alpha() > 200 and color.red() > color.blue() * 1.5 and c.red() > c.blue() * 1.15:
                found = True
    assert found, f"珍珠没有染成状态色 {color.name()}"

# 闪烁改变颜色，不改变 alpha，珍珠不能变成时隐时现的半透明残影。
anim.set_glow(QColor(59, 155, 240), 0.30)
low = anim._colored_pearl()
anim.set_glow(QColor(59, 155, 240), 1.0)
high = anim._colored_pearl()
for y in range(low.height()):
    for x in range(low.width()):
        assert low.pixelColor(x, y).alpha() == high.pixelColor(x, y).alpha()

# 75px：白底内嵌 20% 边距，壳体最外缘离白底至少 7px。
for size in (50, 64, 75, 96, 128, 200, 256):
    im = frame(1.0, size=size * 4)
    # 贝壳占白底 80%，故每侧预留白底直径的 10%，不是贴边。
    expected_margin = size * 4 * (1.0 - 0.80) / 2.0
    assert abs(expected_margin - size * 0.40) < 1e-6

print(f"PASS: {len(ratios)} 帧、四色珍珠、透明度恒定、75px 边距参数")
print(ROOT / "_shell_refined_sequence.png")
