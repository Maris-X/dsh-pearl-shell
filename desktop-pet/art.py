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
from PySide6.QtGui import (
    QBrush,
    QColor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)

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


def draw_face(
    p: QPainter,
    x: float,
    y: float,
    size: float,
    radius_ratio: float = 0.30,
    shadow: bool = True,
) -> None:
    """白色圆角方块底。

    shadow=True 保留原来的「多层灰色渐变投影」；
    默认调用方会传 shadow=False 改用状态色光晕 draw_glow()，
    因为主人 2026-11-04 要求阴影跟着状态灯变色、从中心往外渐隐。
    """
    r = size * radius_ratio
    rect = QRectF(x, y, size, size)
    path = QPainterPath()
    path.addRoundedRect(rect, r, r)

    p.save()
    p.setPen(Qt.PenStyle.NoPen)

    if shadow:
        # ── 旧版灰色投影：12 层 + 上淡下深的垂直渐变 ──
        layers = 12
        max_grow = 0.26              # 最外层外扩比例（比白底大 26%）
        shift_y = size * 0.045       # 整体下沉，模拟光从左上来
        for i in range(layers):
            t = i / (layers - 1)             # 0 = 最外, 1 = 最内
            grow = size * max_grow * (1.0 - t) ** 1.25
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


def rounded_square_path(x: float, y: float, size: float, radius: float) -> QPainterPath:
    """圆角方块轮廓，**起点在正上方中点、顺时针**。

    从正上方顺时针起笔，进度才会像时钟一样从 12 点往下走，
    和网页版进度环的观感一致。
    """
    r = max(0.0, min(radius, size / 2.0))
    x2 = x + size
    y2 = y + size
    cx = x + size / 2.0
    path = QPainterPath()
    if r <= 0.01:
        path.moveTo(cx, y)
        path.lineTo(x2, y)
        path.lineTo(x2, y2)
        path.lineTo(x, y2)
        path.lineTo(x, y)
        path.lineTo(cx, y)
        return path
    path.moveTo(cx, y)                                                # 正上方起点
    path.lineTo(x2 - r, y)                                            # 上边右行
    path.arcTo(QRectF(x2 - 2 * r, y, 2 * r, 2 * r), 90, -90)          # 右上角
    path.lineTo(x2, y2 - r)                                           # 右边下行
    path.arcTo(QRectF(x2 - 2 * r, y2 - 2 * r, 2 * r, 2 * r), 0, -90)  # 右下角
    path.lineTo(x + r, y2)                                            # 下边左行
    path.arcTo(QRectF(x, y2 - 2 * r, 2 * r, 2 * r), 270, -90)         # 左下角
    path.lineTo(x, y + r)                                             # 左边上行
    path.arcTo(QRectF(x, y, 2 * r, 2 * r), 180, -90)                  # 左上角
    path.lineTo(cx, y)                                                # 回到起点
    return path


def _segment(path: QPainterPath, t0: float, t1: float, steps: int) -> QPainterPath:
    """按长度比例截取轮廓的一段（t0/t1 ∈ 0..1）。"""
    out = QPainterPath()
    t0 = max(0.0, min(1.0, t0))
    t1 = max(0.0, min(1.0, t1))
    if t1 <= t0:
        return out
    steps = max(2, int(steps))
    for i in range(steps + 1):
        t = t0 + (t1 - t0) * (i / steps)
        pt = path.pointAtPercent(t)
        if i == 0:
            out.moveTo(pt)
        else:
            out.lineTo(pt)
    return out


def draw_outline_ring(
    p: QPainter,
    ratio: float,
    accent: QColor,
    x: float,
    y: float,
    size: float,
    radius: float,
    width: float,
    shimmer_phase: float | None = None,
) -> None:
    """贴着圆角方块外沿的**描边式**进度环（2026-11-04 主人新要求）。

    对齐主人手绘那张图：方块外面一圈描边——
    - **未完成**：淡色（状态色提亮 + 低不透明度），像底稿轮廓；
    - **已完成**：深色（状态色压深 + 高不透明度），压在底稿上，
      从正上方顺时针铺开；
    - **流光**：一条高亮轨迹沿「已完成」那段循环扫过。

    几何全部由调用方给（圆角方块的 x/y/size/radius），
    本函数不再自己从边长反推圆心——BUG-007 就是这么被裁掉的。
    """
    width = max(1.0, float(width))
    path = rounded_square_path(x, y, size, radius)
    if path.isEmpty():
        return

    perim = max(1.0, path.length())
    steps = max(48, min(720, int(perim / 1.6)))
    ratio = max(0.0, min(1.0, float(ratio)))

    p.save()
    p.setBrush(Qt.BrushStyle.NoBrush)

    # ── 底轨：极淡中性色，保证空白处也看得出「这里有一圈」──
    track = QColor(0x2B, 0x3A, 0x52)
    track.setAlpha(22)
    p.setPen(QPen(track, width * 0.85, Qt.PenStyle.SolidLine,
                  Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.drawPath(path)

    # ── 未完成：淡色轮廓（整圈打底）──
    # 比底轨明显、又远弱于已完成段，让「淡 = 没做完」一眼看得出来
    pale = tint(accent, 0.58)
    pale.setAlphaF(0.34)
    p.setPen(QPen(pale, width, Qt.PenStyle.SolidLine,
                  Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.drawPath(path)

    if ratio > 0.0005:
        # ── 已完成：深色描边，正上方顺时针铺开 ──
        # 先铺一层稍宽的柔光，深色段才有「浮起来」的分量
        halo = QColor(accent.red(), accent.green(), accent.blue())
        halo.setAlphaF(0.22)
        p.setPen(QPen(halo, width * 1.9, Qt.PenStyle.SolidLine,
                      Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPath(_segment(path, 0.0, ratio, max(24, int(steps * ratio) + 8)))

        deep = darken(accent, 0.42)
        deep.setAlphaF(1.0)
        p.setPen(QPen(deep, width, Qt.PenStyle.SolidLine,
                      Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPath(_segment(path, 0.0, ratio, max(24, int(steps * ratio) + 8)))

        # ── 流光：沿已完成段循环扫过 ──
        if shimmer_phase is not None and ratio > 0.05:
            span = 0.16
            travel = ratio + span              # 光斑走完一圈再回来
            center_t = (float(shimmer_phase) % 1.0) * travel
            t0 = max(0.0, center_t - span)
            t1 = min(ratio, center_t)
            if t1 > t0:
                seg = _segment(path, t0, t1, max(16, int(steps * (t1 - t0)) + 8))
                hot = tint(accent, 0.62)
                # 三层叠出柔光：外层宽而淡，内层细而亮。
                # 亮度刻意压住（最亮 0.55），否则白光会盖掉深色进度段
                for widen, alpha in ((2.4, 0.08), (1.6, 0.16), (0.90, 0.55)):
                    c = QColor(hot.red(), hot.green(), hot.blue())
                    c.setAlphaF(alpha)
                    p.setPen(QPen(c, width * widen, Qt.PenStyle.SolidLine,
                                  Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
                    p.drawPath(seg)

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


# 注：旧的圆形进度环 draw_ring() 已于 2026-11-04 移除。
# 主人要求把进度环改成「贴着方块外沿的描边」，圆形环与圆角方块的边对不上，
# 现由 draw_outline_ring() 取代（见上）。

