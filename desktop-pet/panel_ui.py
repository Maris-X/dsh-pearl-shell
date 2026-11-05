# -*- coding: utf-8 -*-
"""左键点开的状态对话框。

对齐网页版 client.js 里的 panel：
  - 第一行：状态圆点 + 状态名 + 进度 X/Y
  - 标题（对话名）
  - 详情
  - 底部进度条
"""
from __future__ import annotations

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from core import LAMP_RULES, STATE_LABEL

INK = QColor(0x1F, 0x29, 0x37)
MUTED = QColor(0x6B, 0x77, 0x87)
BG = QColor(0xFF, 0xFF, 0xFF)
BORDER = QColor(0x2B, 0x3A, 0x52, 36)
TRACK = QColor(0x2B, 0x3A, 0x52, 34)

PAD = 11
RADIUS = 11
WIDTH = 240
ROW_H = 18
LINE_H = 17


class StatusPanel(QWidget):
    def __init__(self, cfg, parent=None) -> None:
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)

        self.cfg = cfg
        self._state = "IDLE"
        self._dot = LAMP_RULES["IDLE"][0]
        self._label = STATE_LABEL["IDLE"]
        self._count = ""
        self._title = ""
        self._detail = ""
        self._ratio: float | None = None
        self._ball_size = int(getattr(cfg, "ball_size", 64) or 64)
        self.resize(self._width(), 110)
        self.setWindowOpacity(0.0)

    # ── 数据 ──
    def refresh(self, client) -> None:
        state = client.state
        self._state = state
        self._dot = LAMP_RULES.get(state, LAMP_RULES["DISCONNECTED"])[0]
        self._label = STATE_LABEL.get(state, state)

        prog = client.progress
        if prog:
            done, total = prog
            self._count = f"{done}/{total}"
            self._ratio = (done / total) if total else 0.0
        else:
            self._count = ""
            self._ratio = None

        self._title = client.bubble_title() or ""
        snap = client.latest.get("snapshot") or {}
        self._detail = str(snap.get("detail") or "")
        # 标题与详情重复时只保留标题，避免面板出现两行一样的字
        if self._detail.strip() == self._title.strip():
            self._detail = ""
        self._relayout()
        self.update()

    def _relayout(self) -> None:
        h = PAD * 2 + ROW_H
        if self._title:
            h += LINE_H
        if self._detail:
            h += LINE_H
        if self._ratio is not None:
            h += 12
        self.resize(self._width(), h)

    def _width(self) -> int:
        """面板宽度随球大小自适应（球大面板也大，视觉比例一致）。"""
        return max(190, min(360, int(float(self._ball_size) * 4.4)))

    def set_ball_size(self, ball_size: int) -> None:
        """球尺寸变了，面板跟着换宽度。"""
        if int(ball_size) == int(self._ball_size):
            return
        self._ball_size = int(ball_size)
        self._relayout()
        self.update()

    # ── 定位 ──
    def _target_pos(self, anchor: QPoint, ball_w: int, ball_h: int) -> tuple[int, int]:
        scr = QGuiApplication.screenAt(anchor) or QGuiApplication.primaryScreen()
        geo = scr.availableGeometry() if scr else None

        w, h = self.width(), self.height()
        x = anchor.x() + ball_w // 2 - w // 2
        y = anchor.y() - h - 6
        if geo is not None:
            if y < geo.top() + 4:
                y = anchor.y() + ball_h + 6
            x = max(geo.left() + 4, min(x, geo.right() - w - 4))
        return int(x), int(y)

    def reposition(self, anchor: QPoint, ball_w: int, ball_h: int) -> None:
        """只挪位置，不重新 show（跟随球移动时用）。"""
        x, y = self._target_pos(anchor, ball_w, ball_h)
        self.move(x, y)

    def show_near(self, anchor: QPoint, ball_w: int, ball_h: int) -> None:
        self.reposition(anchor, ball_w, ball_h)
        self.setWindowOpacity(1.0)
        self.show()

    # ── 绘制 ──
    def paintEvent(self, _ev) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w = float(self.width())
        h = float(self.height())

        body = QPainterPath()
        body.addRoundedRect(0.5, 0.5, w - 1.0, h - 1.0, RADIUS, RADIUS)
        p.setPen(Qt.PenStyle.NoPen)
        shadow = QColor(20, 30, 50, 26)
        p.translate(0, 1.5)
        p.setBrush(shadow)
        p.drawPath(body)
        p.translate(0, -1.5)
        p.setBrush(BG)
        p.setPen(QPen(BORDER, 1.0))
        p.drawPath(body)

        y = float(PAD)

        # 第一行：圆点 + 状态 + 计数
        d = 8.0
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(self._dot[0], self._dot[1], self._dot[2]))
        p.drawEllipse(PAD, int(y + ROW_H / 2 - d / 2), int(d), int(d))

        f = QFont(self.font())
        f.setBold(True)
        p.setFont(f)
        p.setPen(INK)
        p.drawText(int(PAD + d + 7), int(y), int(w - PAD * 2 - d - 7 - 46), int(ROW_H),
                   int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), self._label)

        if self._count:
            fm = p.fontMetrics()
            p.setFont(self.font())
            p.setPen(MUTED)
            tw = fm.horizontalAdvance(self._count)
            p.drawText(int(w - PAD - tw), int(y), int(tw + 2), int(ROW_H),
                       int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter), self._count)
        y += ROW_H

        # 标题
        if self._title:
            f2 = QFont(self.font())
            f2.setBold(True)
            p.setFont(f2)
            p.setPen(INK)
            p.drawText(int(PAD), int(y), int(w - PAD * 2), int(LINE_H),
                       int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), self._title)
            y += LINE_H

        # 详情
        if self._detail:
            p.setFont(self.font())
            p.setPen(MUTED)
            fm = p.fontMetrics()
            text = fm.elidedText(self._detail, Qt.TextElideMode.ElideRight, int(w - PAD * 2))
            p.drawText(int(PAD), int(y), int(w - PAD * 2), int(LINE_H),
                       int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), text)
            y += LINE_H

        # 进度条
        if self._ratio is not None:
            bar_h = 4.0
            bar_w = w - PAD * 2
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(TRACK)
            p.drawRoundedRect(PAD, int(y + 4), int(bar_w), int(bar_h), 2, 2)
            p.setBrush(QColor(self._dot[0], self._dot[1], self._dot[2]))
            fill = max(2.0, bar_w * max(0.0, min(1.0, self._ratio)))
            p.drawRoundedRect(PAD, int(y + 4), int(fill), int(bar_h), 2, 2)
