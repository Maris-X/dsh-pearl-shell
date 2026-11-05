# -*- coding: utf-8 -*-
"""DSH 悬浮球 —— 珍珠蚌（贝壳）视觉。

2026-11-05 主人改版要求：
  - 悬浮球从「圆角方块 + 鲸鱼」改成**圆形**球体；
  - 内部图案换成**紫色动画风贝壳**（取消鲸鱼）；
  - 贝壳有「合上 / 打开」两种形态，切换要**流畅过渡动画**；
  - 打开时露出珍珠，珍珠按状态发光：
        运行中 -> 蓝光；出错 -> 红光；提问（等人）-> 橙光；运行完成 -> 绿光；
  - 一段对话完成后 10 分钟没有新任务 -> 回到空闲的**合上**状态。

造型思路（对齐主人给的参考图）：
  合上 = 一整片扇形贝壳（壳口是一条水平缝）；
  打开 = 上瓣向上抬起并略微后仰、下瓣留作托碗，中间露出珍珠。
  用「上下分离 + 上瓣后仰」而不是「绕铰链硬转」——
  后者在 50px 尺寸下会变成吃豆人那种剪开状，且珍珠会被瓣盖住。

配色走动画风：壳身紫有体积感（外缘深、受光面亮），描边深紫；
珍珠暖白 + 珠光高光。整幅图纯代码绘制，不依赖图片素材。

几何按「球心 + 半径归一化」计算，任何球尺寸（28~256）都不用重算路径。
"""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, Qt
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

# ── 配色 ──────────────────────────────────────────────────────────────────
SHELL_DEEP = QColor(0x5B, 0x3A, 0x8E)     # 深紫（壳顶阴影）
SHELL_MID = QColor(0x8B, 0x63, 0xC4)      # 主紫
SHELL_LIGHT = QColor(0xC6, 0xAB, 0xEA)    # 亮紫（受光面）
SHELL_OUTER = QColor(0xED, 0xE2, 0xFA)    # 近白紫（壳口）
SHELL_EDGE = QColor(0x46, 0x2B, 0x73)     # 轮廓线

PEARL_WHITE = QColor(0xFF, 0xFD, 0xF8)    # 珍珠基底暖白
PEARL_SHADE = QColor(0xE4, 0xDC, 0xEC)    # 珍珠暗面

# ── 合上时整体轮廓（归一化到半径 r）──
# 尺寸刻意压在球体内部：圆球是「容器」，贝壳永远不能顶到球边，
# 否则 50px 下看着像被裁掉。下面这几个值都留了 ~10% 边距。
SHELL_HALF_W = 0.62      # 半宽
SHELL_TOP_K = -0.40      # 上瓣顶（负 = 往上）
SHELL_APEX_K = 0.56      # 下瓣底（正 = 往下）
SPLIT_K = 0.12           # 壳口分离线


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
def draw_ball_face(p: QPainter, cx: float, cy: float, r: float) -> None:
    """圆形球体白底（极轻竖向渐变，避免死白显得扁平）。"""
    p.save()
    p.setPen(Qt.PenStyle.NoPen)
    grad = QLinearGradient(cx, cy - r, cx, cy + r)
    grad.setColorAt(0.00, QColor(0xFF, 0xFF, 0xFF))
    grad.setColorAt(0.72, QColor(0xFC, 0xFA, 0xFF))
    grad.setColorAt(1.00, QColor(0xF2, 0xEE, 0xFA))
    p.setBrush(QBrush(grad))
    p.drawEllipse(QPointF(cx, cy), r, r)
    p.restore()


