# -*- coding: utf-8 -*-
"""v18 STATE-GLOW render driver.

Produces the three deliverables described in the design brief
(docs: v18 pearl state-glow render prompt):

    frames_v18_blue\\A_open\\             25 frames, 0 deg -> 90 deg, FIXED glow,
                                          NO magic sparks (open/close layer only)
    frames_v18_blue\\B_breath_full\\     32 frames, 90 deg, breath level per frame,
                                          with magic sparks
    frames_v18_blue\\B_breath_glowonly\\ 32 frames, same camera, shells HIDDEN

Everything about the v17 look (geometry, shell materials, lights, colour
management) is inherited untouched through build_shell_v17.build(); only the
pearl emission, the halo billboard and the sparks are added — see
build_shell_v18_glow.py.

The camera is framed ONCE (auto_frame over all 13 sample angles) and then
frozen and re-asserted on every frame, exactly like v17.

Usage:
    blender -b --factory-startup -P render_frames_v18.py
"""
import importlib.util
import json
import math
import os
import time

import bpy

_HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = _HERE
ROOT = os.path.join(PROJ, "frames_v18_blue")
A_DIR = os.path.join(ROOT, "A_open")
B_DIR = os.path.join(ROOT, "B_breath_full")
G_DIR = os.path.join(ROOT, "B_breath_glowonly")

N_A = 25
# 主人要求呼吸周期 2 秒；播放帧率沿用 v17 的 20fps ⇒ 2.0s × 20fps = 40 帧
N_B = 40
RES = 512
SAMPLES = int(os.environ.get("DSH_V18_SAMPLES", "160"))
N_B_OVERRIDE = os.environ.get("DSH_V18_NB")
if N_B_OVERRIDE:
    N_B = int(N_B_OVERRIDE)
SMOKE = os.environ.get("DSH_V18_SMOKE") == "1"
ONLY = os.environ.get("DSH_V18_ONLY", "ABG").upper()   # subset of A/G/B
DO_A = "A" in ONLY
DO_B = "B" in ONLY
DO_G = "G" in ONLY
STATE = "工作 / 思考"
COLOR_HEX = "#3B9BF0"


def load(name):
    path = os.path.join(PROJ, name + ".py")
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def smoothstep01(u):
    u = max(0.0, min(1.0, u))
    return u * u * (3.0 - 2.0 * u)


