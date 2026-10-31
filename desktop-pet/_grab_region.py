# -*- coding: utf-8 -*-
"""只读区域保存：截取屏幕一块区域，按行输出不重复的 ARGB 色块（供 PowerShell 还原成 PNG）。

之所以绕这一道：PowerShell 的 System.Drawing.Clone/CopyFromScreen 在本机
对某些矩形会抛 "内存不足"，但 Bitmap.GetPixel 是可用的。
这里用 Python ctypes 调 BitBlt 抓屏，输出 run-length 文本，PowerShell 再还原。
"""
import ctypes
import ctypes.wintypes as wt
import sys

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)

user32.GetDC.argtypes = [wt.HWND]
user32.GetDC.restype = wt.HDC
user32.ReleaseDC.argtypes = [wt.HWND, wt.HDC]
gdi32.CreateCompatibleDC.argtypes = [wt.HDC]
gdi32.CreateCompatibleDC.restype = wt.HDC
gdi32.CreateCompatibleBitmap.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int]
gdi32.CreateCompatibleBitmap.restype = wt.HBITMAP
gdi32.SelectObject.argtypes = [wt.HDC, wt.HGDIOBJ]
gdi32.SelectObject.restype = wt.HGDIOBJ
gdi32.BitBlt.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                         wt.HDC, ctypes.c_int, ctypes.c_int, wt.DWORD]
gdi32.GetDIBits.argtypes = [wt.HDC, wt.HBITMAP, wt.UINT, wt.UINT, ctypes.c_void_p,
                            ctypes.c_void_p, wt.UINT]
gdi32.DeleteObject.argtypes = [wt.HGDIOBJ]
gdi32.DeleteDC.argtypes = [wt.HDC]

SRCCOPY = 0x00CC0020
CAPTUREBLT = 0x40000000
DIB_RGB_COLORS = 0


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG),
        ("biPlanes", wt.WORD), ("biBitCount", wt.WORD), ("biCompression", wt.DWORD),
        ("biSizeImage", wt.DWORD), ("biXPelsPerMeter", wt.LONG),
        ("biYPelsPerMeter", wt.LONG), ("biClrUsed", wt.DWORD), ("biClrImportant", wt.DWORD),
    ]


def grab(x, y, w, h, use_captureblt=True):
    hdc = user32.GetDC(None)
    mem = gdi32.CreateCompatibleDC(hdc)
    bmp = gdi32.CreateCompatibleBitmap(hdc, w, h)
    old = gdi32.SelectObject(mem, bmp)
    flags = SRCCOPY | (CAPTUREBLT if use_captureblt else 0)
    ok = gdi32.BitBlt(mem, 0, 0, w, h, hdc, x, y, flags)
    if not ok:
        raise RuntimeError(f"BitBlt failed err={ctypes.get_last_error()}")
    bi = BITMAPINFOHEADER()
    bi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bi.biWidth = w
    bi.biHeight = -h  # 负值 = 自上而下
    bi.biPlanes = 1
    bi.biBitCount = 32
    bi.biCompression = 0
    buf = (ctypes.c_ubyte * (w * h * 4))()
    got = gdi32.GetDIBits(mem, bmp, 0, h, buf, ctypes.byref(bi), DIB_RGB_COLORS)
    gdi32.SelectObject(mem, old)
    gdi32.DeleteObject(bmp)
    gdi32.DeleteDC(mem)
    user32.ReleaseDC(None, hdc)
    if got != h:
        raise RuntimeError(f"GetDIBits returned {got} rows, expected {h}")
    # BGRA -> 每行 run-length
    rows = []
    for j in range(h):
        base = j * w * 4
        runs = []
        last = None
        count = 0
        for i in range(w):
            k = base + i * 4
            px = (buf[k + 2], buf[k + 1], buf[k], buf[k + 3])
            if px == last:
                count += 1
            else:
                if last is not None:
                    runs.append(f"{count}:{last[0]},{last[1]},{last[2]},{last[3]}")
                last = px
                count = 1
        runs.append(f"{count}:{last[0]},{last[1]},{last[2]},{last[3]}")
        rows.append("|".join(runs))
    return rows


if __name__ == "__main__":
    x, y, w, h = (int(v) for v in sys.argv[1:5])
    rows = grab(x, y, w, h)
    sys.stdout.write("\n".join(rows))