# ── 两瓣轮廓 ──────────────────────────────────────────────────────────────
def _upper_valve_path(cx: float, cy: float, r: float) -> QPainterPath:
    """上瓣：从壳口线 (SPLIT_K) 向上张开的宽扇形，扇顶圆润。"""
    w = r * SHELL_HALF_W
    y_split = cy + r * SPLIT_K
    y_top = cy + r * SHELL_TOP_K

    path = QPainterPath()
    path.moveTo(QPointF(cx - w, y_split))
    # 左下 -> 扇顶：外弧
    path.cubicTo(
        QPointF(cx - w * 0.99, y_top + (y_split - y_top) * 0.62),
        QPointF(cx - w * 0.62, y_top - (y_split - y_top) * 0.06),
        QPointF(cx - w * 0.18, y_top),
    )
    # 扇顶 -> 右下：外弧
    path.cubicTo(
        QPointF(cx + w * 0.30, y_top - (y_split - y_top) * 0.05),
        QPointF(cx + w * 0.97, y_top + (y_split - y_top) * 0.58),
        QPointF(cx + w, y_split),
    )
    # 壳口（沿分离线回到左侧，轻微内凹，像壳口边缘）
    path.cubicTo(
        QPointF(cx + w * 0.55, y_split + r * 0.045),
        QPointF(cx - w * 0.55, y_split + r * 0.045),
        QPointF(cx - w, y_split),
    )
    path.closeSubpath()
    return path


def _lower_valve_path(cx: float, cy: float, r: float) -> QPainterPath:
    """下瓣：从壳口线向下收成壳顶的托碗（合上时和上瓣拼成完整扇形）。"""
    w = r * SHELL_HALF_W
    y_split = cy + r * SPLIT_K
    y_apex = cy + r * SHELL_APEX_K

    path = QPainterPath()
    path.moveTo(QPointF(cx - w, y_split))
    # 左腰 -> 壳顶
    path.cubicTo(
        QPointF(cx - w * 0.86, y_split + (y_apex - y_split) * 0.56),
        QPointF(cx - w * 0.42, y_apex - r * 0.02),
        QPointF(cx - w * 0.10, y_apex),
    )
    # 壳顶 -> 右腰
    path.cubicTo(
        QPointF(cx + w * 0.24, y_apex - r * 0.01),
        QPointF(cx + w * 0.84, y_split + (y_apex - y_split) * 0.52),
        QPointF(cx + w, y_split),
    )
    # 壳口（沿分离线回到左侧）
    path.cubicTo(
        QPointF(cx + w * 0.55, y_split - r * 0.04),
        QPointF(cx - w * 0.55, y_split - r * 0.04),
        QPointF(cx - w, y_split),
    )
    path.closeSubpath()
    return path


def _valve_gradient(cx: float, y_from: float, y_to: float,
                    c_edge: QColor, c_mid: QColor, c_tip: QColor) -> QLinearGradient:
    """壳瓣受光渐变：壳口最亮，向壳顶渐深。"""
    grad = QLinearGradient(cx, y_from, cx, y_to)
    grad.setColorAt(0.00, c_edge)
    grad.setColorAt(0.30, c_mid)
    grad.setColorAt(1.00, c_tip)
    return grad


def _draw_ribs(p: QPainter, cx: float, cy: float, r: float,
               upper: bool, alpha: float) -> None:
    """壳面放射细纹（贝棱），动画风的灵魂细节。"""
    w = r * SHELL_HALF_W
    y_split = cy + r * SPLIT_K
    if upper:
        y_tip = cy + r * SHELL_TOP_K
        s = -1.0
    else:
        y_tip = cy + r * SHELL_APEX_K
        s = 1.0
    span = abs(y_tip - y_split)

    p.save()
    p.setBrush(Qt.BrushStyle.NoBrush)
    pen = QPen(
        QColor(0x4A, 0x2E, 0x77, int(255 * max(0.0, min(1.0, alpha)))),
        max(0.6, r * 0.016),
    )
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(pen)

    ribs = 7
    for i in range(ribs):
        u = (i + 1) / (ribs + 1.0)                  # 0..1 横向位置
        bulge = math.sin(math.pi * u) ** 0.65       # 中间最长
        tip_x = cx + (u - 0.5) * 2.0 * w * 0.80
        tip_y = y_split + s * span * (0.42 + 0.58 * bulge)
        foot_x = cx + (u - 0.5) * 2.0 * w * 0.16
        line = QPainterPath()
        line.moveTo(QPointF(foot_x, y_split + s * span * 0.05))
        line.quadTo(
            QPointF(cx + (u - 0.5) * 2.0 * w * 0.44, y_split + s * span * 0.52),
            QPointF(tip_x, tip_y),
        )
        p.drawPath(line)
    p.restore()


