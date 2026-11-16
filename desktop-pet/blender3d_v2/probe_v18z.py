# -*- coding: utf-8 -*-
"""v18b-20 修正呼吸形态：白 -> 蓝 -> 白（不是亮蓝 -> 暗蓝）。

主人反馈两点：
  1. 末帧怎么变黑了？应该是从白变蓝再变白。
  2. 蓝色不纯净，发灰。

根因：
  * v1.4 用 PEARL_BRIGHT_MIN 做「亮度呼吸」，谷值只是把蓝色压暗 -> 看起来发黑。
  * 发灰是因为染色恒定 + 白色高光/SSS/镜面一直掺白，峰值蓝得不纯。

本探针改成「色相呼吸」：
  谷值 = v17 原始暖白（tint=0，白光亮着）
  峰值 = 海浪蓝（tint=1，同时把 Coat/SSS/Spec 压掉，蓝才纯净）
GPU 渲染，每档 2 帧，约 8 秒。
"""
import importlib.util
import os

import bpy

PROJ = r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"
OUT = os.path.join(PROJ, "renders", "v18f_probe")

VARIANTS = [
    ("p1", dict(PEARL_TINT_HEX="#0E7FC9", PEARL_TINT=1.00,
                PEARL_TINT_FLOOR=0.0, PEARL_BRIGHT_MIN=1.0,
                PEARL_KILL_FOLLOW_LEVEL=1.0,
                PEARL_KILL_COAT=0.95, PEARL_KILL_SSS=0.85,
                PEARL_KILL_SPEC=0.90,
                PEARL_EMIT_BASE=0.45, PEARL_EMIT_RIM=0.35,
                GLOW_HEX="#0E7FC9")),
    ("p2", dict(PEARL_TINT_HEX="#0A74B8", PEARL_TINT=1.00,
                PEARL_TINT_FLOOR=0.0, PEARL_BRIGHT_MIN=1.0,
                PEARL_KILL_FOLLOW_LEVEL=1.0,
                PEARL_KILL_COAT=0.98, PEARL_KILL_SSS=0.90,
                PEARL_KILL_SPEC=0.95,
                PEARL_EMIT_BASE=0.65, PEARL_EMIT_RIM=0.50,
                GLOW_HEX="#0A74B8")),
]
LEVELS = [0.0, 0.19, 0.5, 1.0]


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
