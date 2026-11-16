# -*- coding: utf-8 -*-
"""v18 多色质检（green / orange / red）。

与蓝色版 qa_v18_final.py 的差异：
  1. **没有星辉**（V1.1 起星辉改运行时随机生成），所以不做星辉位置检查，
     反而要**反向检查素材里不能有孤立亮点**（这是新验收项 #6）。
  2. 每色的「主色通道差」不同：
        蓝 B−R ≥ +0.40（已交付）
        绿 G−R ≥ +0.35
        橙 R−B ≥ +0.30
        红 R−G ≥ +0.30
  3. 呼吸基线复用蓝色版的 level=0 参考帧：三色同机位同几何，
     level=0 就是 v17 暖白无辉光，与蓝色版那张完全同源。

用法：
    python qa_v18_color.py green
"""
import importlib.util
import json
import os
import struct
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import png16_probe as P

PROJ = r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"
V17 = os.path.join(PROJ, "frames_v17_16bit")
BLUE_DIR = os.path.join(PROJ, "frames_v18_blue")
REF = os.path.join(PROJ, "renders", "v18_ref", "level0_full.png")
BG = 235.0 / 255.0
N_A, N_B = 25, 40

# 主色通道对：绿 G-R / 橙 R-B / 红 R-G / 蓝 B-R
CHANNEL = {
    "green": (1, 0, "G-R", 0.35),
    "orange": (0, 2, "R-B", 0.30),
    "red": (0, 1, "R-G", 0.30),
    "blue": (2, 0, "B-R", 0.40),
}

ROWS = []


def row(name, detail, verdict):
    ROWS.append({"name": name, "detail": detail, "verdict": verdict})
    print("[%s] %-34s %s" % (verdict, name, detail))


def read(path):
    a = P.read_png16(path).astype(np.float32) / 65535.0
    return a[..., :3], a[..., 3]


def comp(rgb, al):
    return rgb * al[..., None] + BG * (1 - al[..., None])


def luma(c):
    return 0.2126 * c[..., 0] + 0.7152 * c[..., 1] + 0.0722 * c[..., 2]


def png_header(path):
    with open(path, "rb") as fh:
        head = fh.read(33)
    w, h = struct.unpack(">II", head[16:24])
    return w, h, head[24], head[25]