def _draw_valve(p: QPainter, cx: float, cy: float, r: float, upper: bool,
                open_ratio: float, dfx: float, dfy: float, deg: float,
                scale: float = 1.0) -> None:
    """画一片壳瓣。

    dfx/dfy: 相对位移（打开时上瓣上抬、下瓣略下沉）
    deg:     整体旋转角（正 = 顺时针，让上瓣「后仰」）
    scale:   缩放（打开时上瓣略微缩小，制造远景后退感）
    """
    path = _upper_valve_path(cx, cy, r) if upper else _lower_valve_path(cx, cy, r)

    p.save()
    t = QTransform()
    t.translate(cx, cy)
    t.rotate(deg)
    t.scale(scale, scale)
    t.translate(-cx, -cy)
    t.translate(dfx, dfy)
    p.setTransform(t, True)

    y_split = cy + r * SPLIT_K
    if upper:
        grad = _valve_gradient(cx, y_split, cy + r * SHELL_TOP_K,
                               SHELL_OUTER, SHELL_MID, SHELL_DEEP)
    else:
        grad = _valve_gradient(cx, y_split, cy + r * SHELL_APEX_K,
                               SHELL_OUTER, SHELL_LIGHT, SHELL_MID)

    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(grad))
    p.drawPath(path)

    p.setPen(QPen(
        QColor(SHELL_EDGE.red(), SHELL_EDGE.green(), SHELL_EDGE.blue(), 240),
        max(1.0, r * 0.040),
        Qt.PenStyle.SolidLine,
        Qt.PenCapStyle.RoundCap,
        Qt.PenJoinStyle.RoundJoin,
    ))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(path)

    _draw_ribs(p, cx, cy, r, upper, alpha=0.22 + 0.12 * open_ratio)
    p.restore()


