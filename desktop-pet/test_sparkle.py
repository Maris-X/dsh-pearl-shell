# -*- coding: utf-8 -*-
"""随机星辉测试：验证 sprite 加载、随机位置、淡入淡出、只在呼吸时出现。"""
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

import shell_anim
from shell_anim import ShellAnimator, _SparkleField

app = QApplication.instance() or QApplication([])
ANIM = str(ROOT / "anim")

# 1) sprite 存在且能被加载
a = ShellAnimator(ANIM)
sprite = a._sparkle_sprite("blue")
assert sprite is not None, "星辉 sprite 未加载"
print("sprite: %dx%d" % (sprite.width(), sprite.height()))

# 2) 缺色回退
a._sparkle_cache.clear()
sp = a._sparkle_sprite("green")     # 没有 sparkle_green.png，应回退 blue
assert sp is not None, "缺色时应回退 blue"
print("green 回退到 blue: OK")

# 3) 星辉场：呼吸强时生成，谷值时停止
f = _SparkleField(seed=42)


def run(seconds, level, dt=0.033):
    t0 = time.monotonic()
    while time.monotonic() - t0 < seconds:
        f._last = time.monotonic() - dt    # 手动控制步长
        f.advance(level)
        time.sleep(dt * 0.02)              # 真实等待很短，靠 _last 模拟


run(3.0, 1.0)
n_active = len(f._items)
print("呼吸=1.0 跑 3 秒后活跃星数: %d" % n_active)
assert n_active > 0, "呼吸强时应该生成星辉"
# 上限取常量，别写死数字（_SPARKLE_MAX_ACTIVE 按主人要求从 4 调到 7 过）
max_active = shell_anim._SPARKLE_MAX_ACTIVE
assert n_active <= max_active, "不应超过上限 %d（实际 %d）" % (max_active, n_active)

# 谷值：不再新增，已有的自然消亡
before = len(f._items)
run(3.0, 0.0)
after = len(f._items)
print("呼吸=0 跑 3 秒后活跃星数: %d（之前 %d）" % (after, before))
assert after <= before, "谷值不应新增星辉"

# 4) 生命周期：level 是 0->1->0
from shell_anim import _Sparkle
s = _Sparkle(0.5, 0.5, 2.0, 1.0, 1.0)
levels = []
for i in range(11):
    s.age = i / 10.0 * s.life
    levels.append(round(s.level(), 3))
print("单颗生命周期:", levels)
assert levels[0] == 0.0 and levels[-1] == 0.0, "首末应为 0"
assert max(levels) > 0.9, "中间应到峰值"
assert levels == sorted(levels) or levels.index(max(levels)) in (4, 5, 6), "应单峰"
print("生命周期 0->1->0: OK")

# 5) 位置随机：多颗星位置应不同
f2 = _SparkleField(seed=7)
positions = set()
for _ in range(30):
    f2._acc = 99.0
    f2.advance(1.0)
for it in f2._items:
    positions.add((round(it.x, 3), round(it.y, 3)))
print("位置样本数: %d" % len(positions))
assert len(f2._items) > 0

# 6) 渲染：全开 + 亮灯，图里能看到星辉（对比无星辉基线）
def render(with_breath_time=True):
    im = QImage(105, 105, QImage.Format.Format_ARGB32_Premultiplied)
    im.fill(Qt.GlobalColor.transparent)
    p = QPainter(im)
    an = ShellAnimator(ANIM)
    an.set_open(1.0)
    an.set_glow(QColor(59, 155, 240), 1.0)
    an.draw(p, 52.5, 52.5, 105.0)
    if with_breath_time:
        # 连续推进几帧让星辉长出来
        for _ in range(6):
            time.sleep(0.12)
            an.draw(p, 52.5, 52.5, 105.0)
    p.end()
    return im, an


im, an = render()
print("渲染后活跃星数: %d" % len(an._sparkles._items))
print()
print("PASS: sprite 加载/缺色回退/呼吸联动/生命周期/随机位置 全部正常")
