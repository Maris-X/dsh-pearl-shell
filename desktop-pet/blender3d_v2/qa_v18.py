# -*- coding: utf-8 -*-
"""紫色珍珠贝桌宠 v18「状态辉光」渲染产物 QA —— V1.1

纯 Python 质检：不依赖 Blender、不依赖任何中间产物，命令行一把跑完。

    python qa_v18.py

检查项（对应任务书第十节验收标准）
  0. v17 自测：位深 / 包围盒锚点 / 透明背景  —— 复用 v17 素材验证检查代码本身
  1. 位深：直读 PNG IHDR（不靠 PIL 猜），断言 bit_depth == 16
  2. 亮度曲线：B_breath_full 逐帧珍珠区平均亮度（固定掩码，掩码源自 v17 全开帧）
  3. 曲线判据：单调性 / 突跳 / 首末差 / 谷值
  4. 星辉稳定性：B_breath_full 珍珠外围环带的亮点逐帧质心漂移 < 1.5px
  5. 杂项：尺寸 512×512、全透明帧（黑场）、A 层包围盒锚点 spread ≤ 1px
  6. 汇总 JSON → frames_v18_blue_qa.json

v18 目录不存在时打印 SKIP 继续，不崩。

亮度口径说明（重要）
  本脚本全程使用「sRGB 编码值上的 Rec.709 加权亮度」，不做线性化：
      L = 0.2126*R' + 0.7152*G' + 0.0722*B'
  （R'G'B' 为 PNG 里的编码值 / 65535，即显示域亮度）
  理由：验收关心的是「人眼在屏幕上看到多亮」，而 16bit 素材后处理链路也工作在
  编码域；线性化会放大暗部噪声、且与 v17 既有 QA 口径不一致。所有亮度数值均为此口径。
"""

import json
import os
import struct
import sys
import zlib

import numpy as np

VERSION = "V1.1"

# ============================================================ 路径（集中在此改）
# 需要临时指向别的工程目录时，可用命令行 --proj=D:\path\to\proj 覆盖，不必改文件。
def _arg_value(flag):
    for a in sys.argv[1:]:
        if a.startswith(flag + "="):
            return a.split("=", 1)[1].strip('"').strip("'")
    return None


PROJ = _arg_value("--proj") or \
    r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"

V17_DIR = os.path.join(PROJ, "frames_v17_16bit")   # 自测素材 + 掩码来源
V17_MASK_FRAME = "shell_24.png"                    # 全开帧（90°）→ 算珍珠掩码
V17_PATTERN = "shell_%02d.png"                     # v17 文件名模板（25 帧）

V18_ROOT = os.path.join(PROJ, "frames_v18_blue")
A_DIR = os.path.join(V18_ROOT, "A_open")               # 25 帧 00..24
B_FULL_DIR = os.path.join(V18_ROOT, "B_breath_full")   # 32 帧 00..31
B_GLOW_DIR = os.path.join(V18_ROOT, "B_breath_glowonly")

RENDERS_DIR = os.path.join(PROJ, "renders")
MASK_OUT = os.path.join(RENDERS_DIR, "v18_pearl_mask.png")   # 掩码核对图
REPORT_OUT = os.path.join(PROJ, "frames_v18_blue_qa.json")

# ============================================================ 规格与阈值
EXPECT_W, EXPECT_H = 512, 512
EXPECT_BIT = 16
A_FRAMES = 25
B_FRAMES = 32

# 珍珠掩码 —— 口径（按 lead 2026-11-11 修正）：
#   主口径：取 B_breath_glowonly 的帧（贝壳不可见，珍珠是画面上唯一实心圆），
#           用 alpha > 0.9 的区域，向内腐蚀 8px 作为固定掩码。
#           好处：确定性、不受壳体制约、与 B 层量亮度完全同源。
#   兜底：v18 尚未产出时退回 v17 全开帧（L/饱和度判据），并在报告里明确标注。
MASK_ALPHA_MIN = 0.90            # glowonly 口径：alpha > 0.9
MASK_ERODE = 8                   # glowonly 口径：向内腐蚀 8px
# 以下三项仅用于 v17 兜底口径
MASK17_ALPHA_MIN = 200 / 255.0
MASK17_L_MIN = 0.65
MASK17_SAT_MAX = 0.25
MASK17_ERODE = 4

# 亮度曲线
MONO_TOL = 1e-6                  # 单调判定容差（归一化后）
JUMP_RATIO_MAX = 3.0             # 相邻帧差：最大值 / 中位数 的比值上限
SECOND_DIFF_SIGMA = 4.0          # 二阶差分异常尖峰：超过 k×MAD 判异常
FIRST_LAST_MAX = 0.02            # 首末帧亮度差 < 2%（末帧 i=31 对首帧 i=0）
# 谷值：任务书公式 level = 0.25 + 0.75*0.5*(1-cos(2πi/32))，谷 0.25 / 峰 1.0
VALLEY_MIN_RATIO = 0.15          # 硬下限：不许暗到几乎没有（任务书 15~25% 区间）
VALLEY_TARGET = 0.25             # 期望值：谷/峰 ≈ 0.25
VALLEY_MAX_RATIO = 0.40          # 硬上限：谷不许太亮（否则呼吸幅度几乎看不见）

# 星辉
STAR_HP_SIGMA = 10.0             # 背景高斯半径（去掉大尺度辉光）
STAR_RING_IN = 1.02              # 环带内边界 = R * 1.02
STAR_RING_OUT = 1.90             # 环带外边界 = R * 1.90
STAR_K_MAD = 2.5                 # 阈值 = 环带残差 median + k*MAD
STAR_MIN_AREA = 8                # （连通域口径遗留，峰值口径不再使用）
STAR_PEAK_WIN = 9                # 局部极大值窗口
STAR_CENTROID_R = 4              # 加权质心半径
STAR_DEDUPE_PX = 15              # 去重半径
STAR_MAX_COUNT = 12              # 最多保留几颗（按峰值强弱）
STAR_MATCH_PX = 12               # 跨帧匹配半径
STAR_DRIFT_MAX = 1.5             # 质心漂移上限（px）

# A 层包围盒
BBOX_ALPHA_MIN = 200 / 255.0     # 与 v17 QA 口径一致
BBOX_SPREAD_MAX = 1.0


# ============================================================ PNG 16bit 解码
# PIL 读 RGBA16 会静默降到 8bit（实测 max=255），所以自己解 PNG；IHDR 直读位深。
CHANNELS = {0: 1, 2: 3, 4: 2, 6: 4}


def png_ihdr(path):
    """只读文件头，返回真实 IHDR 字段（不经过任何库的猜测）。"""
    with open(path, "rb") as fh:
        data = fh.read(33)
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG: %s" % path)
    w, h, depth, ctype, comp, filt, inter = struct.unpack(">IIBBBBB", data[16:29])
    return {"width": w, "height": h, "bit_depth": depth, "color_type": ctype,
            "interlace": inter}


