# -*- coding: utf-8 -*-
"""把一大块屏幕按 tile 网格统计「有没有内容」，用来找透明/叠层窗口里的内容到底画到哪去了。

用法: python _tile_map.py X Y W H TILE
对每个 tile 统计不同颜色数（distinct），
  <=1 纯色（空白）    用小写 . 表示
  >1  有内容          用数字 0-9 表示内容量级（distinct 取对数压缩）
只读，不改任何东西。
"""
import ctypes
import sys
import struct
from collections import defaultdict

gdi = ctypes.WinDLL("gdi32", use_last_error=True)
user32 = ctypes.WinDLL("user32", use_last_error=True)

SRCCOPY = 0x00CC0020


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", ctypes.c_uint32), ("biWidth", ctypes.c_int32), ("biHeight", ctypes.c_int32),
        ("biPlanes", ctypes.c_uint16), ("biBitCount", ctypes.c_uint16),
        ("biCompression", ctypes.c_uint32), ("biSizeImage", ctypes.c_uint32),
        ("biXPelsPerMeter", ctypes.c_int32), ("biYPelsPerMeter", ctypes.c_int32),
        ("biClrUsed", ctypes.c_uint32), ("biClrImportant", ctypes.c_uint32),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", ctypes.c_uint32 * 3)]


def capture(x: int, y: int, w: int, h: int) -> bytearray:
    hdc = user32.GetDC(None)
    mdc = gdi.CreateCompatibleDC(hdc)
    bmp = gdi.CreateCompatibleBitmap(hdc, w, h)
    gdi.SelectObject(mdc, bmp)
    if not gdi.BitBlt(mdc, 0, 0, w, h, hdc, x, y, SRCCOPY):
        raise ctypes.WinError(ctypes.get_last_error())
    bi = BITMAPINFO()
    ctypes.memset(ctypes.byref(bi), 0, ctypes.sizeof(bi))
    bi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bi.bmiHeader.biWidth = w
    bi.bmiHeader.biHeight = -h
    bi.bmiHeader.biPlanes = 1
    bi.bmiHeader.biBitCount = 32
    bi.bmiHeader.biCompression = 0
    stride = ((w * 4 + 3) // 4) * 4
    buf = ctypes.create_string_buffer(stride * h)
    got = gdi.GetDIBits(mdc, bmp, 0, h, buf, ctypes.byref(bi), 0)
    if got == 0:
        raise ctypes.WinError(ctypes.get_last_error())
    gdi.DeleteObject(bmp)
    gdi.DeleteDC(mdc)
    user32.ReleaseDC(None, hdc)
    return buf, stride


def main() -> None:
    x, y, w, h, tile = (int(a) for a in sys.argv[1:6])
    buf, stride = capture(x, y, w, h)
    cols = w // tile
    rows = h // tile
    print(f"region={x},{y} size={w}x{h} tile={tile} grid={cols}x{rows}")
    for r in range(rows):
        chars = []
        for c in range(cols):
            seen = set()
            base = r * tile
            for dy in range(0, tile, 2):
                row = (base + dy) * stride
                for dx in range(0, tile, 2):
                    off = row + (c * tile + dx) * 4
                    px = bytes(buf[off:off + 4])
                    if px[:3] != b"\x00\x00\x00":
                        seen.add(px)
            d = len(seen)
            if d <= 1:
                chars.append(".")
            else:
                # 压缩到 0-9
                import math
                chars.append(str(min(9, 1 + int(math.log2(d)))))
        print(f"  y={y + r * tile:5d}  {''.join(chars)}")


if __name__ == "__main__":
    main()
