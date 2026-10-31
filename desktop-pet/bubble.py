# -*- coding: utf-8 -*-
"""气泡窗口：显示当前任务标题，自动淡出。

独立于球窗口（球是圆形窗口，气泡是另一个窗口），
这样气泡出现/消失都不会影响球的位置。

主人要求：气泡内容以网页版为准，但「运行中的任务」显示对话名字而非工作区名。
"""
from __future__ import annotations

import sys

from PySide6.QtCore import QPoint, QPropertyAnimation, Qt, QTimer, QEasingCurve
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

INK = QColor(0x1F, 0x29, 0x37)
MUTED = QColor(0x6B, 0x77, 0x87)
BG = QColor(0xFF, 0xFF, 0xFF)
BORDER = QColor(0x2B, 0x3A, 0x52, 34)

PAD_X = 10
PAD_Y = 7
RADIUS = 9
TAIL = 6          # 气泡小尖角
MAX_W = 260


class Bubble(QWidget):
    """无边框透明小气泡，画在球旁边。"""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self._title = ""
        self._detail = ""
        self._tail_on_right = True

        self._fade = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade.setDuration(160)
        self._fade.setEasingCurve(QEasingCurve.Type.OutCubic)

        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self.hide_animated)

        self.setWindowOpacity(0.0)

    # ── 内容 ──
    def set_text(self, title: str, detail: str = "") -> None:
        self._title = (title or "").strip()
        self._detail = (detail or "").strip()
        self._relayout()

    def _relayout(self) -> None:
        fm = self.fontMetrics()
        title = self._title or " "
        w = min(MAX_W, max(84, fm.horizontalAdvance(title) + PAD_X * 2 + 4))
        f = QFont(self.font())
        f.setPointSizeF(max(7.5, f.pointSizeF() * 0.92))
        self.resize(int(w), int(PAD_Y * 2 + fm.height() + TAIL))

    # ── 显示/隐藏 ──
    def show_near(self, anchor_global: QPoint, ball_rect_w: int, ball_rect_h: int, prefer_right: bool = False) -> None:
        """把气泡摆到球的上方（空间不足则下方），左右自动对齐。"""
        self._relayout()
        self._place(anchor_global, ball_rect_w, ball_rect_h)
        if not self.isVisible():
            self.setWindowOpacity(0.0)
            self.show()
        self._fade.stop()
        self._fade.setStartValue(self.windowOpacity())
        self._fade.setEndValue(1.0)
        self._fade.start()

    def reposition(self, anchor_global: QPoint, ball_rect_w: int, ball_rect_h: int) -> None:
        """只挪位置，不重新淡入（跟随球移动时用）。"""
        if not self.isVisible():
            return
        self._place(anchor_global, ball_rect_w, ball_rect_h)

    def _place(self, anchor_global: QPoint, ball_rect_w: int, ball_rect_h: int) -> None:
        scr = QGuiApplication.screenAt(anchor_global) or QGuiApplication.primaryScreen()
        geo = scr.availableGeometry() if scr else None

        bw, bh = self.width(), self.height()
        # 默认放球的正上方
        x = anchor_global.x() + ball_rect_w // 2 - bw // 2
        y = anchor_global.y() - bh + 2

        if geo is not None:
            if y < geo.top() + 4:
                # 上方放不下 -> 放到球下方
                y = anchor_global.y() + ball_rect_h - 2
            x = max(geo.left() + 4, min(x, geo.right() - bw - 4))

        self._tail_on_right = x + bw / 2 >= anchor_global.x() + ball_rect_w / 2
        self.move(int(x), int(y))

    def hold(self, ms: int) -> None:
        self._hide_timer.start(max(600, ms))

    def hide_animated(self) -> None:
        if not self.isVisible():
            return
        self._fade.stop()
        self._fade.setStartValue(self.windowOpacity())
        self._fade.setEndValue(0.0)
        try:
            self._fade.finished.disconnect(self.hide)
        except (RuntimeError, TypeError):
            pass
        self._fade.finished.connect(self.hide)
        self._fade.start()

    # ── 绘制 ──
    def paintEvent(self, _ev) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        w = float(self.width())
        h = float(self.height() - TAIL)

        body = QPainterPath()
        body.addRoundedRect(0.5, 0.5, w - 1.0, h - 1.0, RADIUS, RADIUS)

        # 小尖角（指向球）
        tail_x = w * (0.72 if self._tail_on_right else 0.28)
        tail = QPainterPath()
        tail.moveTo(tail_x - TAIL, h - 1.0)
        tail.lineTo(tail_x, h + TAIL - 1.0)
        tail.lineTo(tail_x + TAIL, h - 1.0)
        tail.closeSubpath()

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(20, 30, 50, 30))
        p.translate(0, 1.2)
        p.drawPath(body)
        p.drawPath(tail)
        p.translate(0, -1.2)

        p.setBrush(BG)
        p.setPen(QPen(BORDER, 1.0))
        p.drawPath(body)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(BG)
        p.drawPath(tail)

        # 文字
        f = QFont(self.font())
        f.setPointSizeF(max(7.5, f.pointSizeF() * 0.92))
        f.setBold(True)
        p.setFont(f)
        p.setPen(INK)
        p.drawText(
            int(PAD_X), int(PAD_Y), int(w - PAD_X * 2), int(h - PAD_Y * 2),
            int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
            self._title,
        )
