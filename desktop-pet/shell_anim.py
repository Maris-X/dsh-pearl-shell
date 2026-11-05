# -*- coding: utf-8 -*-
"""像素贝壳序列帧播放器（2026-11-05，方案 A）。

不再在运行时对平面图做拉伸/压扁/旋转，也不再逐帧重绘珍珠：
  - make_sequence.py 离线生成 9 帧开合序列；
  - 运行时只按帧号贴图，12fps 推进，像素画不会被实时插值糊掉；
  - 每套调色板（白/蓝/绿/橙/红 × 正常/闪烁暗）都是完整帧，
    珍珠颜色来自原素材的亮度映射，不额外画圆、不盖光晕；
  - 画面四周留 10% 白边（素材占 80%），解决图案贴边问题。

素材布局：
  anim/frames/{palette}_{normal|dim}/00.png ... 08.png
  anim/frames/meta.json
"""
from __future__ import annotations

import json
import os
import time
from collections import OrderedDict

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter

PALETTES = {
    "white": (255, 255, 255),
    "blue": (59, 155, 240),
    "green": (52, 190, 120),
    "orange": (235, 145, 40),
    "red": (230, 70, 70),
}


def _nearest_palette(color: QColor) -> str:
    r, g, b = color.red(), color.green(), color.blue()
    if max(r, g, b) - min(r, g, b) < 18:
        return "white"
    best, dist = "blue", 1 << 60
    for name, (pr, pg, pb) in PALETTES.items():
        if name == "white":
            continue
        d = (r - pr) ** 2 + (g - pg) ** 2 + (b - pb) ** 2
        if d < dist:
            best, dist = name, d
    return best


class ShellAnimator:
    """按 open_ratio 播放预生成的开合序列帧。素材缺失时 ready=False。"""

    def __init__(self, anim_dir: str) -> None:
        self.dir = anim_dir
        self.frames_dir = os.path.join(anim_dir, "frames")
        self.count = 0
        self.fps = 12
        self._meta: dict = {}
        self._cache: OrderedDict[tuple[str, str], list[QImage]] = OrderedDict()
        self._frames: list[QImage] | None = None
        self._loaded_key: tuple[str, str] | None = None
        self._palette = "white"
        self._variant = "normal"
        self._glow = QColor(0x3B, 0x9B, 0xF0)
        self._glow_alpha = 1.0
        self._open = 0.0
        self._idx = 0
        self._started = False
        self._last_step = 0.0
        self._load_meta()

    def _load_meta(self) -> None:
        path = os.path.join(self.frames_dir, "meta.json")
        if not os.path.isfile(path):
            return
        try:
            with open(path, encoding="utf-8") as fh:
                self._meta = json.load(fh)
            self.count = int(self._meta.get("count", 0))
            self.fps = max(1, int(self._meta.get("fps", 12)))
        except Exception:
            self.count = 0

    @property
    def ready(self) -> bool:
        return self.count > 0 and os.path.isdir(self.frames_dir)

    # ── 状态 ──
    def set_open(self, ratio: float) -> None:
        self._open = max(0.0, min(1.0, float(ratio)))
        target = self._target_index()
        if not self._started:
            # 首次 set_open 直接落到当前目标：启动时已经是打开态就别补播
            # 一整段开合；之后的 0↔1 变化才走动画。
            self._idx = target
            self._started = True

    @property
    def open_ratio(self) -> float:
        return self._open

    def set_glow(self, color: QColor, alpha: float) -> None:
        """设置珍珠状态色与闪烁亮度；接口名保留。"""
        self._glow = QColor(color)
        self._glow_alpha = max(0.0, min(1.0, float(alpha)))
        palette = _nearest_palette(self._glow)
        variant = "normal" if self._glow_alpha >= 0.62 else "dim"
        if (palette, variant) != (self._palette, self._variant):
            self._palette, self._variant = palette, variant
            self._frames = None

    def _target_index(self) -> int:
        return max(0, min(self.count - 1, int(round(self._open * (self.count - 1)))))

    # ── 素材 ──
    def _load_set(self, palette: str, variant: str) -> list[QImage] | None:
        key = (palette, variant)
        if key in self._cache:
            self._cache.move_to_end(key)
            return self._cache[key]
        folder = os.path.join(self.frames_dir, f"{palette}_{variant}")
        images: list[QImage] = []
        for i in range(self.count):
            path = os.path.join(folder, f"{i:02d}.png")
            img = QImage(path)
            if img.isNull():
                images = []
                break
            images.append(img.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied))
        if not images:
            return None
        self._cache[key] = images
        while len(self._cache) > 4:
            self._cache.popitem(last=False)
        return images

    def _ensure_frames(self) -> list[QImage] | None:
        if self._frames is not None:
            return self._frames
        key = (self._palette, self._variant)
        frames = self._load_set(*key)
        if frames is None and key != ("white", "normal"):
            # 调色板缺失时退回白珍珠，保证还能显示
            frames = self._load_set("white", "normal")
        self._frames = frames
        self._loaded_key = key if frames is not None else None
        return frames

    # ── 播放 ──
    def draw(self, p: QPainter, cx: float, cy: float, size: float) -> None:
        """在 (cx, cy) 处画一个直径约 size 的球面图案。

        帧素材内部已经留了 10% 白边，所以这里的 size 直接传球体直径，
        不再乘 0.94；像素图用最近邻，避免边缘发糊。
        """
        if not self.ready:
            return
        size = float(max(1.0, size))
        target = self._target_index()
        if target != self._idx:
            now = time.monotonic()
            if now - self._last_step >= 1.0 / self.fps:
                self._idx += 1 if target > self._idx else -1
                self._last_step = now
        frames = self._ensure_frames()
        if not frames:
            return
        frame = frames[max(0, min(len(frames) - 1, self._idx))]
        p.save()
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        p.drawImage(
            QRectF(cx - size / 2.0, cy - size / 2.0, size, size),
            frame,
            QRectF(0, 0, frame.width(), frame.height()),
        )
        p.restore()
