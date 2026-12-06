# -*- coding: utf-8 -*-
"""DSH 悬浮球 —— 通用绘制件（球底色、状态光晕、进度环、颜色/缓动工具）。

2026-11-05 改版后，球体是**圆形**、图案是**珍珠蚌**（见 shell.py）。
珍珠贝造型已随改版移除（老版本在 git 历史里），这里只保留通用部件。

坐标约定：一律由调用方显式给出「圆心 + 半径」或「矩形 + 尺寸」，
**绝不从边长反推圆心**——BUG-007 就是那么被裁掉一块的。
"""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)

# 通用配色
INK = QColor(0x2B, 0x3A, 0x52)      # 深蓝墨色（字体 / 底轨）
FACE = QColor(0xFF, 0xFF, 0xFF)     # 白色球底


def draw_glow(
    p: QPainter,
    color: QColor,
    alpha: float,
    cx: float,
    cy: float,
    radius: float,
) -> None:
    """状态色光晕：中心最实、越往外越淡，到 radius 处完全透明。

    颜色由调用方传「状态灯当前色」，亮度由 alpha 传（灯闪的时候跟着闪），
    所以灯一变色、一闪烁，光晕同步跟着变。

    ⚠️ 2026-11-04 主人要求：这个光晕取代原来的灰色多层阴影，
    并且 alpha 必须在窗口边界之前降到 0，否则会被窗口切出一条硬边。
    """
    cx = float(cx)
    cy = float(cy)
    radius = max(1.0, float(radius))

    grad = QRadialGradient(QPointF(cx, cy), radius)
    # 中心 -> 边缘：越靠外越透明，1.0 处 alpha = 0
    for at, factor in (
        (0.00, 0.52),
        (0.34, 0.42),
        (0.58, 0.26),
        (0.78, 0.11),
        (0.92, 0.035),
        (1.00, 0.00),
    ):
        c = QColor(color.red(), color.green(), color.blue())
        c.setAlphaF(max(0.0, min(1.0, alpha * factor)))
        grad.setColorAt(at, c)

    p.save()
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(grad))
    p.drawEllipse(QPointF(cx, cy), radius, radius)
    p.restore()


# ── 断连（DISCONNECTED）「不可用」灰阶映射 ───────────────────────────────
# 2026-11-16 主人要求：断连时按「白色空闲态」显示，但整颗球调暗调灰，
# 像不可用的按钮；外圈阴影也变黑灰。
#
# 只有一条映射，球底和珍珠蚌素材都用它，否则会出现「亮底 + 暗壳」的错层：
#   out = LIFT + GAIN × 亮度(0..255)     RGB 三通道取同一个值 = 真去色
# GAIN < 1 除了压暗还收一档对比，观感是「失活」而不是「单纯变暗」。
# 档位由主人 2026-11-16 在四张样张里选定：球底 187（比 IDLE 的 220 暗 15%）。
DISABLED_LIFT = 44
DISABLED_GAIN = 0.56


def disabled_gray(level: float) -> int:
    """把 0..255 的亮度按「不可用」映射成 0..255 的灰阶值。"""
    v = int(DISABLED_LIFT + float(level) * DISABLED_GAIN)
    return max(0, min(255, v))


# ── 颜色工具 ──────────────────────────────────────────────────────────────
def tint(color: QColor, toward_white: float) -> QColor:
    """把颜色往白色提亮（0=原色，1=纯白）。"""
    k = max(0.0, min(1.0, toward_white))
    return QColor(
        int(round(color.red() + (255 - color.red()) * k)),
        int(round(color.green() + (255 - color.green()) * k)),
        int(round(color.blue() + (255 - color.blue()) * k)),
    )


def darken(color: QColor, toward_black: float) -> QColor:
    """把颜色往黑色压深（0=原色，1=纯黑），用于「已完成」的深色描边。"""
    k = max(0.0, min(1.0, toward_black))
    return QColor(
        int(round(color.red() * (1.0 - k))),
        int(round(color.green() * (1.0 - k))),
        int(round(color.blue() * (1.0 - k))),
    )


def draw_arc_ring(
    p: QPainter,
    ratio: float,
    accent: QColor,
    cx: float,
    cy: float,
    radius: float,
    width: float,
    shimmer_phase: float | None = None,
) -> None:
    """圆弧式进度环（2026-11-05 圆形球体版）。

    球体改成圆形后，进度环也改成沿圆周走的弧：
    - **未完成**：淡色整圈打底（状态色提亮 + 低不透明度）；
    - **已完成**：深色弧，从正上方 12 点方向顺时针铺开；
    - **流光**：沿已完成段循环扫过。

    圆心/半径由调用方显式给出，本函数不从边长反推——BUG-007 的教训。
    """
    radius = max(1.0, float(radius))
    width = max(1.0, float(width))
    ratio = max(0.0, min(1.0, float(ratio)))
    rect = QRectF(cx - radius, cy - radius, radius * 2.0, radius * 2.0)

    p.save()
    p.setBrush(Qt.BrushStyle.NoBrush)

    # ── 底轨：极淡中性色 ──
    track = QColor(0x2B, 0x3A, 0x52)
    track.setAlpha(22)
    p.setPen(QPen(track, width * 0.85, Qt.PenStyle.SolidLine,
                  Qt.PenCapStyle.RoundCap))
    p.drawEllipse(rect)

    # ── 未完成：淡色整圈 ──
    pale = tint(accent, 0.58)
    pale.setAlphaF(0.34)
    p.setPen(QPen(pale, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawEllipse(rect)

    if ratio > 0.0005:
        span_deg = -360.0 * ratio          # 负 = 顺时针
        # ── 已完成：深色弧 + 稍宽柔光 ──
        halo = QColor(accent.red(), accent.green(), accent.blue())
        halo.setAlphaF(0.22)
        p.setPen(QPen(halo, width * 1.9, Qt.PenStyle.SolidLine,
                      Qt.PenCapStyle.RoundCap))
        p.drawArc(rect, 90 * 16, int(span_deg * 16))

        deep = darken(accent, 0.42)
        deep.setAlphaF(1.0)
        p.setPen(QPen(deep, width, Qt.PenStyle.SolidLine,
                      Qt.PenCapStyle.RoundCap))
        p.drawArc(rect, 90 * 16, int(span_deg * 16))

        # ── 流光：沿已完成段循环扫过 ──
        if shimmer_phase is not None and ratio > 0.05:
            span = 0.16
            travel = ratio + span
            center_t = (float(shimmer_phase) % 1.0) * travel
            t0 = max(0.0, center_t - span)
            t1 = min(ratio, center_t)
            if t1 > t0:
                # 角度：从正上方（90°）顺时针
                a0 = 90.0 - 360.0 * t0
                a1 = 90.0 - 360.0 * t1
                hot = tint(accent, 0.62)
                for widen, alpha in ((2.4, 0.08), (1.6, 0.16), (0.90, 0.55)):
                    c = QColor(hot.red(), hot.green(), hot.blue())
                    c.setAlphaF(alpha)
                    p.setPen(QPen(c, width * widen, Qt.PenStyle.SolidLine,
                                  Qt.PenCapStyle.RoundCap))
                    p.drawArc(rect, int(a1 * 16), int((a0 - a1) * 16))

    p.restore()


# 注：旧的圆形进度环 draw_ring() 已于 2026-11-04 移除。
# 主人要求把进度环改成「贴着方块外沿的描边」，圆形环与圆角方块的边对不上，
# 现由 draw_outline_ring() 取代（见上）。

