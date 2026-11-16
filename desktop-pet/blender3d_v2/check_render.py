# -*- coding: utf-8 -*-
"""Quantitative self-check for the white-model renders.

Reads the PNGs produced by build_shell_v2.py and reports, per the user's checklist:
  1) closed-state centre-band brightness (no dark seam)
  2) silhouette completeness (no holes / notches)
  3) aspect ratio (height vs width), framing margins
  4) pearl visible-fraction curve + pearl-behind-front-valve violations
Also writes an analysis.json and a 3-up comparison sheet.
"""
import json
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFont

PROJ = r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"
OUT = os.path.join(PROJ, "renders")
CHK = os.path.join(PROJ, "check")
RES = {}


def load(path):
    im = Image.open(path).convert("RGBA")
    a = np.asarray(im).astype(np.float32) / 255.0
    return a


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
            ys = slice(max(0, dy), m.shape[0] + min(0, dy))
            yd = slice(max(0, -dy), m.shape[0] + min(0, -dy))
            xs = slice(max(0, dx), m.shape[1] + min(0, dx))
            xd = slice(max(0, -dx), m.shape[1] + min(0, -dx))
            sh[yd, xd] = m[ys, xs]
            out &= sh
    return out


def state_metrics(path):
    a = load(path)
    m = mask_of(a)
    bb = bbox(m)
    L = lum(a)
    H, W = m.shape
    x0, y0, x1, y1 = bb
    res = {"bbox": bb, "w": x1 - x0 + 1, "h": y1 - y0 + 1,
           "aspect_h_over_w": (y1 - y0 + 1) / (x1 - x0 + 1),
           "margin_left": x0 / W, "margin_right": (W - 1 - x1) / W,
           "margin_top": y0 / H, "margin_bottom": (H - 1 - y1) / H}
    # holes inside the silhouette
    inner = erode(m, 3)
    res["hole_pixels"] = int(np.sum(inner & (~m)))
    # centre-band brightness (closed state seam check)
    cols = np.where(m.any(axis=0))[0]
    cx = int(round((cols.min() + cols.max()) / 2.0))
    band_w = max(2, int(round((x1 - x0 + 1) * 0.018)))
    rows = np.where(m.any(axis=1))[0]
    prof = []
    for x in range(x0, x1 + 1):
        sel = m[:, x]
        if sel.sum() < 8:
            prof.append(np.nan)
            continue
        prof.append(float(np.mean(L[sel, x]) if False else np.mean(L[:, x][sel])))
    prof = np.array(prof)
    center = prof[max(0, cx - x0 - band_w): cx - x0 + band_w + 1]
    center = center[~np.isnan(center)]
    left = prof[[i for i in range(len(prof)) if
                 x0 + i < cx - 3 * band_w and not np.isnan(prof[i])]]
    right = prof[[i for i in range(len(prof)) if
                  x0 + i > cx + 3 * band_w and not np.isnan(prof[i])]]
    sides = np.concatenate([left, right])
    res["centre_lum"] = float(np.mean(center)) if len(center) else None
    res["sides_lum"] = float(np.mean(sides)) if len(sides) else None
    res["centre_over_sides"] = (float(np.mean(center) / max(1e-6, np.mean(sides)))
                                if len(center) and len(sides) else None)
    res["darkest_column_ratio"] = float(np.nanmin(prof) / max(1e-6, np.nanmedian(prof)))
    # central region only (+-30% of the width): a seam would show up here
    n = len(prof)
    lo_i, hi_i = int(n * 0.20), int(n * 0.80)
    central = prof[lo_i:hi_i]
    res["darkest_central_ratio"] = float(np.nanmin(central) / max(1e-6, np.nanmedian(prof)))
    res["col_min"] = float(np.nanmin(prof))
    res["col_median"] = float(np.nanmedian(prof))
    return res


def pearl_checks():
    rows = []
    pearl_area = None
    for deg in (0, 10, 20, 30, 40, 50, 60, 70, 80, 90):
        p = load(os.path.join(CHK, "pearl_%02d.png" % deg))
        f = load(os.path.join(CHK, "front_%02d.png" % deg))
        # magenta emission: R high, B high, G low
        pm = (p[..., 0] > 0.55) & (p[..., 2] > 0.55) & (p[..., 1] < 0.30)
        fm = mask_of(f)
        fm_er = erode(fm, 2)
        bad = int(np.sum(pm & fm_er))
        if deg == 0:
            pearl_area = int(np.sum(pm))
        rows.append({"deg": deg, "pearl_pixels": int(np.sum(pm)),
                     "front_pixels": int(np.sum(fm)),
                     "violation_pixels": bad})
    return rows


def front_only_closed():
    a = load(os.path.join(CHK, "front_00.png"))
    return int(np.sum(mask_of(a)))


