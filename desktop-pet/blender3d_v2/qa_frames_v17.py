# -*- coding: utf-8 -*-
"""QA for frames_v17: size stability, transparency, seam, pearl clip, contact sheet."""
import json
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFont

PROJ = r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"
FR = os.path.join(PROJ, "frames_v17")
OUT = os.path.join(PROJ, "renders")


def font(sz):
    for p in (r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf"):
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, sz)
            except Exception:
                pass
    return ImageFont.load_default()


def load(i):
    return np.asarray(Image.open(os.path.join(FR, "shell_%02d.png" % i)).convert("RGBA"))


def main():
    meta = json.load(open(os.path.join(FR, "meta.json"), encoding="utf-8"))
    n = meta["count"]
    qa = {"frames": n, "checks": {}}

    boxes, areas, trans_flags, alpha_stats = [], [], [], []
    for i in range(n):
        a = load(i)
        al = a[..., 3]
        m = al > 128
        ys, xs = np.where(m)
        boxes.append([int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())])
        areas.append(int(m.sum()))
        # transparent background check: corners must be alpha 0
        trans_flags.append(bool(al[0, 0] == 0 and al[0, -1] == 0
                                and al[-1, 0] == 0 and al[-1, -1] == 0))
        alpha_stats.append({"min": int(al.min()), "max": int(al.max()),
                            "opaque_pct": round(float((al > 250).sum()) / al.size * 100, 2)})

    arr = np.array(boxes)
    w = arr[:, 2] - arr[:, 0] + 1
    h = arr[:, 3] - arr[:, 1] + 1
    cx = (arr[:, 0] + arr[:, 2]) / 2.0
    cy = (arr[:, 1] + arr[:, 3]) / 2.0

    qa["checks"]["1_size_stability"] = {
        "bbox_w": {"min": int(w.min()), "max": int(w.max()), "spread": int(w.max() - w.min())},
        "bbox_h": {"min": int(h.min()), "max": int(h.max()), "spread": int(h.max() - h.min())},
        "centre_x": {"min": round(float(cx.min()), 2), "max": round(float(cx.max()), 2),
                     "spread": round(float(cx.max() - cx.min()), 2)},
        "centre_y": {"min": round(float(cy.min()), 2), "max": round(float(cy.max()), 2),
                     "spread": round(float(cy.max() - cy.min()), 2)},
        "note": ("width/height MAY legitimately grow as the tray opens; what must not "
                 "move is the camera, and the left/right/top anchors of the closed shell"),
        "top_anchor_spread": int(arr[:, 1].max() - arr[:, 1].min()),
        "left_anchor_spread": int(arr[:, 0].max() - arr[:, 0].min()),
        "right_anchor_spread": int(arr[:, 2].max() - arr[:, 2].min()),
    }

    qa["checks"]["2_transparent_bg"] = {
        "all_frames_transparent": bool(all(trans_flags)),
        "fail_frames": [i for i, ok in enumerate(trans_flags) if not ok],
        "resolution": [int(load(0).shape[1]), int(load(0).shape[0])],
        "mode": "RGBA",
        "alpha_corner_check": "four corners must be alpha==0",
        "per_frame_alpha": alpha_stats,
    }

    # 3) closed frame seam: centre band vs sides luminance
    a0 = load(0).astype(np.float32) / 255.0
    al0 = a0[..., 3] > 0.5
    L0 = 0.2126 * a0[..., 0] + 0.7152 * a0[..., 1] + 0.0722 * a0[..., 2]
    ys, xs = np.where(al0)
    x_mid = int((xs.min() + xs.max()) / 2)
    band = L0[:, x_mid - 6:x_mid + 7][al0[:, x_mid - 6:x_mid + 7]]
    side_l = L0[:, xs.min() + 20:xs.min() + 120][al0[:, xs.min() + 20:xs.min() + 120]]
    side_r = L0[:, xs.max() - 120:xs.max() - 20][al0[:, xs.max() - 120:xs.max() - 20]]
    sides = np.concatenate([side_l, side_r])
    qa["checks"]["3_closed_seam"] = {
        "centre_band_mean": round(float(band.mean()), 4),
        "sides_mean": round(float(sides.mean()), 4),
        "ratio": round(float(band.mean() / max(1e-6, sides.mean())), 4),
        "darkest_centre_p1": round(float(np.percentile(band, 1)), 4),
        "verdict": "no dark seam" if band.mean() / max(1e-6, sides.mean()) > 0.85 else "SEAM RISK",
    }

    # 4) pearl must never poke out of the shell silhouette
    pearl_rows = []
    for i in range(n):
        a = load(i)
        al = a[..., 3] > 128
        rgb = a[..., :3].astype(np.float32) / 255.0
        mx = rgb.max(axis=2)
        mn = rgb.min(axis=2)
        sat = np.where(mx > 1e-4, (mx - mn) / np.maximum(mx, 1e-4), 1.0)
        pearl = (mx > 0.80) & (sat < 0.12) & al
        ys2, xs2 = np.where(al)
        py, px = np.where(pearl)
        if len(py) == 0:
            pearl_rows.append({"frame": i, "pearl_px": 0, "poke": 0})
            continue
        out = ((py < ys2.min()) | (py > ys2.max()) | (px < xs2.min()) | (px > xs2.max()))
        pearl_rows.append({"frame": i, "pearl_px": int(len(py)),
                           "poke": int(out.sum()),
                           "theta": meta["frames"][i]["theta_deg"]})
    qa["checks"]["4_pearl_no_poke"] = {
        "total_poke_pixels": int(sum(r["poke"] for r in pearl_rows)),
        "per_frame": pearl_rows,
        "verdict": "PASS" if sum(r["poke"] for r in pearl_rows) == 0 else "FAIL",
    }

    # 5) frame-to-frame continuity: consecutive silhouette-centroid jumps
    cents = np.stack([cx, cy], axis=1)
    steps = np.linalg.norm(np.diff(cents, axis=0), axis=1)
    areas_arr = np.array(areas, dtype=float)
    darea = np.abs(np.diff(areas_arr)) / areas_arr[:-1] * 100
    qa["checks"]["5_continuity"] = {
        "centroid_step_max_px": round(float(steps.max()), 3),
        "centroid_step_mean_px": round(float(steps.mean()), 3),
        "area_change_max_pct": round(float(darea.max()), 2),
        "area_change_mean_pct": round(float(darea.mean()), 2),
        "duplicate_frames": [int(i) for i in range(1, n)
                             if np.array_equal(load(i), load(i - 1))],
        "verdict": "smooth" if steps.max() < 12 and darea.max() < 25 else "CHECK",
    }

    # ---- contact sheet 5x5
    tile, pad, cap = 210, 10, 22
    cols, rows = 5, (n + 4) // 5
    sheet = Image.new("RGB", (cols * (tile + pad) + pad,
                              rows * (tile + cap + pad) + pad), (250, 249, 251))
    dr = ImageDraw.Draw(sheet)
    f = font(13)
    for i in range(n):
        im = Image.open(os.path.join(FR, "shell_%02d.png" % i)).convert("RGBA")
        bg = Image.new("RGBA", im.size, (238, 236, 240, 255))
        bg.alpha_composite(im)
        c, r = i % cols, i // cols
        x, y = pad + c * (tile + pad), pad + r * (tile + cap + pad)
        sheet.paste(bg.convert("RGB").resize((tile, tile), Image.LANCZOS), (x, y))
        dr.text((x + 3, y + tile + 3),
                "f%02d θ=%.0f°" % (i, meta["frames"][i]["theta_deg"]),
                fill=(60, 55, 70), font=f)
    cs = os.path.join(OUT, "v17_sequence_contact.png")
    sheet.save(cs)
    qa["contact_sheet"] = cs

    # ---- gif
    gif_frames = []
    for i in range(n):
        im = Image.open(os.path.join(FR, "shell_%02d.png" % i)).convert("RGBA")
        bg = Image.new("RGBA", im.size, (238, 236, 240, 255))
        bg.alpha_composite(im)
        gif_frames.append(bg.convert("RGB").resize((256, 256), Image.LANCZOS))
    gif = os.path.join(OUT, "v17_opening.gif")
    gif_frames[0].save(gif, save_all=True, append_images=gif_frames[1:],
                       duration=int(1000 / meta["fps"]), loop=0, disposal=2)
    qa["gif"] = gif
    qa["timing"] = meta["timing"]

    with open(os.path.join(PROJ, "frames_v17_qa.json"), "w", encoding="utf-8") as fh:
        json.dump(qa, fh, ensure_ascii=False, indent=1)
    print(json.dumps(qa, ensure_ascii=False, indent=1)[:4000])


if __name__ == "__main__":
    main()
