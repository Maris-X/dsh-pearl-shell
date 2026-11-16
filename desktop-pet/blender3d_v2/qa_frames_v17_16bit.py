# -*- coding: utf-8 -*-
"""Contact sheet + QA for the 16-bit sequence (reads RGBA16 via png16_probe)."""
import json
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from png16_probe import read_png16

PROJ = r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"
FR = os.path.join(PROJ, "frames_v17_16bit")
OUT = os.path.join(PROJ, "renders")


def font(sz):
    for p in (r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf"):
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, sz)
            except Exception:
                pass
    return ImageFont.load_default()


def load8(i):
    """Read a 16-bit frame and hand back 8-bit RGB for compositing."""
    a = read_png16(os.path.join(FR, "shell_%02d.png" % i))
    return (a.astype(np.float32) / 257.0).clip(0, 255).astype(np.uint8)


def main():
    meta = json.load(open(os.path.join(FR, "meta.json"), encoding="utf-8"))
    n = meta["count"]
    qa = {"frames": n, "bit_depth": 16, "checks": {}}

    boxes, trans = [], []
    for i in range(n):
        a = read_png16(os.path.join(FR, "shell_%02d.png" % i))
        al = a[..., 3]
        m = al > 32768
        ys, xs = np.where(m)
        boxes.append([int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())])
        trans.append(bool(al[0, 0] == 0 and al[0, -1] == 0
                          and al[-1, 0] == 0 and al[-1, -1] == 0))
    arr = np.array(boxes)
    cx = (arr[:, 0] + arr[:, 2]) / 2.0

    qa["checks"]["1_size_stability"] = {
        "bbox_w_spread": int(arr[:, 2].max() - arr[:, 0].min()
                             - (arr[:, 2].min() - arr[:, 0].min())) if False else int(
            (arr[:, 2] - arr[:, 0]).max() - (arr[:, 2] - arr[:, 0]).min()),
        "left_anchor_spread": int(arr[:, 0].max() - arr[:, 0].min()),
        "right_anchor_spread": int(arr[:, 2].max() - arr[:, 2].min()),
        "top_anchor_spread": int(arr[:, 1].max() - arr[:, 1].min()),
        "centre_x_spread": round(float(cx.max() - cx.min()), 2),
    }
    qa["checks"]["2_transparent_bg"] = {"all_transparent": bool(all(trans)),
                                        "fail_frames": [i for i, ok in enumerate(trans) if not ok]}

    # contact sheet
    tile, pad, cap = 210, 10, 22
    cols = 5
    rows = (n + cols - 1) // cols
    sheet = Image.new("RGB", (cols * (tile + pad) + pad,
                              rows * (tile + cap + pad) + pad), (250, 249, 251))
    dr = ImageDraw.Draw(sheet)
    f = font(13)
    for i in range(n):
        a8 = load8(i)
        im = Image.fromarray(a8, "RGBA")
        bg = Image.new("RGBA", im.size, (238, 236, 240, 255))
        bg.alpha_composite(im)
        c, r = i % cols, i // cols
        x, y = pad + c * (tile + pad), pad + r * (tile + cap + pad)
        sheet.paste(bg.convert("RGB").resize((tile, tile), Image.LANCZOS), (x, y))
        dr.text((x + 3, y + tile + 3),
                "f%02d θ=%.0f°" % (i, meta["frames"][i]["theta_deg"]),
                fill=(60, 55, 70), font=f)
    cs = os.path.join(OUT, "v17_16bit_contact.png")
    sheet.save(cs)
    qa["contact_sheet"] = cs
    qa["timing"] = meta["timing"]

    with open(os.path.join(PROJ, "frames_v17_16bit_qa.json"), "w", encoding="utf-8") as fh:
        json.dump(qa, fh, ensure_ascii=False, indent=1)
    print(json.dumps(qa, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
