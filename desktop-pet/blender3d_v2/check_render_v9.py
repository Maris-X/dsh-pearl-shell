# -*- coding: utf-8 -*-
"""Quantitative self-check for the v9 white-model renders.

Same checks as v2 plus: pearl rides with the tray (reveal curve), tilted-camera
preview sheet, structure evidence sheet.
"""
import json
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFont

PROJ = r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"
OUT = os.path.join(PROJ, "renders")
CHK = os.path.join(PROJ, "check_v9")
PREFIX = "v9_"
RES = {}


def load(path):
    return np.asarray(Image.open(path).convert("RGBA")).astype(np.float32) / 255.0


def lum(a):
    return 0.2126 * a[..., 0] + 0.7152 * a[..., 1] + 0.0722 * a[..., 2]


def mask_of(a, thr=0.5):
    return a[..., 3] > thr


def bbox(m):
    ys, xs = np.where(m)
    if len(xs) == 0:
        return None
    return int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())


def erode(m, k=2):
    out = m.copy()
    for dy in range(-k, k + 1):
        for dx in range(-k, k + 1):
            if dx == 0 and dy == 0:
                continue
            sh = np.zeros_like(m)
            sh[max(0, dy):m.shape[0] + min(0, dy), max(0, dx):m.shape[1] + min(0, dx)] = \
                m[max(0, -dy):m.shape[0] + min(0, -dy), max(0, -dx):m.shape[1] + min(0, -dx)]
            out &= sh
    return out


def state_metrics(path):
    a = load(path)
    m = mask_of(a)
    bb = bbox(m)
    L = lum(a)
    Himg, Wimg = m.shape
    x0, y0, x1, y1 = bb
    res = {"bbox": bb, "w": x1 - x0 + 1, "h": y1 - y0 + 1,
           "aspect_w_over_h": (x1 - x0 + 1) / (y1 - y0 + 1),
           "aspect_h_over_w": (y1 - y0 + 1) / (x1 - x0 + 1),
           "margin_left": x0 / Wimg, "margin_right": (Wimg - 1 - x1) / Wimg,
           "margin_top": y0 / Himg, "margin_bottom": (Himg - 1 - y1) / Himg}
    inner = erode(m, 3)
    res["hole_pixels"] = int(np.sum(inner & (~m)))
    prof = []
    for x in range(x0, x1 + 1):
        sel = m[:, x]
        if sel.sum() < 8:
            prof.append(np.nan)
            continue
        prof.append(float(np.mean(L[:, x][sel])))
    prof = np.array(prof)
    cx = (x0 + x1) // 2
    band = max(2, int(round((x1 - x0 + 1) * 0.018)))
    center = prof[max(0, cx - x0 - band): cx - x0 + band + 1]
    center = center[~np.isnan(center)]
    left = prof[[i for i in range(len(prof)) if x0 + i < cx - 3 * band and not np.isnan(prof[i])]]
    right = prof[[i for i in range(len(prof)) if x0 + i > cx + 3 * band and not np.isnan(prof[i])]]
    sides = np.concatenate([left, right])
    med = max(1e-6, float(np.nanmedian(prof)))
    res["centre_over_sides"] = (float(np.mean(center) / max(1e-6, np.mean(sides)))
                                if len(center) and len(sides) else None)
    n = len(prof)
    central = prof[int(n * 0.20):int(n * 0.80)]
    res["darkest_central_ratio"] = float(np.nanmin(central) / med)
    res["darkest_column_ratio"] = float(np.nanmin(prof) / med)
    return res


def pearl_checks():
    rows = []
    for deg in (0, 10, 20, 30, 40, 50, 60, 70, 80, 90):
        p = load(os.path.join(CHK, "pearl_%02d.png" % deg))
        f = load(os.path.join(CHK, "front_%02d.png" % deg))
        pm = (p[..., 0] > 0.55) & (p[..., 2] > 0.55) & (p[..., 1] < 0.30)
        fm = erode(mask_of(f), 2)
        rows.append({"deg": deg, "pearl_pixels": int(np.sum(pm)),
                     "violation_pixels": int(np.sum(pm & fm))})
    return rows


def label_font(sz):
    for p in (r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\msyhbd.ttc",
              r"C:\Windows\Fonts\simhei.ttf"):
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, sz)
            except Exception:
                pass
    return ImageFont.load_default()


def compose(images, caps, out_path, tile=768, cap_h=74, cols=3, pad=22,
            bg=(238, 236, 240)):
    tiles = []
    for p in images:
        im = Image.open(p).convert("RGBA")
        b = Image.new("RGBA", im.size, (*bg, 255))
        b.alpha_composite(im)
        tiles.append(b.convert("RGB").resize((tile, tile), Image.LANCZOS))
    rows = (len(tiles) + cols - 1) // cols
    W = tile * cols + pad * (cols + 1)
    H = (tile + cap_h) * rows + pad * (rows + 1)
    sheet = Image.new("RGB", (W, H), (250, 249, 251))
    dr = ImageDraw.Draw(sheet)
    f = label_font(34 if tile > 500 else 26)
    for i, (im, cap) in enumerate(zip(tiles, caps)):
        c, r = i % cols, i // cols
        x = pad + c * (tile + pad)
        y = pad + r * (tile + cap_h + pad)
        sheet.paste(im, (x, y))
        fs = f
        size = 34 if tile > 500 else 26
        while dr.textlength(cap, font=fs) > tile - 16 and size > 12:
            size -= 2
            fs = label_font(size)
        tw = dr.textlength(cap, font=fs)
        dr.text((x + (tile - tw) / 2, y + tile + 12), cap, fill=(58, 52, 68), font=fs)
    sheet.save(out_path)
    return out_path