def read_png16(path):
    """返回 uint16 RGBA (H,W,4)。支持 color_type 0/2/4/6、非隔行、5 种行滤波。"""
    with open(path, "rb") as fh:
        data = fh.read()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG: %s" % path)
    pos = 8
    idat = b""
    w = h = depth = ctype = inter = None
    while pos < len(data):
        ln = struct.unpack(">I", data[pos:pos + 4])[0]
        typ = data[pos + 4:pos + 8]
        body = data[pos + 8:pos + 8 + ln]
        pos += 12 + ln
        if typ == b"IHDR":
            w, h, depth, ctype, _comp, _filt, inter = struct.unpack(">IIBBBBB", body[:13])
        elif typ == b"IDAT":
            idat += body
        elif typ == b"IEND":
            break
    if depth != 16:
        raise ValueError("expected 16-bit, got %d (%s)" % (depth, path))
    if inter != 0:
        raise ValueError("interlaced PNG not supported: %s" % path)
    ch = CHANNELS[ctype]
    raw = zlib.decompress(idat)
    bpp = ch * 2                     # bytes per pixel
    stride = w * bpp
    arr = np.frombuffer(raw, dtype=np.uint8).reshape(h, stride + 1)
    ftypes = arr[:, 0]
    lines = arr[:, 1:]
    out = np.zeros((h, stride), dtype=np.uint8)
    for y in range(h):
        ft = int(ftypes[y])
        line = lines[y]
        prev = out[y - 1] if y > 0 else np.zeros(stride, dtype=np.uint8)
        if ft == 0:
            cur = line
        elif ft == 1:                                    # Sub
            b = line.reshape(w, bpp).astype(np.uint16)
            cur = np.cumsum(b, axis=0, dtype=np.uint16).astype(np.uint8).reshape(stride)
        elif ft == 2:                                    # Up
            cur = (line.astype(np.uint16) + prev.astype(np.uint16)).astype(np.uint8)
        elif ft == 3:                                    # Average
            c = line.astype(np.int32)
            pv = prev.astype(np.int32)
            for i in range(stride):
                a = c[i - bpp] if i >= bpp else 0
                c[i] = (c[i] + ((a + pv[i]) >> 1)) & 0xFF
            cur = c.astype(np.uint8)
        elif ft == 4:                                    # Paeth
            c = line.astype(np.int32)
            pv = prev.astype(np.int32)
            for i in range(stride):
                a = c[i - bpp] if i >= bpp else 0
                b = pv[i]
                d = pv[i - bpp] if i >= bpp else 0
                p = a + b - d
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - d)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else d)
                c[i] = (c[i] + pr) & 0xFF
            cur = c.astype(np.uint8)
        else:
            raise ValueError("bad PNG filter %d in %s" % (ft, path))
        out[y] = cur
    px = out.reshape(h, w, ch * 2).view(">u2").astype(np.uint16)
    if ch == 4:
        return px
    rgba = np.zeros((h, w, 4), dtype=np.uint16)
    if ch == 1:
        rgba[..., 0] = rgba[..., 1] = rgba[..., 2] = px[..., 0]
        rgba[..., 3] = 65535
    elif ch == 2:
        rgba[..., 0] = rgba[..., 1] = rgba[..., 2] = px[..., 0]
        rgba[..., 3] = px[..., 1]
    elif ch == 3:
        rgba[..., :3] = px
        rgba[..., 3] = 65535
    return rgba


def load_rgba_f(path):
    """读 16bit PNG → float32 RGBA，值域 0..1。"""
    return read_png16(path).astype(np.float32) / 65535.0


# ============================================================ 图像工具
def lum709(rgb):
    """sRGB 编码域 Rec.709 亮度（口径见文件头说明）。"""
    return 0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2]


def sat(rgb):
    mx = rgb.max(axis=2)
    mn = rgb.min(axis=2)
    return np.where(mx > 1e-6, (mx - mn) / np.maximum(mx, 1e-6), 0.0)


def erode(mask, k):
    """4 邻域方形腐蚀 k 次（纯 numpy，无需 scipy）。"""
    out = mask.copy()
    for _ in range(k):
        e = out.copy()
        e[1:, :] &= out[:-1, :]
        e[:-1, :] &= out[1:, :]
        e[:, 1:] &= out[:, :-1]
        e[:, :-1] &= out[:, 1:]
        out = e
    return out


def _label_components(mask):
    """8 邻域连通域标记，返回 (labels, [(area, cx, cy), ...])。"""
    h, w = mask.shape
    lab = np.full((h, w), -1, dtype=np.int32)
    comps = []
    ys, xs = np.where(mask)
    cur = 0
    for y0, x0 in zip(ys, xs):
        if lab[y0, x0] != -1:
            continue
        stack = [(y0, x0)]
        lab[y0, x0] = cur
        n = 0
        sx = sy = 0
        while stack:
            y, x = stack.pop()
            n += 1
            sx += x
            sy += y
            for dy in (-1, 0, 1):
                yy = y + dy
                if yy < 0 or yy >= h:
                    continue
                for dx in (-1, 0, 1):
                    xx = x + dx
                    if 0 <= xx < w and lab[yy, xx] == -1 and mask[yy, xx]:
                        lab[yy, xx] = cur
                        stack.append((yy, xx))
        comps.append((n, sx / n, sy / n))
        cur += 1
    return lab, comps


def largest_component(mask):
    lab, comps = _label_components(mask)
    if not comps:
        return np.zeros_like(mask)
    i = int(np.argmax([c[0] for c in comps]))
    return lab == i


def gauss_blur(img, sigma):
    """可分离高斯模糊（reflect 边界），纯 numpy。"""
    r = max(1, int(round(sigma * 3)))
    k = np.arange(-r, r + 1, dtype=np.float32)
    k = np.exp(-k * k / (2.0 * sigma * sigma))
    k /= k.sum()
    p = np.pad(img, ((r, r), (r, r)), mode="reflect")
    t = np.apply_along_axis(lambda m: np.convolve(m, k, "same"), 1, p)
    t = np.apply_along_axis(lambda m: np.convolve(m, k, "same"), 0, t)
    return t[r:-r, r:-r]


def list_frames(folder, count, pattern="%02d.png"):
    """返回存在的帧路径列表 [(idx, path)]；目录不存在回 (None, [])，缺帧只记录不崩。

    pattern 决定文件名模板：v18 是 "00.png"，v17 是 "shell_00.png"。
    """
    if not os.path.isdir(folder):
        return None, []
    found = []
    missing = []
    for i in range(count):
        p = os.path.join(folder, pattern % i)
        if os.path.isfile(p):
            found.append((i, p))
        else:
            missing.append(i)
    return found, missing


def bbox_of(alpha_mask):
    ys, xs = np.where(alpha_mask)
    if len(xs) == 0:
        return None
    return int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())


def anchors_of(alpha_mask):
    bb = bbox_of(alpha_mask)
    if bb is None:
        return None
    x0, y0, x1, y1 = bb
    return {"left": x0, "right": x1, "top": y0, "bottom": y1,
            "centre_x": (x0 + x1) / 2.0, "centre_y": (y0 + y1) / 2.0,
            "bbox": bb, "area": int(alpha_mask.sum())}


def smoothstep(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3.0 - 2.0 * t)


def theta_of(i, n):
    """v17 开合角公式 theta = 90 * smoothstep(i/(n-1))。"""
    if n <= 1:
        return 0.0
    return 90.0 * smoothstep(i / float(n - 1))


