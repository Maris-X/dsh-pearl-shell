# -*- coding: utf-8 -*-
"""GPU(CUDA/OptiX) vs CPU 单帧基准：同一帧、同 160 spp，比耗时与像素差。

背景：v18 渲染脚本里 sc.cycles.device='CPU' 是从 v17 16bit 管线照抄的，
目的是跟主人已定稿的 v17 帧保持像素级一致（同设备/同降噪）。本脚本验证
换 GPU 后到底快多少、画质差多少，再决定值不值得切。
"""
import importlib.util
import json
import os
import time

import bpy

PROJ = r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"
OUT = os.path.join(PROJ, "renders", "v18_gpu_bench")
STATE_FRAME = "B_breath_full/20"   # 峰值帧（level=1.0），信息量最大
LEVEL = 1.0
THETA = 90.0
SAMPLES = 160


def load(name):
    path = os.path.join(PROJ, name + ".py")
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def render(V18, name, device, denoiser, samples=SAMPLES):
    state = V18.build_v18(with_stars=True, glow=True)
    sc = bpy.context.scene
    sc.render.resolution_x = 512
    sc.render.resolution_y = 512
    sc.render.film_transparent = True
    sc.render.image_settings.file_format = 'PNG'
    sc.render.image_settings.color_mode = 'RGBA'
    sc.render.image_settings.color_depth = '16'
    sc.render.engine = 'CYCLES'
    sc.cycles.device = device
    sc.cycles.samples = samples
    sc.cycles.use_denoising = True
    sc.cycles.denoiser = denoiser
    if device == 'GPU':
        prefs = bpy.context.preferences.addons['cycles'].preferences
        prefs.compute_device_type = 'OPTIX'
        prefs.get_devices()
        for d in prefs.devices:
            d.use = (d.type == 'OPTIX')
        sc.cycles.device = 'GPU'
    V18.V17.auto_frame(state["objs"])
    cam = state["objs"]["cam"]
    loc, rot, osc = cam.location.copy(), cam.rotation_euler.copy(), cam.data.ortho_scale
    V18.set_state_v18(state, THETA)
    V18.apply_level(state, LEVEL)
    V18.set_star_phase(state, 0.5)
    cam.location, cam.rotation_euler, cam.data.ortho_scale = loc, rot, osc
    bpy.context.view_layer.update()
    path = os.path.join(OUT, name + ".png")
    sc.render.filepath = path
    t0 = time.perf_counter()
    bpy.ops.render.render(write_still=True)
    dt = time.perf_counter() - t0
    print("BENCH %s device=%s denoiser=%s %.2fs" % (name, device, denoiser, dt))
    return path, dt


def main():
    os.makedirs(OUT, exist_ok=True)
    V18 = load("build_shell_v18_glow")
    res = {}
    for name, dev, den in (
            ("cpu_oidn", 'CPU', 'OPENIMAGEDENOISE'),
            ("gpu_optix", 'GPU', 'OPTIX'),
            ("gpu_oidn", 'GPU', 'OPENIMAGEDENOISE')):
        p, dt = render(V18, name, dev, den)
        res[name] = {"path": p, "seconds": round(dt, 2), "device": dev,
                     "denoiser": den}
    with open(os.path.join(OUT, "bench.json"), "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False, indent=1)
    print("DONE")


if __name__ == "__main__":
    main()
