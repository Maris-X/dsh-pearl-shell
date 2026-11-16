# -*- coding: utf-8 -*-
"""紫色珍珠贝桌宠 v18「状态辉光」预览产出 —— V1.1

    python preview_v18.py              # 正式：读 frames_v18_blue
    python preview_v18.py --selftest   # 自测：用 v17 16bit 素材跑通整条链路（输出到 renders\\）

产出
  1. preview_105px\\            A 抽 5 帧 + B 抽 5 帧 → LANCZOS 缩到 105x105，16bit RGBA
  2. preview_105px_zoom.png    每张 105 图放大到 420 展示（深灰棋盘底），网格排列
  3. preview_sheet.png         A 一行 / B 一行，浅灰底，标注帧号与 θ
  4. 小尺寸可读性量化：105px 图上「珍珠区相对 v17 同帧的 b 通道提升量」
     与「外围亮点数量≥3」，打印并写入 JSON

口径
  * 缩放全程在 float32 16bit 域内做（不先降 8bit），最后才落盘 16bit。
  * RGBA 缩放走「预乘 alpha → 缩放 → 还原直通 alpha」，避免透明边缘出现暗边/彩边。
  * 显示用的联系表/放大图按 8bit sRGB 落盘（仅供人眼看，不参与任何数值判据）。
  * 亮度/色值口径同 qa_v18.py：sRGB 编码域。

全部路径与参数集中在文件开头。
"""

import json
import os
import struct
import sys
import zlib

import numpy as np

# 复用 qa_v18.py 的唯一真源（16bit PNG 解码 / 珍珠掩码 / 阈值）
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from qa_v18 import (  # noqa: E402
        B_FRAMES, V17_DIR, V17_PATTERN, build_pearl_mask, expected_level,
        load_rgba_f, lum709, png_ihdr, read_png16, theta_of,
    )
except ImportError as e:  # pragma: no cover
    sys.exit("需要同目录的 qa_v18.py（提供 16bit PNG 解码与珍珠掩码）: %s" % e)

VERSION = "V1.2"

# ============================================================ 路径（集中在此改）
# 需要临时指向别的工程目录时，可用命令行 --proj=D:\path\to\proj 覆盖，不必改文件。
def _arg_value(flag):
    for a in sys.argv[1:]:
        if a.startswith(flag + "="):
            return a.split("=", 1)[1].strip('"').strip("'")
    return None


PROJ = _arg_value("--proj") or \
    r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"
V18_ROOT = os.path.join(PROJ, "frames_v18_blue")
A_DIR = os.path.join(V18_ROOT, "A_open")
B_FULL_DIR = os.path.join(V18_ROOT, "B_breath_full")
B_GLOW_DIR = os.path.join(V18_ROOT, "B_breath_glowonly")

RENDERS_DIR = os.path.join(PROJ, "renders")
OUT_105 = os.path.join(V18_ROOT, "preview_105px")
OUT_ZOOM = os.path.join(V18_ROOT, "preview_105px_zoom.png")
OUT_SHEET = os.path.join(V18_ROOT, "preview_sheet.png")
OUT_JSON = os.path.join(V18_ROOT, "preview_v18_metrics.json")

# 自测模式输出（不污染正式目录）
SELF_105 = os.path.join(RENDERS_DIR, "v18_preview_selftest", "preview_105px")
SELF_ZOOM = os.path.join(RENDERS_DIR, "v18_preview_selftest", "preview_105px_zoom.png")
SELF_SHEET = os.path.join(RENDERS_DIR, "v18_preview_selftest", "preview_sheet.png")
SELF_JSON = os.path.join(RENDERS_DIR, "v18_preview_selftest", "preview_v18_metrics.json")

# ============================================================ 参数
TARGET_PX = 105                     # 桌宠实际显示尺寸
ZOOM = 4                            # 放大倍数：105 -> 420
SRC_N = 512                         # v18 源分辨率
A_COUNT, B_COUNT = 25, 32
A_PICK = [0, 6, 12, 18, 24]         # 5 帧
B_PICK = [0, 8, 16, 24, 31]         # 5 帧

# 联系表
SHEET_BG = (236, 234, 238)          # 浅灰底板
SHEET_TILE = 176
SHEET_PAD = 12
SHEET_CAP = 24
SHEET_TITLE = 26

