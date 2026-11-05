# -*- coding: utf-8 -*-
"""像素贝壳动画播放器（2026-11-05，素材驱动）。

设计目标（主人要求）：
  - **素材与代码解耦**：图案全放 anim/ 目录，换素材只换图片，不动代码；
  - **要用的时候自己播放**：对外只暴露 set_open() / draw()，内部管动画；
  - 动画用「真分层」实现：后壳不动、前瓣向下翻开、珍珠随之弹出。

素材（anim/）：
  shell_closed.png     合上状态（整片贝壳）
  layer_back.png       打开态·后壳（背景，不动）
  layer_tray.png       打开态·前瓣（向下翻开成托盘）
  layer_pearl.png      打开态·珍珠
  meta.json            各层相对原画布的**比例**位置/尺寸

动画（不是淡入淡出，是真分层动）：
  合上 → 打开：
    ① 合上图淡出；
    ② 后壳始终显示（背景墙）；
    ③ 前瓣绕「后缘铰链」向前翻转 0°→90°，纵向按 cos 压扁，
       就是盖子向下翻开、最终平放成托盘；
    ④ 珍珠从下方冒出、放大，停到托盘中央。
  全程由 0..1 的 open_ratio 驱动 + 缓动，可停在任意中间态。
"""
from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter


def ease_in_out(t: float) -> float:
    t = max(0.0, min(1.0, float(t)))
    return t * t * (3.0 - 2.0 * t)


def ease_out_back(t: float, overshoot: float = 0.14) -> float:
    t = max(0.0, min(1.0, float(t)))
    c = 1.0 + overshoot
    return 1.0 + c * (t - 1.0) ** 3 + overshoot * (t - 1.0) ** 2


@dataclass
class Layer:
    """一层素材：图片 + 相对原画布的比例位置/尺寸。"""
    image: QImage
    nx: float
    ny: float
    nw: float
    nh: float


