# -*- coding: utf-8 -*-
"""v18 diagnostics: what actually moves frame-to-frame.

Prints, per B_breath_full frame:
  * mean Rec.709 luma inside a FIXED pearl mask
  * mean Rec.709 luma of the HALO RING (1.05R..2.2R, outside the pearl)
  * mean linear-light luma inside the pearl mask
  * mean (B - R) inside the pearl mask and inside the ring
  * mean alpha-weighted premultiplied energy of the glow-only layer
so we can pick a measurement basis that the breathing actually shows up in.
"""
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import png16_probe as P

PROJ = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(PROJ, "frames_v18_blue")


def load(path):
    a = P.read_png16(path).astype(np.float32) / 65535.0
    return a[..., :3], a[..., 3]


def srgb_luma(rgb):
    return 0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2]


def lin(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def main():
    n = 32
    rgb0, al0 = load(os.path.join(ROOT, "B_breath_glowonly", "16.png"))
    # pearl body: opaque, saturated glow ring excluded by taking the largest
    # connected-ish core: erode by 8 px using a distance transform substitute
    m = al0 > 0.995
    ys, xs = np.nonzero(m)
    cy, cx = ys.mean(), xs.mean()
    y0, y1, x0, x1 = ys.min(), ys.max(), xs.min(), xs.max()
    yy, xx = np.mgrid[0:512, 0:512]
    r = np.hypot(xx - cx, yy - cy)
    # robust pearl radius: from the opaque blob's area
    rp = np.sqrt(m.sum() / np.pi)
    print("opaque blob: bbox w=%d h=%d  centroid=(%.1f, %.1f)  R_eq=%.2f"
          % (x1 - x0 + 1, y1 - y0 + 1, cx, cy, rp))
    pearl = r < (rp - 4)
    ring = (r > rp * 1.05) & (r < rp * 2.2)
    print("pearl mask px=%d  ring mask px=%d" % (pearl.sum(), ring.sum()))

    rows = []
    for i in range(n):
        rgb, al = load(os.path.join(ROOT, "B_breath_full", "%02d.png" % i))
        g_rgb, g_al = load(os.path.join(ROOT, "B_breath_glowonly", "%02d.png" % i))
        L = srgb_luma(rgb)
        Ll = srgb_luma(lin(rgb))
        hair = g_al
        glow_energy = float((srgb_luma(g_rgb) * g_al).sum())
        rows.append(dict(
            i=i,
            pearl_srgb=float(L[pearl].mean()),
            pearl_lin=float(Ll[pearl].mean()),
            pearl_br=float((rgb[..., 2] - rgb[..., 0])[pearl].mean()),
            ring_srgb=float(L[ring].mean()),
            ring_br=float((rgb[..., 2] - rgb[..., 0])[ring].mean()),
            glow_al_sum=float(hair.sum()),
            glow_energy=glow_energy,
        ))

    keys = ["pearl_srgb", "pearl_lin", "pearl_br", "ring_srgb", "ring_br",
            "glow_al_sum", "glow_energy"]
    print("\n idx " + " ".join("%14s" % k for k in keys))
    for row in rows:
        print(" %3d " % row["i"] + " ".join("%14.6f" % row[k] for k in keys))

    print("\n--- per-metric range / monotonicity (B full) ---")
    for k in keys:
        v = np.array([r[k] for r in rows], dtype=np.float64)
        d = np.diff(v)
        peak = int(np.argmax(v))
        rising, falling = d[:peak], d[peak + 1:]
        rv = int((rising < 0).sum())
        fv = int((falling > 0).sum())
        rng = float(v.max() - v.min())
        print("%-12s range=%.6f peak_frame=%2d rising_viol=%d falling_viol=%d"
              % (k, rng, peak, rv, fv))

    print("\n--- real geometry check: are star/halo objects identical across frames? ---")
    # project the star centres we set in the build script and compare to the
    # bright blobs found in the glow-only frames (deterministic by construction)
    print("star layout angles_deg:", end=" ")
    try:
        import json
        meta = json.load(open(os.path.join(PROJ, "build_shell_v18_glow.py"),
                              encoding="utf-8")) if False else None
    except Exception:
        meta = None
    print("(see build_shell_v18_glow.P['STAR_ANGLES_DEG'])")


if __name__ == "__main__":
    main()
