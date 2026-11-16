# -*- coding: utf-8 -*-
"""v18b-23 精调峰值亮度到 #0077BE 附近。

已知标定点（峰值珍珠平均 sRGB）：
  tint #065A93 + emit 1.60 -> (0.425, 0.699, 0.965)  太亮
  tint #003370 + emit 0.30 -> (0.188, 0.339, 0.513)  太暗
目标 #0077BE -> (0.000, 0.467, 0.745)
中间补三档，挑最接近的。
"""
import importlib.util
import os

import bpy

PROJ = r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"
OUT = os.path.join(PROJ, "renders", "v18f_probe")

COMMON = dict(
    PEARL_TINT=1.00, PEARL_TINT_FLOOR=0.0, PEARL_BRIGHT_MIN=1.0,
    PEARL_KILL_FOLLOW_LEVEL=1.0,
    PEARL_KILL_COAT=0.96, PEARL_KILL_SSS=0.90, PEARL_KILL_SPEC=0.94,
    HALO_HEX="#4AA5E8",
)
VARIANTS = [
    ("r1", dict(PEARL_TINT_HEX="#004B85", PEARL_EMIT_BASE=0.55,
                PEARL_EMIT_RIM=0.45, GLOW_HEX="#0E7FC9")),
    ("r2", dict(PEARL_TINT_HEX="#00427A", PEARL_EMIT_BASE=0.85,
                PEARL_EMIT_RIM=0.65, GLOW_HEX="#0E7FC9")),
    ("r3", dict(PEARL_TINT_HEX="#00538F", PEARL_EMIT_BASE=0.70,
                PEARL_EMIT_RIM=0.55, GLOW_HEX="#0E7FC9")),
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
