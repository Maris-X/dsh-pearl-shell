# -*- coding: utf-8 -*-
"""只读窗口探针：枚举桌面球进程的所有顶层窗口，输出几何/可见性/样式。
不修改任何东西，仅用于排查。"""
import ctypes
import ctypes.wintypes as wt
import json
import sys

user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.EnumWindows.argtypes = [ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM), wt.LPARAM]
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
user32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetWindowLongW.argtypes = [wt.HWND, ctypes.c_int]
user32.GetWindow.argtypes = [wt.HWND, wt.UINT]
user32.IsIconic.argtypes = [wt.HWND]

GWL_STYLE, GWL_EXSTYLE = -16, -20
WS_VISIBLE = 0x10000000
WS_EX_TOOLWINDOW, WS_EX_LAYERED, WS_EX_TOPMOST, WS_EX_TRANSPARENT = 0x80, 0x80000, 0x8, 0x20


def main(pid):
    out = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def cb(hwnd, _):
        p = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
        if p.value != pid:
            return True
        r = wt.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        cls = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, cls, 256)
        txt = ctypes.create_unicode_buffer(512)
        user32.GetWindowTextW(hwnd, txt, 512)
        style = user32.GetWindowLongW(hwnd, GWL_STYLE)
        ex = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        out.append({
            "hwnd": hex(hwnd),
            "class": cls.value,
            "title": txt.value,
            "rect": [r.left, r.top, r.right, r.bottom],
            "size": [r.right - r.left, r.bottom - r.top],
            "visible": bool(style & WS_VISIBLE),
            "iconic": bool(user32.IsIconic(hwnd)),
            "toolwindow": bool(ex & WS_EX_TOOLWINDOW),
            "layered": bool(ex & WS_EX_LAYERED),
            "topmost": bool(ex & WS_EX_TOPMOST),
            "transparent": bool(ex & WS_EX_TRANSPARENT),
            "owner": hex(user32.GetWindow(hwnd, 4)) if user32.GetWindow(hwnd, 4) else None,
            "style": hex(style & 0xFFFFFFFF),
            "exstyle": hex(ex & 0xFFFFFFFF),
        })
        return True

    user32.EnumWindows(cb, 0)
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main(int(sys.argv[1]))