def setup_output(sc):
    sc.render.resolution_x = RES
    sc.render.resolution_y = RES
    sc.render.resolution_percentage = 100
    sc.render.film_transparent = True
    sc.render.image_settings.file_format = 'PNG'
    sc.render.image_settings.color_mode = 'RGBA'
    sc.render.image_settings.color_depth = '16'
    # the approved v17 16-bit sequence was rendered with Cycles / 160 spp and
    # OpenImageDenoise -- repeat it verbatim so the shell matches pixel for pixel.
    # DSH_V18_DEVICE=GPU 只用于快速迭代/探针：实测 GPU(OptiX/OIDN) 比 CPU 快约
    # 5 倍（2.7~3.0s vs 13.3~16.5s），但壳面降噪噪点与 v17 基线有 mean≈0.016 的
    # 差异，**最终交付必须留 CPU**，否则 A 层不再与 v17 逐像素一致。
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
    for d in (A_DIR, B_DIR, G_DIR):
        os.makedirs(d, exist_ok=True)

    V18 = load("build_shell_v18_glow")
    state = V18.build_v18(with_stars=True, glow=True)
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
    render_meta = {
        "engine": sc.render.engine,
        "samples": sc.cycles.samples,
        "denoise": sc.cycles.use_denoising,
        "view_transform": sc.view_settings.view_transform,
        "resolution": [RES, RES],
        "color_depth": 16,
        "film_transparent": True,
    }

    def freeze_cam():
        cam.location = cam_loc
        cam.rotation_euler = cam_rot
        cam.data.ortho_scale = cam_scale
        bpy.context.view_layer.update()

    def shoot(path):
        sc.render.filepath = path
        t0 = time.perf_counter()
        bpy.ops.render.render(write_still=True)
        return time.perf_counter() - t0

    # ------------------------------------------------ A: 25-frame open/close
    V18.hide_shells(state, False)
    for s in state["stars"]:
        s["obj"].hide_render = True          # A layer carries no sparks
    a_records, a_times = [], []
    a_list = [0, 12, 24] if SMOKE else list(range(N_A))
    if not DO_A:
        a_list = []
    for i in a_list:
        theta = 90.0 * smoothstep01(i / (N_A - 1.0))
        V18.set_state_v18(state, theta)
        V18.apply_level(state, 1.0)          # FIXED glow level, no breathing
        freeze_cam()
        name = "%02d.png" % i
        dt = shoot(os.path.join(A_DIR, name))
        a_times.append(dt)
        a_records.append({"index": i, "file": name,
                          "theta_deg": round(theta, 4),
                          "u": round(i / (N_A - 1.0), 6),
                          "glow_level": 1.0,
                          "render_seconds": round(dt, 2)})
        print("A %02d theta=%7.3f %.2fs" % (i, theta, dt))

    # ------------------------------------------------ B: breath, full frame
    V18.hide_shells(state, False)
    for s in state["stars"]:
        s["obj"].hide_render = False
    b_records, b_times, b_levels = [], [], []
    b_list = [0, 8, 16, 24] if SMOKE else list(range(N_B))
    if not DO_B:
        b_list = []
    for i in b_list:
        u = i / float(N_B)
        amp = 0.5 * (1.0 - math.cos(2.0 * math.pi * u))      # 0 -> 1 -> 0
        level = V18.P["BREATH_FLOOR"] + (1.0 - V18.P["BREATH_FLOOR"]) * amp
        V18.set_state_v18(state, 90.0)
        V18.apply_level(state, level)
        V18.set_star_phase(state, u)
        freeze_cam()
        name = "%02d.png" % i
        dt = shoot(os.path.join(B_DIR, name))
        b_times.append(dt)
        b_levels.append(round(level, 6))
        b_records.append({"index": i, "file": name, "u": round(u, 6),
                          "amp_0_1": round(amp, 6),
                          "glow_level": round(level, 6),
                          "theta_deg": 90.0,
                          "render_seconds": round(dt, 2)})
        print("B %02d u=%.4f amp=%.4f level=%.4f %.2fs" % (i, u, amp, level, dt))

    # ------------------------------------- B2: breath, glow-only (no shells)
    V18.hide_shells(state, True)
    g_times = []
    for i in (b_list if DO_G else []):
        u = i / float(N_B)
        amp = 0.5 * (1.0 - math.cos(2.0 * math.pi * u))
        level = V18.P["BREATH_FLOOR"] + (1.0 - V18.P["BREATH_FLOOR"]) * amp
        V18.set_state_v18(state, 90.0)
        V18.apply_level(state, level)
        V18.set_star_phase(state, u)
        freeze_cam()
        dt = shoot(os.path.join(G_DIR, "%02d.png" % i))
        g_times.append(dt)
        print("G %02d level=%.4f %.2fs" % (i, level, dt))
    V18.hide_shells(state, False)

    # ------------------------------------------------- QA reference: level=0
    # 呼吸比值的唯一干净口径：同一像素对「level=0 无辉光帧」作差，再比谷/峰。
    # 用 Rec.709 亮度会被蓝色 0.0722 的权重抹平，用 v17 基线又会混进
    # 「本体恒定染色」的偏移 —— 所以这里专门渲一张 level=0 的参考帧给 qa 用。
    # 只是质检参考，不进交付目录。
    ref_dir = os.path.join(PROJ, "renders", "v18_ref")
    os.makedirs(ref_dir, exist_ok=True)
    if not SMOKE:
        V18.set_state_v18(state, 90.0)
        V18.apply_level(state, 0.0)
        V18.set_star_phase(state, 0.0)
        freeze_cam()
        sc.render.filepath = os.path.join(ref_dir, "level0_full.png")
        bpy.ops.render.render(write_still=True)
        print("REF level0_full saved")
        V18.hide_shells(state, True)
        for s in state["stars"]:
            s["obj"].hide_render = True
        V18.apply_level(state, 0.0)
        freeze_cam()
        sc.render.filepath = os.path.join(ref_dir, "level0_glowonly.png")
        bpy.ops.render.render(write_still=True)
        V18.hide_shells(state, False)
        for s in state["stars"]:
            s["obj"].hide_render = False
        print("REF level0_glowonly saved")

    # ------------------------------------------------------------------ meta
    camera_meta = {
        "type": "ORTHO",
        "ortho_scale": round(cam_scale, 6),
        "location": [round(v, 6) for v in cam_loc],
        "rotation_euler": [round(v, 6) for v in cam_rot],
        "tilt_deg": V18.V17.S["CAM_TILT"],
        "per_frame_reframe": False,
        "auto_frame": frame,
    }
    glow_meta = {
        "state": STATE,
        "color_hex": COLOR_HEX,
        "params": {k: v for k, v in V18.P.items()},
    }

    if DO_A:
        with open(os.path.join(A_DIR, "meta.json"), "w", encoding="utf-8") as fh:
            json.dump({
                "version": "v18-blue",
                "layer": "A_open",
                "count": N_A,
                "fps_reference": 20,
                "easing": "smoothstep",
                "theta_formula": "theta_i = 90 * smoothstep(i/24), i = 0..24",
                "theta_range": [0.0, 90.0],
                "glow": "fixed level 1.0 (no breathing in this layer)",
                "stars": False,
                "camera": camera_meta,
                "render": render_meta,
                "glow_params": glow_meta,
                "timing": {"total_seconds": round(sum(a_times), 2)},
                "frames": a_records,
            }, fh, ensure_ascii=False, indent=1)

    if DO_B:
        with open(os.path.join(B_DIR, "meta.json"), "w", encoding="utf-8") as fh:
            json.dump({
                "version": "v18-blue",
                "layer": "B_breath_full",
                "count": N_B,
                "fps_reference": 20,
                "period_seconds_at_20fps": round(N_B / 20.0, 3),
                "theta_deg": 90.0,
                "brightness_curve": "amp_i = 0.5*(1-cos(2*pi*i/N)); "
                                    "level = FLOOR + (1-FLOOR)*amp",
                "breath_floor": V18.P["BREATH_FLOOR"],
                "loop": "i=0 amp=0 and i=N touches amp->0 again: seamless",
                "stars": True,
                "camera": camera_meta,
                "render": render_meta,
                "glow_params": glow_meta,
                "timing": {"total_seconds": round(sum(b_times), 2)},
                "levels": b_levels,
                "frames": b_records,
            }, fh, ensure_ascii=False, indent=1)

    if DO_G:
        with open(os.path.join(G_DIR, "meta.json"), "w", encoding="utf-8") as fh:
            json.dump({
                "version": "v18-blue",
                "layer": "B_breath_glowonly",
                "count": N_B,
                "note": "shells hidden; pearl + halo + sparks only; same camera "
                        "and projection as B_breath_full; transparent background",
                "theta_deg": 90.0,
                "breath_floor": V18.P["BREATH_FLOOR"],
                "levels": b_levels,
                "camera": camera_meta,
                "render": render_meta,
                "glow_params": glow_meta,
                "timing": {"total_seconds": round(sum(g_times), 2)},
                "stars": True,
            }, fh, ensure_ascii=False, indent=1)

    print("TOTAL A %.1fs B %.1fs G %.1fs" %
          (sum(a_times), sum(b_times), sum(g_times)))
    print("DONE")


if __name__ == "__main__":
    main()
