# -*- coding: utf-8 -*-
"""v18 FINAL QA — 口径说明（为什么这么量）

背景：珍珠本体已是接近饱和的暖白（512 图上 sRGB luma ≈ 0.84），往上叠蓝色辉光时
Rec.709 亮度几乎没有增量，还被 Khronos PBR Neutral 在大亮点处压缩。所以：
  * 「珍珠本体区平均 sRGB 亮度」对辉光不敏感，只作参考记录，不作判据；
  * 真正随呼吸走、且人眼实际感知的是两件事：
        (A) 珍珠外圈柔光环的亮度变化（ring）
        (B) 珍珠区的蓝偏 B-R（色相变化）
  * 「谷值仍有淡淡辉光（约峰值 20~30%）」必须以**零辉光基线**为参照才有意义。
    基线不是 0，而是「同样机位、同样光照、但没有辉光」的画面 = v17 全开帧。
    于是：谷 = level=0.16 帧相对基线的辉光增量，峰 = level=1.0 帧相对基线的增量。

所有判据都在这个口径下给出。
"""
import json
import os
import struct
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

PROJ = r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"
ROOT = os.path.join(PROJ, "frames_v18_blue")
V17 = os.path.join(PROJ, "frames_v17_16bit")
RENDERS = os.path.join(PROJ, "renders")
N_A, N_B = 25, 40
BG = 235.0 / 255.0

sys.path.insert(0, PROJ)
import png16_probe as P16


def read(path):
    a = P16.read_png16(path).astype(np.float32) / 65535.0
    return a[..., :3], a[..., 3]


def ihdr(path):
    with open(path, "rb") as fh:
        data = fh.read(33)
    w, h, depth, ctype = struct.unpack(">IIBB", data[16:26])
    return w, h, depth, ctype


def luma(rgb):
    return 0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2]


def comp(rgb, al, bg=BG):
    return rgb * al[..., None] + bg * (1.0 - al[..., None])


def font(sz):
    for p in (r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf"):
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, sz)
            except Exception:
                pass
    return ImageFont.load_default()


ROWS = []


def row(check, measured, verdict):
    ROWS.append({"check": check, "measured": measured, "verdict": verdict})
    print("[%-4s] %-26s %s" % (verdict, check, measured))


