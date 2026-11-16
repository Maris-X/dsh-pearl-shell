# -*- coding: utf-8 -*-
"""v18 呼吸辉光层接入验证：素材识别、全开时接呼吸、关灯不呼吸、回退正常。"""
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

from shell_anim import ShellAnimator, _pick_hd_size

app = QApplication.instance() or QApplication([])
ANIM = str(ROOT / "anim")

# 1) 呼吸素材被识别
a = ShellAnimator(ANIM)
print("hd_sizes =", a._hd_sizes, " breath_sizes =", a._breath_sizes)
assert a.hd_ready, "hd 未识别"
assert a.breath_ready, "呼吸素材未识别"
assert 105 in a._breath_sizes

# 2) 呼吸帧数 = 40（独立于开合 25）
bf = a._load_breath_set("blue", "normal", 105)
assert bf is not None, "呼吸帧载入失败"
print("呼吸帧数 =", len(bf), " 尺寸 =", bf[0].width(), "x", bf[0].height())
assert len(bf) == 40, len(bf)
assert bf[0].width() == 105

# 3) 全开 + 亮灯 -> 用呼吸帧；闭壳 -> 不用
def render(ratio, alpha, size=105, wait=0.0):
    a2 = ShellAnimator(ANIM)
    a2.set_open(ratio)
    a2.set_glow(QColor(59, 155, 240), alpha)
    im = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    im.fill(Qt.GlobalColor.transparent)
    p = QPainter(im)
    a2.draw(p, size / 2.0, size / 2.0, size)
    p.end()
    if wait:
        time.sleep(wait)
    return a2, im


a3, im_open = render(1.0, 1.0)
assert a3._breath_enter_at is not None, "全开亮灯应进入呼吸"
print("全开+亮灯: 已进入呼吸")

a4, _ = render(1.0, 0.0)
assert a4._breath_enter_at is None, "关灯不应呼吸"
print("全开+关灯(alpha=0): 未呼吸  OK")

a5, _ = render(0.5, 1.0)
assert a5._breath_enter_at is None, "半开不应呼吸"
print("半开: 未呼吸  OK")

# 4) 呼吸确实在动：同一实例连续取帧，帧号应变化
a6 = ShellAnimator(ANIM)
a6.set_open(1.0)
a6.set_glow(QColor(59, 155, 240), 1.0)
im6 = QImage(105, 105, QImage.Format.Format_ARGB32_Premultiplied)
im6.fill(Qt.GlobalColor.transparent)
p6 = QPainter(im6)
a6.draw(p6, 52.5, 52.5, 105.0)
p6.end()
first = a6._breath_frame(105)
time.sleep(0.35)
later = a6._breath_frame(105)
assert first is not None and later is not None
print("呼吸帧推进:", id(first) != id(later), "（0.35s 内应换帧）")
assert id(first) != id(later), "呼吸帧没有推进"

# 5) 无呼吸素材时回退正常
a7 = ShellAnimator(ANIM)
a7._breath_sizes = []
a7._breath_frames = None
a7._breath_key = None
assert a7._breath_frame(105) is None
print("无呼吸素材: 回退静态帧  OK")

# 6) 超过放大上限时放弃 hd（384 目标不该用 105 帧放 3.66 倍）
a8 = ShellAnimator(ANIM)
assert a8._load_hd_set("white", "normal", 384) is None, "384 不该用 105 帧放大"
print("384 目标: 正确回退 16bit 链路  OK")
assert a8._load_hd_set("white", "normal", 105) is not None, "105 应命中 hd"
print("105 目标: 正确命中 hd  OK")

print()
print("PASS: 呼吸层识别/进入时机/推进/回退 全部正常")
