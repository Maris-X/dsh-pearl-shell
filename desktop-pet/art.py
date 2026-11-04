# -*- coding: utf-8 -*-
"""DSH 鲸鱼悬浮球 —— 视觉部分。

鲸鱼造型对齐网页版 client.js 里的 WHALE_SVG：
  - 圆润身体（向左圆收）
  - 右侧三角尾鳍
  - 白色眼白 + 深蓝瞳孔（眼睛在身体左上）
  - 头顶一道小水柱
底色为白色圆角方块，图案用深蓝墨色 #2b3a52。

坐标按 viewBox 0 0 24 24 描述，绘制时等比缩放到球体尺寸，
这样改尺寸（50 / 96 / 任意）都不需要重算路径。
"""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPen

# 网页版配色
INK = QColor(0x2B, 0x3A, 0x52)      # 深蓝墨色（图案）
FACE = QColor(0xFF, 0xFF, 0xFF)     # 白色底
VB = 24.0                            # viewBox 尺寸

# 图案在 viewBox 中占据的范围（网页版图形大致落在 x 2..22, y 1..15）
ART_X0, ART_Y0, ART_W, ART_H = 2.0, 1.2, 20.0, 14.2


def draw_whale(p: QPainter, cx: float, cy: float, size: float, scale: float = 1.0) -> None:
    """在 (cx, cy) 处画一只深蓝色鲸鱼。

    size 是白底方块的边长；scale 可额外缩放图案。
    图案会完整落在白底之内（含尾巴），不会被切边。
    """
    unit = size / VB
    # 图形在 viewBox 中横跨 x 2.5..21.5、纵跨 y 1.6..15.3。
    # 1.18 时贴白底边缘太满，主人要求缩到约 80% -> 1.18 * 0.80 ≈ 0.95
    art_scale = unit * 0.95 * scale

    art_cx = (2.5 + 21.5) / 2.0   # 12.0
    art_cy = (1.6 + 15.3) / 2.0   # 8.45

    p.save()
    p.translate(cx, cy)
    p.scale(art_scale, art_scale)
    p.translate(-art_cx, -art_cy)

    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(INK)

    # ── 身体：圆润的鲸身（左侧圆收，右下收窄） ──
    body = QPainterPath()
    body.moveTo(14.6, 10.4)
    body.cubicTo(14.1, 7.3, 11.6, 5.0, 8.6, 5.0)
    body.cubicTo(5.2, 5.0, 2.5, 7.9, 2.5, 11.4)
    body.cubicTo(2.5, 12.6, 2.8, 13.7, 3.4, 14.6)
    body.cubicTo(3.7, 15.1, 4.4, 15.2, 4.8, 14.9)
    body.cubicTo(5.2, 14.6, 5.4, 14.0, 5.1, 13.5)
    body.cubicTo(4.7, 12.9, 4.5, 12.2, 4.5, 11.4)
    body.cubicTo(4.5, 9.0, 6.4, 7.0, 8.6, 7.0)
    body.cubicTo(10.6, 7.0, 12.3, 8.5, 12.7, 10.6)
    body.cubicTo(12.75, 10.9, 13.0, 11.1, 13.3, 11.1)
    body.lineTo(14.6, 11.1)
    body.closeSubpath()
    body.moveTo(14.9, 10.7)
    p.drawPath(body)

    # ── 尾鳍：右侧三角 ──
    tail = QPainterPath()
    tail.moveTo(14.9, 10.7)
    tail.lineTo(18.3, 10.7)          # 上缘
    tail.lineTo(21.5, 8.1)           # 上尖
    tail.lineTo(20.5, 11.7)          # 内收
    tail.lineTo(21.5, 15.3)          # 下尖
    tail.lineTo(18.3, 12.7)
    tail.lineTo(14.9, 12.7)
    tail.closeSubpath()
    p.drawPath(tail)

    # ── 眼睛：白圈 + 深蓝瞳 ──
    p.setBrush(FACE)
    eye = QRectF(5.15, 8.25, 2.3, 2.3)
    p.drawEllipse(eye)
    p.setBrush(INK)
    p.drawEllipse(QRectF(6.05, 9.05, 1.0, 1.0))

    # ── 水柱：头顶一道弧线 ──
    pen = QPen(INK, 1.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
    pen.setBrush(INK)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    spout = QPainterPath()
    spout.moveTo(11.2, 4.8)
    spout.cubicTo(11.2, 3.3, 12.1, 2.2, 13.1, 1.6)
    p.drawPath(spout)
    # 小水珠
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(INK)
    p.drawEllipse(QPointF(13.55, 4.35), 0.42, 0.42)

    p.restore()


def draw_face(p: QPainter, x: float, y: float, size: float, radius_ratio: float = 0.30) -> None:
    """白色圆角方块底 + 多层灰色渐变投影。

    投影做法：从大到小叠 5 层半透明深灰圆角矩形，逐层偏移并降低透明度，
    模拟真实的柔和外阴影。纯代码实现，不需要任何图片素材。
    """
    r = size * radius_ratio
    rect = QRectF(x, y, size, size)
    path = QPainterPath()
    path.addRoundedRect(rect, r, r)

    p.save()
    p.setPen(Qt.PenStyle.NoPen)

    # ── 投影：12 层 + 上淡下深的垂直渐变 ──
    # 为什么用渐变：如果每层都是纯色，阴影会均匀包住四周，看起来像「灰色相框」。
    # 把每层的填充改成上透明、下加深，阴影就只沉在底部，分离感强且不脏。
    layers = 12
    max_grow = 0.26              # 最外层外扩比例（比白底大 26%）
    shift_y = size * 0.045       # 整体下沉，模拟光从左上来
    for i in range(layers):
        t = i / (layers - 1)             # 0 = 最外, 1 = 最内
        grow = size * max_grow * (1.0 - t) ** 1.25
        # 内层更深：0.006 -> 0.040
        alpha = 0.006 + 0.034 * (t ** 0.85)
        top = y - grow + shift_y
        height = size + grow * 2
        shade = QPainterPath()
        shade.addRoundedRect(QRectF(x - grow, top, size + grow * 2, height), r + grow, r + grow)

        grad = QLinearGradient(0.0, top, 0.0, top + height)
        c_top = QColor(0x0C, 0x12, 0x1C)
        c_top.setAlphaF(alpha * 0.10)
        c_mid = QColor(0x0C, 0x12, 0x1C)
        c_mid.setAlphaF(alpha * 0.55)
        c_bot = QColor(0x0C, 0x12, 0x1C)
        c_bot.setAlphaF(min(1.0, alpha * 1.35))
        grad.setColorAt(0.00, c_top)
        grad.setColorAt(0.55, c_mid)
        grad.setColorAt(1.00, c_bot)

        p.setBrush(QBrush(grad))
        p.drawPath(shade)

    # ── 白色主体 ──
    p.setBrush(FACE)
    p.drawPath(path)
    p.restore()


def draw_lamp(p: QPainter, color: QColor, alpha: float, cx: float, cy: float, d: float) -> None:
    """指示灯：柔和光晕 + 实心圆 + 高光点。d 为灯的外径。

    实心圆用高不透明度保证颜色饱满，光晕单独一层做柔和过渡。
    """
    glow = QColor(color.red(), color.green(), color.blue())
    glow.setAlphaF(0.16 * alpha)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(glow)
    p.drawEllipse(QPointF(cx, cy), d * 0.90, d * 0.90)

    lamp = QColor(color.red(), color.green(), color.blue())
    lamp.setAlphaF(min(1.0, alpha * 1.06))
    p.setBrush(lamp)
    p.drawEllipse(QPointF(cx, cy), d * 0.50, d * 0.50)

    hi = QColor(255, 255, 255)
    hi.setAlphaF(0.55 * alpha)
    p.setBrush(hi)
    p.drawEllipse(QPointF(cx - d * 0.15, cy - d * 0.16), d * 0.15, d * 0.15)


def draw_ring(
    p: QPainter,
    ratio: float,
    accent: QColor,
    cx: float,
    cy: float,
    radius: float,
    width: float,
) -> None:
    """进度环：以 (cx, cy) 为圆心、radius 为半径画一圈。

    ⚠️ BUG-007（2026-11-04）：旧实现收的是「环自身的边长 size」，
    调用方传 `pad * 2 + content`，于是
      1) 环心被算到 39.75，而窗口中心是 37 —— 偏了 2.75px；
      2) 环半径 38.6px > 窗口半宽 37px —— 右侧和下侧被窗边直接裁掉，
         桌面球上看到的就是「进度环下方和右侧缺一块」。
    现在改成显式传圆心和半径，半径的合法性由调用方（pet.py）保证：
    `radius + width / 2 <= 窗口半宽`，即整圈画笔都落在窗口内。
    """
    ring = QRectF(cx - radius, cy - radius, radius * 2.0, radius * 2.0)
    p.save()
    p.setBrush(Qt.BrushStyle.NoBrush)
    # 轨道：淡淡的灰蓝，保证在浅色桌面上也看得见
    p.setPen(QPen(QColor(0x2B, 0x3A, 0x52, 46), width))
    p.drawEllipse(ring)
    if ratio > 0:
        pen = QPen(accent, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        span = int(-360 * 16 * max(0.0, min(1.0, ratio)))
        p.drawArc(ring, 90 * 16, span)
    p.restore()
