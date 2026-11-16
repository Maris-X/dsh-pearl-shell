# -*- coding: utf-8 -*-
"""v18b-18 海浪蓝定色：三档候选，按与 #0077BE 的色距挑最像的。

背景：#0077BE 直接当 Base Color，在 v17 五灯强照下会被顶亮 -> Khronos 去饱和
成灰蓝（实测 rgb 0.61/0.64/0.76，B-R 只有 +0.16）。
用「更暗的蓝本底 + 中等蓝色自发光」把饱和度找回来。
"""
import importlib.util
import os

import bpy

PROJ = r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"
OUT = os.path.join(PROJ, "renders", "v18e_probe")

VARIANTS = [
    ("o1", dict(PEARL_TINT=1.00, PEARL_TINT_HEX="#00629E",
                PEARL_EMIT_BASE=0.55, PEARL_EMIT_RIM=0.45,
                GLOW_HEX="#0E7FC9")),
    ("o2", dict(PEARL_TINT=1.00, PEARL_TINT_HEX="#00568C",
                PEARL_EMIT_BASE=0.85, PEARL_EMIT_RIM=0.65,
                GLOW_HEX="#1287D4")),
    ("o3", dict(PEARL_TINT=1.00, PEARL_TINT_HEX="#0077BE",
                PEARL_EMIT_BASE=0.35, PEARL_EMIT_RIM=0.30,
                PEARL_KILL_COAT=0.92, PEARL_KILL_SSS=0.80,
                PEARL_KILL_SPEC=0.88, GLOW_HEX="#0A6FB5")),
]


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
        V18.P.clear(); V18.P.update(BASE); V18.P.update(ovr)
        V18.P["PEARL_BRIGHT_MIN"] = 1.0     # 定色阶段先关掉亮度呼吸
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
        V18.set_state_v18(state, 90.0)
        V18.apply_level(state, 1.0)
        V18.set_star_phase(state, 0.5)
        cam.location, cam.rotation_euler, cam.data.ortho_scale = loc, rot, osc
        bpy.context.view_layer.update()
        sc.render.filepath = os.path.join(OUT, "%s_peak.png" % name)
        bpy.ops.render.render(write_still=True)
        print("PROBE", name)
    print("DONE")


if __name__ == "__main__":
    main()