# 放大对照图
ZOOM_BG_DARK = (46, 46, 52)         # 深灰棋盘
ZOOM_BG_LIGHT = (66, 66, 74)
ZOOM_CHECK = 40                     # 棋盘格边长（420 尺度上的像素）

# 小尺寸可读性
STAR_COUNT_MIN = 3                  # 外围亮点数量下限
STAR_SMALL_K_MAD = 2.5
STAR_SMALL_HP_SIGMA = 2.0           # 105px 尺度下的背景高斯半径
STAR_SMALL_MIN_AREA = 1
STAR_SMALL_DEDUPE = 5               # 去重半径（105px 尺度，亮点本身只有几像素）
RING_IN, RING_OUT = 1.02, 1.90      # 与 qa_v18 一致的环带定义
BLUE_SHIFT_MIN = 0.01               # b 通道提升量的最小可感知值（编码域，约 2.6/255）


# ============================================================ 16bit PNG 写
def write_png16_rgba(path, arr_u16):
    """写 16bit RGBA PNG（PIL 不支持 RGBA16，自己拼 IHDR/IDAT）。"""
    h, w = arr_u16.shape[:2]
    raw = bytearray()
    be = arr_u16.astype(">u2").tobytes()
    stride = w * 8
    for y in range(h):
        raw.append(0)                                   # filter: None
        raw += be[y * stride:(y + 1) * stride]

    def chunk(typ, body):
        return (struct.pack(">I", len(body)) + typ + body
                + struct.pack(">I", zlib.crc32(typ + body) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", w, h, 16, 6, 0, 0, 0)
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b""))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(png)


# ============================================================ 缩放
def resize_f(img, size, resample=None):
    """float32 单通道缩放（PIL F 模式，LANCZOS）。"""
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    im = Image.fromarray(np.ascontiguousarray(img, dtype=np.float32), "F")
    if resample is None:
        resample = Image.LANCZOS
    out = im.resize((size, size), resample)
    return np.asarray(out, dtype=np.float32)


def downscale_rgba16(a16, size):
    """16bit RGBA → size×size，全程 float32 域：预乘 → LANCZOS → 还原直通 alpha。

    返回 uint16 RGBA。
    """
    a = a16.astype(np.float32) / 65535.0
    rgb = a[..., :3]
    al = a[..., 3]
    pre = rgb * al[..., None]                       # 预乘 alpha
    r_pre = np.stack([resize_f(pre[..., c], size) for c in range(3)], axis=-1)
    r_a = resize_f(al, size)
    out = np.zeros((size, size, 4), dtype=np.float32)
    safe = r_a > 1e-6
    for c in range(3):
        ch = np.zeros_like(r_a)
        ch[safe] = r_pre[..., c][safe] / r_a[safe]
        out[..., c] = np.clip(ch, 0.0, 1.0)
    out[..., 3] = np.clip(r_a, 0.0, 1.0)
    return (np.clip(out, 0.0, 1.0) * 65535.0 + 0.5).astype(np.uint16)


