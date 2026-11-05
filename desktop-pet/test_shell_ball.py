# -*- coding: utf-8 -*-
"""珍珠蚌球体的离屏校验（2026-11-05 圆形改版）。

检查：
1. **圆形球体不被窗口裁切**：所有尺寸下不透明像素离窗口边都有余量；
2. **贝壳不越界**：贝壳像素必须整个落在球体内部（球是容器）；
3. **开合单调**：open_ratio 增大时，贝壳占据的纵向范围确实变大（真的在张开）；
4. **开合状态机**：有任务张开、完成后 10 分钟自动合上、空闲合上；
5. **状态色联动**：珍珠辉光颜色跟着状态变（蓝/绿/橙/红）。

用法：QT_QPA_PLATFORM=offscreen python test_shell_ball.py
"""
from __future__ import annotations

import os
import sys
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QColor, QImage  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import core  # noqa: E402

core.StateClient.start = lambda self: None  # type: ignore[assignment]
core.StateClient.stop = lambda self: None   # type: ignore[assignment]

import pet  # noqa: E402

SIZES = (28, 32, 40, 50, 64, 96, 128, 200, 256)


class FakeClient:
    def __init__(self, progress=None, state="WORKING"):
        self.latest = {}
        self.state = state
        self.online = True
        self.port = 0
        self.progress = progress

    def bubble_title(self):
        return ""


def make_ball(size=50, state="WORKING", progress=None, open_ratio=1.0):
    cfg = core.PetConfig()
    cfg.ball_size = size
    cfg.show_progress = False      # 环会干扰贝壳的像素判定，单测里先关
    cfg.show_lamp = True
    cfg.x, cfg.y = 200, 200

    ball = pet.WhaleBall(cfg, FakeClient(progress, state))
    ball._anim.stop()
    rgb, _ = core.LAMP_RULES[state]
    ball._lamp_cur = tuple(float(v) for v in rgb)
    ball._open_ratio = open_ratio
    return ball


def render(ball) -> QImage:
    w, h = ball.width(), ball.height()
    img = QImage(w, h, QImage.Format.Format_ARGB32)
    img.fill(QColor(0, 0, 0, 0))
    ball.render(img)
    ball._tray = None
    ball.deleteLater()
    return img


def shell_bounds(img: QImage, alpha_min: int = 120):
    """找「紫色贝壳」像素的包围盒（高饱和紫：蓝>红>绿 且蓝-绿 差值大）。"""
    w, h = img.width(), img.height()
    x0, y0, x1, y1 = w, h, -1, -1
    for y in range(h):
        for x in range(w):
            c = img.pixelColor(x, y)
            if c.alpha() < alpha_min:
                continue
            r, g, b = c.red(), c.green(), c.blue()
            # 紫色系：蓝和红都明显高于绿
            if b > g + 25 and r > g + 10:
                x0 = min(x0, x)
                x1 = max(x1, x)
                y0 = min(y0, y)
                y1 = max(y1, y)
    return x0, y0, x1, y1


def opaque_margin(img: QImage) -> int:
    """不透明像素离窗口四边的最小距离。"""
    w, h = img.width(), img.height()
    x0, y0, x1, y1 = w, h, -1, -1
    for y in range(h):
        for x in range(w):
            if img.pixelColor(x, y).alpha() >= 8:
                x0 = min(x0, x)
                x1 = max(x1, x)
                y0 = min(y0, y)
                y1 = max(y1, y)
    if x1 < 0:
        return -1
    return min(x0, y0, w - 1 - x1, h - 1 - y1)


