# -*- coding: utf-8 -*-
"""Assemble preview assets from frames/: GIF, contact sheet, 96px strip, QA json."""
import json
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFont

PROJ = r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"
FR = os.path.join(PROJ, "frames")
OUT = os.path.join(PROJ, "renders")
BG = (238, 236, 240)


def frame_paths():
    meta = json.load(open(os.path.join(FR, "meta.json"), encoding="utf-8"))
    return meta, [os.path.join(FR, r["file"]) for r in meta["frames"]]


def font(sz):
    for p in (r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf"):
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, sz)
            except Exception:
                pass
    return ImageFont.load_default()


def on_bg(path, size=None, bg=BG):
    im = Image.open(path).convert("RGBA")
    b = Image.new("RGBA", im.size, (*bg, 255))
    b.alpha_composite(im)
    im = b.convert("RGB")
    if size:
        im = im.resize((size, size), Image.LANCZOS)
    return im


def main():
    meta, paths = frame_paths()
    n = len(paths)
    qa = {"count": n, "fps": meta.get("fps", 20)}

    # ---- 1) GIF (256 px, 20 fps, light background, loops)
    gif_frames = [on_bg(p, 256) for p in paths]
    gif_path = os.path.join(OUT, "v7_opening_preview.gif")
    gif_frames[0].save(gif_path, save_all=True, append_images=gif_frames[1:],
                       duration=int(1000 / meta.get("fps", 20)), loop=0,
                       disposal=2, optimize=False)
    qa["gif"] = gif_path

    # ---- 2) contact sheet 5 x 5
    tile, pad, cap = 190, 10, 24
    cols = 5
    rows = (n + cols - 1) // cols
    sheet = Image.new("RGB", (cols * (tile + pad) + pad, rows * (tile + cap + pad) + pad),
                      (250, 249, 251))
    dr = ImageDraw.Draw(sheet)
    f = font(14)
    for i, p in enumerate(paths):
        c, r = i % cols, i // cols
        x, y = pad + c * (tile + pad), pad + r * (tile + cap + pad)
        sheet.paste(on_bg(p, tile), (x, y))
        cap_t = "f%02d θ=%.0f°" % (i, meta["frames"][i]["theta_deg"])
        dr.text((x + 3, y + tile + 4), cap_t, fill=(60, 55, 70), font=f)
    cs_path = os.path.join(OUT, "v7_sequence_contact.png")
    sheet.save(cs_path)
    qa["contact"] = cs_path

    # ---- 3) 96 px strip (pet size, 4 key frames, nearest x4)
    picks = [0, 8, 16, 24]
    strip = Image.new("RGB", (96 * 4 + 50, 116), (250, 249, 251))
    for i, idx in enumerate(picks):
        strip.paste(on_bg(paths[idx], 96), (10 + i * 106, 10))
    big = strip.resize((strip.width * 4, strip.height * 4), Image.NEAREST)
    p96 = os.path.join(OUT, "v7_sequence_96px_x4.png")
    big.save(p96)
    qa["strip96"] = p96

    # ---- 4) QA: alpha bbox per frame (no clipping) + pearl visibility curve
    boxes, areas = [], []
    for p in paths:
        a = np.asarray(Image.open(p).convert("RGBA"))[..., 3].astype(np.float32) / 255.0
        m = a > 0.5
        ys, xs = np.where(m)
        boxes.append([int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())])
        areas.append(int(m.sum()))
    arr = np.array(boxes)
    qa["alpha_bbox_union"] = [int(arr[:, 0].min()), int(arr[:, 1].min()),
                              int(arr[:, 2].max()), int(arr[:, 3].max())]
    qa["margins_px"] = {"left": int(arr[:, 0].min()),
                        "right": int(511 - arr[:, 2].max()),
                        "top": int(arr[:, 1].min()),
                        "bottom": int(511 - arr[:, 3].max())}
    qa["area_px_min_max"] = [min(areas), max(areas)]
    with open(os.path.join(PROJ, "sequence_qa.json"), "w", encoding="utf-8") as fh:
        json.dump(qa, fh, ensure_ascii=False, indent=1)
    print(json.dumps(qa, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
