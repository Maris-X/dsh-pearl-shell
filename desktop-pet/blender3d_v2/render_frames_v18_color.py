# -*- coding: utf-8 -*-
"""v18 状态辉光 · 多色渲染驱动（green / orange / red）

按 `E:\\AI\\dsh-whale-ball\\v18-剩余三色渲染任务表_V1.1.md` 执行：
  * 只改三个 HEX：PEARL_TINT_HEX / GLOW_HEX / HALO_HEX，其余参数照抄蓝色版
  * **星辉全部停用**（STAR_COUNT=0，build_v18(with_stars=False)）
    星辉已改由程序运行时随机生成，素材里必须干净
  * **机位不重算**：直接读 frames_v18_blue/A_open/meta.json 里冻结的相机参数，
    原样套用。三色各自 auto_frame 会导致贝壳大小不一致，切状态时跳变。
  * 输出到 frames_v18_<色名>，结构照蓝色版

用法：
    $env:DSH_V18_COLOR="green"
    & $BLENDER -b --factory-startup -P render_frames_v18_color.py
"""
import importlib.util
import json
import math
import os
import time

import bpy

PROJ = r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"
BLUE_DIR = os.path.join(PROJ, "frames_v18_blue")

# 色值表：V1.1 任务表推导值 + 2026-11-15 调优（见 README_v18_tune_note.md）
# 调优根因：自发光色的「非主色通道」会被 sRGB 编码抬高，导致峰帧珍珠发浅。
#   orange 原 GLOW #F2AD2E 的 B=0.18 → 峰帧 B 落到 0.41，肉眼偏琥珀；
#   red    原 GLOW #E84F55 的 B=0.33 → 峰帧偏珊瑚红；
#   green  原 GLOW #31BF7C 的 R=0.19 → 峰帧偏薄荷绿。
# 把该通道直接砍到 0 后，三色峰帧分别落到 #F2A54C / #F04355 / #47DC90。
PALETTES = {
    "green": dict(state="IDLE / SUCCESS", state_cn="空闲 / 完成",
                  base="#3ABF7C", tint="#00512F", glow="#00BF6E",
                  halo="#49D493", halo_str=80.0, period_ms=2000,
                  target_peak="#3ABF7C"),
    "orange": dict(state="WAITING", state_cn="等你确认",
                   base="#F2A52E", tint="#543500", glow="#EE9A00",
                   halo="#FFB81C", halo_str=60.0, period_ms=850,
                   target_peak="#F2A52E"),
    "red": dict(state="ERROR", state_cn="出错了",
                base="#E84B55", tint="#5A0018", glow="#E83040",
                halo="#FF5C67", halo_str=80.0, period_ms=2000,
                target_peak="#E84B55"),
}

COLOR = os.environ.get("DSH_V18_COLOR", "").lower()
if COLOR not in PALETTES:
    raise SystemExit("DSH_V18_COLOR 必须是 green / orange / red 之一，当前=%r"
                     % COLOR)
PAL = PALETTES[COLOR]

ROOT = os.path.join(PROJ, "frames_v18_%s" % COLOR)
A_DIR = os.path.join(ROOT, "A_open")
B_DIR = os.path.join(ROOT, "B_breath_full")
G_DIR = os.path.join(ROOT, "B_breath_glowonly")

N_A = 25
N_B = 40
RES = 512
SAMPLES = int(os.environ.get("DSH_V18_SAMPLES", "160"))
SMOKE = os.environ.get("DSH_V18_SMOKE") == "1"
ONLY = os.environ.get("DSH_V18_ONLY", "ABG").upper()
DO_A = "A" in ONLY
DO_B = "B" in ONLY
DO_G = "G" in ONLY


def load(name):
    path = os.path.join(PROJ, name + ".py")
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def smoothstep01(u):
    u = max(0.0, min(1.0, u))
    return u * u * (3.0 - 2.0 * u)


