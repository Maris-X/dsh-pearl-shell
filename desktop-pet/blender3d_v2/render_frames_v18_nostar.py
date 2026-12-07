# -*- coding: utf-8 -*-
"""v18 蓝色呼吸层「无星辉」重渲：为运行时随机星辉做准备。

背景：
  已交付的 B_breath_full 里把 7 颗星辉烘进了 RGB。要做到「随机位置 + 淡入淡出」，
  星辉必须由运行时代码画，素材里不能再有固定星辉，否则会看到两套星辉叠在一起。

做法：
  复制 render_frames_v18.py 的呼吸层流程，只改两点：
    1. STAR_COUNT = 0（不建任何星辉几何）
    2. 输出到 frames_v18_blue_nostar，绝不覆盖已验收的 frames_v18_blue

只渲 B 层 40 帧（A 层开合不要星辉，本来就没有，无需重渲）。

用法：
  . <你的 Blender 隔离环境脚本>   （载入 $BLENDER、把配置与缓存指到独立目录）
  $env:DSH_V18_DEVICE="GPU"; $env:DSH_V18_SAMPLES="160"
  & $BLENDER -b --factory-startup -P render_frames_v18_nostar.py
"""
import importlib.util
import json
import math
import os
import time

import bpy

_HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = _HERE
ROOT = os.path.join(PROJ, "frames_v18_blue_nostar")
B_DIR = os.path.join(ROOT, "B_breath_full")

N_B = 40
RES = 512
SAMPLES = int(os.environ.get("DSH_V18_SAMPLES", "160"))


def load(name):
    path = os.path.join(PROJ, name + ".py")
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def setup_output(sc):
    sc.render.resolution_x = RES
    sc.render.resolution_y = RES
    sc.render.resolution_percentage = 100
    sc.render.film_transparent = True
    sc.render.image_settings.file_format = 'PNG'
    sc.render.image_settings.color_mode = 'RGBA'
    sc.render.image_settings.color_depth = '16'
    sc.render.engine = 'CYCLES'
    device = os.environ.get("DSH_V18_DEVICE", "CPU").upper()
    if device == "GPU":
        prefs = bpy.context.preferences.addons['cycles'].preferences
        prefs.compute_device_type = 'OPTIX'
        prefs.get_devices()
        for d in prefs.devices:
            d.use = (d.type == 'OPTIX')
        sc.cycles.device = 'GPU'
    else:
        sc.cycles.device = 'CPU'
    sc.cycles.samples = SAMPLES
    sc.cycles.use_denoising = True
    sc.cycles.use_adaptive_sampling = True
    sc.cycles.max_bounces = 6
    sc.cycles.diffuse_bounces = 3
    sc.cycles.glossy_bounces = 3
    sc.cycles.transmission_bounces = 4
    try:
        sc.cycles.denoiser = 'OPENIMAGEDENOISE'
    except Exception:
        pass


def main():
    os.makedirs(B_DIR, exist_ok=True)

    V18 = load("build_shell_v18_glow")
    # 关键：with_stars=False + STAR_COUNT=0，彻底不建星辉
    V18.P["STAR_COUNT"] = 0
    state = V18.build_v18(with_stars=False, glow=True)

    sc = bpy.context.scene
    setup_output(sc)

    frame = V18.V17.auto_frame(state["objs"])
    cam = state["objs"]["cam"]
    cam_loc = cam.location.copy()
    cam_rot = cam.rotation_euler.copy()
    cam_scale = cam.data.ortho_scale
    print("FROZEN_CAMERA", {"ortho_scale": cam_scale,
                            "location": list(cam_loc),
                            "rotation": list(cam_rot),
                            "auto_frame": frame})
    print("STAR_COUNT =", V18.P["STAR_COUNT"], " stars built =", len(state["stars"]))

    def freeze_cam():
        cam.location = cam_loc
        cam.rotation_euler = cam_rot
        cam.data.ortho_scale = cam_scale
        bpy.context.view_layer.update()

    V18.hide_shells(state, False)
    for s in state["stars"]:
        s["obj"].hide_render = True

    records, times, levels = [], [], []
    t_all = time.perf_counter()
    for i in range(N_B):
        u = i / float(N_B)
        amp = 0.5 * (1.0 - math.cos(2.0 * math.pi * u))
        level = V18.P["BREATH_FLOOR"] + (1.0 - V18.P["BREATH_FLOOR"]) * amp
        V18.set_state_v18(state, 90.0)
        V18.apply_level(state, level)
        freeze_cam()
        name = "%02d.png" % i
        sc.render.filepath = os.path.join(B_DIR, name)
        t0 = time.perf_counter()
        bpy.ops.render.render(write_still=True)
        dt = time.perf_counter() - t0
        times.append(dt)
        levels.append(round(level, 6))
        records.append({"index": i, "file": name, "u": round(u, 6),
                        "amp_0_1": round(amp, 6),
                        "glow_level": round(level, 6),
                        "theta_deg": 90.0,
                        "render_seconds": round(dt, 2)})
        print("B %02d u=%.4f level=%.4f %.2fs" % (i, u, level, dt))

    camera_meta = {
        "type": "ORTHO",
        "ortho_scale": round(cam_scale, 6),
        "location": [round(v, 6) for v in cam_loc],
        "rotation_euler": [round(v, 6) for v in cam_rot],
        "tilt_deg": V18.V17.S["CAM_TILT"],
        "per_frame_reframe": False,
        "auto_frame": frame,
    }
    with open(os.path.join(B_DIR, "meta.json"), "w", encoding="utf-8") as fh:
        json.dump({
            "version": "v18-blue-nostar",
            "layer": "B_breath_full",
            "count": N_B,
            "note": "无星辉版：星辉改由运行时代码随机生成，本层只保留珍珠+雾圈呼吸",
            "stars": False,
            "theta_deg": 90.0,
            "levels": levels,
            "camera": camera_meta,
            "render": {
                "engine": sc.render.engine,
                "samples": sc.cycles.samples,
                "denoise": sc.cycles.use_denoising,
                "view_transform": sc.view_settings.view_transform,
                "resolution": [RES, RES],
                "color_depth": 16,
                "film_transparent": True,
            },
            "glow_params": {k: v for k, v in V18.P.items()},
            "timing": {"total_seconds": round(time.perf_counter() - t_all, 2)},
            "frames": records,
        }, fh, ensure_ascii=False, indent=1)

    print("DONE nostar B layer ->", B_DIR)
    print("total %.1fs  mean %.2fs/frame" % (time.perf_counter() - t_all,
                                             sum(times) / len(times)))


if __name__ == "__main__":
    main()
