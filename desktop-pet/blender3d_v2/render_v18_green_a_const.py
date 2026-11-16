# -*- coding: utf-8 -*-
"""绿色 A 层「常亮态」重渲：辉光强度 1.0 -> 0.78。

背景：绿色对应 IDLE / SUCCESS，LAMP_RULES 里 period=0，是常亮不呼吸的状态。
      已交付的 frames_v18_green/A_open 用的是呼吸峰值亮度 1.0，实机偏深偏亮。
      本次改成峰值与谷值之间约 70% 的中间档：
          0.19 + (1.00 - 0.19) * 0.70 = 0.757  ->  取 0.78

只重渲 A 层 25 帧，B 层一律不动。
其余参数（色值、光晕、机位、开合角度、渲染规格）全部照抄已交付的绿色版本。
机位直接从 frames_v18_blue/A_open/meta.json 读取冻结值，不重算 auto_frame。

输出：frames_v18_green_v2/A_open/shell_00.png ... shell_24.png

用法：
    $env:DSH_V18_DEVICE="GPU"
    & $BLENDER -b --factory-startup -P render_v18_green_a_const.py
"""
import importlib.util
import json
import os
import time

import bpy

PROJ = r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"
BLUE_DIR = os.path.join(PROJ, "frames_v18_blue")
ROOT = os.path.join(PROJ, "frames_v18_green_v2")
A_DIR = os.path.join(ROOT, "A_open")

N_A = 25
RES = 512
SAMPLES = int(os.environ.get("DSH_V18_SAMPLES", "160"))
SMOKE = os.environ.get("DSH_V18_SMOKE") == "1"

# 常亮档：0.19 + (1-0.19)*0.70 = 0.757 -> 0.78（任务书指定）
CONST_LEVEL = 0.78

# 已交付绿版（V1.1 调优后）的三个色值，一个字都不改
PALETTE = dict(
    PEARL_TINT_HEX="#00512F",
    GLOW_HEX="#00BF6E",
    HALO_HEX="#49D493",
    HALO_STR=80.0,
    STAR_COUNT=0,
    # 下面两个只是为了写进 meta，实际取 V18.P 的值
)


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
    with open(os.path.join(BLUE_DIR, "A_open", "meta.json"),
              encoding="utf-8") as fh:
        cam = json.load(fh)["camera"]
    return cam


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
    try:
        sc.cycles.denoiser = 'OPENIMAGEDENOISE'
    except Exception:
        pass


def main():
    os.makedirs(A_DIR, exist_ok=True)
    V18 = load("build_shell_v18_glow")
    V18.P.update(PALETTE)
    state = V18.build_v18(with_stars=False, glow=True)
    print("GREEN_CONST level=%.2f  tint=%s glow=%s halo=%s HALO_STR=%.1f"
          % (CONST_LEVEL, V18.P["PEARL_TINT_HEX"], V18.P["GLOW_HEX"],
             V18.P["HALO_HEX"], V18.P["HALO_STR"]))

    sc = bpy.context.scene
    setup_output(sc)

    cam = state["objs"]["cam"]
    cam_meta = blue_camera()
    cam.location = tuple(cam_meta["location"])
    cam.rotation_euler = tuple(cam_meta["rotation_euler"])
    cam.data.ortho_scale = cam_meta["ortho_scale"]
    bpy.context.view_layer.update()
    print("CAMERA_FROM_BLUE ortho_scale=%.6f loc=%s"
          % (cam_meta["ortho_scale"], cam_meta["location"]))

    cam_loc = cam.location.copy()
    cam_rot = cam.rotation_euler.copy()
    cam_scale = cam.data.ortho_scale

    def freeze_cam():
        cam.location = cam_loc
        cam.rotation_euler = cam_rot
        cam.data.ortho_scale = cam_scale
        bpy.context.view_layer.update()

    V18.hide_shells(state, False)
    idxs = [0, 12, 24] if SMOKE else list(range(N_A))
    records, times = [], []
    for i in idxs:
        theta = 90.0 * smoothstep01(i / (N_A - 1.0))
        V18.set_state_v18(state, theta)
        V18.apply_level(state, CONST_LEVEL)     # 恒定，不随帧变化
        freeze_cam()
        name = "shell_%02d.png" % i
        path = os.path.join(A_DIR, name)
        sc.render.filepath = path
        t0 = time.perf_counter()
        bpy.ops.render.render(write_still=True)
        dt = time.perf_counter() - t0
        times.append(dt)
        records.append({"index": i, "file": name,
                        "theta_deg": round(theta, 4),
                        "u": round(i / (N_A - 1.0), 6),
                        "glow_level": CONST_LEVEL,
                        "render_seconds": round(dt, 2)})
        print("A %02d theta=%7.3f level=%.2f %.2fs" % (i, theta, CONST_LEVEL, dt))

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
    camera_meta = {
        "type": "ORTHO",
        "ortho_scale": round(cam_scale, 6),
        "location": [round(v, 6) for v in cam_loc],
        "rotation_euler": [round(v, 6) for v in cam_rot],
        "tilt_deg": cam_meta.get("tilt_deg"),
        "per_frame_reframe": False,
        "source": "frames_v18_blue/A_open/meta.json（原样套用，未重算）",
    }
    with open(os.path.join(A_DIR, "meta.json"), "w", encoding="utf-8") as fh:
        json.dump({
            "version": "v18-green-v2",
            "layer": "A_open",
            "note": "constant glow level 0.78, no breathing in this layer",
            "count": N_A,
            "fps_reference": 20,
            "easing": "smoothstep",
            "theta_formula": "theta_i = 90 * smoothstep(i/24), i = 0..24",
            "theta_range": [0.0, 90.0],
            "glow": "constant level 0.78 (IDLE / SUCCESS 常亮，不呼吸)",
            "glow_level": CONST_LEVEL,
            "glow_level_derivation": "0.19 + (1.00-0.19)*0.70 = 0.757 -> 0.78",
            "stars": False,
            "camera": camera_meta,
            "render": render_meta,
            "glow_params": {
                "state": "IDLE / SUCCESS",
                "state_cn": "空闲 / 完成",
                "color_hex": "#3ABF7C",
                "params": {k: v for k, v in V18.P.items()},
            },
            "timing": {"total_seconds": round(sum(times), 2)},
            "frames": records,
        }, fh, ensure_ascii=False, indent=1)
    print("TOTAL %.1fs  DONE" % sum(times))


if __name__ == "__main__":
    main()