def pearl_mean(img: QImage, size: int) -> tuple[int, int, int]:
    """珍珠中心区域的平均色（珍珠本体已是新的状态指示灯）。"""
    w, h = img.width(), img.height()
    cx, cy = w / 2.0, h / 2.0
    rad = size * 0.10
    best = (0, 0, 0)
    best_sat = 0
    for y in range(max(0, int(cy - rad)), min(h, int(cy + rad) + 1)):
        for x in range(max(0, int(cx - rad)), min(w, int(cx + rad) + 1)):
            if (x - cx) ** 2 + (y - cy) ** 2 > rad * rad:
                continue
            c = img.pixelColor(x, y)
            if c.alpha() < 200:
                continue
            # 取珍珠中心区域里饱和度最高的像素，避开周围紫壳的干扰。
            sat = max(c.red(), c.green(), c.blue()) - min(c.red(), c.green(), c.blue())
            if sat > best_sat:
                best_sat = sat
                best = (c.red(), c.green(), c.blue())
    return best


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    fails: list[str] = []

    print("── 1) 圆球不被窗口裁切 / 贝壳落在球内 ──")
    for size in SIZES:
        ball = make_ball(size=size)
        w, h = ball.width(), ball.height()
        ball_r = size / 2.0
        cx = cy = w / 2.0
        img = render(ball)

        m = opaque_margin(img)
        ok_clip = m >= 1
        if not ok_clip:
            fails.append(f"{size}: 不透明像素贴边 m={m}")

        bx0, by0, bx1, by1 = shell_bounds(img)
        ok_inside = False
        if bx1 >= 0:
            # 逐个贝壳像素判断到圆心的距离。不能用包围盒四角：
            # 立式贝壳顶端和底端天然会超出 bbox 角，但轮廓仍在圆内。
            import math as _m

            worst = 0.0
            for yy in range(by0, by1 + 1):
                for xx in range(bx0, bx1 + 1):
                    c = img.pixelColor(xx, yy)
                    if c.alpha() < 120:
                        continue
                    r, g, b = c.red(), c.green(), c.blue()
                    if b > g + 25 and r > g + 10:
                        worst = max(worst, _m.hypot(xx - cx, yy - cy))
            ok_inside = worst <= ball_r + 2
        else:
            fails.append(f"{size}: 找不到贝壳像素")

        status = "OK" if (ok_clip and ok_inside) else "FAIL"
        if status == "FAIL":
            fails.append(f"{size}: clip={ok_clip} inside={ok_inside}")
        print(f"  球{size:>4} 窗口={w}x{h} 边距={m:>3} 贝壳盒=({bx0},{by0})-({bx1},{by1}) {status}")

    print("── 2) 开合单调：open_ratio 越大，贝壳纵向越高 ──")
    heights = []
    for r in (0.0, 0.25, 0.5, 0.75, 1.0):
        ball = make_ball(50, open_ratio=r)
        img = render(ball)
        _x0, y0, _x1, y1 = shell_bounds(img)
        hh = (y1 - y0 + 1) if y1 >= 0 else 0
        heights.append(hh)

        # 同时校验「张开到底也不越出球体」：贝壳最远像素到球心 <= 球半径
        w, h = img.width(), img.height()
        cx, cy = w / 2.0, h / 2.0
        ball_r = 50 / 2.0
        worst = 0.0
        for y in range(h):
            for x in range(w):
                c = img.pixelColor(x, y)
                if c.alpha() < 120:
                    continue
                rr, gg, bb = c.red(), c.green(), c.blue()
                if bb > gg + 25 and rr > gg + 10:      # 紫色贝壳像素
                    worst = max(worst, ((x - cx) ** 2 + (y - cy) ** 2) ** 0.5)
        ok = worst <= ball_r + 1.5
        if not ok:
            fails.append(f"open={r:.2f} 贝壳越出球体 worst={worst:.1f} > {ball_r}")
        print(f"  open={r:.2f} 贝壳高度={hh:>3} 最远半径={worst:5.1f} 球半径={ball_r} "
              f"{'OK' if ok else 'FAIL'}")
    if not all(heights[i] <= heights[i + 1] + 1 for i in range(len(heights) - 1)):
        fails.append(f"开合非单调: {heights}")
    if heights[-1] <= heights[0]:
        fails.append("完全打开和合上高度一样，说明没张开")
    print(f"  合上={heights[0]} 打开={heights[-1]}  "
          f"{'OK' if heights[-1] > heights[0] else 'FAIL'}")

    print("── 3) 开合状态机 ──")
    ball = make_ball(50, state="WORKING", open_ratio=0.0)
    for _ in range(20):
        ball._advance_shell("WORKING")
    ok_open = ball._open_ratio > 0.95
    print(f"  WORKING 20 帧后 open={ball._open_ratio:.2f} {'OK' if ok_open else 'FAIL'}")
    if not ok_open:
        fails.append("有任务时不张开")

    # 模拟「完成 10 分钟后」：把活跃时间往前拨
    ball._last_active_at = time.monotonic() - 11 * 60
    for _ in range(20):
        ball._advance_shell("IDLE")
    ok_closed = ball._open_ratio < 0.05
    print(f"  IDLE+11分钟 20 帧后 open={ball._open_ratio:.2f} {'OK' if ok_closed else 'FAIL'}")
    if not ok_closed:
        fails.append("空闲超过 10 分钟没有合上")

    # 余温内（5 分钟）应保持张开
    ball._open_ratio = 1.0
    ball._last_active_at = time.monotonic() - 5 * 60
    for _ in range(20):
        ball._advance_shell("IDLE")
    ok_warm = ball._open_ratio > 0.95
    print(f"  IDLE+5分钟  20 帧后 open={ball._open_ratio:.2f} {'OK' if ok_warm else 'FAIL'}")
    if not ok_warm:
        fails.append("10 分钟余温内被过早合上")

    # SUCCESS 不该无限续命：连续 SUCCESS 若干帧后，把时间拨老应该能合上
    ball._open_ratio = 1.0
    for _ in range(10):
        ball._advance_shell("SUCCESS")
    t_before = ball._last_active_at
    for _ in range(10):
        ball._advance_shell("SUCCESS")
    ok_no_refresh = abs(ball._last_active_at - t_before) < 1e-6
    print(f"  SUCCESS 不刷新活跃时间 {'OK' if ok_no_refresh else 'FAIL'}")
    if not ok_no_refresh:
        fails.append("SUCCESS 在刷新活跃时间，10 分钟规则会失效")

    print("── 4) 状态色联动（珍珠本体）──")
    seen = {}
    for state in ("WORKING", "SUCCESS", "WAITING", "ERROR"):
        img = render(make_ball(50, state=state))
        seen[state] = pearl_mean(img, 50)
        print(f"  {state:<10} 珍珠均值 RGB={seen[state]}")
    checks = {
        "WORKING(蓝)": seen["WORKING"][2] > seen["WORKING"][0],
        "SUCCESS(绿)": seen["SUCCESS"][1] > seen["SUCCESS"][0] and seen["SUCCESS"][1] > seen["SUCCESS"][2],
        "WAITING(橙)": seen["WAITING"][0] > seen["WAITING"][1] > seen["WAITING"][2],
        "ERROR(红)": seen["ERROR"][0] > seen["ERROR"][1],
    }
    for k, v in checks.items():
        print(f"  断言 {k:<12} {'OK' if v else 'FAIL'}")
        if not v:
            fails.append(f"状态色 {k} 不符合预期")

    print()
    if fails:
        print(f"结果：{len(fails)} 项失败")
        for f in fails:
            print("  -", f)
        return 1
    print("结果：全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