# ============================================================ 1. 位深检查
def check_bit_depth(frames, label, limit=None):
    rows = []
    bad = []
    for idx, path in frames:
        if limit is not None and idx >= limit:
            break
        ih = png_ihdr(path)
        rows.append({"frame": idx, "width": ih["width"], "height": ih["height"],
                     "bit_depth": ih["bit_depth"], "color_type": ih["color_type"]})
        if ih["bit_depth"] != EXPECT_BIT:
            bad.append(idx)
    res = {
        "checked": len(rows),
        "bit_depth_set": sorted({r["bit_depth"] for r in rows}),
        "color_type_set": sorted({r["color_type"] for r in rows}),
        "size_set": sorted({(r["width"], r["height"]) for r in rows}),
        "pass": (len(bad) == 0 and len(rows) > 0),
        "status": ("PASS" if (len(bad) == 0 and len(rows) > 0)
                   else ("WRONG_BIT_DEPTH" if bad else "INCOMPLETE")),
        "bad_frames": bad,
        "source": "直读 PNG IHDR（非 PIL 推断）",
        "sample": rows[:3],
    }
    return res


# ============================================================ 2. 珍珠掩码
def build_pearl_mask_v18(prefer_idx=0):
    """主口径：从 B_breath_glowonly 取珍珠掩码（贝壳不可见，珍珠是唯一实心圆）。

    alpha > 0.9 → 最大连通域 → 向内腐蚀 8px。
    返回 (mask, info) ；glowonly 不可用时返回 (None, info) 让上层退回兜底口径。
    """
    if not os.path.isdir(B_GLOW_DIR):
        return None, {"status": "GLOWONLY_DIR_MISSING", "dir": B_GLOW_DIR}
    # 优先用指定帧，缺了就用目录里编号最小的那帧（保证确定性：永远取最小可用帧号）
    cand = []
    for i in range(B_FRAMES):
        p = os.path.join(B_GLOW_DIR, "%02d.png" % i)
        if os.path.isfile(p):
            cand.append((i, p))
    if not cand:
        return None, {"status": "GLOWONLY_EMPTY", "dir": B_GLOW_DIR}
    pick = dict(cand).get(prefer_idx)
    if pick is None:
        pick = cand[0][1]
    idx = int(os.path.basename(pick)[:2])

    a = load_rgba_f(pick)
    al = a[..., 3]
    seed = al > MASK_ALPHA_MIN
    core = largest_component(seed)
    mask = erode(core, MASK_ERODE)
    if int(mask.sum()) < 200:
        return None, {"status": "MASK_TOO_SMALL", "frame": pick,
                      "mask_px": int(mask.sum())}
    info = {
        "status": "OK",
        "basis": "B_breath_glowonly",
        "source_frame": pick,
        "source_frame_index": idx,
        "seed_px": int(seed.sum()),
        "largest_component_px": int(core.sum()),
        "mask_px": int(mask.sum()),
        "mask_coverage_pct": round(100.0 * mask.sum() / (a.shape[0] * a.shape[1]), 3),
        "criterion": "alpha>%.2f → 最大连通域 → 腐蚀 %d px" % (MASK_ALPHA_MIN, MASK_ERODE),
        "bbox": bbox_of(mask),
    }
    return mask, info


def build_pearl_mask_v17():
    """兜底口径：v18 尚未产出时，从 v17 全开帧推（L/饱和度区分珍珠与壳）。"""
    path = os.path.join(V17_DIR, V17_MASK_FRAME)
    if not os.path.isfile(path):
        return None, {"status": "V17_MASK_FRAME_MISSING", "path": path}
    a = load_rgba_f(path)
    rgb = a[..., :3]
    al = a[..., 3]
    L = lum709(rgb)
    s = sat(rgb)
    seed = (al > MASK17_ALPHA_MIN) & (L > MASK17_L_MIN) & (s < MASK17_SAT_MAX)
    core = largest_component(seed)
    mask = erode(core, MASK17_ERODE)
    info = {
        "status": "FALLBACK_V17",
        "basis": "v17 shell_24 (兜底口径)",
        "source_frame": path,
        "seed_px": int(seed.sum()),
        "largest_component_px": int(core.sum()),
        "mask_px": int(mask.sum()),
        "mask_coverage_pct": round(100.0 * mask.sum() / (a.shape[0] * a.shape[1]), 3),
        "criterion": "alpha>%d/255 且 L>%.2f 且 sat<%.2f → 最大连通域 → 腐蚀 %d px"
                     % (int(MASK17_ALPHA_MIN * 255), MASK17_L_MIN,
                        MASK17_SAT_MAX, MASK17_ERODE),
        "bbox": bbox_of(mask),
        "warning": "v18 的 B_breath_glowonly 不可用，本掩码来自 v17；"
                   "等 v18 产出后重跑会切回主口径",
    }
    return mask, info


def build_pearl_mask():
    """取珍珠掩码：优先 v18 glowonly 主口径，失败退回 v17 兜底口径。

    返回 (mask, info, base_frame_array)。
    """
    mask, info = build_pearl_mask_v18()
    if mask is not None:
        base = load_rgba_f(info["source_frame"]) if os.path.isfile(info["source_frame"]) else None
        return mask, info, base
    f_mask, f_info = build_pearl_mask_v17()
    info["primary_failed"] = info.get("status")
    if f_mask is None:
        return None, info, None
    f_info["primary_failed_reason"] = info
    return f_mask, f_info, load_rgba_f(f_info["source_frame"])


def save_mask_png(mask):
    """掩码可视化：白=掩码，深灰=非掩码（8bit，仅供人核对）。"""
    from PIL import Image
    vis = np.where(mask, 255, 45).astype(np.uint8)
    os.makedirs(RENDERS_DIR, exist_ok=True)
    Image.fromarray(vis, "L").save(MASK_OUT)
    return MASK_OUT


# ============================================================ 3. 亮度曲线
def expected_level(i, n):
    """任务书规定的亮度系数：level = 0.25 + 0.75*0.5*(1-cos(2πi/n))。

    i=0 → 0.25（最暗）、i=n/2 → 1.0（最亮）、i=n-1 → ≈0.2534（回到最暗）。
    注意：是 i/n 而不是 i/(n-1)，所以末帧 level 略高于首帧（这正是循环无缝的来源）。
    """
    return 0.25 + 0.75 * 0.5 * (1.0 - np.cos(2.0 * np.pi * i / float(n)))