# ── 珍珠 ──────────────────────────────────────────────────────────────────
def draw_pearl(p: QPainter, cx: float, cy: float, r: float,
               glow: QColor, intensity: float, scale: float = 1.0) -> None:
    """珍珠：状态色辉光 + 暖白珠体 + 珠光高光。

    intensity 0..1 是发光强度（跟状态闪烁走），glow 是发光颜色。
    """
    pr = r * scale
    if pr <= 0.25:
        return

    p.save()
    p.setPen(Qt.PenStyle.NoPen)

    # 1) 外层辉光：状态色向外渐隐
    halo = QRadialGradient(QPointF(cx, cy), pr * 2.4)
    for at, a in ((0.00, 0.50), (0.34, 0.28), (0.62, 0.12), (0.85, 0.035), (1.00, 0.0)):
        c = QColor(glow.red(), glow.green(), glow.blue())
        c.setAlphaF(max(0.0, min(1.0, a * intensity)))
        halo.setColorAt(at, c)
    p.setBrush(QBrush(halo))
    p.drawEllipse(QPointF(cx, cy), pr * 2.4, pr * 2.4)

    # 2) 珍珠本体：偏上受光
    body = QRadialGradient(QPointF(cx - pr * 0.30, cy - pr * 0.34), pr * 1.55)
    body.setColorAt(0.00, QColor(0xFF, 0xFF, 0xFF))
    body.setColorAt(0.42, PEARL_WHITE)
    body.setColorAt(0.78, PEARL_SHADE)
    body.setColorAt(1.00, QColor(0xCF, 0xC6, 0xDC))
    p.setBrush(QBrush(body))
    p.drawEllipse(QPointF(cx, cy), pr, pr)

    # 3) 状态色反光：珍珠本身也带同色光，而不只是外面套光圈
    tint_layer = QRadialGradient(QPointF(cx, cy), pr)
    c0 = QColor(glow.red(), glow.green(), glow.blue())
    c0.setAlphaF(max(0.0, min(1.0, 0.32 * intensity)))
    c1 = QColor(glow.red(), glow.green(), glow.blue())
    c1.setAlphaF(0.0)
    tint_layer.setColorAt(0.0, c0)
    tint_layer.setColorAt(1.0, c1)
    p.setBrush(QBrush(tint_layer))
    p.drawEllipse(QPointF(cx, cy), pr * 0.98, pr * 0.98)

    # 4) 高光点（动画风的关键）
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
    """画完整的珍珠蚌。

    open_ratio: 0 = 合上（空闲），1 = 完全打开（珍珠完全露出）。
    """
    e = ease_in_out(open_ratio)

    # 小尺寸补偿：小于 40px 时贝壳细节会糊成一团紫，按球径整体放大一点。
    # ⚠️ 上限 1.12：再大贝壳会顶到球边（32px 时实测会越界 2px）。
    # 依据：像素半径 r<20 时放大到 1.12 倍，r>=40 时回到 1.0。
    if r < 20.0:
        zoom = 1.12
    elif r < 40.0:
        zoom = 1.12 - (r - 20.0) / 20.0 * 0.12
    else:
        zoom = 1.0
    rx = r * zoom            # 贝壳用的「等效半径」

    # 打开时：上瓣上抬 + 后仰 + 略微缩小；下瓣略下沉。
    # 上下合计 0.42r 的拉开量，50px 球上多出约 21px 的开口，
    # 珍珠才是「露出来」而不是「挤出来」。
    # 下瓣下沉量受限于球体底部（下瓣底 0.56r + 0.12r = 0.68r，仍在球内）。
    upper_dy = -rx * 0.30 * e
    upper_dfx = 0.0
    upper_deg = -3.5 * e
    upper_scale = 1.0 - 0.05 * e

    lower_dy = rx * 0.12 * e

    # 珍珠坐在「下瓣托碗」里：圆心略低于壳口线，这样珍珠下半被下瓣托住、
    # 上半完整露在上瓣下面，不会被任何一瓣压掉半张脸。
    pearl_cy = cy + rx * (SPLIT_K + 0.02 + 0.16 * e)

    # ── 珍珠：张开时放大，合上时缩到壳缝里 ──
    pr = rx * (0.24 + 0.08 * e)
    show_pearl = e > 0.02
    pearl_scale = 0.25 + 0.75 * ease_out_back(e)

    # ── 下瓣（托碗）──
    _draw_valve(p, cx, cy, rx, False, e, 0.0, lower_dy, 0.0, 1.0)

    # ── 珍珠 ──
    if show_pearl:
        draw_pearl(p, cx, pearl_cy, pr, glow, glow_intensity, scale=pearl_scale)
    elif glow_intensity > 0.01:
        # 合上时让一丝状态光从壳缝透出，空闲也看得出「会亮」
        seam = QRadialGradient(QPointF(cx, cy + rx * SPLIT_K), rx * 0.62)
        c = QColor(glow.red(), glow.green(), glow.blue())
        c.setAlphaF(0.20 * glow_intensity)
        seam.setColorAt(0.0, c)
        c2 = QColor(glow.red(), glow.green(), glow.blue())
        c2.setAlphaF(0.0)
        seam.setColorAt(1.0, c2)
        p.save()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(seam))
        p.drawEllipse(QPointF(cx, cy + rx * SPLIT_K), rx * 0.62, rx * 0.13)
        p.restore()

    # ── 上瓣（抬起，压在上面）──
    _draw_valve(p, cx, cy, rx, True, e, upper_dfx, upper_dy, upper_deg, upper_scale)