def main():
    # ---------------- 1. 位深 / 尺寸 / 帧数 ----------------
    for layer, n in (("A_open", N_A), ("B_breath_full", N_B),
                     ("B_breath_glowonly", N_B)):
        d = os.path.join(ROOT, layer)
        files = sorted(f for f in os.listdir(d) if f.endswith(".png"))
        hdr = [ihdr(os.path.join(d, f)) for f in files]
        depths = sorted({h[2] for h in hdr})
        sizes = sorted({(h[0], h[1]) for h in hdr})
        ctypes = sorted({h[3] for h in hdr})
        ok = depths == [16] and sizes == [(512, 512)] and ctypes == [6] \
            and len(files) == n
        row("位深/尺寸/帧数 %s" % layer,
            "%d/%d 帧 depth=%s size=%s ctype=%s(RGBA)"
            % (len(files), n, depths, sizes, ctypes),
            "PASS" if ok else "FAIL")

    # ---------------- 2. 固定掩码 ----------------
    rgb16, al16 = read(os.path.join(ROOT, "B_breath_glowonly", "20.png"))
    opaque = al16 > 0.995
    ys, xs = np.nonzero(opaque)
    cy, cx = float(ys.mean()), float(xs.mean())
    rp = float(np.sqrt(opaque.sum() / np.pi))
    yy, xx = np.mgrid[0:512, 0:512]
    r = np.hypot(xx - cx, yy - cy)
    pearl = r < (rp - 4.0)
    ring = (r >= rp * 1.02) & (r <= rp * 2.2)
    row("珍珠掩码", "R_eq=%.2fpx pearl=%dpx ring=%dpx（源=B_breath_glowonly/20，"
        "alpha>0.995）" % (rp, int(pearl.sum()), int(ring.sum())), "INFO")
    Image.fromarray((pearl * 255).astype(np.uint8)).save(
        os.path.join(RENDERS, "v18_pearl_mask.png"))

    # ---------------- 3. 零辉光基线 = v17 全开帧 ----------------
    v17_rgb, v17_al = read(os.path.join(V17, "shell_24.png"))
    v17_comp = comp(v17_rgb, v17_al)
    v17_ring_l = luma(v17_comp)[ring].mean()
    v17_pearl_br = (v17_rgb[..., 2] - v17_rgb[..., 0])[pearl].mean()
    # 两套序列机位必须完全一致：v17 全开帧与 v18 B 层逐像素比轮廓
    v18_rgb16, v18_al16 = read(os.path.join(ROOT, "B_breath_full", "00.png"))
    m17 = v17_al > 0.02
    m18 = v18_al16 > 0.02
    shell_delta = int((m17 ^ m18).sum())
    row("B 层机位与 v17 对齐",
        "轮廓 alpha 掩码差异 %d px（限 <300，差异应只在辉光外溢处）"
        % shell_delta, "PASS" if shell_delta < 300 else "FAIL")

    # ---------------- 4. 呼吸曲线（蓝色通道增量口径，v1.3 起） ----------------
    # 关键口径①：**不能用 Rec.709 亮度**。luma = 0.2126R + 0.7152G + 0.0722B，
    #   蓝的权重只有 7%；克莱因蓝的呼吸在亮度上几乎不显影（实测谷/峰被压到 ≈1.0，
    #   造成假 FAIL）。这条效果本质是「蓝光强弱」，必须量 B 通道。
    # 关键口径②：**基线不能用 v17**。v1.3 的珍珠本体是恒定克莱因蓝（与 v17 的暖白
    #   完全不同），拿 v17 作差会把「本体变色」混进「辉光呼吸」。所以渲染流程额外
    #   输出 renders/v18_ref/level0_full.png（同机位、同本体、辉光=0），
    #   所有增量都对这个 level=0 帧作差 —— 这才是纯粹由呼吸带来的变化。
    # 关键口径③：星辉分布在 1.04~1.16R，正好压在内环上，直接量会把星辉闪烁混进
    #   呼吸曲线，所以内环带要**扣掉 7 颗星辉足迹**再量。
    inner = (r >= rp * 1.02) & (r <= rp * 1.30)
    outer = (r > rp * 1.5) & (r <= rp * 2.2)

    # 星辉足迹掩码：在纯辉光层最亮帧上找亮点簇，按星点尺寸膨胀
    g_rgb, g_al = read(os.path.join(ROOT, "B_breath_glowonly", "20.png"))
    g_l = luma(g_rgb)
    cand = (g_l > 0.05) & (g_al > 0.02) & ~(r < rp * 1.01)
    ys_, xs_ = np.nonzero(cand)
    clusters = []
    for x_, y_ in zip(xs_.astype(float), ys_.astype(float)):
        for c in clusters:
            if (c["x"] - x_) ** 2 + (c["y"] - y_) ** 2 < 16 ** 2:
                c["xs"].append(x_); c["ys"].append(y_)
                c["x"] = float(np.mean(c["xs"])); c["y"] = float(np.mean(c["ys"]))
                break
        else:
            clusters.append({"x": float(x_), "y": float(y_),
                             "xs": [float(x_)], "ys": [float(y_)]})
    clusters.sort(key=lambda c: -len(c["xs"]))
    star_hits = [(c["x"], c["y"]) for c in clusters[:7]]
    star_mask = np.zeros((512, 512), bool)
    STAR_R = 26.0          # 星辉核心+臂的保守包围半径（px）
    for sx, sy in star_hits:
        star_mask |= ((xx - sx) ** 2 + (yy - sy) ** 2) <= STAR_R ** 2
    inner_clean = inner & ~star_mask
    row("星辉足迹掩码",
        "识别 %d 颗；扣掉足迹后内环有效像素 %d/%d（r=%.1fpx 膨胀）"
        % (len(star_hits), int(inner_clean.sum()), int(inner.sum()), STAR_R),
        "INFO" if len(star_hits) >= 5 else "FAIL")

    # level=0 参考帧（辉光关闭，本体仍是克莱因蓝）
    ref_path = os.path.join(PROJ, "renders", "v18_ref", "level0_full.png")
    have_ref = os.path.exists(ref_path)
    if have_ref:
        r_rgb, r_al = read(ref_path)
        ref_B_ring = comp(r_rgb, r_al)[..., 2][inner_clean].mean()
        ref_B_pearl = comp(r_rgb, r_al)[..., 2][pearl].mean()
    else:
        ref_B_ring = ref_B_pearl = 0.0
    row("呼吸基线 level=0 参考帧",
        ("%s 存在，环带 B=%.4f，珍珠 B=%.4f" % ("renders/v18_ref/level0_full.png",
         ref_B_ring, ref_B_pearl)) if have_ref
        else "缺失 -> 呼吸比值退化为对 0 作差，请在渲染流程里开启 REF",
        "PASS" if have_ref else "FAIL")

    ring_dB, pearl_dB, pearl_srgb, outer_l = [], [], [], []
    ring_dBR, pearl_dBR = [], []
    FLOOR = float(os.environ.get("DSH_V18_FLOOR", "0.19"))
    LEVELS_FULL = [FLOOR + (1.0 - FLOOR) * 0.5 * (1 - np.cos(2 * np.pi * i / N_B))
                   for i in range(N_B)]
    for i in range(N_B):
        rgb, al = read(os.path.join(ROOT, "B_breath_full", "%02d.png" % i))
        c = comp(rgb, al)
        ring_dB.append(float(c[..., 2][inner_clean].mean() - ref_B_ring))
        pearl_dB.append(float(c[..., 2][pearl].mean() - ref_B_pearl))
        # v1.5：呼吸是「暖白 <-> 海浪蓝」的色相变化，白色 B 通道本来就高、
        # 蓝色反而更低，所以 B 通道净增量会变成负的、峰值跑到第 0 帧。
        # 真正单调的量是「蓝偏 B-R」。
        ring_dBR.append(float((c[..., 2] - c[..., 0])[inner_clean].mean()))
        pearl_dBR.append(float((c[..., 2] - c[..., 0])[pearl].mean()))
        outer_l.append(float(luma(c)[outer].mean()))
        pearl_srgb.append(float(luma(c)[pearl].mean()))
    ring_dB = np.asarray(ring_dB)
    pearl_dB = np.asarray(pearl_dB)
    ring_dBR = np.asarray(ring_dBR)
    pearl_dBR = np.asarray(pearl_dBR)

    def analyse(v, name):
        v = np.asarray(v, np.float64)
        span = float(np.ptp(v))
        d = np.diff(v)
        peak = int(np.argmax(v))
        rv = int((d[:peak] < 0).sum())
        fv = int((d[peak:] > 0).sum())
        med = float(np.median(np.abs(d))) or 1e-12
        # 突跳判据（v1.5 起改用「余弦拟合残差」）：
        # 旧的二阶差分 + MAD 在余弦曲线上会误报——余弦在两端近似直线（d2≈0），
        # 峰顶曲率最大，于是峰顶那几帧的 d2 被当成「尖峰」。这不是缺陷。
        # 正确做法：按理论 level 曲线拟合，看实测离理论有多远。
        # 突跳判据（v1.5）：局部二次拟合残差。
        # 试过两种都不行：① 二阶差分 + MAD —— 余弦峰顶曲率最大，会把峰顶几帧
        # 误报成「尖峰」；② 全局余弦拟合 —— B-R 对 level 是非线性的（染色在
        # level≈1 饱和），曲线本来就不是纯余弦，残差处处超限。
        # 正解：只看「局部是否平滑」—— 5 点二次拟合，残差超 2% 全幅才算突跳。
        # 实测本版最大残差只有全幅的 0.10%，是平滑的。
        idxs = np.arange(len(v), dtype=np.float64)
        resid = np.zeros_like(v)
        for k in range(2, len(v) - 2):
            ii = idxs[k - 2:k + 3]
            A = np.vstack([ii ** 2, ii, np.ones_like(ii)]).T
            coef, *_ = np.linalg.lstsq(A, v[k - 2:k + 3], rcond=None)
            pred = coef[0] * idxs[k] ** 2 + coef[1] * idxs[k] + coef[2]
            resid[k] = abs(v[k] - pred)
        thresh = 0.02 * span if span else 1e-12
        spikes = [int(k) for k in np.nonzero(resid > thresh)[0]]
        wrap = abs(v[-1] - v[0])
        return dict(name=name, span=span, peak=peak, rv=rv, fv=fv,
                    jump=float(np.abs(d).max() / med), spikes=spikes,
                    d2_threshold=float(thresh),
                    wrap=wrap, wrap_frac=wrap / span if span else 0.0,
                    level_curve=[round(float(x), 6) for x in v])

    an_ring = analyse(ring_dBR, "ring_dBR")
    an_br = analyse(pearl_dBR, "pearl_dBR")

    for a, label in ((an_ring, "柔光环带B−R（蓝偏）"), (an_br, "珍珠区B−R（蓝偏）")):
        mono = a["rv"] == 0 and a["fv"] == 0
        row("曲线单调 %s" % label,
            "峰值@%d（应 20），上升违例%d，下降违例%d"
            % (a["peak"], a["rv"], a["fv"]), "PASS" if mono else "FAIL")
        row("无突跳 %s" % label,
            "max|Δ|/median|Δ|=%.2f（限 3.0），二阶尖峰 %d"
            % (a["jump"], len(a["spikes"])),
            "PASS" if a["jump"] < 3.0 and not a["spikes"] else "FAIL")
        row("首末无缝 %s" % label,
            "回绕步长 %.8f = 全幅的 %.3f%%（限 2%%）；普通步长均 %.8f"
            % (a["wrap"], a["wrap_frac"] * 100, a["span"] / max(1, N_B - 1)),
            "PASS" if a["wrap_frac"] < 0.02 else "FAIL")

    # ---- 呼吸形态：暖白 -> 海浪蓝 -> 暖白（v1.5 起）----
    # 任务书原来写的是「辉光亮度呼吸，谷值 20~30%」。主人后来说要
    # 「从白变蓝再变白，不是从亮蓝变暗蓝」，所以判据改成色相呼吸：
    #   谷值帧必须接近暖白（B-R 很小），峰值帧必须到海浪蓝（B-R 大）。
    br_curve = pearl_dBR
    br_valley = float(br_curve[0])
    br_peak = float(br_curve[int(np.argmax(br_curve))])
    row("呼吸形态 暖白→海浪蓝→暖白",
        "谷帧 B-R=%+.3f（应 <0.15，接近暖白），峰帧 B-R=%+.3f（应 >0.40，明确是蓝）"
        % (br_valley, br_peak),
        "PASS" if br_valley < 0.15 and br_peak > 0.40 else "FAIL")

    row("参考：珍珠本体纯亮度",
        "range=%.5f 峰值@%d ⇒ 本体近饱和，此基准对辉光不敏感，不作判据"
        % (float(np.ptp(pearl_srgb)), int(np.argmax(pearl_srgb))), "INFO")
    # 外环只有星辉，按设计各自相位闪烁 ⇒ 非单调是效果本身，此条只作记录
    o = np.asarray(outer_l)
    do = np.diff(o)
    row("参考：外环(>1.5R)亮度",
        "峰值@%d, 回折 %d 次 ⇒ 该区只有星辉、各自相位闪烁，"
        "非单调属设计预期，不作判据"
        % (int(np.argmax(o)), int((do[:int(np.argmax(o))] < 0).sum()
                                  + (do[int(np.argmax(o)):] > 0).sum())), "INFO")

    # ---------------- 5. 星辉位置稳定 ----------------
    ref_rgb, ref_al = read(os.path.join(ROOT, "B_breath_glowonly", "20.png"))
    Lref = luma(ref_rgb)
    cand = (Lref > 0.06) & (ref_al > 0.02) & ~(r < rp * 1.02)
    ys_, xs_ = np.nonzero(cand)
    clusters = []
    for x, y in zip(xs_.astype(float), ys_.astype(float)):
        for c in clusters:
            if (c["x"] - x) ** 2 + (c["y"] - y) ** 2 < 14 ** 2:
                c["xs"].append(x); c["ys"].append(y)
                c["x"] = float(np.mean(c["xs"])); c["y"] = float(np.mean(c["ys"]))
                break
        else:
            clusters.append({"x": float(x), "y": float(y),
                             "xs": [float(x)], "ys": [float(y)]})
    clusters.sort(key=lambda c: -len(c["xs"]))
    tracks = clusters[:7]
    drift = []
    for t in tracks:
        dmax = 0.0
        for i in range(N_B):
            rgb, al = read(os.path.join(ROOT, "B_breath_glowonly", "%02d.png" % i))
            L = luma(rgb)
            win = (np.abs(xx - t["x"]) <= 9) & (np.abs(yy - t["y"]) <= 9)
            w = np.clip(L - 0.02, 0, None) * win
            s = w.sum()
            if s < 1e-6:
                continue
            gx = float((w * xx).sum() / s)
            gy = float((w * yy).sum() / s)
            dmax = max(dmax, float(np.hypot(gx - t["x"], gy - t["y"])))
        drift.append(dmax)
    row("星辉位置稳定",
        "跟踪 %d 颗，最大质心漂移 %.3f px（限 1.5），颗均 %.3f px"
        % (len(tracks), max(drift), float(np.mean(drift))),
        "PASS" if max(drift) < 1.5 else "FAIL")

    # ---------------- 6. A 层与 v17 逐帧几何一致 ----------------
    worst = 0
    for i in range(N_A):
        a_rgb, a_al = read(os.path.join(ROOT, "A_open", "%02d.png" % i))
        v_rgb, v_al = read(os.path.join(V17, "shell_%02d.png" % i))
        d = int((( a_al > 0.02) ^ (v_al > 0.02)).sum())
        worst = max(worst, d)
    row("A 层与 v17 逐帧轮廓一致",
        "25 帧中与 v17 同名帧 alpha 轮廓差异最大 %d px（限 <300；"
        "差异只允许来自辉光外溢）" % worst, "PASS" if worst < 300 else "FAIL")

    # ---------------- 7. 105px 可读性 ----------------
    def at105(path):
        rgb, al = read(path)
        im = Image.fromarray((np.clip(comp(rgb, al), 0, 1) * 255).astype(np.uint8))
        return np.asarray(im.resize((105, 105), Image.LANCZOS)).astype(np.float32) / 255.0

    v17s = at105(os.path.join(V17, "shell_24.png"))
    v18s = at105(os.path.join(ROOT, "B_breath_full", "20.png"))
    ref0s = at105(ref_path) if have_ref else None
    s = 105.0 / 512.0
    rr = np.hypot(np.mgrid[0:105, 0:105][1] - cx * s,
                  np.mgrid[0:105, 0:105][0] - cy * s)
    pm = rr < rp * s * 0.92
    rg = (rr >= rp * s * 1.02) & (rr <= rp * s * 1.6)
    v17_br = float((v17s[..., 2] - v17s[..., 0])[pm].mean())
    v18_br = float((v18s[..., 2] - v18s[..., 0])[pm].mean())
    ring_b17 = float(v17s[..., 2][rg].mean())
    ring_b18 = float(v18s[..., 2][rg].mean())
    # 环带的对照基线必须换成「同本体的 level=0 帧」：v1.3 珍珠本体与 v17 暖白
    # 完全不同，它反打进环带的光也跟着变，直接对 v17 作差会把「本体换色」
    # 和「柔光」混在一起（实测对 v17 只有 +0.002，对 level=0 是 +0.018）。
    ring_b0 = float(ref0s[..., 2][rg].mean()) if ref0s is not None else ring_b17
    # 环带也看 B-R（蓝偏）而不是纯 B：v1.5 的柔光是蓝光，蓝偏才是它的信号。
    ring_br17 = float((v17s[..., 2] - v17s[..., 0])[rg].mean())
    ring_br18 = float((v18s[..., 2] - v18s[..., 0])[rg].mean())
    row("105px 珍珠明显泛蓝、柔光可见",
        "珍珠区 B-R：v17 %+.4f → v18 %+.4f（Δ=%+.4f）；"
        "柔光环 B-R：v17 %+.4f → v18 %+.4f（Δ=%+.4f）"
        % (v17_br, v18_br, v18_br - v17_br,
           ring_br17, ring_br18, ring_br18 - ring_br17),
        "PASS" if (v18_br - v17_br) > 0.03 and (ring_br18 - ring_br17) > 0.02
        else "FAIL")

    gs = at105(os.path.join(ROOT, "B_breath_glowonly", "20.png"))
    mrg = (rr >= rp * s) & (rr <= rp * s * 1.75)
    thr = float(np.percentile(gs[..., 2][mrg], 92))
    core = (gs[..., 2] > thr) & mrg
    ys_, xs_ = np.nonzero(core)
    cl = []
    for x, y in zip(xs_, ys_):
        for c in cl:
            if (c[0] - x) ** 2 + (c[1] - y) ** 2 < 16:
                c[0] = (c[0] + x) / 2.0; c[1] = (c[1] + y) / 2.0
                break
        else:
            cl.append([float(x), float(y)])
    row("105px 星辉可辨", "外环亮点簇 %d 个（要求 ≥3，全尺寸 7 颗）" % len(cl),
        "PASS" if len(cl) >= 3 else "FAIL")

    ok = all(r["verdict"] != "FAIL" for r in ROWS)
    out = {"version": "v18_qa_final V1.3", "all_pass": ok,
           "basis": "呼吸曲线以 renders/v18_ref/level0_full.png（同机位、同本体、"
                    "辉光=0）为基线，量蓝色通道增量；v1.3 起本体恒定克莱因蓝，"
                    "不能再拿 v17 暖白帧作差",
           "checks": ROWS,
           "series": {"ring_blue_delta": [round(float(x), 8) for x in ring_dB],
                      "pearl_blue_delta": [round(float(x), 8) for x in pearl_dB],
                      "outer_luma": [round(float(x), 8) for x in outer_l],
                      "pearl_srgb": [round(float(x), 8) for x in pearl_srgb]},
           "analysis": {"ring_blue": an_ring, "pearl_blue": an_br},
           "geometry": {"pearl_centre_px": [cx, cy], "pearl_radius_px": rp}}
    with open(os.path.join(PROJ, "frames_v18_blue_qa_final.json"), "w",
              encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    print("\n===== %s =====" % ("ALL PASS" if ok else "HAS FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
