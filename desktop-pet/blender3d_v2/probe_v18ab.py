# -*- coding: utf-8 -*-
"""v18b-22 峰值调暗到真正「海浪蓝」：只靠漫反射着色，不叠强自发光。

上一轮的教训：自发光一强，峰值就洗成天蓝（rgb 0.48/0.70/0.96），
比目标 #0077BE (0/0.47/0.75) 亮太多。
这一轮：染色色压到低亮度蓝，自发光只留一点点，靠漫反射本色出蓝。

target = #0077BE 的 sRGB (0.00, 0.467, 0.745)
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
    ("q1", dict(PEARL_TINT_HEX="#004099", PEARL_EMIT_BASE=0.10,
                PEARL_EMIT_RIM=0.10, GLOW_HEX="#0E7FC9")),
    ("q2", dict(PEARL_TINT_HEX="#003370", PEARL_EMIT_BASE=0.30,
                PEARL_EMIT_RIM=0.25, GLOW_HEX="#0E7FC9")),
    ("q3", dict(PEARL_TINT_HEX="#0050B0", PEARL_EMIT_BASE=0.00,
                PEARL_EMIT_RIM=0.00, GLOW_HEX="#0E7FC9")),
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
