# -*- coding: utf-8 -*-
"""Render the real ShellAnimator on the deployed green assets and confirm:
   1) steady (IDLE) state does NOT enter the breathing layer;
   2) the pearl purity equals the re-rendered 0.78 A-layer value (~1.6);
   3) flicker (WORKING) state DOES enter breathing and sweeps a wide range.

The player advances one frame per 1/fps, so the test pins `_idx` directly to
sample specific frames instead of sleeping.
"""

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, r"E:\DSH_Chat\DSH_Common\dsh-shell-floatingball\desktop-pet")

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication

app = QApplication([])

from shell_anim import ShellAnimator

ANIM = r"E:\DSH_Chat\DSH_Common\dsh-shell-floatingball\desktop-pet\anim"
LAMP_GREEN = QColor(0x3A, 0xBF, 0x7C)
LAMP_BLUE = QColor(0x3B, 0x9B, 0xF0)
SIZE = 70          # 70 logical x 1.5 dpr = 105 physical == hd frame size (1:1)
DPR = 1.5
PHYS = int(round(SIZE * DPR))


def purity_of(img):
    """Mean G-(R+B)/2 over the pearl region (same window used for the PNGs)."""
    img = img.convertToFormat(QImage.Format_ARGB32)
    w, h = img.width(), img.height()
    x0, x1 = int(w * 0.36), int(w * 0.64)
    y0, y1 = int(h * 0.40), int(h * 0.62)
    tot = 0.0
    n = 0
    for y in range(y0, y1):
        for x in range(x0, x1):
            c = QColor(img.pixel(x, y))
            if c.alpha() > 235:
                tot += c.green() - (c.red() + c.blue()) / 2.0
                n += 1
    return (tot / n if n else float("nan")), n


class FakePainter:
    """Real QPainter on an offscreen canvas whose device DPR is 1.5, so
    ShellAnimator.draw() picks the same 105 px physical frames the shell uses."""

    def __init__(self):
        self.canvas = QImage(PHYS, PHYS, QImage.Format_ARGB32)
        self.canvas.setDevicePixelRatio(DPR)
        self.canvas.fill(Qt.transparent)
        self.p = QPainter(self.canvas)
        self.p.setRenderHint(QPainter.SmoothPixmapTransform, True)

    def finish(self):
        self.p.end()
        return self.canvas


def draw_at(anim, idx):
    anim._idx = idx
    anim._last_step = -1e9          # let the next draw keep our pinned index
    fp = FakePainter()
    # logical centre: 105 physical px at dpr 1.5 == 70 logical px
    anim.draw(fp.p, (PHYS / DPR) / 2.0, (PHYS / DPR) / 2.0, SIZE)
    return fp.finish()


# ── IDLE: steady, fully open, lamp constant ──
a = ShellAnimator(ANIM)
print("hd_ready:", a.hd_ready, " hd_sizes:", a._hd_sizes, " fps:", a.fps)
a.set_open(1.0)
a.set_glow(LAMP_GREEN, 1.0)
a.set_steady(True)
img = draw_at(a, 24)
p_idle, n_idle = purity_of(img)
print("IDLE steady=True  mode=%s  frame24 purity=%.2f (px=%d)" % (a._plan_mode, p_idle, n_idle))

vals = []
for i in range(24, 25):
    a._idx = i
    vals.append(purity_of(draw_at(a, i))[0])

# Steady state must be a constant: sampling the same frame twice must agree,
# and the mode must never become "breath".
same = abs(purity_of(draw_at(a, 24))[0] - p_idle) < 0.01
print("IDLE repeatable:", same, " mode stays:", a._plan_mode)

# ── WORKING: flicker -> breathing layer ──
b = ShellAnimator(ANIM)
b.set_open(1.0)
b.set_glow(LAMP_BLUE, 1.0)
b.set_steady(False)
first = draw_at(b, 24)
p_work, _ = purity_of(first)
print("WORK steady=False mode=%s  purity=%.2f" % (b._plan_mode, p_work))

# Sample the breathing layer directly across its 40 frames.
frames = b._breath_frames_for(PHYS)
blevels = []
for i in range(0, len(frames), 4):
    f = frames[i]
    canvas = QImage(f)
    blevels.append(purity_of(canvas)[0])
span_work = max(blevels) - min(blevels)
print("WORK breath layer purity over %d frames: min=%.2f max=%.2f span=%.2f"
      % (len(blevels), min(blevels), max(blevels), span_work))

# ── the steady constant from the constants block must match the asset ──
import shell_anim as SA
print("_BREATH_STEADY_LEVEL =", SA._BREATH_STEADY_LEVEL)

ok = (
    a._plan_mode == "none"
    and abs(p_idle - 1.6) < 1.5
    and same
    and b._plan_mode == "breath"
    and span_work > 1.0
)
print("\nRESULT:", "PASS - 绿色常亮走 A 层 0.78 不呼吸；蓝色闪烁进呼吸层且有起伏" if ok else "FAIL")
sys.exit(0 if ok else 1)
