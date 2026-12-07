# -*- coding: utf-8 -*-
"""四色 105px 素材校验：几何对齐、色相、呼吸曲线、星辉 sprite 匹配。"""
import os

import numpy as np
from PIL import Image

_HERE = os.path.dirname(os.path.abspath(__file__))
ANIM = os.path.join(_HERE, "anim")
COLORS = ("blue", "green", "orange", "red")


def load(p):
    return np.asarray(Image.open(p).convert("RGBA")).astype(np.float64)


def solid_bbox(a, thr=250):
    m = a[:, :, 3] >= thr
    if not m.any():
        return None
    ys, xs = np.where(m)
    return (int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max()))


def main():
    print("=" * 76)
    print("四色 105px 素材校验")
    print("=" * 76)

    # v17 白作为几何基准
    ref = load(os.path.join(ANIM, "hd", "105", "white_normal", "24.png"))
    rb = solid_bbox(ref)
    rw, rh = rb[2] - rb[0] + 1, rb[3] - rb[1] + 1
    rcx, rcy = (rb[0] + rb[2]) / 2, (rb[1] + rb[3]) / 2
    print("v17 白基准: 贝壳 %dx%d 中心(%.1f,%.1f)\n" % (rw, rh, rcx, rcy))

    print("%-8s %-14s %-14s %-10s %s"
          % ("色", "贝壳尺寸", "与v17比", "中心偏移", "色相(峰帧珍珠)"))
    print("-" * 76)

    for c in COLORS:
        d = os.path.join(ANIM, "hd", "105", "%s_normal" % c)
        b = os.path.join(ANIM, "breath", "105", "%s_normal" % c)
        if not os.path.isdir(d):
            print("  %-6s 缺 A 层" % c)
            continue
        na = len([f for f in os.listdir(d) if f.endswith(".png")])
        nb = len([f for f in os.listdir(b) if f.endswith(".png")]) if os.path.isdir(b) else 0

        a = load(os.path.join(d, "24.png"))
        bb = solid_bbox(a)
        w, h = bb[2] - bb[0] + 1, bb[3] - bb[1] + 1
        cx, cy = (bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2

        # 峰帧珍珠色
        pb = load(os.path.join(b, "20.png")) if nb else a
        sub = pb[int(105 * 0.50):int(105 * 0.80), int(105 * 0.36):int(105 * 0.64)]
        suba = pb[int(105 * 0.50):int(105 * 0.80), int(105 * 0.36):int(105 * 0.64), 3]
        m = suba > 200
        c_avg = sub[m][:, :3].mean(axis=0) if m.sum() > 10 else np.array([0, 0, 0])

        print("%-8s %3dx%-3d(A%-2d/B%-2d) %.3f/%.3f  (%+.1f,%+.1f)  RGB(%.0f,%.0f,%.0f)"
              % (c, w, h, na, nb, w / rw, h / rh, cx - rcx, cy - rcy,
                 c_avg[0], c_avg[1], c_avg[2]))

    print()
    print("=== 呼吸曲线（珍珠区主色通道 - 其他通道均值）===")
    CH = {"blue": 2, "green": 1, "orange": 0, "red": 0}
    for c in COLORS:
        b = os.path.join(ANIM, "breath", "105", "%s_normal" % c)
        if not os.path.isdir(b):
            continue
        vals = []
        for i in range(40):
            a = load(os.path.join(b, "%02d.png" % i))
            sub = a[52:82, 38:66, :3]
            mx = sub.max(axis=2)
            mn = sub.min(axis=2)
            vals.append(float((mx - mn).mean()))
        v = np.array(vals)
        dv = np.diff(v)
        peak = int(v.argmax())
        up = sum(1 for i in range(4, 20) if dv[i] < -0.3)
        dn = sum(1 for i in range(20, 36) if dv[i] > 0.3)
        wrap = abs(v[-1] - v[0]) / max(1e-9, v.max() - v.min()) * 100
        print("  %-7s 峰值帧=%2d 谷=%.1f 峰=%.1f 幅度=%.1f 中段违例 %d/%d 首末 %.1f%%  %s"
              % (c, peak, v[0], v.max(), v.max() - v[0], up, dn, wrap,
                 "OK" if peak == 20 and up == 0 and dn == 0 and wrap < 3 else "!!"))

    print()
    print("=== 星辉 sprite ===")
    spdir = os.path.join(ANIM, "sparkle")
    for c in list(COLORS) + ["white"]:
        p = os.path.join(spdir, "sparkle_%s.png" % c)
        if os.path.isfile(p):
            a = load(p)
            print("  sparkle_%-7s RGB(%d,%d,%d)"
                  % (c, a[24, 24, 0], a[24, 24, 1], a[24, 24, 2]))
        else:
            print("  sparkle_%-7s 缺!" % c)


if __name__ == "__main__":
    main()