def composite_displays(a16, size, checker_cell):
    """直通 alpha RGBA16 → 合成到棋盘底上的 8bit RGB（显示用）。"""
    from PIL import Image
    a = a16.astype(np.float32) / 65535.0
    rgb, al = a[..., :3], a[..., 3]
    yy, xx = np.mgrid[0:size, 0:size]
    odd = (((yy // checker_cell) + (xx // checker_cell)) % 2) == 0
    board = np.empty((size, size, 3), dtype=np.float32)
    board[odd] = np.array(ZOOM_BG_DARK, dtype=np.float32) / 255.0
    board[~odd] = np.array(ZOOM_BG_LIGHT, dtype=np.float32) / 255.0
    comp = rgb * al[..., None] + board * (1.0 - al[..., None])
    return Image.fromarray((np.clip(comp, 0, 1) * 255 + 0.5).astype(np.uint8), "RGB")


def to_rgb8_on(a16, base_rgb, size):
    """合成到纯色底，返回 8bit RGB（联系表用）。"""
    from PIL import Image
    a = a16.astype(np.float32) / 65535.0
    rgb, al = a[..., :3], a[..., 3]
    base = np.array(base_rgb, dtype=np.float32) / 255.0
    comp = rgb * al[..., None] + base * (1.0 - al[..., None])
    return Image.fromarray((np.clip(comp, 0, 1) * 255 + 0.5).astype(np.uint8), "RGB")


def font(sz):
    from PIL import ImageFont
    for p in (r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf"):
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, sz)
            except Exception:
                pass
    return ImageFont.load_default()


# ============================================================ 小尺寸可读性
def mask_to(size, mask512):
    """把 512 的布尔珍珠掩码面积缩到 size 尺寸（float 缩放后取阈值）。"""
    m = resize_f(mask512.astype(np.float32), size)
    return m > 0.5


def count_bright_spots(a16_small, ring_mask):
    """105px 图上环带内的亮点个数（高频残差峰值 + 连通域）。"""
    from qa_v18 import _label_components, gauss_blur
    a = a16_small.astype(np.float32) / 65535.0
    L = lum709(a[..., :3])
    al = a[..., 3]
    res = L - gauss_blur(L, STAR_SMALL_HP_SIGMA)
    ring = ring_mask & (al > 0.25)
    if ring.sum() == 0:
        return 0, [], float("nan")
    vals = res[ring]
    med = float(np.median(vals))
    mad = float(np.median(np.abs(vals - med))) * 1.4826
    th = med + STAR_SMALL_K_MAD * max(mad, 1e-6)
    lab, comps = _label_components(ring & (res > th))
    blobs = [(cx, cy, n, float(res[lab == i].max()))
             for i, (n, cx, cy) in enumerate(comps) if n >= STAR_SMALL_MIN_AREA]
    blobs.sort(key=lambda b: -b[3])
    picked = []
    for cx, cy, n, pk in blobs:
        if any((cx - p[0]) ** 2 + (cy - p[1]) ** 2 < STAR_SMALL_DEDUPE ** 2 for p in picked):
            continue
        picked.append((round(cx, 1), round(cy, 1), n, round(pk, 4)))
    return len(picked), picked, round(th, 5)


# ============================================================ 出图
def build_zoom_sheet(items, out_path):
    """105 图 ×ZOOM 放大，网格排列，深灰棋盘底。items: [(label, a16_105)]"""
    from PIL import Image, ImageDraw
    n = len(items)
    cols = min(5, n)
    rows = (n + cols - 1) // cols
    tile = TARGET_PX * ZOOM
    pad = 10
    cap = 22
    w = cols * (tile + pad) + pad
    h = rows * (tile + cap + pad) + pad
    sheet = Image.new("RGB", (w, h), (28, 28, 32))
    dr = ImageDraw.Draw(sheet)
    f = font(15)
    for i, (label, a16) in enumerate(items):
        c, r = i % cols, i // rows if False else i // cols
        x = pad + c * (tile + pad)
        y = pad + r * (tile + cap + pad)
        big = upscale_rgba16(a16, tile)
        sheet.paste(composite_displays(big, tile, ZOOM_CHECK), (x, y))
        dr.text((x + 2, y + tile + 3), label, fill=(200, 200, 208), font=f)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    sheet.save(out_path)
    return out_path


def upscale_rgba16(a16_small, size):
    """105 → size，同 downscale_rgba16 的预乘口径。"""
    a = a16_small.astype(np.float32) / 65535.0
    rgb, al = a[..., :3], a[..., 3]
    pre = rgb * al[..., None]
    r_pre = np.stack([resize_f(pre[..., c], size) for c in range(3)], axis=-1)
    r_a = resize_f(al, size)
    out = np.zeros((size, size, 4), dtype=np.float32)
    safe = r_a > 1e-6
    for c in range(3):
        ch = np.zeros_like(r_a)
        ch[safe] = r_pre[..., c][safe] / r_a[safe]
        out[..., c] = np.clip(ch, 0.0, 1.0)
    out[..., 3] = np.clip(r_a, 0.0, 1.0)
    return (np.clip(out, 0, 1) * 65535.0 + 0.5).astype(np.uint16)


def build_contact_sheet(rows, out_path):
    """rows: [(row_title, [(label, a16_512)])] —— A 一行 / B 一行，浅灰底。"""
    from PIL import Image, ImageDraw
    cols = max(len(r[1]) for r in rows)
    tile = SHEET_TILE
    w = cols * (tile + SHEET_PAD) + SHEET_PAD
    h = SHEET_TITLE + sum(tile + SHEET_CAP + SHEET_PAD for _ in rows) + SHEET_PAD
    sheet = Image.new("RGB", (w, h), SHEET_BG)
    dr = ImageDraw.Draw(sheet)
    f_cap = font(13)
    f_title = font(16)
    y = 4
    dr.text((SHEET_PAD, y), "紫色珍珠贝 v18 状态辉光 · 联系表（A 层开合 / B 层呼吸）",
            fill=(60, 55, 70), font=f_title)
    y = SHEET_TITLE
    for title, items in rows:
        for c, (label, a16) in enumerate(items):
            x = SHEET_PAD + c * (tile + SHEET_PAD)
            img = to_rgb8_on(a16, (214, 212, 218), SRC_N).resize((tile, tile), Image.LANCZOS)
            sheet.paste(img, (x, y))
            dr.text((x + 2, y + tile + 4), label, fill=(60, 55, 70), font=f_cap)
        dr.text((4, y + tile - 14), title, fill=(120, 40, 120), font=f_cap)
        y += tile + SHEET_CAP + SHEET_PAD
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    sheet.save(out_path)
    return out_path


# ============================================================ 主流程
def pick_frames(folder, picks, pattern="%02d.png"):
    out = []
    if not os.path.isdir(folder):
        return None, []
    missing = []
    for i in picks:
        p = os.path.join(folder, pattern % i)
        if os.path.isfile(p):
            out.append((i, p))
        else:
            missing.append(i)
    return out, missing


def main():
    selftest = "--selftest" in sys.argv
    report = {
        "version": "v18_preview " + VERSION,
        "mode": "SELFTEST(v17 素材替代)" if selftest else "v18 正式",
        "python": sys.version.split()[0],
        "target_px": TARGET_PX,
        "zoom": ZOOM,
        "picks": {"A_open": A_PICK, "B_breath_full": B_PICK},
        "luminance_basis": "sRGB 编码域 Rec.709",
        "skipped": [],
        "outputs": {},
    }
    import datetime
    report["generated_at"] = datetime.datetime.now().astimezone().isoformat(timespec="seconds")

    print("=" * 74)
    print("v18 预览产出  %s   [%s]" % (VERSION, report["mode"]))
    print("=" * 74)

    # ---- 选帧来源 ----
    if selftest:
        a_src_dir = V17_DIR
        a_pattern = V17_PATTERN
        b_full_dir = V17_DIR           # B 用 v17 全开帧重复，仅验证代码链路
        b_glow_dir = None
        out_105, out_zoom, out_sheet, out_json = SELF_105, SELF_ZOOM, SELF_SHEET, SELF_JSON
        v17_ref_dir, v17_ref_pattern = V17_DIR, V17_PATTERN
        print("SELFTEST：A 层用 v17 25 帧冒充、B 层用 v17 全开帧冒充，仅为跑通链路；")
        print("          产物落在 renders\\v18_preview_selftest\\，不代表 v18 效果。")
    else:
        if not os.path.isdir(V18_ROOT):
            print("\n[SKIP] v18 目录尚不存在：%s" % V18_ROOT)
            print("       先用 --selftest 验证链路，或等渲染产物就绪后重跑。")
            report["skipped"].append("all")
            report["verdict"] = "SKIP：v18 产物未就绪"
            os.makedirs(os.path.dirname(SELF_JSON), exist_ok=True)
            with open(SELF_JSON, "w", encoding="utf-8") as fh:
                json.dump(report, fh, ensure_ascii=False, indent=1)
            print("=" * 74)
            return
        a_src_dir, a_pattern = A_DIR, "%02d.png"
        b_full_dir, b_glow_dir = B_FULL_DIR, B_GLOW_DIR
        out_105, out_zoom, out_sheet, out_json = OUT_105, OUT_ZOOM, OUT_SHEET, OUT_JSON
        v17_ref_dir, v17_ref_pattern = V17_DIR, V17_PATTERN

    os.makedirs(out_105, exist_ok=True)

    # ---- 珍珠掩码（512 尺度）----
    mask512, pearl_info, _base = build_pearl_mask()
    mask105 = mask_to(TARGET_PX, mask512)
    ys, xs = np.where(mask512)
    pcx, pcy = float(xs.mean()), float(ys.mean())
    pR = float(np.sqrt(mask512.sum() / np.pi))
    s = TARGET_PX / float(SRC_N)
    yy, xx = np.mgrid[0:TARGET_PX, 0:TARGET_PX]
    dist = np.sqrt((xx - pcx * s) ** 2 + (yy - pcy * s) ** 2)
    ring105 = (dist > pR * s * RING_IN) & (dist < pR * s * RING_OUT)
    print("\n珍珠掩码: %d px @512 → %d px @105   R_eq=%.2f→%.2f px"
          % (int(mask512.sum()), int(mask105.sum()), pR, pR * s))

    # ---- 取帧并缩放 ----
    metrics = {"pearl_mask_512": int(mask512.sum()), "pearl_mask_105": int(mask105.sum()),
               "pearl_R_512": round(pR, 2), "pearl_R_105": round(pR * s, 2),
               "frames": []}
    zoom_items = []
    sheet_a, sheet_b = [], []

    tasks = [("A", a_src_dir, a_pattern, A_PICK, True),
             ("B", b_full_dir, "%02d.png" if not selftest else a_pattern,
              B_PICK if not selftest else sorted({i % A_COUNT for i in B_PICK}), False)]
    for layer, folder, pattern, picks, is_a in tasks:
        if folder is None:
            report["skipped"].append("layer_" + layer)
            print("[SKIP] %s 层目录不存在" % layer)
            continue
        # selftest 的 B 层用 v17 帧号取模，保证有帧可读
        frames, missing = pick_frames(folder, picks, pattern)
        if not frames:
            report["skipped"].append("layer_" + layer)
            print("[SKIP] %s 层无可用帧（pattern=%s）" % (layer, pattern))
            continue
        print("\n[%s] 处理 %d 帧%s" % (layer, len(frames),
                                       ("（缺 %s）" % missing) if missing else ""))
        for idx, path in frames:
            a16 = read_png16(path)
            small = downscale_rgba16(a16, TARGET_PX)
            out_p = os.path.join(out_105, "%s_f%02d_105.png" % (layer, idx))
            write_png16_rgba(out_p, small)
            ih = png_ihdr(out_p)

            # v17 同帧参照
            ref_idx = idx if is_a else (A_COUNT - 1)
            ref_p = os.path.join(v17_ref_dir, v17_ref_pattern % min(ref_idx, A_COUNT - 1))
            ref_small = None
            if os.path.isfile(ref_p):
                ref_small = downscale_rgba16(read_png16(ref_p), TARGET_PX)

            # 指标
            sm = small.astype(np.float32) / 65535.0
            b_pearl = float(sm[..., 2][mask105].mean())
            L_pearl = float(lum709(sm[..., :3])[mask105].mean())
            d_b = None
            if ref_small is not None:
                rm = ref_small.astype(np.float32) / 65535.0
                d_b = round(b_pearl - float(rm[..., 2][mask105].mean()), 5)
            # 可读性一律在「完整画面」上量：这是用户实际看到的合成结果。
            # （纯辉光层在 105px 下只剩一圈大光晕，亮点反而数不出来，不适合此判据）
            n_star, star_list, th = count_bright_spots(small, ring105)
            star_source = "full"
            theta = theta_of(idx, A_COUNT) if is_a else 90.0

            metrics["frames"].append({
                "layer": layer, "frame": idx, "theta_deg": round(theta, 1),
                "png_105": out_p, "png_105_bit_depth": ih["bit_depth"],
                "png_105_size": [ih["width"], ih["height"]],
                "pearl_mean_blue": round(b_pearl, 5),
                "pearl_mean_lum": round(L_pearl, 5),
                "blue_shift_vs_v17": d_b,
                "star_count": n_star, "star_count_ok": bool(n_star >= STAR_COUNT_MIN),
                "star_source": star_source,
                "star_spots": star_list,
                "ring_threshold": th,
            })
            print("    f%02d θ=%5.1f  →105 位深=%d  b=%.4f  色偏Δb=%s  亮点=%d %s"
                  % (idx, theta, ih["bit_depth"], b_pearl,
                     ("%.4f" % d_b) if d_b is not None else "n/a",
                     n_star, "OK" if n_star >= STAR_COUNT_MIN else "偏少"))

            label = "%s f%02d θ=%.0f°" % (layer, idx, theta)
            zoom_items.append((label, small))
            if is_a:
                sheet_a.append((label, a16))
            else:
                sheet_b.append((label, a16))

    # ---- 出图 ----
    if zoom_items:
        p = build_zoom_sheet(zoom_items, out_zoom)
        report["outputs"]["preview_105px_zoom"] = p
        print("\n放大对照图(4×): %s" % p)
    if sheet_a or sheet_b:
        rows = []
        if sheet_a:
            rows.append(("A 层 开合 0°→90°", sheet_a))
        if sheet_b:
            rows.append(("B 层 呼吸 90° 固定", sheet_b))
        p = build_contact_sheet(rows, out_sheet)
        report["outputs"]["preview_sheet"] = p
        print("联系表: %s" % p)
    report["outputs"]["preview_105px_dir"] = out_105

    # ---- 汇总 ----
    fr = metrics["frames"]
    shifts = [f["blue_shift_vs_v17"] for f in fr if f["blue_shift_vs_v17"] is not None]
    stars = [f["star_count"] for f in fr]
    sh_mean = round(float(np.mean(shifts)), 5) if shifts else None
    sh_min = round(float(np.min(shifts)), 5) if shifts else None
    sh_max = round(float(np.max(shifts)), 5) if shifts else None
    # 判据：取「均值」而不是「逐帧全部达标」。
    # 理由：A 层前几帧贝壳几乎闭合、珍珠只露一条缝，那里色偏必然接近 0，
    # 逐帧硬判会误伤；均值才反映「缩到 105px 整体是否看得出泛蓝」。
    # 单帧数值仍全部列在 blue_shift_per_frame 里供人核对。
    shift_ok = (sh_mean is not None and sh_mean >= BLUE_SHIFT_MIN)
    star_ok = bool(stars and all(x >= STAR_COUNT_MIN for x in stars))
    metrics["summary"] = {
        "frames": len(fr),
        "blue_shift_mean": sh_mean,
        "blue_shift_min": sh_min,
        "blue_shift_max": sh_max,
        "blue_shift_per_frame": [
            {"layer": f["layer"], "frame": f["frame"], "delta_b": f["blue_shift_vs_v17"]}
            for f in fr
        ],
        "blue_shift_required_mean": BLUE_SHIFT_MIN,
        "blue_shift_ok": bool(shift_ok),
        "star_count_min": min(stars) if stars else None,
        "star_count_max": max(stars) if stars else None,
        "star_count_required": STAR_COUNT_MIN,
        "star_count_ok_all": star_ok,
        "readability_verdict": None,
        "basis": "相对 v17 同帧（A 层同帧号，B 层对应 v17 全开帧 24）；"
                 "b 通道为 sRGB 编码域均值差；星辉在完整画面上数",
    }
    sv = metrics["summary"]
    sv["readability_verdict"] = ("可读" if (shift_ok and star_ok) else "可读性不足")
    # 抽帧有缺 / 总帧未齐时，可读性结论只是暂定
    picked_ok = (len([f for f in fr]) == len(A_PICK) + len(B_PICK))
    sv["provisional"] = not picked_ok
    if sv["provisional"]:
        sv["note"] = ("只处理了 %d 帧（应为 %d 帧），结论为暂定；"
                      "等渲染跑完重跑本脚本才是有效结论"
                      % (len(fr), len(A_PICK) + len(B_PICK)))
    report["metrics"] = metrics

    print("\n[小尺寸可读性 105px]")
    print("    b 通道提升(均值口径): mean=%s min=%s max=%s  门槛≥%.3f → %s"
          % (sh_mean, sh_min, sh_max, BLUE_SHIFT_MIN,
             "PASS" if shift_ok else "FAIL"))
    print("    外围亮点数: min=%s max=%s  下限 %d → %s"
          % (sv["star_count_min"], sv["star_count_max"], STAR_COUNT_MIN,
             "PASS" if star_ok else "FAIL"))
    print("    结论: %s%s" % (sv["readability_verdict"],
                              "（暂定：抽帧不全）" if sv["provisional"] else ""))

    os.makedirs(os.path.dirname(out_json), exist_ok=True)
    with open(out_json, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=1)
    print("\n指标 JSON: %s" % out_json)
    print("=" * 74)


if __name__ == "__main__":
    main()
