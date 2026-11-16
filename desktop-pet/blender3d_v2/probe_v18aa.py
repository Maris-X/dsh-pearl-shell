# -*- coding: utf-8 -*-
"""v18b-21 让峰值蓝「纯净」：染色色加深 + 蓝色自发光提亮。

诊断：白->蓝的形态已经对了（p1/p2），但峰值珍珠 RGB≈(0.55,0.62,0.77) 仍偏灰。
原因和 V1.3 一样——本体被五灯照亮后亮度太高，Khronos PBR Neutral 对高亮去饱和，
R 通道被拉起来。染色色越亮，这种去饱和越明显。

所以：染色色压深（R 更低），亮度靠**纯蓝自发光**补回来。扫 4 档。
"""
import importlib.util
import os

import bpy

PROJ = r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"
OUT = os.path.join(PROJ, "renders", "v18f_probe")

COMMON = dict(
    PEARL_TINT=1.00, PEARL_TINT_FLOOR=0.0, PEARL_BRIGHT_MIN=1.0,
    PEARL_KILL_FOLLOW_LEVEL=1.0,
    PEARL_KILL_COAT=0.96, PEARL_KILL_SSS=0.88, PEARL_KILL_SPEC=0.92,
    HALO_HEX="#4AA5E8",
)
VARIANTS = [
    ("t1", dict(PEARL_TINT_HEX="#0B72B4", PEARL_EMIT_BASE=1.10,
                PEARL_EMIT_RIM=0.85, GLOW_HEX="#1E8FD8")),
    ("t2", dict(PEARL_TINT_HEX="#065A93", PEARL_EMIT_BASE=1.60,
                PEARL_EMIT_RIM=1.20, GLOW_HEX="#2196E0")),
    ("t3", dict(PEARL_TINT_HEX="#04406B", PEARL_EMIT_BASE=2.10,
                PEARL_EMIT_RIM=1.60, GLOW_HEX="#249EE8")),
    ("t4", dict(PEARL_TINT_HEX="#022C4C", PEARL_EMIT_BASE=2.60,
                PEARL_EMIT_RIM=2.00, GLOW_HEX="#2AA6F0")),
]
LEVELS = [0.19, 1.0]


def load(name):
    path = os.path.join(PROJ, name + ".py")
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    os.makedirs(OUT, exist_ok=True)
    V18 = load("build_shell_v18_glow")
    BASE = dict(V18.P)
    prefs = bpy.context.preferences.addons['cycles'].preferences
    prefs.compute_device_type = 'OPTIX'
    prefs.get_devices()
    for d in prefs.devices:
        d.use = (d.type == 'OPTIX')
    for name, ovr in VARIANTS:
        V18.P.clear(); V18.P.update(BASE); V18.P.update(COMMON); V18.P.update(ovr)
        state = V18.build_v18(with_stars=True, glow=True)
        sc = bpy.context.scene
        sc.render.resolution_x = 512
        sc.render.resolution_y = 512
        sc.render.film_transparent = True
        sc.render.image_settings.file_format = 'PNG'
        sc.render.image_settings.color_mode = 'RGBA'
        sc.render.image_settings.color_depth = '16'
        sc.render.engine = 'CYCLES'
        sc.cycles.device = 'GPU'
        sc.cycles.samples = 64
        sc.cycles.use_denoising = True
        sc.cycles.denoiser = 'OPENIMAGEDENOISE'
        V18.V17.auto_frame(state["objs"])
        cam = state["objs"]["cam"]
        loc, rot, osc = cam.location.copy(), cam.rotation_euler.copy(), cam.data.ortho_scale
        for lv in LEVELS:
            V18.set_state_v18(state, 90.0)
            V18.apply_level(state, lv)
            V18.set_star_phase(state, 0.0 if lv < 0.5 else 0.5)
            cam.location, cam.rotation_euler, cam.data.ortho_scale = loc, rot, osc
            bpy.context.view_layer.update()
            sc.render.filepath = os.path.join(OUT, "%s_lv%03d.png" % (name, int(lv * 100)))
            bpy.ops.render.render(write_still=True)
            print("PROBE", name, lv)
    print("DONE")


if __name__ == "__main__":
    main()
