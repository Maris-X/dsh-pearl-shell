# -*- coding: utf-8 -*-
"""状态预览控件（2026-11-05 主人要求）。

设置页里加一块「状态预览」，用来**模拟 harness 的工作状态**，
方便观察悬浮球在不同状态下的开合动画、珍珠发光、进度环效果，
不用真的去跑任务。

实现要点：
- 一个自绘的小球（复用 shell.py / art.py，和桌面球完全同一套绘制代码，
  所见即所得，不存在「预览和实际不一样」的问题）；
- 自带 QTimer，跑和桌面球一样的动画推进（开合度、状态色插值、闪烁相位、
  流光相位），所以预览里能看到**和真机一致**的动画节奏；
- 可以手动选状态、点「模拟一轮任务」自动走一遍
  思考→执行→等待→完成→(10 分钟收缩) 的流程。
"""
from __future__ import annotations

import math
import time

from PySide6.QtCore import QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

import art
import shell
from core import LAMP_RULES, STATE_LABEL


def _anim_dir() -> str:
    """动画素材目录：打包态在 exe 同级 anim/，源码态在脚本同级 anim/。"""
    import os
    import sys

    if getattr(sys, "frozen", False):
        base = os.path.dirname(os.path.abspath(sys.executable))
    else:
        base = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, "anim")


