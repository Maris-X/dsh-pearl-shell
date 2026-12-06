# -*- coding: utf-8 -*-
"""断连（DISCONNECTED）= 不可用外观的离屏校验（2026-11-16）。

主人要求：断连时整颗球按「白色空闲态」压暗调灰，像不可用的按钮；
外圈阴影也变黑灰，不要再出现蓝色辉光（P0）。

检查：
1. **调色板**：断连灯色（以及旧的灰蓝色）落到 white，不再被归到 blue；
2. **整颗球变暗**：断连球面平均亮度明显低于绿色 IDLE；
3. **变灰**：断连球面的饱和度（通道差）接近 0，不是某个状态色；
4. **阴影黑灰**：球外光晕亮度低、三通道接近中性，且 R<G<B 的蓝偏不成立；
5. 顺带产出对比图 `_design\_disconnected_check.png` 供人工看。

用法：python test_disconnected_state.py
"""
from __future__ import annotations

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QColor, QImage  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import core  # noqa: E402

core.StateClient.start = lambda self: None  # type: ignore[assignment]
core.StateClient.stop = lambda self: None   # type: ignore[assignment]

import pet  # noqa: E402
import shell_anim  # noqa: E402


class FakeClient:
    def __init__(self, state="WORKING", progress=None):
        self.latest = {}
        self.state = state
        self.online = True
        self.port = 0
        self.progress = progress

    def bubble_title(self):
        return ""


def make_ball(size=70, state="DISCONNECTED", open_ratio=1.0):
    cfg = core.PetConfig()
    cfg.ball_size = size
    cfg.show_progress = False      # 进度环会干扰像素判定
    cfg.show_lamp = True
    cfg.x, cfg.y = 200, 200
    ball = pet.WhaleBall(cfg, FakeClient(state))
    ball._anim.stop()
    rgb, _ = core.LAMP_RULES[state]
    ball._shell._lamp_cur = [float(v) for v in rgb]
    ball._shell.open_ratio = open_ratio
    return ball


def render(ball) -> QImage:
    img = QImage(ball.width(), ball.height(), QImage.Format.Format_ARGB32)
    img.fill(QColor(0, 0, 0, 0))
    ball.render(img)
    ball._tray = None
    ball.deleteLater()
    return img