def blue_camera():
    """蓝色版冻结的机位（绝对复用，不重算 auto_frame）。"""
    with open(os.path.join(BLUE_DIR, "A_open", "meta.json"),
              encoding="utf-8") as fh:
        meta = json.load(fh)
    cam = meta["camera"]
    return {
        "ortho_scale": cam["ortho_scale"],
        "location": cam["location"],
        "rotation_euler": cam["rotation_euler"],
        "tilt_deg": cam["tilt_deg"],
        "source": "frames_v18_blue/A_open/meta.json（原样套用，未重算）",
    }


def apply_blue_camera(cam, meta):
    cam.location = tuple(meta["location"])
    cam.rotation_euler = tuple(meta["rotation_euler"])
    cam.data.ortho_scale = meta["ortho_scale"]
    bpy.context.view_layer.update()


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
    for d in (A_DIR, B_DIR, G_DIR):
        os.makedirs(d, exist_ok=True)

    V18 = load("build_shell_v18_glow")
    # ---- 只改三个色值 + 光晕强度（橙按任务表降到 60）+ 星辉全关 ----
    V18.P.update({
        "PEARL_TINT_HEX": PAL["tint"],
        "GLOW_HEX": PAL["glow"],
        "HALO_HEX": PAL["halo"],
        "HALO_STR": PAL["halo_str"],
        "STAR_COUNT": 0,
    })
    state = V18.build_v18(with_stars=False, glow=True)
    print("PALETTE", COLOR, PAL["tint"], PAL["glow"], PAL["halo"],
          "HALO_STR=%.1f" % PAL["halo_str"], "STAR_COUNT=0")

    sc = bpy.context.scene
    setup_output(sc)

    cam = state["objs"]["cam"]
    cam_meta = blue_camera()
    apply_blue_camera(cam, cam_meta)
    cam_loc = cam.location.copy()
    cam_rot = cam.rotation_euler.copy()
    cam_scale = cam.data.ortho_scale
    print("CAMERA_FROM_BLUE", cam_meta)

    render_meta = {
        "engine": sc.render.engine,
        "samples": sc.cycles.samples,
        "denoise": sc.cycles.use_denoising,
        "view_transform": sc.view_settings.view_transform,
        "resolution": [RES, RES],
        "color_depth": 16,
        "film_transparent": True,
        "device": sc.cycles.device,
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
    a_records, a_times = [], []
    a_list = [0, 12, 24] if SMOKE else list(range(N_A))
    if not DO_A:
        a_list = []
    for i in a_list:
        theta = 90.0 * smoothstep01(i / (N_A - 1.0))
        V18.set_state_v18(state, theta)
        V18.apply_level(state, 1.0)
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
    b_records, b_times, b_levels = [], [], []
    b_list = [0, 8, 16, 24] if SMOKE else list(range(N_B))
    if not DO_B:
        b_list = []
    for i in b_list:
        u = i / float(N_B)
        amp = 0.5 * (1.0 - math.cos(2.0 * math.pi * u))
        level = V18.P["BREATH_FLOOR"] + (1.0 - V18.P["BREATH_FLOOR"]) * amp
        V18.set_state_v18(state, 90.0)
        V18.apply_level(state, level)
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
        print("B %02d u=%.4f amp=%.4f level=%.4f %.2fs"
              % (i, u, amp, level, dt))

    # ------------------------------------- B2: breath, glow-only (no shells)
    V18.hide_shells(state, True)
    g_times = []
    for i in (b_list if DO_G else []):
        u = i / float(N_B)
        amp = 0.5 * (1.0 - math.cos(2.0 * math.pi * u))
        level = V18.P["BREATH_FLOOR"] + (1.0 - V18.P["BREATH_FLOOR"]) * amp
        V18.set_state_v18(state, 90.0)
        V18.apply_level(state, level)
        freeze_cam()
        dt = shoot(os.path.join(G_DIR, "%02d.png" % i))
        g_times.append(dt)
        print("G %02d level=%.4f %.2fs" % (i, level, dt))
    V18.hide_shells(state, False)

    # ------------------------------------------------- QA reference: level=0
    # 本色的 level=0 = 无染色无辉光，与蓝色版的 level0 完全同源（同机位同几何），
    # 所以直接复用蓝色版那张参考帧即可，不重复渲。
    ref_src = os.path.join(PROJ, "renders", "v18_ref", "level0_full.png")
    print("QA_REF_REUSE", ref_src, os.path.exists(ref_src))

    # ------------------------------------------------------------------ meta
    camera_meta = dict(cam_meta)
    camera_meta["type"] = "ORTHO"
    camera_meta["per_frame_reframe"] = False
    camera_meta["ortho_scale"] = round(cam_scale, 6)
    camera_meta["location"] = [round(v, 6) for v in cam_loc]
    camera_meta["rotation_euler"] = [round(v, 6) for v in cam_rot]

    glow_meta = {
        "state": PAL["state"],
        "state_cn": PAL["state_cn"],
        "color_hex": PAL["base"],
        "target_peak_hex": PAL["target_peak"],
        "params": {k: v for k, v in V18.P.items()},
        "stars": "disabled — 星辉已改为程序运行时随机生成，素材必须无星辉",
    }
    common = {
        "version": "v18-%s" % COLOR,
        "camera": camera_meta,
        "render": render_meta,
        "glow_params": glow_meta,
    }

    if DO_A:
        with open(os.path.join(A_DIR, "meta.json"), "w", encoding="utf-8") as fh:
            json.dump(dict(common, **{
                "layer": "A_open",
                "count": N_A,
                "fps_reference": 20,
                "easing": "smoothstep",
                "theta_formula": "theta_i = 90 * smoothstep(i/24), i = 0..24",
                "theta_range": [0.0, 90.0],
                "glow": "fixed level 1.0 (no breathing in this layer)",
                "stars": False,
                "timing": {"total_seconds": round(sum(a_times), 2)},
                "frames": a_records,
            }), fh, ensure_ascii=False, indent=1)

    if DO_B:
        with open(os.path.join(B_DIR, "meta.json"), "w", encoding="utf-8") as fh:
            json.dump(dict(common, **{
                "layer": "B_breath_full",
                "count": N_B,
                "fps_reference": 20,
                "period_seconds_at_20fps": round(N_B / 20.0, 3),
                "state_semantics_period_ms": PAL["period_ms"],
                "theta_deg": 90.0,
                "brightness_curve": "amp_i = 0.5*(1-cos(2*pi*i/N)); "
                                    "level = FLOOR + (1-FLOOR)*amp",
                "breath_floor": V18.P["BREATH_FLOOR"],
                "loop": "i=0 amp=0 and i=N touches amp->0 again: seamless",
                "stars": False,
                "timing": {"total_seconds": round(sum(b_times), 2)},
                "levels": b_levels,
                "frames": b_records,
            }), fh, ensure_ascii=False, indent=1)

    if DO_G:
        with open(os.path.join(G_DIR, "meta.json"), "w", encoding="utf-8") as fh:
            json.dump(dict(common, **{
                "layer": "B_breath_glowonly",
                "count": N_B,
                "note": "shells hidden; pearl + halo only (no sparks); same "
                        "camera and projection as B_breath_full",
                "theta_deg": 90.0,
                "breath_floor": V18.P["BREATH_FLOOR"],
                "levels": b_levels,
                "timing": {"total_seconds": round(sum(g_times), 2)},
                "stars": False,
            }), fh, ensure_ascii=False, indent=1)

    print("TOTAL A %.1fs B %.1fs G %.1fs"
          % (sum(a_times), sum(b_times), sum(g_times)))
    print("DONE")


if __name__ == "__main__":
    main()