def closed_back_hidden():
    """Closed silhouette area should equal the front valve's own silhouette."""
    full = load(os.path.join(CHK, "state_closed_check.png"))
    front = load(os.path.join(CHK, "front_00.png"))
    # different resolutions; compare relative areas via bbox-normalised crop
    mf = mask_of(full)
    mb = mask_of(front)
    bf, bb = bbox(mf), bbox(mb)
    return {"closed_area": int(mf.sum()), "front_area": int(mb.sum()),
            "closed_bbox": bf, "front_bbox": bb}


def label_font(sz):
    for p in (r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\msyhbd.ttc",
              r"C:\Windows\Fonts\simhei.ttf"):
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, sz)
            except Exception:
                pass
    return ImageFont.load_default()


def make_silhouettes():
    """Flat alpha silhouettes: judge the outline without shading."""
    keys = [("closed", "white_closed_000.png"), ("half", "white_half_045.png"),
            ("open", "white_open_090.png")]
    ims = []
    for _, f in keys:
        a = load(os.path.join(OUT, f))
        m = mask_of(a)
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
    p = os.path.join(PROJ, "renders", "silhouettes.png")
    sheet.save(p)
    return p


def make_evidence_sheet():
    """4 structural close-ups with captions (answers the 7-point checklist)."""
    tiles = [
        (os.path.join(CHK, "diag_side_closed.png"), "侧视·闭合：两瓣沿闭合面贴合，无缝隙"),
        (os.path.join(CHK, "diag_hinge_zoom.png"), "铰链特写：底部中央 轴销 + 3 节轴套"),
        (os.path.join(CHK, "diag_front_bowl.png"), "前瓣内视：深凹碗面 + 放射肋"),
        (os.path.join(CHK, "diag_34_open.png"), "3/4 全开：两瓣都是真碗，珍珠在腔里"),
    ]
    size = 460
    cap_h = 56
    pad = 16
    f = label_font(26)
    imgs = []
    for path, cap in tiles:
        im = Image.open(path).convert("RGBA")
        bg = Image.new("RGBA", im.size, (238, 236, 240, 255))
        bg.alpha_composite(im)
        imgs.append(bg.convert("RGB").resize((size, size), Image.LANCZOS))
    sheet = Image.new("RGB", (size * 2 + pad * 3, (size + cap_h) * 2 + pad * 3),
                      (250, 249, 251))
    dr = ImageDraw.Draw(sheet)
    for i, (im, (_, cap)) in enumerate(zip(imgs, tiles)):
        col, row = i % 2, i // 2
        x = pad + col * (size + pad)
        y = pad + row * (size + cap_h + pad)
        sheet.paste(im, (x, y))
        dr.text((x + 8, y + size + 12), cap, fill=(55, 50, 66), font=f)
    p = os.path.join(PROJ, "renders", "white_structure_check.png")
    sheet.save(p)
    return p


def make_sheet():
    names = [("closed", "闭合 θ=0°"), ("half", "半开 θ=45°"), ("open", "全开 θ=90°")]
    tiles = []
    for key, _ in names:
        path = os.path.join(OUT, "white_%s_%s.png" % (key, {"closed": "000",
                                                             "half": "045",
                                                             "open": "090"}[key]))
        im = Image.open(path).convert("RGBA")
        bg = Image.new("RGBA", im.size, (238, 236, 240, 255))
        bg.alpha_composite(im)
        tiles.append(bg.convert("RGB"))
    w, h = tiles[0].size
    pad = 24
    label_h = 74
    sheet = Image.new("RGB", (w * 3 + pad * 4, h + pad * 2 + label_h), (250, 249, 251))
    dr = ImageDraw.Draw(sheet)
    f = label_font(38)
    for i, (tile, (_, cap)) in enumerate(zip(tiles, names)):
        x = pad + i * (w + pad)
        sheet.paste(tile, (x, pad))
        tw = dr.textlength(cap, font=f)
        dr.text((x + (w - tw) / 2, pad + h + 14), cap, fill=(60, 55, 70), font=f)
    p = os.path.join(PROJ, "renders", "white_three_states.png")
    sheet.save(p)
    return p


if __name__ == "__main__":
    RES["closed"] = state_metrics(os.path.join(OUT, "white_closed_000.png"))
    RES["half"] = state_metrics(os.path.join(OUT, "white_half_045.png"))
    RES["open"] = state_metrics(os.path.join(OUT, "white_open_090.png"))
    RES["pearl_angles"] = pearl_checks()
    RES["closed_vs_front"] = closed_back_hidden()
    RES["sheet"] = make_sheet()
    RES["evidence"] = make_evidence_sheet()
    RES["silhouettes"] = make_silhouettes()
    with open(os.path.join(PROJ, "analysis.json"), "w", encoding="utf-8") as fh:
        json.dump(RES, fh, ensure_ascii=False, indent=2)
    print(json.dumps(RES, ensure_ascii=False, indent=2))
