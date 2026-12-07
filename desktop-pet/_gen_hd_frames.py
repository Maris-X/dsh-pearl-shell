# -*- coding: utf-8 -*-
r"""珍珠贝悬浮球 —— 珍珠贝序列帧「清晰度增强」离线预生成器（方案 C）

为什么离线预生成而不是运行时算：
  1. 打包环境（PyInstaller + PySide6）里没有 numpy，运行时做卷积只能纯 Python 逐像素，
     实测 105x105 单帧约 0.5s，25 帧 × 10 套 = 250 帧要 2 分钟以上，首帧卡顿不可接受。
  2. 帧序列是静态素材，同样的输入永远得到同样的输出 —— 没有任何理由每次启动重算。
  所以：离线用 numpy 生成好 PNG，运行时只读文件，零额外开销。

算法链路（全程 16bit 精度，最后才降 8bit 写出）：
  384x384 RGBA64 源帧
    -> Mitchell-Netravali (B=C=1/3) 分离式降采样到 105x105   [无过冲]
    -> 局部对比增强（8 邻域 min/max 内 clamp，strength=0.70）  [方案 C 的核心]
    -> 8bit + Bayer 4x4 抖动写出（复刻 shell_anim 的降位策略）

实测指标（105 物理像素，真实 Qt 尺寸）：
  现状（70px 最近邻放大）: 内部梯度 21.29 / 内部同色 38.4%
  本方案                : 内部梯度 24.17 / 内部同色 12.3% / 局部过冲 0.00%

用法：
  E:\University\Python\Environments\Common\Scripts\python.exe _gen_hd_frames.py
  （该环境有 numpy 2.4.6 + Pillow 12.2）
"""
import argparse
import json
import os
import sys
import time

import numpy as np

# ---------------------------------------------------------------- 配置
SRC_ROOT = r"E:\DSH_Chat\DSH_Common\dsh-shell-floatingball\desktop-pet\anim_v17_16bit\frames"
OUT_ROOT = r"E:\DSH_Chat\DSH_Common\dsh-shell-floatingball\desktop-pet\anim_hd\frames"

# 目标尺寸：球体在屏幕上的真实物理像素数。
# 球径 70 逻辑 px × 1.5 DPI = 105 物理 px。
# 但设置页允许把球调到 256 → 384 物理 px，那时直接用源帧 1:1（不放大，避免糊）。
SIZES = {
    105: 105,   # 70 逻辑 @1.5x  (默认)
    144: 144,   # 96 逻辑 @1.5x  (源码默认 ball_size)
    180: 180,   # 120 逻辑 @1.5x
    240: 240,   # 160 逻辑 @1.5x
    384: 384,   # 256 逻辑 @1.5x 上限，等于源帧分辨率，1:1 不重采样
}

MITCHELL_B, MITCHELL_C = 1.0 / 3.0, 1.0 / 3.0
CE_STRENGTH = 0.70      # 局部对比增强强度（方案 C 实测选定）
CE_RADIUS = 1           # 邻域半径

BAYER4 = np.array([
    [0, 8, 2, 10],
    [12, 4, 14, 6],
    [3, 11, 1, 9],
    [15, 7, 13, 5],
], dtype=np.float64)


# ---------------------------------------------------------------- 读源帧
def read_png16(path):
    """读 16bit RGBA PNG -> float64 (H,W,4)，值域 0..1。

    用 Pillow 读会静默降到 8bit，所以这里必须先验证位深，
    再决定是否用 Pillow 的 16bit 模式（I;16 / RGBA;16 有限），
    实测 Pillow 12 对 16bit RGBA PNG 支持不稳定，改用自解析 PNG。
    """
    return _read_png16_raw(path)


