# -*- coding: utf-8 -*-
"""Render the 25-frame opening sequence from the v7 (material) scene.

Reuses build_shell_v7.py's builders so the frames are exactly the same model
with the same framing as the approved stills.  Frames are 512x512 RGBA with a
transparent background, theta eased 0 -> 90 deg (smoothstep, so the motion is
soft at both ends).

  blender -b --factory-startup -P render_frames.py
"""
import importlib.util
import json
import math
import os

import bpy

PROJ = r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"
FRAMES = os.path.join(PROJ, "frames")
os.makedirs(FRAMES, exist_ok=True)

N = 25
RES = 512


def load_v7():
    path = os.path.join(PROJ, "build_shell_v7.py")
    spec = importlib.util.spec_from_file_location("build_shell_v7", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def ease(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def main():
    m = load_v7()
    objs = m.build()
    frame = m.auto_frame(objs)
    sc = bpy.context.scene
    sc.render.resolution_x = RES
    sc.render.resolution_y = RES
    sc.render.film_transparent = True
    sc.render.image_settings.file_format = 'PNG'
    sc.render.image_settings.color_mode = 'RGBA'
    print("FRAME", frame)

    records = []
    for i in range(N):
        u = i / (N - 1.0)
        deg = 90.0 * ease(u)
        m.set_state(objs, deg)
        bpy.context.view_layer.update()
        path = os.path.join(FRAMES, "shell_%02d.png" % i)
        sc.render.filepath = path
        bpy.ops.render.render(write_still=True)
        records.append({"index": i, "theta_deg": round(deg, 3), "file": "shell_%02d.png" % i})
        print("FRAME %02d theta=%.2f -> %s" % (i, deg, path))

    meta = {"count": N, "fps": 20, "res": [RES, RES], "easing": "smoothstep",
            "theta_range": [0.0, 90.0], "camera": frame,
            "note": "transparent RGBA, orthographic, 18 deg downward tilt",
            "frames": records}
    with open(os.path.join(FRAMES, "meta.json"), "w", encoding="utf-8") as fh:
        json.dump(meta, fh, ensure_ascii=False, indent=1)
    print("DONE")


if __name__ == "__main__":
    main()
