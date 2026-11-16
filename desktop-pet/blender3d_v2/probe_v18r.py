# -*- coding: utf-8 -*-
"""v18b-12 halo 强度下调（不再饱和，才能看见呼吸）。

h65/h80/h95 的教训：HALO_STR 6.5~9.5 时 halo 本身已经过曝，
谷值(level 0.16)和峰值在色调映射后几乎一样 —— 环带谷/峰≈1.0，呼吸不可见。
必须在「未饱和」区间工作，让 strength 线性可读。
"""
import importlib.util
import os

import bpy

PROJ = r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"
OUT = os.path.join(PROJ, "renders", "v18c_probe")

COMMON = dict(
    PEARL_TINT=1.00, PEARL_TINT_FLOOR=1.00,
    PEARL_KILL_FOLLOW_LEVEL=0.0,
    PEARL_KILL_COAT=0.85, PEARL_KILL_SSS=0.70, PEARL_KILL_SPEC=0.75,
    PEARL_EMIT_BASE=0.40, PEARL_EMIT_RIM=0.30,
    GLOW_HEX="#2A5BE8", HALO_HEX="#3F79FF",
    HALO_SIGMA=0.95, HALO_EXT=3.20,
)
VARIANTS = [("k15", 1.5), ("k25", 2.5), ("k35", 3.5)]
LEVELS = [0.16, 0.58, 1.0]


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
    for name, hstr in VARIANTS:
        V18.P.clear(); V18.P.update(BASE); V18.P.update(COMMON)
        V18.P["HALO_STR"] = hstr
        state = V18.build_v18(with_stars=True, glow=True)
        sc = bpy.context.scene
        sc.render.resolution_x = 512
        sc.render.resolution_y = 512
        sc.render.film_transparent = True
        sc.render.image_settings.file_format = 'PNG'
        sc.render.image_settings.color_mode = 'RGBA'
        sc.render.image_settings.color_depth = '16'
        sc.render.engine = 'CYCLES'
        sc.cycles.device = 'CPU'
        sc.cycles.samples = 48
        sc.cycles.use_denoising = True
        V18.V17.auto_frame(state["objs"])
        cam = state["objs"]["cam"]
        loc, rot, osc = cam.location.copy(), cam.rotation_euler.copy(), cam.data.ortho_scale
        for lv in LEVELS:
            V18.set_state_v18(state, 90.0)
            V18.apply_level(state, lv)
            V18.set_star_phase(state, 0.5)
            cam.location, cam.rotation_euler, cam.data.ortho_scale = loc, rot, osc
            bpy.context.view_layer.update()
            sc.render.filepath = os.path.join(OUT, "%s_lv%03d.png" % (name, int(lv * 100)))
            bpy.ops.render.render(write_still=True)
            print("PROBE", name, lv)
    print("DONE")


if __name__ == "__main__":
    main()