def _read_png16_raw(path):
    """直接解析 PNG（zlib + 反滤波），支持 8/16bit、RGBA/RGB。

    只依赖标准库 zlib + struct，保证在任何 Python 下都能跑。
    """
    import struct
    import zlib

    with open(path, "rb") as fh:
        data = fh.read()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", "不是 PNG: %s" % path

    pos = 8
    width = height = bit_depth = color_type = 0
    idat = bytearray()
    while pos < len(data):
        (ln,) = struct.unpack(">I", data[pos:pos + 4])
        typ = data[pos + 4:pos + 8]
        chunk = data[pos + 8:pos + 8 + ln]
        pos += 12 + ln
        if typ == b"IHDR":
            width, height, bit_depth, color_type = struct.unpack(">IIBB", chunk[:10])
        elif typ == b"IDAT":
            idat += chunk
        elif typ == b"IEND":
            break

    assert bit_depth in (8, 16), "只支持 8/16bit，实际 %d" % bit_depth
    nch = {0: 1, 2: 3, 4: 2, 6: 4}[color_type]
    maxv = 65535.0 if bit_depth == 16 else 255.0
    bpp = nch * (2 if bit_depth == 16 else 1)
    stride = width * bpp

    raw = zlib.decompress(bytes(idat))
    out = np.zeros((height, stride), dtype=np.uint8)
    prev = np.zeros(stride, dtype=np.uint8)
    off = 0
    for y in range(height):
        ft = raw[off]
        off += 1
        line = np.frombuffer(raw[off:off + stride], dtype=np.uint8).astype(np.int32).copy()
        off += stride
        if ft == 0:
            cur = line
        elif ft == 1:                       # Sub
            cur = line
            for i in range(bpp, stride):
                cur[i] = (cur[i] + cur[i - bpp]) & 0xFF
        elif ft == 2:                       # Up
            cur = (line + prev.astype(np.int32)) & 0xFF
        elif ft == 3:                       # Average(Sub+Up)
            cur = line
            for i in range(stride):
                a = cur[i - bpp] if i >= bpp else 0
                b = int(prev[i])
                cur[i] = (cur[i] + ((a + b) >> 1)) & 0xFF
        elif ft == 4:                       # Paeth
            cur = line
            for i in range(stride):
                a = int(cur[i - bpp]) if i >= bpp else 0
                b = int(prev[i])
                c = int(prev[i - bpp]) if i >= bpp else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                cur[i] = (cur[i] + pr) & 0xFF
        else:
            raise ValueError("未知滤波类型 %d" % ft)
        out[y] = cur.astype(np.uint8)
        prev = out[y]

    if bit_depth == 16:
        arr = out.view(">u2").astype(np.float64) / maxv
    else:
        arr = out.astype(np.float64) / maxv
    arr = arr.reshape(height, width, nch)
    if nch == 3:                            # 补 alpha
        a = np.ones((height, width, 1))
        arr = np.concatenate([arr, a], axis=2)
    return arr


# ------------------------------------------------------- Mitchell 重采样
def _mitchell(x):
    """Mitchell-Netravali (B=C=1/3) 核。"""
    B, C = MITCHELL_B, MITCHELL_C
    x = np.abs(x)
    out = np.zeros_like(x)
    m1 = x < 1.0
    xx = x[m1]
    out[m1] = ((12 - 9 * B - 6 * C) * xx ** 3
               + (-18 + 12 * B + 6 * C) * xx ** 2
               + (6 - 2 * B)) / 6.0
    m2 = (x >= 1.0) & (x < 2.0)
    xx = x[m2]
    out[m2] = ((-B - 6 * C) * xx ** 3
               + (6 * B + 30 * C) * xx ** 2
               + (-12 * B - 48 * C) * xx
               + (8 * B + 24 * C)) / 6.0
    return out