def ball_stats(img: QImage, ball_r: float):
    """球体内部（半径 0.92r，避开边缘抗锯齿）的平均色与饱和度。"""
    w, h = img.width(), img.height()
    cx, cy = w / 2.0, h / 2.0
    sr = sg = sb = n = 0
    sat = 0.0
    for y in range(h):
        for x in range(w):
            if ((x - cx) ** 2 + (y - cy) ** 2) ** 0.5 > ball_r * 0.92:
                continue
            c = img.pixelColor(x, y)
            if c.alpha() < 200:
                continue
            r, g, b = c.red(), c.green(), c.blue()
            sr += r
            sg += g
            sb += b
            sat += max(r, g, b) - min(r, g, b)
            n += 1
    if not n:
        return (0, 0, 0), 0.0
    return (sr // n, sg // n, sb // n), sat / n


def glow_stats(img: QImage):
    """球外低 alpha 像素（光晕/阴影）的平均色与平均亮度。"""
    w, h = img.width(), img.height()
    cx, cy = w / 2.0, h / 2.0
    sr = sg = sb = n = 0
    for y in range(h):
        for x in range(w):
            c = img.pixelColor(x, y)
            a = c.alpha()
            if not (6 <= a < 70):
                continue
            # 只取球体之外的环带
            sr += c.red()
            sg += c.green()
            sb += c.blue()
            n += 1
    if not n:
        return (0, 0, 0), 0.0, 0
    return (sr // n, sg // n, sb // n), (sr + sg + sb) / (3.0 * n), n


def save_sheet(named_images, path):
    pad = 8
    w = sum(i.width() for _, i in named_images) + pad * (len(named_images) + 1)
    h = max(i.height() for _, i in named_images) + pad * 2
    from PySide6.QtGui import QPainter
    sheet = QImage(w, h, QImage.Format.Format_ARGB32)
    sheet.fill(QColor(0x20, 0x22, 0x26))      # 深色底，暗球才看得出轮廓
    p = QPainter(sheet)
    x = pad
    for _, img in named_images:
        p.drawImage(x, pad, img)
        x += img.width() + pad
    p.end()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    sheet.save(path)


def main() -> int:
    QApplication.instance() or QApplication(sys.argv)
    fails: list[str] = []

    print("── 1) 调色板判定 ──")
    cases = [
        ("断连新色 0x4A4F57", QColor(0x4A, 0x4F, 0x57), "white"),
        ("断连旧色 138,153,173", QColor(138, 153, 173), "white"),
        ("IDLE 绿 3ABF7C", QColor(0x3A, 0xBF, 0x7C), "green"),
        ("WORKING 蓝 3B9BF0", QColor(0x3B, 0x9B, 0xF0), "blue"),
        ("WAITING 橙 F2A52E", QColor(0xF2, 0xA5, 0x2E), "orange"),
        ("ERROR 红 E84B55", QColor(0xE8, 0x4B, 0x55), "red"),
        ("纯白", QColor(255, 255, 255), "white"),
    ]
    for label, color, want in cases:
        got = shell_anim._nearest_palette(color)
        ok = got == want
        if not ok:
            fails.append(f"调色板 {label} 期望 {want} 实得 {got}")
        print(f"  {label:<24} -> {got:<7} {'OK' if ok else 'FAIL'}")

    print("── 2) 断连 vs 绿色 IDLE：球体压暗、变灰 ──")
    size = 70
    ball_r = size / 2.0
    img_dc = render(make_ball(size, "DISCONNECTED", open_ratio=1.0))
    img_idle = render(make_ball(size, "IDLE", open_ratio=1.0))

    (dc_rgb, dc_sat) = ball_stats(img_dc, ball_r)
    (idle_rgb, idle_sat) = ball_stats(img_idle, ball_r)
    dc_lum = sum(dc_rgb) / 3.0
    idle_lum = sum(idle_rgb) / 3.0

    print(f"  断连 球面平均 RGB={dc_rgb} 亮度={dc_lum:.1f} 饱和度={dc_sat:.2f}")
    print(f"  IDLE 球面平均 RGB={idle_rgb} 亮度={idle_lum:.1f} 饱和度={idle_sat:.2f}")

    ok_dim = dc_lum < idle_lum - 6
    print(f"  断言 变暗（断连比 IDLE 明显暗） {'OK' if ok_dim else 'FAIL'}")
    if not ok_dim:
        fails.append(f"断连球面不够暗：{dc_lum:.1f} vs IDLE {idle_lum:.1f}")

    ok_gray = dc_sat < 6
    print(f"  断言 变灰（饱和度 < 6） {'OK' if ok_gray else 'FAIL'}")
    if not ok_gray:
        fails.append(f"断连球面饱和度 {dc_sat:.2f} 偏高，不够灰")

    print("── 3) 外圈阴影黑灰 ──")
    (dc_glow, dc_glow_lum, dc_n) = glow_stats(img_dc)
    (idle_glow, idle_glow_lum, idle_n) = glow_stats(img_idle)
    print(f"  断连 光晕平均 RGB={dc_glow} 亮度={dc_glow_lum:.1f} 像素={dc_n}")
    print(f"  IDLE 光晕平均 RGB={idle_glow} 亮度={idle_glow_lum:.1f} 像素={idle_n}")

    gr, gg, gb = dc_glow
    ok_dark_glow = dc_glow_lum < idle_glow_lum * 0.75
    ok_neutral = (max(dc_glow) - min(dc_glow)) <= 14
    ok_not_blue = not (gb > gg + 6 and gb > gr + 10)
    for name, ok in (
        ("阴影比 IDLE 光晕暗 25% 以上", ok_dark_glow),
        ("阴影三通道中性（通道差 ≤ 14）", ok_neutral),
        ("不再是蓝色辉光", ok_not_blue),
    ):
        print(f"  断言 {name} {'OK' if ok else 'FAIL'}")
        if not ok:
            fails.append(f"{name} 未达标，实测 RGB={dc_glow}")

    print("── 4) 设置页可模拟断连 ──")
    import preview_ui
    ok_opt = "DISCONNECTED" in preview_ui.ShellPreview.STATES
    print(f"  预览下拉含 DISCONNECTED {'OK' if ok_opt else 'FAIL'}"
          f"（{preview_ui.ShellPreview.STATES}）")
    if not ok_opt:
        fails.append("设置页状态预览里没有 DISCONNECTED")

    print("── 5) 灰阶转换耗时（进断连态时一次性算）──")
    import time as _t
    t0 = _t.perf_counter()
    for _ in range(5):
        shell_anim._disabled_frame(img_dc)
    dt = (_t.perf_counter() - t0) / 5.0
    print(f"  105px 单帧灰阶 {dt * 1000:.1f} ms")
    if dt > 0.15:
        fails.append(f"灰阶转换太慢：{dt * 1000:.0f} ms/帧")

    print("── 6) 产出对比图 ──")
    out = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "_design", "_disconnected_check.png")
    img_closed = render(make_ball(size, "DISCONNECTED", open_ratio=0.0))
    save_sheet([("IDLE", img_idle), ("DISC-open", img_dc),
                ("DISC-closed", img_closed)], out)
    print(f"  {out}")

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
