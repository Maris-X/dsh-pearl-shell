# -*- coding: utf-8 -*-
"""Material look-dev deliverable sheets for v8 (before/after, white/dark composites)."""
import json
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFont

PROJ = r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"
OUT = os.path.join(PROJ, "renders")

WHITE = (255, 255, 255)
DARK = (26, 23, 32)
LIGHT_BG = (250, 249, 251)


def font(sz):
    for p in (r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf"):
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, sz)
            except Exception:
                pass
    return ImageFont.load_default()


def load(path):
    return Image.open(path).convert("RGBA")


def composited(path, bg, size=None):
    im = load(path)
    b = Image.new("RGBA", im.size, (*bg, 255))
    b.alpha_composite(im)
    im = b.convert("RGB")
    if size:
        im = im.resize((size, size), Image.LANCZOS)
    return im


def grid(tiles, caps, out_path, tile=430, cols=2, pad=16, cap_h=40,
         bg=LIGHT_BG, cap_color=(58, 52, 68)):
    rows = (len(tiles) + cols - 1) // cols
    W = cols * (tile + pad) + pad
    H = rows * (tile + cap_h + pad) + pad
    sheet = Image.new("RGB", (W, H), bg)
    dr = ImageDraw.Draw(sheet)
    f = font(26)
    for i, (im, cap) in enumerate(zip(tiles, caps)):
        c, r = i % cols, i // cols
        x, y = pad + c * (tile + pad), pad + r * (tile + cap_h + pad)
        sheet.paste(im, (x, y))
        fs = f
        size = 26
        while dr.textlength(cap, font=fs) > tile - 10 and size > 12:
            size -= 2
            fs = font(size)
        tw = dr.textlength(cap, font=fs)
        dr.text((x + (tile - tw) / 2, y + tile + 8), cap, fill=cap_color, font=fs)
    sheet.save(out_path)
    return out_path


def stats(path):
    a = np.asarray(load(path)).astype(np.float32) / 255.0
    m = a[..., 3] > 0.5
    L = (0.2126 * a[..., 0] + 0.7152 * a[..., 1] + 0.0722 * a[..., 2])[m]
    mx = a[..., :3].max(axis=2)[m]
    mn = a[..., :3].min(axis=2)[m]
    sat = np.where(mx > 1e-4, (mx - mn) / np.maximum(mx, 1e-4), 0.0)
    return {"mean": round(float(L.mean()), 4),
            "p1": round(float(np.percentile(L, 1)), 4),
            "p99": round(float(np.percentile(L, 99)), 4),
            "sat_mean": round(float(sat.mean()), 4),
            "clipped_pct": round(float(np.sum(mx > 0.995) / max(1, m.sum())) * 100, 3),
            "black_pct": round(float(np.sum(mx < 0.02) / max(1, m.sum())) * 100, 3)}


def main():
    states = [("closed", "闭合 θ=0°"), ("half", "半开 θ=45°"), ("open", "全开 θ=90°")]
    rep = {"stats": {}}

    # 1) before / after (v7 vs v8) on the closed and the open state
    tiles, caps = [], []
    for key, cap in (("closed", "闭合"), ("open", "全开")):
        tiles.append(composited(os.path.join(OUT, "v7_white_%s_%s.png" % (
            key, {"closed": "000", "open": "090"}[key])), (238, 236, 240), 430))
        caps.append("%s · 调之前（v7）" % cap)
        tiles.append(composited(os.path.join(OUT, "v8_white_%s_%s.png" % (
            key, {"closed": "000", "open": "090"}[key])), (238, 236, 240), 430))
        caps.append("%s · 调之后（v8）" % cap)
    rep["before_after"] = grid(tiles, caps, os.path.join(OUT, "v8_before_after.png"))

    # 2) on white background
    rep["on_white"] = grid(
        [composited(os.path.join(OUT, "v8_white_%s_%s.png" % (
            k, {"closed": "000", "half": "045", "open": "090"}[k])), WHITE, 420)
         for k, _ in states],
        [c for _, c in states], os.path.join(OUT, "v8_on_white.png"),
        tile=420, cols=3, bg=(245, 245, 247))

    # 3) on dark background
    rep["on_dark"] = grid(
        [composited(os.path.join(OUT, "v8_white_%s_%s.png" % (
            k, {"closed": "000", "half": "045", "open": "090"}[k])), DARK, 420)
         for k, _ in states],
        [c for _, c in states], os.path.join(OUT, "v8_on_dark.png"),
        tile=420, cols=3, bg=(40, 36, 48), cap_color=(226, 220, 236))

    # 4) 96 px check strip (white + dark, x4 nearest)
    strip = Image.new("RGB", (96 * 3 + 40, 96 * 2 + 30), (250, 249, 251))
    for i, (k, _) in enumerate(states):
        p = os.path.join(OUT, "v8_white_%s_%s.png" % (
            k, {"closed": "000", "half": "045", "open": "090"}[k]))
        strip.paste(composited(p, WHITE, 96), (10 + i * 106, 10))
        strip.paste(composited(p, DARK, 96), (10 + i * 106, 116))
    big = strip.resize((strip.width * 4, strip.height * 4), Image.NEAREST)
    rep["strip96"] = os.path.join(OUT, "v8_96px_check.png")
    big.save(rep["strip96"])

    for k, _ in states:
        p = os.path.join(OUT, "v8_white_%s_%s.png" % (
            k, {"closed": "000", "half": "045", "open": "090"}[k]))
        rep["stats"][k] = stats(p)
    with open(os.path.join(PROJ, "material_qa_v8.json"), "w", encoding="utf-8") as fh:
        json.dump(rep, fh, ensure_ascii=False, indent=1)
    print(json.dumps(rep, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