def curve_analysis(values, base_value=None, levels=None):
    """亮度曲线判据。values 为逐帧珍珠区平均亮度（原始口径）。

    (a) 单调上升到峰值再单调下降
    (b) 无突跳：相邻帧差最大值/中位数比值 + 二阶差分尖峰
    (c) 首末帧差 < 2%：末帧 i=N-1 对首帧 i=0（两者 level 应几乎相同）
    (d) 谷值：以「拟合基底」为 0 点算 谷/峰，期望 ≈ 0.25（任务书 level 谷 0.25 / 峰 1.0）

    (d) 的口径说明（这条容易做错）：
      辉光近似线性叠加 → L_i = L0 + k*level_i，其中 L0 是「零辉光」基底。
      谷/峰要按增量算才有物理意义：(L_min - L0) / (L_max - L0) ≈ 0.25。
      L0 不能直接用「最小值」代（那样谷值恒为 0），也不能用 v17 素材（A/B 层口径不同）。
      做法：用已知的 level_i 对 L_i 做最小二乘线性拟合，取截距 c0（level=0 处的亮度）
      作为 L0。若实际渲染的 level 曲线与任务书不符（比如做成 0→1），拟合残差会变大、
      且 (L_min-c0)/(L_max-c0) 会明显偏离 0.25 —— 这正是这条判据的诊断价值。
    """
    v = np.asarray(values, dtype=np.float64)
    n = len(v)
    rng = float(v.max() - v.min())
    if rng <= 1e-9:
        rng = 1e-9
    nv = (v - v.min()) / rng                     # 仅用于看形状（a/b/c）

    peak_i = int(np.argmax(nv))
    peak_val = float(nv[peak_i])

    # (a) 单调性
    up = np.diff(nv[:peak_i + 1])
    dn = np.diff(nv[peak_i:])
    up_bad = int(np.sum(up < -MONO_TOL))
    dn_bad = int(np.sum(dn > MONO_TOL))
    mono_pass = (up_bad == 0 and dn_bad == 0)

    # (b) 突跳
    d1 = np.diff(nv)
    ad1 = np.abs(d1)
    med = float(np.median(ad1)) if len(ad1) else 0.0
    d1_max = float(ad1.max()) if len(ad1) else 0.0
    jump_ratio = (d1_max / med) if med > 1e-12 else float("inf")
    d2 = np.diff(nv, n=2) if n >= 3 else np.array([])
    d2_med = float(np.median(np.abs(d2))) if len(d2) else 0.0
    d2_mad = float(np.median(np.abs(np.abs(d2) - d2_med))) * 1.4826 if len(d2) else 0.0
    d2_max = float(np.abs(d2).max()) if len(d2) else 0.0
    d2_sigma = (np.abs(d2).max() / max(d2_med, 1e-12)) if len(d2) and d2_med > 1e-12 else 0.0
    spikes = [int(i + 1) for i in range(len(d2))
              if np.abs(d2[i]) > d2_med + SECOND_DIFF_SIGMA * max(d2_mad, 1e-9)]
    jump_ok = (jump_ratio <= JUMP_RATIO_MAX) and (len(spikes) == 0)

    # (c) 首末差：末帧 i=N-1 对首帧 i=0
    first_last_rel = abs(float(nv[-1]) - float(nv[0]))
    c_pass = first_last_rel < FIRST_LAST_MAX

    # (d) 谷值：对已知 level 做线性拟合，截距 = 零辉光基底
    if levels is None:
        levels = np.array([expected_level(i, n) for i in range(n)], dtype=np.float64)
    else:
        levels = np.asarray(levels, dtype=np.float64)
    if len(levels) != n:
        raise ValueError("levels 长度与亮度数组不一致")
    A = np.vstack([np.ones(n), levels]).T
    coef, *_ = np.linalg.lstsq(A, v, rcond=None)
    c0, k = float(coef[0]), float(coef[1])
    fit = A @ coef
    fit_resid = v - fit
    fit_rmse = float(np.sqrt(np.mean(fit_resid ** 2)))
    fit_r2 = 1.0 - float(np.sum(fit_resid ** 2) / np.sum((v - v.mean()) ** 2)) \
        if np.sum((v - v.mean()) ** 2) > 1e-18 else 0.0

    span = float(v.max() - c0)
    valley_ratio = ((float(v.min()) - c0) / span) if abs(span) > 1e-12 else float("nan")
    d_pass = bool((not np.isnan(valley_ratio))
                  and VALLEY_MIN_RATIO <= valley_ratio <= VALLEY_MAX_RATIO)
    # 反向重建 level：把实测亮度反投影回 level 轴，看是否复现任务书公式
    level_rec = (v - c0) / k if abs(k) > 1e-12 else np.full(n, np.nan)
    level_err = np.abs(level_rec - levels) if abs(k) > 1e-12 else np.full(n, np.nan)
    level_max_err = float(np.nanmax(level_err)) if np.any(~np.isnan(level_err)) else None

    return {
        "frames": n,
        "raw_mean_lum": [round(float(x), 6) for x in v],
        "normalised_0_1": [round(float(x), 6) for x in nv],
        "peak_frame": peak_i,
        "peak_normalised": round(peak_val, 6),
        "dynamic_range_raw": round(rng, 6),
        "a_monotonic": {
            "pass": bool(mono_pass),
            "rising_violations": up_bad,
            "falling_violations": dn_bad,
            "note": "归一化后逐帧差分；上升段不得出现负步、下降段不得出现正步",
        },
        "b_no_jump": {
            "pass": bool(jump_ok),
            "d1_max": round(d1_max, 6),
            "d1_median": round(med, 6),
            "d1_max_over_median": round(jump_ratio, 3),
            "d1_max_over_median_limit": JUMP_RATIO_MAX,
            "d2_max_abs": round(d2_max, 6),
            "d2_max_over_median": round(d2_sigma, 3),
            "d2_spike_frames": spikes,
            "note": "二阶差分超过 median+%.1f*MAD 记为异常尖峰" % SECOND_DIFF_SIGMA,
        },
        "c_first_last": {
            "pass": bool(c_pass),
            "compared": "末帧 i=%d 对 首帧 i=0" % (n - 1),
            "abs_diff_normalised": round(first_last_rel, 6),
            "first_normalised": round(float(nv[0]), 6),
            "last_normalised": round(float(nv[-1]), 6),
            "limit": FIRST_LAST_MAX,
            "expected_level_first": round(float(levels[0]), 5),
            "expected_level_last": round(float(levels[-1]), 5),
        },
        "d_valley": {
            "pass": bool(d_pass),
            "valley_ratio": (round(valley_ratio, 4) if not np.isnan(valley_ratio) else None),
            "target": VALLEY_TARGET,
            "accepted_range": [VALLEY_MIN_RATIO, VALLEY_MAX_RATIO],
            "fit_baseline_c0": round(c0, 6),
            "fit_slope_k": round(k, 6),
            "fit_rmse": round(fit_rmse, 8),
            "fit_r2": round(fit_r2, 6),
            "level_reconstructed_max_abs_err": (round(level_max_err, 5)
                                                if level_max_err is not None else None),
            "basis": ("对已知 level 做最小二乘线性拟合，截距 c0 当零辉光基底；"
                      "谷/峰 = (Lmin-c0)/(Lmax-c0)，期望 ≈0.25"),
            "note": "拟合 R² 偏低或反投影 level 误差大 ⇒ 实际 level 曲线与任务书公式不符",
        },
        "human_hint": ("形状看 a/b：a 不过=有回折，b 不过=有突跳；"
                       "d 看 valley_ratio 是否落在 25% 附近（任务书 level 谷 0.25/峰 1.0）"),
    }


