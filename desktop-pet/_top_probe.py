# -*- coding: utf-8 -*-
"""给定屏幕坐标，列出 Z 序上所有覆盖该点的顶层窗口（只读）。

用法: python _top_probe.py X Y
输出：WindowFromPoint 命中的 hwnd，以及从 GetTopWindow 开始按 GW_HWNDNEXT
顺序遍历时 rect 覆盖该点的窗口（含 pid / class / title / 可见性 / 样式）。
用来判断「像素上不显示」到底是哪个窗口盖在上面，或是否没有任何窗口覆盖。
"""
import ctypes
import sys
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)

GWL_EXSTYLE = -20
GWL_STYLE = -16
GW_HWNDNEXT = 2
WS_VISIBLE = 0x10000000
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOPMOST = 0x00000008
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000


class RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


def flags(style: int, ex: int) -> str:
    f = []
    if style & WS_VISIBLE:
        f.append("VISIBLE")
    else:
        f.append("hidden")
    if ex & WS_EX_LAYERED:
        f.append("LAYERED")
    if ex & WS_EX_TRANSPARENT:
        f.append("TRANSPARENT")
    if ex & WS_EX_TOPMOST:
        f.append("TOPMOST")
    if ex & WS_EX_TOOLWINDOW:
        f.append("TOOL")
    if ex & WS_EX_NOACTIVATE:
        f.append("NOACTIVATE")
    if style & 0x80000000:
        f.append("POPUP")
    if style & 0x00C00000:
        f.append("MINBOX" if not (style & 0x00010000) else "MAXMIN")
    return "|".join(f)


def describe(hwnd: int) -> str:
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    cls = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, cls, 256)
    title = ctypes.create_unicode_buffer(256)
    user32.GetWindowTextW(hwnd, title, 256)
    style = user32.GetWindowLongW(hwnd, GWL_STYLE) & 0xFFFFFFFF
    ex = user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & 0xFFFFFFFF
    rect = RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    return (f"hwnd={hwnd:#x} pid={pid.value} cls={cls.value!r} title={title.value!r} "
            f"rect={rect.left},{rect.top},{rect.right},{rect.bottom} "
            f"style={style:#010x} ex={ex:#010x} [{flags(style, ex)}]")


def main() -> None:
    x, y = int(sys.argv[1]), int(sys.argv[2])
    pt = POINT(x, y)
    hit = user32.WindowFromPoint(pt)
    print(f"WindowFromPoint({x},{y}) = {hit:#x}")
    print(f"  -> {describe(hit) if hit else 'None'}")

    rect = RECT(0, 0, 0, 0)
    covers = []
    hwnd = user32.GetTopWindow(None)
    order = 0
    while hwnd:
        rect = RECT()
        if user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            if rect.left <= x < rect.right and rect.top <= y < rect.bottom:
                covers.append((order, describe(hwnd)))
        order += 1
        hwnd = user32.GetWindow(hwnd, GW_HWNDNEXT)
        if order > 400:
            break
    print(f"Z 序覆盖该点的顶层窗口（z=0 最上）：{len(covers)} 个")
    for z, desc in covers:
        print(f"  z={z} {desc}")


if __name__ == "__main__":
    main()