def main(color):
    root = os.path.join(PROJ, "frames_v18_%s" % color)
    if color not in CHANNEL:
        print("unknown color", color)
        return 1
    ch_hi, ch_lo, ch_name, ch_min = CHANNEL[color]

    # ---------------- 1. 位深 / 尺寸 / 帧数 ----------------
    for layer, expect in (("A_open", N_A), ("B_breath_full", N_B),
                          ("B_breath_glowonly", N_B)):
        d = os.path.join(root, layer)
        files = sorted(f for f in os.listdir(d) if f.endswith(".png"))
        nums = [int(os.path.splitext(f)[0]) for f in files]
        sizes, depths, ctypes = set(), set(), set()
        for f in files:
            w, h, dep, ct = png_header(os.path.join(d, f))
            sizes.add((w, h)); depths.add(dep); ctypes.add(ct)
        ok = (len(files) == expect and nums == list(range(expect))
              and sizes == {(512, 512)} and depths == {16} and ctypes == {6})
        row("位深/尺寸/帧数 %s" % layer,
            "%d/%d 帧 depth=%s size=%s ctype=%s"
            % (len(files), expect, sorted(depths), sorted(sizes),
               sorted(ctypes)), "PASS" if ok else "FAIL")

    # ---------------- 2. 机位与蓝色版一致 ----------------
    blue_a, _ = read(os.path.join(BLUE_DIR, "A_open", "24.png"))
    our_a, our_al = read(os.path.join(root, "A_open", "24.png"))
    b_al = read(os.path.join(BLUE_DIR, "A_open", "24.png"))[1]
    diff = int(((our_al > 0.02) ^ (b_al > 0.02)).sum())
    row("机位与蓝色版一致", "A_open/24 轮廓 alpha 差异 %d px（限 <300）" % diff,
        "PASS" if diff < 300 else "FAIL")

    # ---------------- 3. 珍珠掩码（取蓝版纯辉光帧） ----------------
    g_rgb, g_al = read(os.path.join(BLUE_DIR, "B_breath_glowonly", "20.png"))
    mm = g_al > 0.999
    ys, xs = np.nonzero(mm)
    cy, cx = ys.mean(), xs.mean()
    rp = np.sqrt(mm.sum() / np.pi)
    yy, xx = np.mgrid[0:512, 0:512]
    r = np.hypot(xx - cx, yy - cy)
    pearl = r < rp * 0.85
    ring = (r >= rp * 1.05) & (r <= rp * 1.60)

    # ---------------- 4. 呼吸曲线（主色通道差） ----------------
    curve, ring_curve, pearl_l = [], [], []
    for i in range(N_B):
        rgb, al = read(os.path.join(root, "B_breath_full", "%02d.png" % i))
        c = comp(rgb, al)
        curve.append(float((c[..., ch_hi] - c[..., ch_lo])[pearl].mean()))
        ring_curve.append(float((c[..., ch_hi] - c[..., ch_lo])[ring].mean()))
        pearl_l.append(float(luma(c)[pearl].mean()))
    curve = np.asarray(curve)
    ring_curve = np.asarray(ring_curve)

    for v, label in ((curve, "珍珠 %s" % ch_name), (ring_curve, "雾圈 %s" % ch_name)):
        span = float(np.ptp(v))
        d = np.diff(v)
        peak = int(np.argmax(v))
        rv = int((d[:peak] < 0).sum())
        fv = int((d[peak:] > 0).sum())
        # 局部二次拟合残差（尖峰判据，与蓝版一致）
        idx = np.arange(len(v), dtype=np.float64)
        resid = np.zeros_like(v)
        for k in range(2, len(v) - 2):
            ii = idx[k - 2:k + 3]
            A = np.vstack([ii ** 2, ii, np.ones_like(ii)]).T
            coef, *_ = np.linalg.lstsq(A, v[k - 2:k + 3], rcond=None)
            resid[k] = abs(v[k] - (coef[0] * idx[k] ** 2 + coef[1] * idx[k] + coef[2]))
        spikes = [int(k) for k in np.nonzero(resid > 0.02 * span)[0]]
        wrap = abs(v[-1] - v[0]) / span if span else 0
        row("曲线单调 %s" % label,
            "峰值@%d 上升违例%d 下降违例%d" % (peak, rv, fv),
            "PASS" if peak == 20 and rv == 0 and fv == 0 else "FAIL")
        row("无突跳 %s" % label, "最大局部残差 %.4f 尖峰数 %d"
            % (float(resid.max()), len(spikes)),
            "PASS" if not spikes else "FAIL")
        row("首末无缝 %s" % label, "回绕步长 = 全幅 %.3f%%（限 2%%）" % (wrap * 100),
            "PASS" if wrap < 0.02 else "FAIL")

    # ---------------- 5. 呼吸形态：暖白 -> 主色 ----------------
    valley = float(curve[0])
    peak = float(curve[20])
    row("呼吸形态 暖白→主色→暖白",
        "谷帧 %s=%+.3f（应 ≈0，暖白），峰帧 %s=%+.3f（应 ≥%.2f）"
        % (ch_name, valley, ch_name, peak, ch_min),
        "PASS" if abs(valley) < 0.15 and peak >= ch_min else "FAIL")

    # ---------------- 6. 素材无星辉（V1.1 新增验收项） ----------------
    # 判据：珍珠轮廓外 1.2~2.2R 的区域，不应出现亮度显著高于周边的孤立小亮斑。
    # 做法：纯辉光层里取亮度图，用「局部中值 vs 单点」找孤立亮点。
    glow_rgb, glow_al = read(os.path.join(root, "B_breath_glowonly", "20.png"))
    L = luma(comp(glow_rgb, glow_al))
    zone = (r >= rp * 1.05) & (r <= rp * 2.4)
    # 用 15x15 邻域均值近似「周边背景」，孤立亮点 = 明显高于邻域均值
    from PIL import ImageFilter
    med = np.asarray(Image.fromarray((L * 255).astype(np.uint8)).filter(
        ImageFilter.MedianFilter(size=15)), dtype=np.float32) / 255.0
    spikes_map = zone & ((L - med) > 0.06)
    n_spikes = int(spikes_map.sum())
    row("素材无星辉", "珍珠外孤立亮点像素 %d（限 0；星辉改运行时生成）" % n_spikes,
        "PASS" if n_spikes == 0 else "FAIL")

    # ---------------- 7. 105px 可读 ----------------
    def at105(path):
        rgb, al = read(path)
        c = np.clip(comp(rgb, al), 0, 1)
        return np.asarray(Image.fromarray((c * 255).astype(np.uint8))
                          .resize((105, 105), Image.LANCZOS)).astype(np.float32) / 255.0

    v17s = at105(os.path.join(V17, "shell_24.png"))
    ours = at105(os.path.join(root, "B_breath_full", "20.png"))
    s = 105.0 / 512.0
    rr = np.hypot(np.mgrid[0:105, 0:105][1] - cx * s,
                  np.mgrid[0:105, 0:105][0] - cy * s)
    pm = rr < rp * s * 0.92
    rg = (rr >= rp * s * 1.02) & (rr <= rp * s * 1.6)
    v17v = float((v17s[..., ch_hi] - v17s[..., ch_lo])[pm].mean())
    ourv = float((ours[..., ch_hi] - ours[..., ch_lo])[pm].mean())
    v17r = float((v17s[..., ch_hi] - v17s[..., ch_lo])[rg].mean())
    ourr = float((ours[..., ch_hi] - ours[..., ch_lo])[rg].mean())
    row("105px 珍珠明显偏主色、雾圈可见",
        "珍珠 %s：v17 %+.4f → %s %+.4f；雾圈 %+.4f（v17 %+.4f）"
        % (ch_name, v17v, color, ourv, ourr, v17r),
        "PASS" if (ourv - v17v) > 0.10 and (ourr - v17r) > 0.02 else "FAIL")

    # ---------------- 8. meta / md5 ----------------
    for layer in ("A_open", "B_breath_full", "B_breath_glowonly"):
        p = os.path.join(root, layer, "meta.json")
        if not os.path.exists(p):
            row("meta %s" % layer, "缺失", "FAIL")
            continue
        m = json.load(open(p, encoding="utf-8"))
        row("meta %s" % layer,
            "count=%s stars=%s version=%s"
            % (m.get("count"), m.get("stars"), m.get("version")),
            "PASS" if m.get("count") else "FAIL")

    ok = all(r["verdict"] != "FAIL" for r in ROWS)
    out = {"version": "v18_qa_color V1.0", "color": color,
           "channel": ch_name, "all_pass": ok, "checks": ROWS,
           "series": {"pearl": [round(float(x), 6) for x in curve],
                      "ring": [round(float(x), 6) for x in ring_curve]},
           "geometry": {"pearl_centre_px": [float(cx), float(cy)],
                        "pearl_radius_px": float(rp)}}
    with open(os.path.join(PROJ, "frames_v18_%s_qa.json" % color), "w",
              encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    print("\n===== %s =====" % ("ALL PASS" if ok else "HAS FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main((sys.argv[1] if len(sys.argv) > 1 else "green").lower()))