class ShellAnimator:
    """像素贝壳开合动画。素材缺失时安全降级（ready=False，不抛异常）。"""

    def __init__(self, anim_dir: str) -> None:
        self.dir = anim_dir
        self._closed: QImage | None = None
        self._back: Layer | None = None
        self._tray: Layer | None = None
        self._pearl: Layer | None = None
        self._open = 0.0
        self._glow = QColor(0x3B, 0x9B, 0xF0)
        self._glow_alpha = 1.0
        self._load()

    # ── 载入 ──
    def _load(self) -> None:
        def load_img(name: str) -> QImage | None:
            path = os.path.join(self.dir, name)
            if not os.path.isfile(path):
                return None
            img = QImage(path)
            if img.isNull():
                return None
            return img.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)

        meta: dict = {}
        meta_path = os.path.join(self.dir, "meta.json")
        if os.path.isfile(meta_path):
            try:
                with open(meta_path, encoding="utf-8") as f:
                    meta = json.load(f)
            except Exception:
                meta = {}

        layers = meta.get("layers") or {}

        closed = layers.get("closed") or {}
        self._closed = load_img(closed.get("file", "shell_closed.png"))

        for key, attr in (("back", "_back"), ("tray", "_tray"), ("pearl", "_pearl")):
            info = layers.get(key) or {}
            img = load_img(info.get("file", f"layer_{key}.png"))
            if img is None:
                continue
            setattr(self, attr, Layer(
                img,
                float(info.get("nx", 0.0)),
                float(info.get("ny", 0.0)),
                float(info.get("nw", 1.0)),
                float(info.get("nh", 1.0)),
            ))

    @property
    def ready(self) -> bool:
        return self._closed is not None and self._back is not None

    # ── 状态 ──
    def set_open(self, ratio: float) -> None:
        self._open = max(0.0, min(1.0, float(ratio)))

    @property
    def open_ratio(self) -> float:
        return self._open

    def set_glow(self, color: QColor, alpha: float) -> None:
        """设置珍珠本体的状态色 / 闪烁亮度。

        方法名沿用历史接口（`set_glow`），但内部已不再画光晕：
        现在直接在珍珠像素上重染状态色。桌面球和设置预览无需改调用。
        """
        self._glow = QColor(color)
        self._glow_alpha = max(0.0, min(1.0, float(alpha)))

    def _colored_pearl(self) -> QImage:
        """重染珍珠本体，保留原图的明暗纹理、轮廓和高光。

        透明度不乘闪烁系数，珍珠不会像灯坏了一样时隐时现；
        闪烁改为状态色在亮度上呼吸。用 QPainter 的合成模式做重染，
        全部在 Qt 的 C++ 侧完成，30fps 下不会逐像素卡顿。
        """
        if self._pearl is None:
            return QImage()
        alpha = self._glow_alpha
        # 闪烁 = 亮度呼吸，不是往白色冲淡。色相始终保持状态色，
        # 这样橙色/绿色在闪烁低谷也认得出，不会变成灰白珠子。
        bright = 0.55 + 0.45 * alpha
        tint = QColor(
            min(255, round(self._glow.red() * bright)),
            min(255, round(self._glow.green() * bright)),
            min(255, round(self._glow.blue() * bright)),
        )
        base = self._pearl.image
        img = QImage(base.size(), QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(Qt.GlobalColor.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        p.drawImage(0, 0, base)
        # 只在珍珠现有像素内铺状态色（SourceAtop 保留原 alpha）。
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceAtop)
        p.fillRect(img.rect(), tint)
        # 用乘法叠回原图明暗：亮部接近纯状态色，暗部自然加深。
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Multiply)
        p.setOpacity(0.55)
        p.drawImage(0, 0, base)
        # 左上方一小块高光，仍然裁剪在珍珠轮廓内。
        p.setOpacity(0.65)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceAtop)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255))
        p.drawEllipse(
            QRectF(base.width() * 0.17, base.height() * 0.14,
                   base.width() * 0.40, base.height() * 0.32)
        )
        p.end()
        return img

    # ── 绘制 ──
    def draw(self, p: QPainter, cx: float, cy: float, size: float) -> None:
        """在 (cx, cy) 处画一个边长约 size 的贝壳。

        ⚠️ 素材（992 画布）四边留白很多，贝壳实际只占中间约 85%。
        这里把「整块原画布」的等效边长放大成 canvas_size，
        让贝壳本体真正填满 size，否则球里会显得很小（2026-11-05 实测）。
        """
        if not self.ready:
            return

        size = float(max(1.0, size))
        e = ease_in_out(self._open)

        # 原画布外围留白比例（实测：贝壳横向 7.5%~93%，纵向 2%~98.5%）
        CROP_W, CROP_H = 0.855, 0.965
        # 让「贝壳实际覆盖范围」正好等于 size
        canvas_size = size / max(CROP_W, CROP_H)
        # 画布中心 = 贝壳视觉中心（留白近似对称，直接用 cx,cy）
        left = cx - canvas_size / 2.0
        top = cy - canvas_size / 2.0

        p.save()
        # 像素画放大必须最近邻，否则边缘糊掉
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)

        def draw_layer(layer: Layer) -> None:
            p.drawImage(
                QRectF(left + layer.nx * canvas_size, top + layer.ny * canvas_size,
                       layer.nw * canvas_size, layer.nh * canvas_size),
                layer.image,
                QRectF(0, 0, layer.image.width(), layer.image.height()),
            )

        # ① 合上图：一开张就淡出（前 35% 内消失）
        closed_alpha = 1.0 - min(1.0, e / 0.35)
        if closed_alpha > 0.01 and self._closed is not None:
            p.setOpacity(closed_alpha)
            p.drawImage(
                QRectF(left, top, canvas_size, canvas_size),
                self._closed,
                QRectF(0, 0, self._closed.width(), self._closed.height()),
            )
            p.setOpacity(1.0)

        if e <= 0.02:
            p.restore()
            return

        # ② 后壳：背景，不动
        if self._back is not None:
            p.setOpacity(min(1.0, e / 0.30))
            draw_layer(self._back)
            p.setOpacity(1.0)

        # ③ 托盘：始终作为一整张图统一变换，不拆分、不裁切。
        #    以托盘上边中点为铰链，纵向缩短模拟视线中的翻转；
        #    横向和颜色不变，所有像素共用同一个变换，
        #    所以不会出现两块壳各自乱动、接缝漏白的割裂感。
        #    末端完整平放，绝不压成一条线。
        if self._tray is not None:
            hinge_x = left + (self._tray.nx + self._tray.nw / 2.0) * canvas_size
            hinge_y = top + self._tray.ny * canvas_size
            squash = 0.30 + 0.70 * e
            # 翻开到一半时托盘向前移动少许，模仿绕铰链转动；
            # 位移施加给整张图，而不是某一块像素。
            tilt = math.sin(math.pi * e) * size * 0.035
            p.save()
            p.translate(hinge_x, hinge_y + tilt)
            p.scale(1.0, squash)
            p.translate(-hinge_x, -hinge_y)
            draw_layer(self._tray)
            p.restore()

        # ④ 珍珠：升起到托盘中央，并直接改变本体颜色与亮度。
        if self._pearl is not None:
            t = ease_out_back(e)
            ps = (0.35 + 0.65 * t) * 1.15
            rise_y = cy + (1.0 - t) * size * 0.12
            colored = Layer(
                self._colored_pearl(), self._pearl.nx, self._pearl.ny,
                self._pearl.nw, self._pearl.nh,
            )
            p.save()
            p.translate(cx, rise_y)
            p.scale(ps, ps)
            p.translate(-cx, -rise_y)
            draw_layer(colored)
            p.restore()

        p.restore()
