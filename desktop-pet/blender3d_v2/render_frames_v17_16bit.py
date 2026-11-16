# -*- coding: utf-8 -*-
"""Render the 25-frame opening sequence from the FROZEN v17 look.

Nothing about the look is touched here: build_shell_v17.py is imported as-is,
so materials, lights, colour management and geometry are exactly what the user
approved.  This script only changes (a) the render resolution to 512x512 and
(b) the valve angle per frame.

Frame consistency rules (the whole point of this script):
  * auto_frame() is evaluated ONCE, over all 13 sample angles, and the resulting
    camera (ortho_scale / cam_z / location / rotation) is then frozen and reused
    verbatim for all 25 frames.  No per-frame framing.
  * Lights are created once inside build() and never touched again.
  * Only objs["front"].rotation_euler[0] changes between frames.

Usage:
  blender -b --factory-startup -P render_frames_v17.py
"""
import importlib.util
import json
import math
import os
import time

import bpy

PROJ = r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"
OUTDIR = os.path.join(PROJ, "frames_v17_16bit")
N = 25
RES = 512
FPS = 20


def load_v17():
    path = os.path.join(PROJ, "build_shell_v17.py")
    spec = importlib.util.spec_from_file_location("build_shell_v17", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def smoothstep01(u):
    u = max(0.0, min(1.0, u))
    return u * u * (3.0 - 2.0 * u)


def main():
    os.makedirs(OUTDIR, exist_ok=True)
    m = load_v17()
    objs = m.build()                     # builds geometry + materials + lights

    # ---- ONE framing pass, then frozen -----------------------------------
    frame = m.auto_frame(objs)
    cam = objs["cam"]
    cam_loc = cam.location.copy()
    cam_rot = cam.rotation_euler.copy()
    cam_scale = cam.data.ortho_scale
    print("FROZEN_CAMERA", {"ortho_scale": cam_scale,
                            "location": list(cam_loc),
                            "rotation": list(cam_rot),
                            "auto_frame": frame})

    sc = bpy.context.scene
    sc.render.resolution_x = RES
    sc.render.resolution_y = RES
    sc.render.resolution_percentage = 100
    sc.render.film_transparent = True
    sc.render.image_settings.file_format = 'PNG'
    sc.render.image_settings.color_mode = 'RGBA'
    sc.render.image_settings.color_depth = '16'

    records = []
    times = []
    for i in range(N):
        theta = 90.0 * smoothstep01(i / (N - 1.0))
        m.set_state(objs, theta)
        # re-assert the frozen camera every frame (belt and braces)
        cam.location = cam_loc
        cam.rotation_euler = cam_rot
        cam.data.ortho_scale = cam_scale
        bpy.context.view_layer.update()

        name = "shell_%02d.png" % i
        path = os.path.join(OUTDIR, name)
        sc.render.filepath = path
        t0 = time.perf_counter()
        bpy.ops.render.render(write_still=True)
        dt = time.perf_counter() - t0
        times.append(dt)
        records.append({
            "index": i,
            "file": name,
            "theta_deg": round(theta, 4),
            "u": round(i / (N - 1.0), 6),
            "smoothstep": round(smoothstep01(i / (N - 1.0)), 6),
            "render_seconds": round(dt, 2),
        })
        print("FRAME %02d theta=%7.3f  %.2fs" % (i, theta, dt))

    meta = {
        "version": "v17",
        "count": N,
        "fps": FPS,
        "resolution": [RES, RES],
        "film_transparent": True,
        "color_mode": "RGBA",
        "easing": "smoothstep",
        "theta_formula": "theta_i = 90 * smoothstep(i/24), i = 0..24",
        "theta_range": [0.0, 90.0],
        "camera_fixed": True,
        "camera": {
            "type": "ORTHO",
            "ortho_scale": round(cam_scale, 6),
            "location": [round(v, 6) for v in cam_loc],
            "rotation_euler": [round(v, 6) for v in cam_rot],
            "tilt_deg": m.S["CAM_TILT"],
            "auto_frame": frame,
        },
        "render": {
            "engine": sc.render.engine,
            "samples": getattr(sc.cycles, "samples", None),
            "denoise": getattr(sc.cycles, "use_denoising", None),
            "view_transform": sc.view_settings.view_transform,
        },
        "timing": {
            "per_frame_seconds": [round(t, 2) for t in times],
            "mean_seconds": round(sum(times) / len(times), 2),
            "total_seconds": round(sum(times), 2),
        },
        "frames": records,
    }
    with open(os.path.join(OUTDIR, "meta.json"), "w", encoding="utf-8") as fh:
        json.dump(meta, fh, ensure_ascii=False, indent=1)
    print("TOTAL %.1fs  mean %.2fs/frame" % (sum(times), sum(times) / len(times)))
    print("DONE")


if __name__ == "__main__":
    main()

