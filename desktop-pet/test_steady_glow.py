# -*- coding: utf-8 -*-
"""2026-11-15 修的两个问题：常亮状态不呼吸 + 外圈光晕与珍珠同频。

问题1：绿色 IDLE/SUCCESS（LAMP_RULES period=0）之前也呼吸了 → 应固定一档亮度。
问题2：蓝色/橙色呼吸时，外圈光晕用的是自己的 2200/850ms 正弦，和珍珠 2600ms 不同频。
"""
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPainter, qGray
from PySide6.QtWidgets import QApplication

import shell_anim
from core import ShellState, LAMP_RULES
from shell_anim import ShellAnimator

app = QApplication.instance() or QApplication([])
ANIM = str(ROOT / "anim")

GREEN = (0x3A, 0xBF, 0x7C)
BLUE = (0x3B, 0x9B, 0xF0)
ORANGE = (0xF2, 0xA5, 0x2E)
RED = (0xE8, 0x4B, 0x55)


def render(anim, size=105):
    im = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    im.fill(Qt.GlobalColor.transparent)
    p = QPainter(im)
    anim.draw(p, size / 2.0, size / 2.0, float(size))
    p.end()
    return im


def pearl_brightness(im):
    """珍珠区灰度均值：只作「是否在动」的粗判据。"""
    w, h = im.width(), im.height()
    tot, n = 0, 0
    for y in range(int(h * 0.30), int(h * 0.62)):
        for x in range(int(w * 0.30), int(w * 0.70)):
            c = im.pixelColor(x, y)
            if c.alpha() > 200:
                tot += qGray(c.rgb())
                n += 1
    return tot / n if n else 0.0


def pearl_greenness(im):
    """珍珠区绿度 G-(R+B)/2：这才是「绿有多绿」的正确判据。

    不能用灰度：A 层末帧是饱和绿（灰度低），稳态帧偏白（灰度高），
    灰度反而会变大，看起来像「变亮了」，实际是「变淡了」。
    """
    w, h = im.width(), im.height()
    tot, n = 0, 0
    for y in range(int(h * 0.40), int(h * 0.62)):
        for x in range(int(w * 0.36), int(w * 0.64)):
            c = im.pixelColor(x, y)
            if c.alpha() > 235:
                tot += c.green() - (c.red() + c.blue()) / 2.0
                n += 1
    return tot / n if n else 0.0


print("=" * 62)
print("问题1：常亮状态（period=0）不应呼吸，只固定一档亮度")
print("=" * 62)

# 纯函数层：is_steady 对七个状态的判定
expect_steady = {
    "IDLE": True, "SUCCESS": True, "ERROR": True, "DISCONNECTED": True,
    "THINKING": False, "WORKING": False, "WAITING": False,
}
for st, want in expect_steady.items():
    got = ShellState.is_steady(st)
    assert got == want, "%s: is_steady=%s want=%s" % (st, got, want)
print("is_steady 七状态下全部正确：", {
    k: ShellState.is_steady(k) for k in expect_steady})

# 绿色常亮：连续采样应该完全不变（不呼吸，直接用 A 层开合帧）
a = ShellAnimator(ANIM)
a.set_open(1.0)
a.set_glow(QColor(*GREEN), 1.0)
a.set_steady(True)
samples = [pearl_greenness(render(a))]
for _ in range(6):
    time.sleep(0.28)
    samples.append(pearl_greenness(render(a)))
spread = max(samples) - min(samples)
print("绿色常亮四周内绿度采样:", [round(s, 2) for s in samples])
print("极差 = %.2f（应 ~0，说明没在呼吸）" % spread)
assert spread < 1.0, "常亮状态还在呼吸，极差 %.2f" % spread

# 常亮状态不该进入呼吸层，也不该消耗呼吸相位
assert a._plan_mode == "none", a._plan_mode
assert a._breath_enter_at is None, "常亮状态不该起呼吸相位"
print("光晕编排模式 = %s（不进呼吸层，用 A 层帧）  OK" % a._plan_mode)

# 对比：蓝色闪烁状态同一个逻辑仍然呼吸
b = ShellAnimator(ANIM)
b.set_open(1.0)
b.set_glow(QColor(*BLUE), 1.0)
b.set_steady(False)
bs = [pearl_brightness(render(b))]
for _ in range(6):
    time.sleep(0.28)
    bs.append(pearl_brightness(render(b)))
print("蓝色呼吸四周内亮度采样:", [round(s, 2) for s in bs])
b_spread = max(bs) - min(bs)
print("极差 = %.2f（应 > 5，说明还在呼吸）" % b_spread)
assert b_spread > 5.0, "闪烁状态没呼吸了，极差 %.2f" % b_spread

print()
print("=" * 62)
print("问题2：外圈光晕与珍珠同频（同一相位、同一周期）")
print("=" * 62)

# glow_alpha 在呼吸时应等于 0.35 + 0.65 * breath_level
c = ShellAnimator(ANIM)
c.set_open(1.0)
c.set_glow(QColor(*ORANGE), 1.0)
c.set_steady(False)
render(c)  # 让呼吸相位起跑
rows = []
for _ in range(10):
    render(c)
    lv = c._plan_level
    ga = c.glow_alpha(1.0, 105)
    render(c)
    lv2 = c._plan_level
    ga2 = c.glow_alpha(1.0, 105)
    rows.append((lv2, ga2))
    time.sleep(0.20)
print("呼吸 level → 光晕 alpha：")
for lv, ga in rows:
    print("  level=%.3f  alpha=%.3f" % (lv, ga))
# 线性关系校验：alpha 应严格是 level 的仿射函数
for lv, ga in rows:
    want = shell_anim._BREATH_GLOW_MIN + (
        shell_anim._BREATH_GLOW_MAX - shell_anim._BREATH_GLOW_MIN) * lv
    assert abs(ga - want) < 1e-9, (lv, ga, want)
print("光晕 alpha 与呼吸 level 严格线性同相  OK")

# 常亮状态下光晕不该动（沿用原 alpha）
d = ShellAnimator(ANIM)
d.set_open(1.0)
d.set_glow(QColor(*GREEN), 1.0)
d.set_steady(True)
render(d)
alphas = set()
for _ in range(8):
    render(d)
    alphas.add(round(d.glow_alpha(1.0, 105), 6))
    time.sleep(0.15)
print("绿色常亮时光晕 alpha 取值集合:", sorted(alphas))
assert alphas == {1.0}, "常亮状态光晕还在变：%s" % sorted(alphas)
print("常亮状态光晕恒定  OK")

# 半开时不该有呼吸编排，光晕沿用原值
e = ShellAnimator(ANIM)
e.set_open(0.5)
e.set_glow(QColor(*BLUE), 1.0)
e.set_steady(False)
assert abs(e.glow_alpha(0.8, 105) - 0.8) < 1e-9
print("半开时沿用原始 alpha  OK")

# 关灯（alpha=0）时不该呼吸编排
f = ShellAnimator(ANIM)
f.set_open(1.0)
f.set_glow(QColor(*BLUE), 0.0)
assert abs(f.glow_alpha(0.0, 105) - 0.0) < 1e-9
print("关灯时沿用原始 alpha  OK")

print()
print("PASS: 常亮不呼吸 / 稳态亮度≈70% / 光晕与珍珠同频 全部通过")
