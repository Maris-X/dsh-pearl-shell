# -*- coding: utf-8 -*-
"""把像素蚌的开合预生成成固定序列帧（方案 A）。

生成内容：
  anim/frames/{palette}_{normal|dim}/00.png ... 08.png

设计约束（2026-11-05 主人反馈后的修正）：
  - 不实时变形、不逐帧重绘：运行时只贴预生成的帧；
  - 后壳和托盘常驻，前盖（闭壳素材）绕底边压下，靠遮挡揭示，
    不做半透明交叉淡入，避免重影和接缝白点；
  - 素材纹理原样保留；珍珠只做调色板替换，保留原明暗/高光；
  - 画面四周预留 10% 白边，解决“图案太大、留白太少”。
"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parent
ANIM = ROOT / "anim"
FRAMES = ANIM / "frames"
CELL = 384              # 96px 逻辑尺寸的 4 倍，运行时最近邻缩放
ART_RATIO = 0.72        # 贝壳占白底 72%，四周各留约 14%（主人要求再小一点）
CANVAS_RATIO = 0.965    # 原素材有效高度比例
FRAME_COUNT = 9
FPS = 12

app = QApplication.instance() or QApplication([])


def _load(name: str) -> QImage:
    img = QImage(str(ANIM / name))
    assert not img.isNull(), f"素材缺失: {name}"
    return img.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)


META = json.loads((ANIM / "meta.json").read_text(encoding="utf-8"))
LAYERS = META["layers"]
CLOSED = _load(LAYERS["closed"]["file"])
BACK = _load(LAYERS["back"]["file"])
TRAY = _load(LAYERS["tray"]["file"])
PEARL = _load(LAYERS["pearl"]["file"])


def base_canvas(cell: int = CELL) -> tuple[float, float, float]:
    canvas = cell * ART_RATIO / CANVAS_RATIO
    return (cell - canvas) / 2.0, (cell - canvas) / 2.0, canvas


def draw_layer(p: QPainter, img: QImage, key: str, left: float, top: float,
               canvas: float) -> None:
    info = LAYERS[key]
    p.drawImage(
        QRectF(left + info["nx"] * canvas, top + info["ny"] * canvas,
               info["nw"] * canvas, info["nh"] * canvas),
        img,
        QRectF(0, 0, img.width(), img.height()),
    )


def tint_pearl(src: QImage, accent: tuple[int, int, int], bright: float) -> QImage:
    """调色板替换：用原珍珠的亮度当索引，保留纹理和高光。

    不改变轮廓、不做模糊、不额外画球；每个像素仍是原素材的一个像素。
    """
    out = QImage(src.size(), QImage.Format.Format_ARGB32_Premultiplied)
    out.fill(Qt.GlobalColor.transparent)
    ar, ag, ab = accent
    for y in range(src.height()):
        for x in range(src.width()):
            c = src.pixelColor(x, y)
            if c.alpha() == 0:
                continue
            lum = (0.2126 * c.red() + 0.7152 * c.green() + 0.0722 * c.blue()) / 255.0
            # 拉伸明暗，让原图的 207 边缘灰带和 118 深边都能看到；
            # 否则整颗会压成一块纯色，看起来像函数画的球。
            t = max(0.0, min(1.0, (lum - 0.58) / 0.40))
            k = (0.35 + 0.65 * t) * bright
            r = min(255, round(ar * k))
            g = min(255, round(ag * k))
            b = min(255, round(ab * k))
            # 只把原图最亮的少量像素留白（253~255），保住高光点。
            if lum > 0.985:
                w = (lum - 0.985) / 0.015 * 0.75
                r = round(r * (1 - w) + 255 * w)
                g = round(g * (1 - w) + 255 * w)
                b = round(b * (1 - w) + 255 * w)
            out.setPixelColor(x, y, QColor(r, g, b, c.alpha()))
    return out


def pearl_at(p: QPainter, pearl: QImage, progress: float, cell: int,
             left: float, top: float, canvas: float) -> None:
    if progress <= 0.0:
        return
    cx = cy = cell / 2.0
    ps = (0.30 + 0.70 * min(1.0, progress)) * 1.15
    rise = (1.0 - min(1.0, progress)) * cell * 0.10
    p.save()
    p.translate(cx, cy + rise)
    p.scale(ps, ps)
    p.translate(-cx, -cy)
    draw_layer(p, pearl, "pearl", left, top, canvas)
    p.restore()


def compose_frame(lid_scale: float, pearl_progress: float, pearl: QImage,
                  first: bool = False) -> QImage:
    img = QImage(CELL, CELL, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
    left, top, canvas = base_canvas()
    hinge_y = top + canvas * 0.965

    if first:
        # 完全合上：只画合上素材，后面什么都不露。
        p.drawImage(
            QRectF(left, top, canvas, canvas), CLOSED,
            QRectF(0, 0, CLOSED.width(), CLOSED.height()),
        )
        p.end()
        return img

    # 后壳 + 托盘常驻，作为前盖压下去之后露出的背景。
    draw_layer(p, BACK, "back", left, top, canvas)
    draw_layer(p, TRAY, "tray", left, top, canvas)
    # 珍珠在前盖后面；前盖压到哪，珍珠才露到哪。
    pearl_at(p, pearl, pearl_progress, CELL, left, top, canvas)
    # 前盖：绕底边旋转的屏幕投影，只做纵向压缩；
    # 横向只轻微扩张，保持整张素材的一次性变换。
    if lid_scale > 0.01:
        p.save()
        p.translate(0, hinge_y)
        p.scale(1.0 + (1.0 - lid_scale) * 0.05, lid_scale)
        p.translate(0, -hinge_y)
        p.drawImage(
            QRectF(left, top, canvas, canvas), CLOSED,
            QRectF(0, 0, CLOSED.width(), CLOSED.height()),
        )
        p.restore()
    p.end()
    return img


# (前盖缩放, 珍珠进度)。前盖 1=全合，0=完全收起。
SEQ = (
    (1.00, 0.00),
    (0.95, 0.00),
    (0.82, 0.18),
    (0.62, 0.40),
    (0.40, 0.65),
    (0.20, 0.85),
    (0.00, 1.00),
    (0.00, 1.05),
    (0.00, 1.00),
)

PALETTES = {
    "white": ((255, 255, 255), 1.0),
    "blue": ((59, 155, 240), 1.0),
    "green": ((52, 190, 120), 1.0),
    "orange": ((235, 145, 40), 1.0),
    "red": ((230, 70, 70), 1.0),
}


def main() -> None:
    FRAMES.mkdir(parents=True, exist_ok=True)
    for name, (accent, _) in PALETTES.items():
        if name == "white":
            normal = PEARL
        else:
            normal = tint_pearl(PEARL, accent, 1.0)
        dim = PEARL if name == "white" else tint_pearl(PEARL, accent, 0.62)
        for variant, pearl in (("normal", normal), ("dim", dim)):
            outdir = FRAMES / f"{name}_{variant}"
            outdir.mkdir(parents=True, exist_ok=True)
            for i, (lid, pp) in enumerate(SEQ):
                frame = compose_frame(lid, pp, pearl, first=(i == 0))
                frame.save(str(outdir / f"{i:02d}.png"))
            print(f"  {outdir.name}: {FRAME_COUNT} frames")
    meta = {
        "cell": CELL,
        "art_ratio": ART_RATIO,
        "count": FRAME_COUNT,
        "fps": FPS,
        "palettes": list(PALETTES),
        "note": "sequence generated by make_sequence.py; runtime only blits frames",
    }
    (FRAMES / "meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"done: {FRAMES}")


if __name__ == "__main__":
    main()