def _weights(out_len, in_len, scale, support=2.0):
    idx = np.arange(in_len, dtype=np.float64)
    W = np.zeros((out_len, in_len))
    for i in range(out_len):
        c = (i + 0.5) * scale - 0.5
        s = support * max(1.0, scale)
        lo, hi = int(np.floor(c - s)), int(np.ceil(c + s))
        lo_c, hi_c = max(0, lo), min(in_len, hi + 1)
        d = (idx[lo_c:hi_c] - c) / max(1.0, scale)
        w = _mitchell(d)
        t = w.sum()
        if abs(t) > 1e-12:
            w = w / t
        else:
            w = np.zeros_like(w)
            w[(lo_c + hi_c) // 2 - lo_c] = 1.0
        W[i, lo_c:hi_c] = w
    return W


def resample_mitchell(img, tw, th):
    """(H,W,4) -> (th,tw,4)，在 premultiplied 空间做，避免透明边缘发白。"""
    if img.shape[0] == th and img.shape[1] == tw:
        return img.copy()
    a = img[:, :, 3:4]
    pm = img.copy()
    pm[:, :, :3] = img[:, :, :3] * a
    Wy = _weights(th, img.shape[0], img.shape[0] / float(th))
    Wx = _weights(tw, img.shape[1], img.shape[1] / float(tw))
    tmp = np.tensordot(Wy, pm, axes=([1], [0]))        # (th, W, 4)
    out = np.einsum("ywc,xw->xyc", tmp, Wx)            # (tw, th, 4)
    out = np.transpose(out, (1, 0, 2))
    out = np.clip(out, 0.0, 1.0)
    a2 = out[:, :, 3:4]
    safe = np.where(a2 > 1e-6, a2, 1.0)
    out[:, :, :3] = np.where(a2 > 1e-6, out[:, :, :3] / safe, 0.0)
    return np.clip(out, 0.0, 1.0)


# ------------------------------------------------ 局部对比增强（无过冲）
def local_contrast_boost(img, strength=CE_STRENGTH, radius=CE_RADIUS):
    """把已有明暗差异拉开，结果 clamp 在 8 邻域 [min,max] 内 —— 绝不产生过冲。

    与 USM / CAS 的区别：不向外插值，所以不会出现白边。
    只动 RGB，alpha 原样保留。
    """
    rgb = img[:, :, :3]
    h, w = rgb.shape[:2]
    r = radius
    pad = np.pad(rgb, ((r, r), (r, r), (0, 0)), mode="edge")
    mn = np.full_like(rgb, np.inf)
    mx = np.full_like(rgb, -np.inf)
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            if dy == 0 and dx == 0:
                continue
            sl = pad[r + dy:r + dy + h, r + dx:r + dx + w, :]
            mn = np.minimum(mn, sl)
            mx = np.maximum(mx, sl)

    out = img.copy()
    mid = (mn + mx) * 0.5
    boosted = mid + (rgb - mid) * (1.0 + strength)
    out[:, :, :3] = np.clip(boosted, np.minimum(rgb, mn), np.maximum(rgb, mx))
    return out


# ------------------------------------------------------ 8bit + 抖动写出
def to_8bit_dithered(img, amp=1.0):
    """16bit float -> 8bit uint8，带 Bayer 4x4 有序抖色（复刻运行时策略）。"""
    h, w = img.shape[:2]
    tile = np.tile(BAYER4, (h // 4 + 1, w // 4 + 1))[:h, :w]
    d = ((tile + 0.5) / 16.0 - 0.5) * amp
    rgb = img[:, :, :3] * 255.0 + d[:, :, None]
    a = img[:, :, 3] * 255.0 + 0.5
    out = np.empty((h, w, 4), dtype=np.uint8)
    out[:, :, :3] = np.clip(rgb + 0.5, 0, 255).astype(np.uint8)
    out[:, :, 3] = np.clip(a, 0, 255).astype(np.uint8)
    return out


def save_png8(arr8, path):
    from PIL import Image

    Image.fromarray(arr8, "RGBA").save(path, optimize=False)


# ---------------------------------------------------------------- 主流程
def process_set(pal_dir, out_dir_for_size, size, src_cache):
    made = 0
    for i in range(25):
        name = "%02d.png" % i
        src_path = os.path.join(pal_dir, name)
        if not os.path.isfile(src_path):
            return made, "缺帧 " + src_path
        img = src_cache.get(src_path)
        if img is None:
            img = read_png16(src_path)
            src_cache[src_path] = img
        small = resample_mitchell(img, size, size)
        boosted = local_contrast_boost(small)
        arr8 = to_8bit_dithered(boosted, amp=1.0 if size >= 192 else 0.7)
        save_png8(arr8, os.path.join(out_dir_for_size, name))
        made += 1
    return made, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sizes", default="105", help="逗号分隔，如 105,144,384")
    ap.add_argument("--variants", default="normal,dim",
                    help="逗号分隔：normal / dim（源帧只有 white_normal 与 white_dim）")
    ap.add_argument("--dry", action="store_true")
    args = ap.parse_args()

    sizes = [int(s) for s in args.sizes.split(",") if s.strip()]
    variants = [v.strip() for v in args.variants.split(",") if v.strip()]

    print("源目录:", SRC_ROOT)
    print("输出目录:", OUT_ROOT)
    print("尺寸:", sizes)
    print("变体:", variants)
    print("增强: Mitchell + 局部对比 %.2f (r=%d)" % (CE_STRENGTH, CE_RADIUS))
    print()

    # 源帧只有 white_normal / white_dim 两套：5 个状态色都是同一份白珍珠帧，
    # 运行时按调色板目录名选，所以这里只按 variant 生成，命名沿用 {palette}_{variant}
    # 由部署脚本分发到各调色板目录。
    src_cache = {}
    total = 0
    t0 = time.time()
    for sz in sizes:
        for var in variants:
            src_dir = os.path.join(SRC_ROOT, "white_%s" % var)
            if not os.path.isdir(src_dir):
                print("  !! 源目录不存在:", src_dir)
                continue
            out_dir = os.path.join(OUT_ROOT, str(sz), "white_%s" % var)
            if not args.dry:
                os.makedirs(out_dir, exist_ok=True)
            made, err = (0, None) if args.dry else process_set(src_dir, out_dir, sz, src_cache)
            if err:
                print("  !!", var, err)
                continue
            total += made
            print("  %4dpx  white_%-6s -> %d 帧  %.1fs" % (sz, var, made, time.time() - t0))

    # 写说明
    if not args.dry:
        meta = {
            "generator": "_gen_hd_frames.py",
            "algorithm": "Mitchell-Netravali(B=C=1/3) + local contrast boost",
            "ce_strength": CE_STRENGTH,
            "ce_radius": CE_RADIUS,
            "sizes": sizes,
            "variants": variants,
            "source": SRC_ROOT,
            "note": "8bit RGBA，Bayer4x4 抖色；按 {palette}_{variant} 目录分发到 anim/frames",
        }
        os.makedirs(OUT_ROOT, exist_ok=True)
        with open(os.path.join(OUT_ROOT, "hd_meta.json"), "w", encoding="utf-8") as fh:
            json.dump(meta, fh, ensure_ascii=False, indent=1)

    # 写说明
    if not args.dry:
        meta = {
            "generator": "_gen_hd_frames.py",
            "algorithm": "Mitchell-Netravali(B=C=1/3) + local contrast boost",
            "ce_strength": CE_STRENGTH,
            "ce_radius": CE_RADIUS,
            "sizes": sizes,
            "variants": variants,
            "source": SRC_ROOT,
            "note": "8bit RGBA，Bayer4x4 抖色；用于替代运行时最近邻放大",
        }
        os.makedirs(OUT_ROOT, exist_ok=True)
        with open(os.path.join(OUT_ROOT, "hd_meta.json"), "w", encoding="utf-8") as fh:
            json.dump(meta, fh, ensure_ascii=False, indent=1)

    print()
    print("完成：%d 帧，用时 %.1fs" % (total, time.time() - t0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
