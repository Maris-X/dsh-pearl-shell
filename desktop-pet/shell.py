# -*- coding: utf-8 -*-
"""DSH 悬浮球 —— 珍珠蚌（扇贝）视觉。

2026-11-05 主人要求（第二版）：
  - 贝壳要像参考图那样**立起来的扇贝**：底部一个壳顶（铰合部），
    向上呈扇形放射展开，左右**严格对称**；
  - 之前那版是「上下两瓣对切」，看着像被劈开，而且不对称，否掉；
  - 合上 / 打开两态，切换要流畅过渡动画；
  - 珍珠按状态发光：运行中蓝、出错红、提问橙、完成绿；
  - 完成后 10 分钟无新任务 -> 回到空闲合上状态。

造型与画法：
  **立式扇贝**——壳顶在下方中央，扇面向左右上方张开。
  这样合上时就是一片完整的扇形贝壳（像参考图 2），
  打开时上瓣向上翻开、露出中间的珍珠。

  轮廓参数化：极坐标。以壳顶为原点，扇面展开角 ±SPREAD 度，
  半径随角度按 R(θ) 变化（中间略长、两侧略短，模拟扇贝的外缘弧）。
  左右用同一个 R(θ) 镜像，保证**绝对对称**——上一版就是手工写
  贝塞尔控制点导致左右不对称。

配色走动画风：壳身紫有体积感（外缘深、受光面亮），描边深紫；
珍珠暖白 + 珠光高光。整幅图纯代码绘制，不依赖图片素材。

几何按「球心 + 半径归一化」计算，任何球尺寸（28~256）都不用重算路径。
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
    QTransform,
)

import art

# ── 配色 ──────────────────────────────────────────────────────────────────
SHELL_DEEP = QColor(0x5B, 0x3A, 0x8E)     # 深紫（壳顶阴影）
SHELL_MID = QColor(0x8B, 0x63, 0xC4)      # 主紫
SHELL_LIGHT = QColor(0xC6, 0xAB, 0xEA)    # 亮紫（受光面）
SHELL_OUTER = QColor(0xF2, 0xEA, 0xFB)    # 近白紫（壳口）
SHELL_EDGE = QColor(0x46, 0x2B, 0x73)     # 轮廓线

PEARL_WHITE = QColor(0xFF, 0xFD, 0xF8)    # 珍珠基底暖白
PEARL_SHADE = QColor(0xE4, 0xDC, 0xEC)    # 珍珠暗面

# ── 立式扇贝的几何（归一化到球半径 r）──
# 壳顶（铰合部）在球心下方；扇面朝上展开 ±SPREAD 度。
SHELL_SPREAD_DEG = 64.0     # 单边展开角（总扇角 128°，宽扇形更像扇贝）
SHELL_R_K = 0.70            # 扇面半径（相对球半径）——留出边距，别顶到球边
SHELL_APEX_K = 0.44         # 壳顶距球心的纵向偏移（正 = 球心下方）
SHELL_NOTCH_K = 0.10        # 底部铰合小凸起的高度


# ── 缓动 ──────────────────────────────────────────────────────────────────
def ease_in_out(t: float) -> float:
    """平滑 S 形缓动（开合动画用，起止都不突兀）。"""
    t = max(0.0, min(1.0, float(t)))
    return t * t * (3.0 - 2.0 * t)


def ease_out_back(t: float, overshoot: float = 0.12) -> float:
    """带一点回弹的缓动（珍珠弹出时用，显得活泼）。"""
    t = max(0.0, min(1.0, float(t)))
    c = 1.0 + overshoot
    return 1.0 + c * (t - 1.0) ** 3 + overshoot * (t - 1.0) ** 2


# ── 球形底 ────────────────────────────────────────────────────────────────
def draw_ball_face(p: QPainter, cx: float, cy: float, r: float,
                   disabled: bool = False) -> None:
    """圆形球体白底（极轻竖向渐变，避免死白显得扁平）。

    disabled=True 时画断连用的灰底：整颗球「像不可用的按钮」。
    灰底直接走 art.disabled_gray（与珍珠蚌帧同一条映射），白底三个渐变点
    分别按 255 / 250 / 242 的亮度算出来，避免「亮底 + 暗壳」的错层感。
    """
    p.save()
    p.setPen(Qt.PenStyle.NoPen)
    grad = QLinearGradient(cx, cy - r, cx, cy + r)
    if disabled:
        for at, lum in ((0.00, 255.0), (0.72, 250.0), (1.00, 242.0)):
            v = art.disabled_gray(lum)
            grad.setColorAt(at, QColor(v, v, v))
    else:
        grad.setColorAt(0.00, QColor(0xFF, 0xFF, 0xFF))
        grad.setColorAt(0.72, QColor(0xFC, 0xFA, 0xFF))
        grad.setColorAt(1.00, QColor(0xF2, 0xEE, 0xFA))
    p.setBrush(QBrush(grad))
    p.drawEllipse(QPointF(cx, cy), r, r)
    p.restore()


# ── 扇贝轮廓（左右严格对称）────────────────────────────────────────────────
def _radius_profile(t: float) -> float:
    """扇面半径随角度变化：t=0 中间最长，t=1 两侧最短。

    扇贝的外缘不是正圆弧，中间（顶部）略凸、越靠两侧越收，
    这样才能立住「扇形」而不是「圆扇形」。
    """
    t = max(0.0, min(1.0, abs(t)))
    # 中间 1.0，两侧收到 0.86；用平滑的 cos 过渡
    return 1.0 - 0.14 * (t ** 1.6)


def _valve_path(cx: float, cy: float, r: float, shrink: float = 1.0) -> QPainterPath:
    """一整片立式扇贝的轮廓。

    壳顶在 (cx, cy + r*SHELL_APEX_K)，扇面向上左右各展开 SHELL_SPREAD_DEG。
    左右用同一套半径 → 严格镜像对称。
    """
    apex_x = cx
    apex_y = cy + r * SHELL_APEX_K
    base_r = r * SHELL_R_K * shrink

    spread = math.radians(SHELL_SPREAD_DEG)
    steps = 64

    path = QPainterPath()

    # 从左下角出发，沿外缘顺时针扫到右下角（角度从 180+90-... 说起）
    # 极角 convention：0 = 正上方，负往左、正往右
    left_ang = -spread
    right_ang = spread

    # 起点：左边缘
    a = left_ang
    rr = base_r * _radius_profile(a / spread)
    path.moveTo(QPointF(apex_x + rr * math.sin(a), apex_y - rr * math.cos(a)))

    for i in range(1, steps + 1):
        a = left_ang + (right_ang - left_ang) * (i / steps)
        rr = base_r * _radius_profile(a / spread)
        path.lineTo(QPointF(apex_x + rr * math.sin(a), apex_y - rr * math.cos(a)))

    # 右侧回到壳顶，并画出底部的铰合小凸起（扇贝的「壳脚」）
    notch_w = r * 0.13
    notch_h = r * SHELL_NOTCH_K
    path.lineTo(QPointF(apex_x + notch_w, apex_y + notch_h * 0.35))
    path.cubicTo(
        QPointF(apex_x + notch_w * 0.6, apex_y + notch_h),
        QPointF(apex_x - notch_w * 0.6, apex_y + notch_h),
        QPointF(apex_x - notch_w, apex_y + notch_h * 0.35),
    )
    path.closeSubpath()
    return path


def _valve_gradient(cx: float, cy: float, r: float, dark_k: float = 1.0) -> QRadialGradient:
    """壳面渐变：壳顶（下方）偏亮，外缘偏深，中间再压一道紫。"""
    apex_y = cy + r * SHELL_APEX_K
    grad = QRadialGradient(QPointF(cx, apex_y), r * SHELL_R_K * 1.05)
    grad.setColorAt(0.00, SHELL_OUTER)
    grad.setColorAt(0.22, SHELL_LIGHT)
    grad.setColorAt(0.58, SHELL_MID)
    grad.setColorAt(0.86, _mix(SHELL_MID, SHELL_DEEP, 0.55 * dark_k))
    grad.setColorAt(1.00, SHELL_DEEP)
    return grad


def _mix(a: QColor, b: QColor, k: float) -> QColor:
    k = max(0.0, min(1.0, k))
    return QColor(
        int(round(a.red() + (b.red() - a.red()) * k)),
        int(round(a.green() + (b.green() - a.green()) * k)),
        int(round(a.blue() + (b.blue() - a.blue()) * k)),
    )


def _draw_ribs(p: QPainter, cx: float, cy: float, r: float,
               shrink: float, alpha: float) -> None:
    """扇面的放射细纹（贝棱）：从壳顶向外的直线，**左右对称**。"""
    apex_x = cx
    apex_y = cy + r * SHELL_APEX_K
    base_r = r * SHELL_R_K * shrink
    spread = math.radians(SHELL_SPREAD_DEG)

    p.save()
    p.setBrush(Qt.BrushStyle.NoBrush)
    pen = QPen(
        QColor(0x4A, 0x2E, 0x77, int(255 * max(0.0, min(1.0, alpha)))),
        max(0.6, r * 0.015),
    )
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(pen)

    # 奇数条棱，保证正中间有一条（对称感更强）
    ribs = 9
    for i in range(ribs):
        # t ∈ [-1, 1]，0 = 正中间
        t = (i - (ribs - 1) / 2.0) / ((ribs - 1) / 2.0)
        a = spread * t
        rr = base_r * _radius_profile(t) * 0.94     # 不画到最外缘，留个边
        x = apex_x + rr * math.sin(a)
        y = apex_y - rr * math.cos(a)
        line = QPainterPath()
        line.moveTo(QPointF(apex_x + math.sin(a) * r * 0.06,
                            apex_y - math.cos(a) * r * 0.06))
        line.lineTo(QPointF(x, y))
        p.drawPath(line)
    p.restore()


def _draw_valve(p: QPainter, cx: float, cy: float, r: float,
                shrink: float, tilt_deg: float, dy: float,
                open_ratio: float) -> None:
    """画一整片立式扇贝。

    tilt_deg / dy 用于「打开」时的整体旋转与上移。
    """
    path = _valve_path(cx, cy, r, shrink)

    p.save()
    if abs(tilt_deg) > 0.001 or abs(dy) > 0.001:
        t = QTransform()
        # 绕壳顶旋转，扇面才有「翻开」的感觉
        pivot_x = cx
        pivot_y = cy + r * SHELL_APEX_K
        t.translate(pivot_x, pivot_y)
        t.rotate(tilt_deg)
        t.translate(-pivot_x, -pivot_y)
        t.translate(0.0, dy)
        p.setTransform(t, True)

    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(_valve_gradient(cx, cy, r)))
    p.drawPath(path)

    # 描边：深紫，动画风张力
    p.setPen(QPen(
        QColor(SHELL_EDGE.red(), SHELL_EDGE.green(), SHELL_EDGE.blue(), 240),
        max(1.0, r * 0.040),
        Qt.PenStyle.SolidLine,
        Qt.PenCapStyle.RoundCap,
        Qt.PenJoinStyle.RoundJoin,
    ))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(path)

    _draw_ribs(p, cx, cy, r, shrink, alpha=0.22 + 0.10 * open_ratio)
    p.restore()


# ── 珍珠 ──────────────────────────────────────────────────────────────────
def draw_pearl(p: QPainter, cx: float, cy: float, r: float,
               glow: QColor, intensity: float, scale: float = 1.0) -> None:
    """珍珠：状态色辉光 + 暖白珠体 + 珠光高光。"""
    pr = r * scale
    if pr <= 0.25:
        return

    p.save()
    p.setPen(Qt.PenStyle.NoPen)

    # 1) 外层辉光
    halo = QRadialGradient(QPointF(cx, cy), pr * 2.4)
    for at, a in ((0.00, 0.50), (0.34, 0.28), (0.62, 0.12), (0.85, 0.035), (1.00, 0.0)):
        c = QColor(glow.red(), glow.green(), glow.blue())
        c.setAlphaF(max(0.0, min(1.0, a * intensity)))
        halo.setColorAt(at, c)
    p.setBrush(QBrush(halo))
    p.drawEllipse(QPointF(cx, cy), pr * 2.4, pr * 2.4)

    # 2) 珠体
    body = QRadialGradient(QPointF(cx - pr * 0.30, cy - pr * 0.34), pr * 1.55)
    body.setColorAt(0.00, QColor(0xFF, 0xFF, 0xFF))
    body.setColorAt(0.42, PEARL_WHITE)
    body.setColorAt(0.78, PEARL_SHADE)
    body.setColorAt(1.00, QColor(0xCF, 0xC6, 0xDC))
    p.setBrush(QBrush(body))
    p.drawEllipse(QPointF(cx, cy), pr, pr)

    # 3) 状态色反光
    tint_layer = QRadialGradient(QPointF(cx, cy), pr)
    c0 = QColor(glow.red(), glow.green(), glow.blue())
    c0.setAlphaF(max(0.0, min(1.0, 0.32 * intensity)))
    c1 = QColor(glow.red(), glow.green(), glow.blue())
    c1.setAlphaF(0.0)
    tint_layer.setColorAt(0.0, c0)
    tint_layer.setColorAt(1.0, c1)
    p.setBrush(QBrush(tint_layer))
    p.drawEllipse(QPointF(cx, cy), pr * 0.98, pr * 0.98)

    # 4) 高光
    hi = QRadialGradient(QPointF(cx - pr * 0.34, cy - pr * 0.40), pr * 0.55)
    hi.setColorAt(0.0, QColor(255, 255, 255, 235))
    hi.setColorAt(1.0, QColor(255, 255, 255, 0))
    p.setBrush(QBrush(hi))
    p.drawEllipse(QPointF(cx - pr * 0.34, cy - pr * 0.40), pr * 0.55, pr * 0.55)

    p.setBrush(QColor(255, 255, 255, 150))
    p.drawEllipse(QPointF(cx + pr * 0.30, cy + pr * 0.26), pr * 0.11, pr * 0.11)

    p.restore()


# ── 整体：蚌 ──────────────────────────────────────────────────────────────
def draw_shell(
    p: QPainter,
    cx: float,
    cy: float,
    r: float,
    open_ratio: float,
    glow: QColor,
    glow_intensity: float,
) -> None:
    """画完整的立式扇贝珍珠蚌。

    open_ratio: 0 = 合上（一片完整扇形），1 = 打开（上瓣翻开、露出珍珠）。
    """
    e = ease_in_out(open_ratio)

    # 小尺寸补偿：小于 40px 时贝壳细节会糊，按球径整体放大一点。
    # 上限 1.12（再大顶到球边）。
    if r < 20.0:
        zoom = 1.12
    elif r < 40.0:
        zoom = 1.12 - (r - 20.0) / 20.0 * 0.12
    else:
        zoom = 1.0
    rx = r * zoom

    apex_y = cy + rx * SHELL_APEX_K

    # 珍珠位置：坐在后瓣的「碗口」上方。
    # ⚠️ 画法是「后瓣 → 珍珠 → 前瓣」，所以珍珠的下缘会被后瓣遮住一点，
    # 这个位置要比壳口线再抬高些，才不会「陷进壳里只剩半个球」。
    pearl_r = rx * (0.19 + 0.10 * e)
    pearl_cy = apex_y - rx * SHELL_R_K * (0.46 + 0.06 * e)

    if e <= 0.02:
        # ── 合上：一整片扇形贝壳 ──
        _draw_valve(p, cx, cy, rx, 1.0, 0.0, 0.0, e)

        # 缝隙里透出一丝状态光，空闲也看得出「会亮」
        if glow_intensity > 0.01:
            seam = QRadialGradient(QPointF(cx, apex_y - rx * 0.18), rx * 0.52)
            c = QColor(glow.red(), glow.green(), glow.blue())
            c.setAlphaF(0.20 * glow_intensity)
            seam.setColorAt(0.0, c)
            c2 = QColor(glow.red(), glow.green(), glow.blue())
            c2.setAlphaF(0.0)
            seam.setColorAt(1.0, c2)
            p.save()
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QBrush(seam))
            p.drawEllipse(QPointF(cx, apex_y - rx * 0.18), rx * 0.52, rx * 0.16)
            p.restore()
        return

    # ── 打开：后瓣（碗）+ 珍珠 + 前瓣（翻上去）──
    # 后瓣：只缩小一点，位置不动，当「托碗」
    _draw_valve(p, cx, cy, rx, 0.94, 0.0, 0.0, e)

    draw_pearl(p, cx, pearl_cy, pearl_r, glow, glow_intensity,
               scale=0.30 + 0.70 * ease_out_back(e))

    # 前瓣：向上抬起 + 后仰 + 缩小，把中间让给珍珠
    upper_dy = -rx * 0.62 * e
    upper_tilt = -7.0 * e
    upper_shrink = 1.0 - 0.26 * e
    _draw_valve(p, cx, cy, rx, upper_shrink, upper_tilt, upper_dy, e)
