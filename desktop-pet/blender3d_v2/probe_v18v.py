# -*- coding: utf-8 -*-
"""v18b-16 诊断：为什么海浪蓝渲染成了灰白？

隔离两个变量：① 亮度呼吸节点是否把本体压灰；② #0077BE 本身在强光下是否被洗白。
GPU 渲染，每帧 3 秒。
"""
import importlib.util
import os

import bpy

PROJ = r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"
OUT = os.path.join(PROJ, "renders", "v18d_probe")

VARIANTS = [
    ("iso1_bright_off", dict(PEARL_BRIGHT_MIN=1.0)),
    ("iso2_tint100", dict(PEARL_BRIGHT_MIN=1.0, PEARL_TINT=1.00)),
    ("iso3_nokill", dict(PEARL_BRIGHT_MIN=1.0, PEARL_TINT=1.00,
                         PEARL_KILL_COAT=0.0, PEARL_KILL_SSS=0.0,
                         PEARL_KILL_SPEC=0.0)),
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
        sc.cycles.samples = 48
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
        sc.render.filepath = os.path.join(OUT, "%s.png" % name)
        bpy.ops.render.render(write_still=True)
        print("PROBE", name)
    print("DONE")


if __name__ == "__main__":
    main()