def make_sheet():
    return compose(
        [os.path.join(OUT, "v9_white_closed_000.png"),
         os.path.join(OUT, "v9_white_half_045.png"),
         os.path.join(OUT, "v9_white_open_090.png")],
        ["闭合 θ=0°", "半开 θ=45°", "全开 θ=90°"],
        os.path.join(OUT, "v9_white_three_states.png"))


def make_evidence_sheet():
    return compose(
        [os.path.join(CHK, "diag_side_closed.png"),
         os.path.join(CHK, "diag_34_open.png"),
         os.path.join(CHK, "diag_front_bowl.png"),
         os.path.join(CHK, "diag_pearl_seat.png")],
        ["侧视·闭合：两瓣贴合无缝隙",
         "3/4 全开：底缘自然相连",
         "前瓣（托盘）：深凹碗面",
         "珍珠坐在托盘碗底"],
        os.path.join(OUT, "v9_white_structure_check.png"),
        tile=560, cols=2)


def make_frontview_sheet():
    return compose(
        [os.path.join(CHK, "frontview_closed_000.png"),
         os.path.join(CHK, "frontview_half_045.png"),
         os.path.join(CHK, "frontview_open_090.png")],
        ["严格正面（参考）闭合", "严格正面（参考）半开", "严格正面（参考）全开"],
        os.path.join(OUT, "v9_frontview_reference.png"))


def make_anim_sheet():
    """9 samples of the opening, 2 rows of 5/4, plus a 96px pet-size strip."""
    tiles = [os.path.join(CHK, "anim_%02d.png" % k) for k in range(9)]
    caps = ["θ=%d°" % round(90.0 * k / 8.0) for k in range(9)]
    p = compose(tiles, caps, os.path.join(OUT, "v9_opening_sequence.png"),
                tile=420, cols=5)
    # 96 px strip (the real pet size, x4 zoom with nearest so it stays honest)
    ims96 = []
    for f in [os.path.join(OUT, "v9_white_closed_000.png"),
              os.path.join(CHK, "anim_03.png"),
              os.path.join(CHK, "anim_05.png"),
              os.path.join(OUT, "v9_white_open_090.png")]:
        im = Image.open(f).convert("RGBA")
        bg = Image.new("RGBA", im.size, (238, 236, 240, 255))
        bg.alpha_composite(im)
        ims96.append(bg.convert("RGB").resize((96, 96), Image.LANCZOS))
    big = Image.new("RGB", (96 * 4 + 50, 116), (250, 249, 251))
    for i, im in enumerate(ims96):
        big.paste(im, (10 + i * 106, 10))
    big = big.resize((big.width * 4, big.height * 4), Image.NEAREST)
    big.save(os.path.join(OUT, "v9_preview_96px_x4.png"))
    return p


def make_parts_sheet():
    return compose(
        [os.path.join(CHK, "parts_closed_000.png"),
         os.path.join(CHK, "parts_half_045.png"),
         os.path.join(CHK, "parts_open_090.png")],
        ["前瓣（深灰）覆盖后瓣 — 闭合", "前瓣（深灰）向前下翻 — 半开",
         "前瓣（深灰）平放成托盘 — 全开"],
        os.path.join(OUT, "v9_parts_split.png"), tile=420, cols=3)


def make_silhouettes():
    keys = ["v9_white_closed_000.png", "v9_white_half_045.png", "v9_white_open_090.png"]
    ims = []
    for f in keys:
        m = mask_of(load(os.path.join(OUT, f)))
        h, w = m.shape
        rgb = np.zeros((h, w, 3), dtype=np.uint8)
        rgb[m] = (235, 233, 240)
        rgb[~m] = (38, 36, 44)
        ims.append(Image.fromarray(rgb))
    w, h = ims[0].size
    pad = 12
    sheet = Image.new("RGB", (w * 3 + pad * 4, h + pad * 2), (20, 19, 24))
    for i, im in enumerate(ims):
        sheet.paste(im, (pad + i * (w + pad), pad))
    p = os.path.join(OUT, "v9_silhouettes.png")
    sheet.save(p)
    return p


if __name__ == "__main__":
    RES["closed"] = state_metrics(os.path.join(OUT, "v9_white_closed_000.png"))
    RES["half"] = state_metrics(os.path.join(OUT, "v9_white_half_045.png"))
    RES["open"] = state_metrics(os.path.join(OUT, "v9_white_open_090.png"))
    RES["pearl_angles"] = pearl_checks()
    RES["sheet"] = make_sheet()
    RES["evidence"] = make_evidence_sheet()
    RES["frontview"] = make_frontview_sheet()
    RES["anim"] = make_anim_sheet()
    RES["parts"] = make_parts_sheet()
    RES["silhouettes"] = make_silhouettes()
    with open(os.path.join(PROJ, "analysis_v9.json"), "w", encoding="utf-8") as fh:
        json.dump(RES, fh, ensure_ascii=False, indent=2)
    print(json.dumps({"closed": {k: RES["closed"][k] for k in
                                 ("w", "h", "aspect_w_over_h", "margin_left", "margin_bottom",
                                  "centre_over_sides", "darkest_central_ratio", "hole_pixels")},
                      "open": {k: RES["open"][k] for k in
                               ("w", "h", "aspect_w_over_h", "margin_bottom", "margin_top")},
                      "pearl": RES["pearl_angles"]}, ensure_ascii=False, indent=1))