# ============================================================ 4. 星辉
def detect_stars(L, alpha, ring_mask, hpsigma=STAR_HP_SIGMA):
    """环带内高频残差找亮点。

    返回 [(cx, cy, peak_residual)]，按峰值降序。

    做法：L - gauss_blur(L, hpsigma) 得到高频残差 → 环带内 median+k*MAD 阈值 →
    9x9 局部极大值 → 按峰值强弱去重 → 每个峰值在 ±4px 内做「残差强度加权质心」。

    用峰值 + 加权质心而不是「连通域质心」：连通域在噪声桥接时会把两个亮点
    糊成一个、质心乱跳（实测合成场上漂移 5.5px）；峰值定位配合局部加权质心
    在同样数据上漂移 <0.01px，这才是「位置固定、只变亮度」该有的判据精度。
    """
    res = L - gauss_blur(L, hpsigma)
    ri = ring_mask
    if ri.sum() == 0:
        return []
    vals = res[ri]
    med = float(np.median(vals))
    mad = float(np.median(np.abs(vals - med))) * 1.4826
    th = med + STAR_K_MAD * max(mad, 1e-6)
    cand = ri & (res > th)
    if not cand.any():
        return []

    # 9x9 局部极大值
    from numpy.lib.stride_tricks import sliding_window_view
    win = STAR_PEAK_WIN
    filled = np.where(cand, res, -1e9)
    pad = np.pad(filled, win // 2, mode="constant", constant_values=-1e9)
    mx = sliding_window_view(pad, (win, win)).max(axis=(2, 3))
    peaks = cand & (filled >= mx - 1e-9)
    pys, pxs = np.where(peaks)
    if len(pys) == 0:
        return []
    order = np.argsort(-res[pys, pxs])

    h, w = L.shape
    picked = []
    for i in order:
        y, x = int(pys[i]), int(pxs[i])
        if any((x - p[0]) ** 2 + (y - p[1]) ** 2 < STAR_DEDUPE_PX ** 2 for p in picked):
            continue
        r0 = STAR_CENTROID_R
        y0, y1 = max(0, y - r0), min(h, y + r0 + 1)
        x0, x1 = max(0, x - r0), min(w, x + r0 + 1)
        sub = np.maximum(res[y0:y1, x0:x1], 0.0)
        tot = float(sub.sum())
        if tot > 1e-9:
            sy, sx = np.mgrid[y0:y1, x0:x1]
            cy = float((sub * sy).sum() / tot)
            cx = float((sub * sx).sum() / tot)
        else:
            cx, cy = float(x), float(y)
        picked.append((cx, cy, float(res[y, x])))
        if len(picked) >= STAR_MAX_COUNT:
            break
    return picked


def analyse_stars(paths, mask, pearl_centroid, pearl_R):
    """逐帧检测星辉 → 跨帧跟踪 → 质心漂移。"""
    h, w = mask.shape
    yy, xx = np.mgrid[0:h, 0:w]
    cx, cy = pearl_centroid
    dist = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
    ring = (dist > pearl_R * STAR_RING_IN) & (dist < pearl_R * STAR_RING_OUT)

    per_frame = []
    for idx, path in paths:
        a = load_rgba_f(path)
        L = lum709(a[..., :3])
        al = a[..., 3]
        ring_i = ring & (al > 0.5)
        stars = detect_stars(L, al, ring_i)
        per_frame.append({"frame": idx, "count": len(stars),
                          "stars": [(round(s[0], 2), round(s[1], 2),
                                     round(s[2], 4)) for s in stars]})

    if not per_frame:
        return {"pass": None, "reason": "no frames"}

    # 选星辉最多（并列取亮度最大的后帧）的一帧做参考
    ref_i = max(range(len(per_frame)), key=lambda i: (per_frame[i]["count"], i))
    ref = per_frame[ref_i]["stars"]
    if not ref:
        return {"pass": False,
                "reason": "参考帧未检出任何星辉亮点（可能是辉光太淡/星辉被贝壳完全挡住）",
                "per_frame_counts": [f["count"] for f in per_frame]}

    tracks = []
    for si, s in enumerate(ref):
        rx, ry = s[0], s[1]
        pos = []
        missing = []
        for f in per_frame:
            best = None
            bestd = 1e18
            for st in f["stars"]:
                d = (st[0] - rx) ** 2 + (st[1] - ry) ** 2
                if d < bestd:
                    bestd = d
                    best = st
            if best is not None and bestd <= STAR_MATCH_PX ** 2:
                pos.append({"frame": f["frame"], "x": round(best[0], 2),
                            "y": round(best[1], 2),
                            "dx": round(best[0] - rx, 3),
                            "dy": round(best[1] - ry, 3)})
            else:
                missing.append(f["frame"])
        if pos:
            dxs = np.array([p["dx"] for p in pos])
            dys = np.array([p["dy"] for p in pos])
            drift = np.sqrt(dxs ** 2 + dys ** 2)
            tracks.append({
                "star": si,
                "ref_xy": [round(rx, 2), round(ry, 2)],
                "matched_frames": len(pos),
                "missing_frames": missing,
                "max_drift_px": round(float(drift.max()), 3),
                "mean_drift_px": round(float(drift.mean()), 3),
                "std_x": round(float(dxs.std()), 3),
                "std_y": round(float(dys.std()), 3),
                "positions": pos,
            })

    drift_max = max(t["max_drift_px"] for t in tracks) if tracks else None
    ok = drift_max is not None and drift_max < STAR_DRIFT_MAX
    return {
        "pass": bool(ok),
        "reference_frame": per_frame[ref_i]["frame"],
        "reference_star_count": len(ref),
        "tracked_stars": len(tracks),
        "drift_limit_px": STAR_DRIFT_MAX,
        "max_drift_px": drift_max,
        "star_tracks": tracks,
        "per_frame_counts": [f["count"] for f in per_frame],
        "detector": {
            "highpass_sigma_px": STAR_HP_SIGMA,
            "ring": "R*%.2f ~ R*%.2f" % (STAR_RING_IN, STAR_RING_OUT),
            "threshold": "median + %.1f*MAD of ring residual" % STAR_K_MAD,
            "peak_window_px": STAR_PEAK_WIN,
            "centroid_radius_px": STAR_CENTROID_R,
            "pearl_R_px": round(pearl_R, 2),
        },
        "note": "任务书只允许亮度变化 → 质心漂移应≈0；漂移大说明星辉位置在逐帧抖动。"
                "本项在 B_breath_full 上测（贝壳遮挡下的真实观感）。",
    }


# ============================================================ 5. 杂项
def check_misc(frames, label):
    h_ = w_ = None
    transparent = []
    anchors = []
    for idx, path in frames:
        ih = png_ihdr(path)
        if h_ is None:
            h_, w_ = ih["height"], ih["width"]
        a = load_rgba_f(path)
        al = a[..., 3]
        if float(al.max()) <= 1e-6:
            transparent.append(idx)
        an = anchors_of(al > BBOX_ALPHA_MIN)
        if an is not None:
            an["frame"] = idx
            anchors.append(an)
    size_ok = all(png_ihdr(p)["width"] == EXPECT_W and png_ihdr(p)["height"] == EXPECT_H
                  for _, p in frames) if frames else False
    spread = {}
    if anchors:
        spread = {
            "left": int(max(a["left"] for a in anchors) - min(a["left"] for a in anchors)),
            "right": int(max(a["right"] for a in anchors) - min(a["right"] for a in anchors)),
            "top": int(max(a["top"] for a in anchors) - min(a["top"] for a in anchors)),
            "bottom": int(max(a["bottom"] for a in anchors) - min(a["bottom"] for a in anchors)),
            "centre_x": round(max(a["centre_x"] for a in anchors)
                              - min(a["centre_x"] for a in anchors), 2),
            "centre_y": round(max(a["centre_y"] for a in anchors)
                              - min(a["centre_y"] for a in anchors), 2),
        }
    anchor_ok = bool(spread) and max(spread["left"], spread["right"],
                                     spread["centre_x"]) <= BBOX_SPREAD_MAX
    return {
        "frames": len(frames),
        "size_pass": bool(size_ok),
        "expected_size": [EXPECT_W, EXPECT_H],
        "alpha_bbox_all_transparent_frames": transparent,
        "alpha_no_blackout_pass": len(transparent) == 0,
        "bbox_anchor_spread_px": spread,
        "bbox_anchor_limit_px": BBOX_SPREAD_MAX,
        "bbox_anchor_pass": anchor_ok,
        "first_frame_bbox": (anchors[0]["bbox"] if anchors else None),
        "last_frame_bbox": (anchors[-1]["bbox"] if anchors else None),
    }


# ============================================================ main
def main():
    report = {
        "version": "v18_qa " + VERSION,
        "generated_at": None,
        "python": sys.version.split()[0],
        "project": PROJ,
        "paths": {
            "v17": V17_DIR,
            "v18_root": V18_ROOT,
            "A_open": A_DIR,
            "B_breath_full": B_FULL_DIR,
            "B_breath_glowonly": B_GLOW_DIR,
            "mask_out": MASK_OUT,
        },
        "luminance_basis": "sRGB 编码域 Rec.709 加权：L = 0.2126R' + 0.7152G' + 0.0722B'（不做线性化）",
        "sections": {},
        "skipped": [],
    }
    import datetime
    report["generated_at"] = datetime.datetime.now().astimezone().isoformat(timespec="seconds")

    print("=" * 74)
    print("v18 状态辉光 QA  %s" % VERSION)
    print("=" * 74)

    # ---------- v17 自测（v17 素材仍作为检查代码本身的回归基准） ----------
    v17_frames, v17_missing = list_frames(V17_DIR, A_FRAMES, V17_PATTERN)
    if v17_frames is None:
        print("[SKIP] v17 素材目录不存在：%s" % V17_DIR)
        report["skipped"].append("v17_selftest")
    else:
        print("\n[0] v17 自测（验证检查代码本身，沿用 v17 已定稿数值）")
        bit = check_bit_depth(v17_frames, "v17")
        misc = check_misc(v17_frames, "v17")
        report["sections"]["0_v17_selftest"] = {
            "frames_found": len(v17_frames), "frames_missing": v17_missing,
            "bit_depth": bit, "misc": misc,
        }
        print("    位深: set=%s  color_type=%s  pass=%s (%d 帧)"
              % (bit["bit_depth_set"], bit["color_type_set"], bit["pass"], bit["checked"]))
        print("    尺寸: %s  pass=%s" % (bit["size_set"], misc["size_pass"]))
        sp = misc["bbox_anchor_spread_px"]
        print("    包围盒锚点 spread: left=%s right=%s top=%s bottom=%s centre_x=%s"
              % (sp.get("left"), sp.get("right"), sp.get("top"), sp.get("bottom"), sp.get("centre_x")))
        print("    透明背景: 全透明帧=%s  pass=%s"
              % (misc["alpha_bbox_all_transparent_frames"], misc["alpha_no_blackout_pass"]))

    # ---------- 珍珠掩码（主口径：v18 glowonly；兜底：v17） ----------
    print("\n[0b] 珍珠掩码")
    mask, pearl_info, base_frame = build_pearl_mask()
    if mask is None:
        print("    FAIL：无法构建珍珠掩码（v18 glowonly 与 v17 兜底都不可用）")
        report["sections"]["mask"] = {"status": "FAIL", "detail": pearl_info}
    else:
        mask_path = save_mask_png(mask)
        pearl_info["mask_png"] = mask_path
        if base_frame is not None:
            pearl_info["base_pearl_mean_lum"] = round(
                float(lum709(base_frame[..., :3])[mask].mean()), 6)
        report["sections"]["mask"] = pearl_info
        print("    口径: %s" % pearl_info.get("basis"))
        if pearl_info.get("basis") == "B_breath_glowonly":
            print("    源帧: f%02d  seed=%d px → 腐蚀 %dpx → 掩码 %d px (%.2f%%)  bbox=%s"
                  % (pearl_info.get("source_frame_index", -1), pearl_info["seed_px"],
                     MASK_ERODE, pearl_info["mask_px"], pearl_info["mask_coverage_pct"],
                     pearl_info["bbox"]))
        else:
            print("    源帧: %s  seed=%d px → 腐蚀 %dpx → 掩码 %d px (%.2f%%)  bbox=%s"
                  % (os.path.basename(pearl_info["source_frame"]), pearl_info["seed_px"],
                     MASK17_ERODE, pearl_info["mask_px"], pearl_info["mask_coverage_pct"],
                     pearl_info["bbox"]))
            print("    ⚠ 主口径不可用（%s），当前为 v17 兜底掩码；v18 产出后重跑会切回主口径"
                  % pearl_info.get("primary_failed_reason", {}).get("status", "?"))
        print("    掩码图: %s" % mask_path)

    # ---------- v18 ----------
    have_v18 = os.path.isdir(V18_ROOT)
    if not have_v18:
        print("\n[SKIP] v18 目录尚不存在：%s" % V18_ROOT)
        for sec in ("1_bit_depth", "2_brightness_curve", "3_curve_criteria",
                    "4_star_stability", "5_misc"):
            report["skipped"].append(sec)
        report["summary"] = {
            "v18_present": False,
            "verdict": "SKIP：v18 产物未就绪，仅完成 v17 自测与掩码构建",
            "selftest": "见 sections.0_v17_selftest",
        }
    else:
        # 1. 位深
        print("\n[1] v18 位深（IHDR 直读）")
        a_frames, a_missing = list_frames(A_DIR, A_FRAMES)
        b_frames, b_missing = list_frames(B_FULL_DIR, B_FRAMES)
        g_frames, g_missing = list_frames(B_GLOW_DIR, B_FRAMES)
        bd = {}
        for tag, fr, miss in (("A_open", a_frames, a_missing),
                              ("B_breath_full", b_frames, b_missing),
                              ("B_breath_glowonly", g_frames, g_missing)):
            if fr is None:
                print("    %-20s SKIP（目录不存在）" % tag)
                bd[tag] = {"skip": True, "reason": "dir missing"}
                report["skipped"].append("1_bit_depth." + tag)
                continue
            r = check_bit_depth(fr, tag)
            r["frames_missing"] = miss
            r["complete"] = len(miss) == 0
            bd[tag] = r
            total = r["checked"] + len(miss)
            print("    %-20s %d/%d 帧  depth=%s  ctype=%s  size=%s  %s"
                  % (tag, r["checked"], total, r["bit_depth_set"],
                     r["color_type_set"], r["size_set"], r["status"]))
            if miss:
                print("      缺失帧 %d 个: %s" % (len(miss), miss[:12]))
        report["sections"]["1_bit_depth"] = bd

        # 2/3. 亮度曲线（需要掩码）
        if mask is not None and b_frames:
            b_full_complete = (len(b_missing) == 0)
            print("\n[2] B_breath_full 珍珠区平均亮度（固定掩码 %d px，源=%s）"
                  % (int(mask.sum()), pearl_info.get("basis")))
            vals = []
            for idx, path in b_frames:
                a = load_rgba_f(path)
                vals.append(float(lum709(a[..., :3])[mask].mean()))
                print("    f%02d  mean_L=%.5f" % (idx, vals[-1]))
            # level 按「实际拿到的帧号」给，缺帧时也能对得上
            levels = np.array([expected_level(i, B_FRAMES) for i, _ in b_frames],
                              dtype=np.float64)
            curve = curve_analysis(vals, levels=levels)
            # 帧不齐时曲线形态天然不成立（缺帧会造成假突跳/假回折），标 provisional 不参与判定
            curve["provisional"] = not b_full_complete
            curve["frames_missing"] = b_missing
            curve["levels_used"] = [round(float(x), 5) for x in levels]
            report["sections"]["2_brightness_curve"] = curve
            report["sections"]["3_curve_criteria"] = {
                k: curve[k] for k in ("a_monotonic", "b_no_jump", "c_first_last", "d_valley")
            }
            if not b_full_complete:
                report["sections"]["3_curve_criteria"]["provisional"] = True
                report["sections"]["3_curve_criteria"]["note"] = (
                    "B 层只渲染了 %d/%d 帧，缺帧会让曲线判据失真；"
                    "以下数值仅供参考，等渲染跑完重跑本脚本才是有效结论"
                    % (len(b_frames), B_FRAMES))
            nv = curve["normalised_0_1"]
            if curve["provisional"]:
                print("    ⚠ 暂定值：B 层只有 %d/%d 帧，缺帧会让曲线/突跳判据失真"
                      % (len(b_frames), B_FRAMES))
            print("    归一化: " + " ".join("%.3f" % x for x in nv))
            print("    峰值帧=%d  动态范围=%.5f" % (curve["peak_frame"], curve["dynamic_range_raw"]))
            print("    (a) 单调  pass=%s  上升异常=%d 下降异常=%d"
                  % (curve["a_monotonic"]["pass"], curve["a_monotonic"]["rising_violations"],
                     curve["a_monotonic"]["falling_violations"]))
            print("    (b) 无突跳 pass=%s  d1max/d1med=%.2f (限 %.1f)  二阶尖峰=%s"
                  % (curve["b_no_jump"]["pass"], curve["b_no_jump"]["d1_max_over_median"],
                     JUMP_RATIO_MAX, curve["b_no_jump"]["d2_spike_frames"]))
            print("    (c) 首末差 pass=%s  |Δ|=%.4f (限 %.2f)  [%s]"
                  % (curve["c_first_last"]["pass"], curve["c_first_last"]["abs_diff_normalised"],
                     FIRST_LAST_MAX, curve["c_first_last"]["compared"]))
            dv = curve["d_valley"]
            print("    (d) 谷值   pass=%s  谷/峰=%s (目标 %.2f, 接受 %.2f~%.2f)  "
                  "拟合基底c0=%.5f R²=%.4f"
                  % (dv["pass"], dv["valley_ratio"], VALLEY_TARGET,
                     VALLEY_MIN_RATIO, VALLEY_MAX_RATIO, dv["fit_baseline_c0"],
                     dv["fit_r2"]))
            if dv.get("level_reconstructed_max_abs_err") is not None:
                print("        反投影 level 最大偏差=%.4f（大 ⇒ 实际 level 曲线与任务书公式不符）"
                      % dv["level_reconstructed_max_abs_err"])
        else:
            for sec in ("2_brightness_curve", "3_curve_criteria"):
                report["skipped"].append(sec)
            print("\n[SKIP] 亮度曲线：掩码或 B_breath_full 缺失")

        # 4. 星辉（只在 B 层验：A_open 不带星辉，按 lead 2026-11-11 口径修正）
        if mask is not None and b_frames:
            print("\n[3] 星辉稳定性（B_breath_full；环带 R*%.2f~%.2f）"
                  % (STAR_RING_IN, STAR_RING_OUT))
            print("    注：A_open 按约定不含星辉，本项不对 A 层做")
            ys, xs = np.where(mask)
            pcx, pcy = float(xs.mean()), float(ys.mean())
            pR = float(np.sqrt(mask.sum() / np.pi))
            star = analyse_stars(b_frames, mask, (pcx, pcy), pR)
            star["provisional"] = not b_full_complete
            star["frames_missing"] = b_missing
            star["layer"] = "B_breath_full"
            report["sections"]["4_star_stability"] = star
            print("    珍珠: 质心=(%.1f,%.1f)  R_eq=%.2f px" % (pcx, pcy, pR))
            print("    参考帧=%s  检出=%s" % (star.get("reference_frame"),
                                             star.get("reference_star_count")))
            print("    逐帧星数: %s" % star.get("per_frame_counts"))
            if star.get("pass") is not None:
                print("    最大质心漂移=%.3f px (限 %.1f)  pass=%s"
                      % (star["max_drift_px"], STAR_DRIFT_MAX, star["pass"]))
                for t in star["star_tracks"]:
                    print("      star#%d ref=(%.1f,%.1f) 命中%d帧 缺失=%s max漂移=%.2fpx"
                          % (t["star"], t["ref_xy"][0], t["ref_xy"][1], t["matched_frames"],
                             (t["missing_frames"][:6] or "-"), t["max_drift_px"]))
            else:
                print("    FAIL/NA: %s" % star.get("reason"))
        else:
            report["skipped"].append("4_star_stability")
            print("\n[SKIP] 星辉：掩码或 B_breath_full 缺失")

        # 5. 杂项
        print("\n[4] 杂项（尺寸/透明帧/A 层锚点）")
        misc_v18 = {}
        for tag, fr in (("A_open", a_frames), ("B_breath_full", b_frames),
                        ("B_breath_glowonly", g_frames)):
            if fr is None:
                misc_v18[tag] = {"skip": True}
                print("    %-20s SKIP" % tag)
                continue
            r = check_misc(fr, tag)
            misc_v18[tag] = r
            sp = r["bbox_anchor_spread_px"]
            print("    %-20s 尺寸pass=%s 全透明帧=%s 锚点spread(left/right/cx)=%s/%s/%s pass=%s"
                  % (tag, r["size_pass"], r["alpha_bbox_all_transparent_frames"],
                     sp.get("left"), sp.get("right"), sp.get("centre_x"),
                     r["bbox_anchor_pass"]))
        report["sections"]["5_misc"] = misc_v18

        # 汇总（区分「产物未齐」与「检查不通过」），并整理成 README 表格
        rows = []          # (检查项, 实测值, 判定)
        verdicts = []
        incomplete = []

        bit_all = [r for r in (bd.get(t, {}) for t in
                               ("A_open", "B_breath_full", "B_breath_glowonly"))
                   if not r.get("skip")]
        for tag in ("A_open", "B_breath_full", "B_breath_glowonly"):
            r = bd.get(tag, {})
            if r.get("skip"):
                rows.append(("位深 %s" % tag, "目录不存在", "SKIP"))
                continue
            total = r["checked"] + len(r["frames_missing"])
            if r.get("status") == "WRONG_BIT_DEPTH":
                verdicts.append(("位深." + tag, False))
                rows.append(("位深 %s" % tag, "depth=%s（应为 16）" % r["bit_depth_set"], "FAIL"))
            elif not r.get("complete"):
                incomplete.append(tag)
                rows.append(("位深 %s" % tag,
                             "%d/%d 帧 depth=%s" % (r["checked"], total, r["bit_depth_set"]),
                             "INCOMPLETE"))
            else:
                verdicts.append(("位深." + tag, True))
                rows.append(("位深 %s" % tag,
                             "%d/%d 帧 depth=%s ctype=%s" % (r["checked"], total,
                                                             r["bit_depth_set"],
                                                             r["color_type_set"]), "PASS"))

        # 掩码
        if mask is not None:
            rows.append(("珍珠掩码", "%d px（%.2f%%），源=%s"
                         % (pearl_info["mask_px"], pearl_info["mask_coverage_pct"],
                            pearl_info.get("basis")), "INFO"))

        # 曲线
        cc = report["sections"].get("3_curve_criteria")
        if cc:
            if cc.get("provisional"):
                incomplete.append("亮度曲线(B层帧未齐)")
                rows.append(("亮度曲线 a/b/c/d",
                             "B 层 %d/%d 帧，缺帧结论不可靠" % (len(b_frames), B_FRAMES),
                             "INCOMPLETE"))
            else:
                verdicts.append(("曲线c首末", bool(cc["c_first_last"]["pass"])))
                verdicts.append(("曲线d谷值", bool(cc["d_valley"]["pass"])))
                rows.append(("曲线(a) 单调",
                             "上升异常 %d / 下降异常 %d"
                             % (cc["a_monotonic"]["rising_violations"],
                                cc["a_monotonic"]["falling_violations"]),
                             "PASS" if cc["a_monotonic"]["pass"] else "FAIL"))
                rows.append(("曲线(b) 无突跳",
                             "d1max/d1med=%.2f（限 %.1f），二阶尖峰 %d 个"
                             % (cc["b_no_jump"]["d1_max_over_median"], JUMP_RATIO_MAX,
                                len(cc["b_no_jump"]["d2_spike_frames"])),
                             "PASS" if cc["b_no_jump"]["pass"] else "FAIL"))
                rows.append(("曲线(c) 首末差",
                             "|Δ|=%.4f（限 %.2f，末帧 i=31 对首帧 i=0）"
                             % (cc["c_first_last"]["abs_diff_normalised"], FIRST_LAST_MAX),
                             "PASS" if cc["c_first_last"]["pass"] else "FAIL"))
                rows.append(("曲线(d) 谷值",
                             "谷/峰=%s（目标 %.2f，接受 %.2f~%.2f）"
                             % (cc["d_valley"]["valley_ratio"], VALLEY_TARGET,
                                VALLEY_MIN_RATIO, VALLEY_MAX_RATIO),
                             "PASS" if cc["d_valley"]["pass"] else "FAIL"))

        # 星辉
        st = report["sections"].get("4_star_stability", {})
        if st:
            if st.get("pass") is None:
                rows.append(("星辉位置稳定", st.get("reason", "无法判定"), "FAIL"))
            elif st.get("provisional"):
                incomplete.append("星辉稳定(B层帧未齐)")
                rows.append(("星辉位置稳定", "B 层 %d/%d 帧，缺帧结论不可靠"
                             % (len(b_frames), B_FRAMES), "INCOMPLETE"))
            else:
                verdicts.append(("星辉稳定", bool(st["pass"])))
                rows.append(("星辉位置稳定",
                             "最大质心漂移 %.3f px（限 %.1f），跟踪 %d 颗，逐帧星数 %s"
                             % (st["max_drift_px"], STAR_DRIFT_MAX,
                                st.get("tracked_stars", 0),
                                st.get("per_frame_counts")),
                             "PASS" if st["pass"] else "FAIL"))

        # 杂项
        for tag in ("A_open", "B_breath_full", "B_breath_glowonly"):
            m = misc_v18.get(tag, {})
            if m.get("skip") or not m.get("frames"):
                continue
            sp = m["bbox_anchor_spread_px"]
            rows.append(("%s 尺寸/黑场" % tag,
                         "512×512=%s，全透明帧 %d 个"
                         % (m["size_pass"], len(m["alpha_bbox_all_transparent_frames"])),
                         "PASS" if (m["size_pass"] and m["alpha_no_blackout_pass"]) else "FAIL"))
            if tag == "A_open":
                verdicts.append(("A层锚点", bool(m["bbox_anchor_pass"])))
                rows.append(("A层包围盒锚点",
                             "left %s / right %s / centre_x %s px（限 ≤%.0f）"
                             % (sp.get("left"), sp.get("right"), sp.get("centre_x"),
                                BBOX_SPREAD_MAX),
                             "PASS" if m["bbox_anchor_pass"] else "FAIL"))
            else:
                verdicts.append((tag + ".无黑场", bool(m["alpha_no_blackout_pass"])))

        report["summary"] = {
            "v18_present": True,
            "complete": len(incomplete) == 0,
            "incomplete_layers": incomplete,
            "checks": {k: v for k, v in verdicts},
            "all_run_checks_pass": all(v for _, v in verdicts) if verdicts else None,
            "readme_table": [{"check": a, "measured": b, "verdict": c} for a, b, c in rows],
            "note": ("产物未齐的层未纳入判定，只报 INCOMPLETE；"
                     "等渲染跑完再重跑本脚本即可得到完整结论"),
        }

        # ---- 打印可直贴 README 的表格 ----
        print("\n[5] 汇总")
        if incomplete:
            print("    ⚠ 未完成层（不判定，等渲染跑完）: %s" % ", ".join(incomplete))
        print("\n### v18 状态辉光 · 验收结果\n")
        print("| 检查项 | 实测值 | 判定 |")
        print("|---|---|---|")
        for a, b, v in rows:
            print("| %s | %s | %s |" % (a, b, v))
        verdict_txt = ("全部已判定项通过" if verdicts and all(v for _, v in verdicts)
                       else ("存在未通过项" if verdicts else "暂无可判定项"))
        print("\n**总判定**：%s%s\n"
              % (verdict_txt,
                 "；产物未齐，结论待定" if incomplete else ""))

    os.makedirs(os.path.dirname(REPORT_OUT), exist_ok=True)
    with open(REPORT_OUT, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=1)
    print("\n报告已写入: %s" % REPORT_OUT)
    print("=" * 74)
    print(json.dumps(report.get("summary", {}), ensure_ascii=False, indent=1))
    print("=" * 74)


if __name__ == "__main__":
    main()
