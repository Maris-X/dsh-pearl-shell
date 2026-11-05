# -*- coding: utf-8 -*-
"""从备份的像素素材制作浅色内侧与干净托盘；不依赖 NumPy。

运行：python refine_assets.py
只读 anim/source_v1/，写入 anim/。原素材始终保留。
"""
from pathlib import Path
import json
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "anim" / "source_v1"
DST = ROOT / "anim"


def inside_half_shell(w: int, h: int):
    """只处理扇面的内部，不碰深色外轮廓和铰链。"""
    return lambda x, y: (
        7 <= x < w - 7
        and 9 <= y < int(h * 0.77)
        and abs((x + 0.5) / w - 0.5) < 0.455 - 0.08 * (y / h)
    )


def lighten_back(im: Image.Image) -> Image.Image:
    """内侧浅紫与托盘同色系；外侧深色轮廓保留。"""
    im = im.convert("RGBA")
    out = im.copy()
    p, q = im.load(), out.load()
    w, h = im.size
    inside = inside_half_shell(w, h)
    for y in range(h):
        for x in range(w):
            r, g, b, a = p[x, y]
            if a < 128:
                continue
            lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
            # 整个后壳都归到浅紫系：外轮廓只保留一圈稍深的包边，
            # 不再留下原来那两个深色「耳朵」。
            if not inside(x, y) or lum < 58:
                q[x, y] = (139, 92, 177, 255)
                continue
            t = max(0.0, min(1.0, (lum - 58.0) / 142.0))
            q[x, y] = (
                round(184 + 42 * t),
                round(143 + 40 * t),
                round(211 + 32 * t),
                255,
            )
    return out


def crop_tray(im: Image.Image) -> Image.Image:
    """去掉误并入前瓣的后壳，补回被珍珠挡住的少量像素。

    原始图层的中上方有后壳碎片，直接旋转就会把两块不连续的图
    一起翻动，看起来就是「割裂」。这里保留真正的碗沿（y>=28），
    再依据左右对称补出完整的椭圆形碗沿；每个中间帧都只处理这一整张图。
    """
    im = im.convert("RGBA")
    w, h = im.size
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    q = out.load()
    cx, cy = (w - 1) / 2.0, 29.0
    rx, ry = (w - 1) / 2.0, 38.0
    for y in range(0, 68):
        for x in range(w):
            rr = ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2
            if rr > 1.04:
                continue
            if rr >= 0.78:
                color = (151, 86, 190, 255)       # 碗沿紫色包边
            else:
                color = (198, 158, 232, 255)      # 与托盘内侧同色
            q[x, y] = color
    for y in range(44, h):
        for x in range(w):
            # 前瓣的厚度与底座：连续，不带原后壳的竖向碎片。
            t = (y - 44) / max(1, h - 45)
            half = w * (0.46 - 0.13 * t)
            if abs(x - cx) <= half:
                q[x, y] = (151, 86, 190, 255) if y < 51 else (134, 72, 174, 255)
    return out


def clean_pearl(im: Image.Image) -> Image.Image:
    """去掉连通域拆分时带入的壳像素，只保留圆形珍珠。"""
    im = im.convert("RGBA")
    out = Image.new("RGBA", im.size, (0, 0, 0, 0))
    p, q = im.load(), out.load()
    w, h = im.size
    cx, cy = (w - 1) / 2.0, (h - 1) / 2.0
    for y in range(h):
        for x in range(w):
            r, g, b, a = p[x, y]
            ellipse = ((x - cx) / (w * 0.48)) ** 2 + ((y - cy) / (h * 0.48)) ** 2
            if a and ellipse <= 1.0 and min(r, g, b) >= 165:
                q[x, y] = (r, g, b, 255)
    return out


def main():
    meta = json.loads((SRC / "meta.json").read_text(encoding="utf-8"))
    back = lighten_back(Image.open(SRC / "layer_back.png"))
    back.save(DST / "layer_back.png")
    tray = crop_tray(Image.open(SRC / "layer_tray.png"))
    tray.save(DST / "layer_tray.png")
    pearl = clean_pearl(Image.open(SRC / "layer_pearl.png"))
    pearl.save(DST / "layer_pearl.png")
    print(f"back={back.size}; tray={tray.size}; pearl={pearl.size}; source preserved={SRC}")


if __name__ == "__main__":
    main()
