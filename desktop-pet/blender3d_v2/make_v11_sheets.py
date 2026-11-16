# -*- coding: utf-8 -*-
"""v11 deliverable sheets: 3 states, 96px check, before/after (v8 -> v11), white/dark."""
import json
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFont

PROJ = r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"
OUT = os.path.join(PROJ, "renders")
WHITE = (255, 255, 255)
DARK = (26, 23, 32)
BG = (238, 236, 240)
LIGHT = (250, 249, 251)

FILES = {"closed": "000", "half": "045", "open": "090"}
CAPS = {"closed": "闭合 θ=0°", "half": "半开 θ=45°", "open": "全开 θ=90°"}


def font(sz):
    for p in (r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf"):
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, sz)
            except Exception:
                pass
    return ImageFont.load_default()


def comp(path, bg, size=None):
    im = Image.open(path).convert("RGBA")
    b = Image.new("RGBA", im.size, (*bg, 255))
    b.alpha_composite(im)
    im = b.convert("RGB")
    if size:
        im = im.resize((size, size), Image.LANCZOS)
    return im


def v11(key):
    return os.path.join(OUT, "v11_white_%s_%s.png" % (key, FILES[key]))


def v8(key):
    return os.path.join(OUT, "v8_white_%s_%s.png" % (key, FILES[key]))


def grid(tiles, caps, out, tile=430, cols=2, pad=16, cap_h=42, bg=LIGHT,
         cap_color=(58, 52, 68)):
    rows = (len(tiles) + cols - 1) // cols
    W = cols * (tile + pad) + pad
    H = rows * (tile + cap_h + pad) + pad
    sheet = Image.new("RGB", (W, H), bg)
    dr = ImageDraw.Draw(sheet)
    for i, (im, cap) in enumerate(zip(tiles, caps)):
        c, r = i % cols, i // cols
        x, y = pad + c * (tile + pad), pad + r * (tile + cap_h + pad)
        sheet.paste(im, (x, y))
        size = 26
        while dr.textlength(cap, font=font(size)) > tile - 10 and size > 12:
            size -= 2
        f = font(size)
        tw = dr.textlength(cap, font=f)
        dr.text((x + (tile - tw) / 2, y + tile + 8), cap, fill=cap_color, font=f)
    sheet.save(out)
    return out


def stats(path):
    a = np.asarray(Image.open(path).convert("RGBA")).astype(np.float32) / 255.0
    m = a[..., 3] > 0.5
    L = (0.2126 * a[..., 0] + 0.7152 * a[..., 1] + 0.0722 * a[..., 2])[m]
    mx = a[..., :3].max(axis=2)[m]
    mn = a[..., :3].min(axis=2)[m]
    sat = np.where(mx > 1e-4, (mx - mn) / np.maximum(mx, 1e-4), 0.0)
    return {"mean": round(float(L.mean()), 4), "p1": round(float(np.percentile(L, 1)), 4),
            "p99": round(float(np.percentile(L, 99)), 4),
            "sat_mean": round(float(sat.mean()), 4),
            "clipped_pct": round(float(np.sum(mx > 0.995) / max(1, m.sum())) * 100, 3),
            "black_pct": round(float(np.sum(mx < 0.02) / max(1, m.sum())) * 100, 3)}


def main():
    rep = {"stats": {}, "files": {}}
    order = ["closed", "half", "open"]

    # 1) three states on a light card stock
    rep["files"]["three_states"] = grid(
        [comp(v11(k), BG, 430) for k in order], [CAPS[k] for k in order],
        os.path.join(OUT, "v11_white_three_states.png"), tile=430, cols=3, bg=LIGHT)

    # 2) 96 px real-size check (open state), 4x nearest so the texture can be judged
    op = comp(v11("open"), BG, 96)
    strip = Image.new("RGB", (96 * 3 + 40, 96 + 30), LIGHT)
    for i, im in enumerate([comp(v11("closed"), BG, 96), comp(v11("half"), BG, 96), op]):
        strip.paste(im, (10 + i * 106, 10))
    big = strip.resize((strip.width * 4, strip.height * 4), Image.NEAREST)
    rep["files"]["check96"] = os.path.join(OUT, "v11_96px_check.png")
    big.save(rep["files"]["check96"])
    # also a pure 96 px png of the open state (no upscale)
    op.save(os.path.join(OUT, "v11_open_96px.png"))

    # 3) before / after (v8 -> v11)
    tiles, caps = [], []
    for k, cap in (("closed", "闭合"), ("open", "全开")):
        tiles.append(comp(v8(k), BG, 430))
        caps.append("%s · 调之前（v8）" % cap)
        tiles.append(comp(v11(k), BG, 430))
        caps.append("%s · 调之后（v11）" % cap)
    rep["files"]["before_after"] = grid(
        tiles, caps, os.path.join(OUT, "v11_before_after.png"), tile=430, cols=2)

    # 4) white / dark composites
    rep["files"]["on_white"] = grid(
        [comp(v11(k), WHITE, 420) for k in order], [CAPS[k] for k in order],
        os.path.join(OUT, "v11_on_white.png"), tile=420, cols=3, bg=(245, 245, 247))
    rep["files"]["on_dark"] = grid(
        [comp(v11(k), DARK, 420) for k in order], [CAPS[k] for k in order],
        os.path.join(OUT, "v11_on_dark.png"), tile=420, cols=3, bg=(40, 36, 48),
        cap_color=(226, 220, 236))

    for k in order:
        rep["stats"][k] = stats(v11(k))
    with open(os.path.join(PROJ, "material_qa_v11.json"), "w", encoding="utf-8") as fh:
        json.dump(rep, fh, ensure_ascii=False, indent=1)
    print(json.dumps(rep, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()