class ShellPreview(QWidget):
    """自绘的状态预览小球（和桌面球同一套绘制 + 动画推进）。"""

    # 预览里可选的模拟状态（顺序按「日常最常看到的」排）
    STATES = ("IDLE", "THINKING", "WORKING", "WAITING", "SUCCESS", "ERROR")

    def __init__(self, ball_size: int = 96, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._size = max(64, int(ball_size))
        self._state = "IDLE"
        self._progress: tuple[int, int] | None = None
        self._show_progress = True
        self._show_glow = True

        # 与桌面球一致的三份动画状态
        start = LAMP_RULES["DISCONNECTED"][0]
        self._lamp_cur = [float(start[0]), float(start[1]), float(start[2])]
        self._lamp_phase = 0.0
        self._shimmer_phase = 0.0
        self._open_ratio = 0.0
        self._last_active_at = time.monotonic()

        # 预览也用同一套素材动画，保证「所见即所得」
        try:
            from shell_anim import ShellAnimator

            self._shell_anim: ShellAnimator | None = ShellAnimator(_anim_dir())
            if not self._shell_anim.ready:
                self._shell_anim = None
        except Exception:
            self._shell_anim = None

        self.setMinimumSize(self._size + 40, self._size + 40)

        # 30fps，与桌面球的节奏一致
        self._anim = QTimer(self)
        self._anim.timeout.connect(self._tick)
        self._anim.start(33)

    # ── 外部控制 ──
    def set_state(self, state: str) -> None:
        self._state = state if state in LAMP_RULES else "IDLE"
        if self._state in ("THINKING", "WORKING", "WAITING"):
            self._last_active_at = time.monotonic()

    def set_progress(self, progress: tuple[int, int] | None) -> None:
        self._progress = progress

    def set_show_progress(self, on: bool) -> None:
        self._show_progress = bool(on)

    def set_show_glow(self, on: bool) -> None:
        self._show_glow = bool(on)

    def set_ball_size(self, size: int) -> None:
        self._size = max(48, min(200, int(size)))
        self.setMinimumSize(self._size + 40, self._size + 40)
        self.update()

    def rewind_idle(self) -> None:
        """把「最后活跃时间」往前拨 11 分钟，立刻看到 10 分钟自动合上的效果。"""
        self._last_active_at = time.monotonic() - 11 * 60
        self._state = "IDLE"

    # ── 动画推进（与 pet.py 的 _tick / _advance_shell 同逻辑）──
    def _tick(self) -> None:
        state = self._state
        rgb, period = LAMP_RULES.get(state, LAMP_RULES["DISCONNECTED"])

        step = 0.22
        for i in range(3):
            self._lamp_cur[i] += (rgb[i] - self._lamp_cur[i]) * step

        if period > 0:
            self._lamp_phase = (self._lamp_phase + 33.0 / period) % 1.0
        else:
            self._lamp_phase = (self._lamp_phase + 0.05) % 1.0

        self._shimmer_phase = (self._shimmer_phase + 33.0 / 1000.0 * 0.42) % 1.0

        # 开合状态机（与 pet.py 一致）
        now = time.monotonic()
        if state in ("THINKING", "WORKING", "WAITING"):
            self._last_active_at = now
            want_open = 1.0
        elif state in ("SUCCESS", "ERROR"):
            want_open = 1.0
        elif (now - self._last_active_at) * 1000.0 < 10 * 60 * 1000:
            want_open = 1.0
        else:
            want_open = 0.0

        delta = want_open - self._open_ratio
        if abs(delta) <= 0.085:
            self._open_ratio = want_open
        else:
            self._open_ratio += 0.085 if delta > 0 else -0.085
        self._open_ratio = max(0.0, min(1.0, self._open_ratio))

        self.update()

    def _lamp_alpha(self) -> float:
        _rgb, period = LAMP_RULES.get(self._state, LAMP_RULES["DISCONNECTED"])
        if period <= 0:
            return 1.0
        s = (math.sin(self._lamp_phase * 2.0 * math.pi - math.pi / 2.0) + 1.0) / 2.0
        return 0.30 + 0.70 * s

    # ── 绘制（与 pet.py 的 paintEvent 同顺序）──
    def paintEvent(self, _ev) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        w, h = self.width(), self.height()
        total = float(min(w, h))
        content = float(self._size)
        pad = (total - content) / 2.0
        cx = cy = total / 2.0
        ball_r = content / 2.0

        alpha = self._lamp_alpha()
        accent = QColor(int(self._lamp_cur[0]), int(self._lamp_cur[1]), int(self._lamp_cur[2]))

        if self._show_glow:
            art.draw_glow(p, accent, alpha, cx, cy, total / 2.0)

        shell.draw_ball_face(p, cx, cy, ball_r)
        # 与桌面球同一套预生成序列帧（没素材时退回代码绘制版）
        if self._shell_anim is not None and self._shell_anim.ready:
            pearl_color = accent if self._show_glow else QColor(255, 255, 255)
            pearl_alpha = alpha if self._show_glow else 1.0
            self._shell_anim.set_glow(pearl_color, pearl_alpha)
            self._shell_anim.set_open(self._open_ratio)
            self._shell_anim.draw(p, cx, cy, content)
        else:
            shell.draw_shell(p, cx, cy, ball_r, self._open_ratio, accent, alpha)

        if self._show_progress and self._progress:
            done, total_n = self._progress
            ratio = (done / total_n) if total_n else 0.0
            ring_w = max(1.6, content * 0.045)
            ring_gap = max(1.5, content * 0.026)
            art.draw_arc_ring(
                p, ratio, accent, cx, cy,
                ball_r + ring_gap + ring_w / 2.0, ring_w,
                shimmer_phase=self._shimmer_phase,
            )


class PreviewPanel(QWidget):
    """状态预览 + 控制按钮。"""

    def __init__(self, ball_size: int = 96, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(8)

        self.view = ShellPreview(ball_size)
        holder = QHBoxLayout()
        holder.addStretch(1)
        holder.addWidget(self.view)
        holder.addStretch(1)
        root.addLayout(holder)

        # 状态选择
        row1 = QHBoxLayout()
        row1.addWidget(QLabel("模拟状态"))
        self.cb_state = QComboBox()
        for s in ShellPreview.STATES:
            self.cb_state.addItem(STATE_LABEL.get(s, s), s)
        self.cb_state.currentIndexChanged.connect(self._on_state_changed)
        row1.addWidget(self.cb_state, 1)
        root.addLayout(row1)

        # 进度模拟
        row2 = QHBoxLayout()
        row2.addWidget(QLabel("模拟进度"))
        self.cb_progress = QComboBox()
        for label, val in (("无进度", None), ("1/5", (1, 5)), ("2/5", (2, 5)),
                           ("3/5", (3, 5)), ("4/5", (4, 5)), ("5/5", (5, 5))):
            self.cb_progress.addItem(label, val)
        self.cb_progress.currentIndexChanged.connect(self._on_progress_changed)
        row2.addWidget(self.cb_progress, 1)
        root.addLayout(row2)

        # 快捷按钮
        row3 = QHBoxLayout()
        b_walk = QPushButton("模拟一轮任务")
        b_walk.setToolTip("自动走一遍：思考 → 执行(进度递增) → 等待 → 完成 → 空闲")
        b_walk.clicked.connect(self._simulate_task)
        row3.addWidget(b_walk)

        b_rewind = QPushButton("快进到空闲合上")
        b_rewind.setToolTip("把最后活跃时间往前拨 11 分钟，立刻看到 10 分钟自动合上的效果")
        b_rewind.clicked.connect(self._rewind)
        row3.addWidget(b_rewind)
        root.addLayout(row3)

        self._walk_timer = QTimer(self)
        self._walk_timer.setSingleShot(True)
        self._walk_timer.timeout.connect(self._walk_next_step)
        self._walk: list[tuple[int, str, tuple[int, int] | None, str]] = []
        self._walk_idx = 0

    # ── 交互 ──
    def _on_state_changed(self, _idx: int) -> None:
        s = self.cb_state.currentData()
        if s:
            self.view.set_state(str(s))

    def _on_progress_changed(self, _idx: int) -> None:
        self.view.set_progress(self.cb_progress.currentData())

    def _rewind(self) -> None:
        self.view.rewind_idle()

    def _simulate_task(self) -> None:
        """走一遍完整任务流程，每步停留一会儿，能看清动画过渡。"""
        self._walk = [
            (400, "THINKING", None, "思考中"),
            (600, "WORKING", (1, 5), "执行 1/5"),
            (600, "WORKING", (2, 5), "执行 2/5"),
            (600, "WORKING", (3, 5), "执行 3/5"),
            (600, "WORKING", (4, 5), "执行 4/5"),
            (900, "WAITING", None, "等待确认"),
            (700, "SUCCESS", (5, 5), "完成"),
            (1200, "IDLE", None, "回到空闲"),
        ]
        self._walk_idx = 0
        self._walk_next_step()

    def _walk_next_step(self) -> None:
        if self._walk_idx >= len(self._walk):
            return
        delay, state, prog, _label = self._walk[self._walk_idx]
        self.view.set_state(state)
        self.view.set_progress(prog)
        # 同步下拉框，避免显示和实际不一致
        i = self.cb_state.findData(state)
        if i >= 0:
            self.cb_state.blockSignals(True)
            self.cb_state.setCurrentIndex(i)
            self.cb_state.blockSignals(False)
        self._walk_idx += 1
        self._walk_timer.start(delay)
