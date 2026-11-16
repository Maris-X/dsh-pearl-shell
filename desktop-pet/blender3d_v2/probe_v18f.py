# -*- coding: utf-8 -*-
"""v18b 星辉形态微调：s2 的泛蓝强度 + 三种更柔的星辉形态。"""
import importlib.util
import os

import bpy

PROJ = r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"
OUT = os.path.join(PROJ, "renders", "v18b_probe")

POWER = dict(PEARL_EMIT_BASE=0.30, PEARL_EMIT_RIM=0.90, PEARL_EMIT_POWER=1.4,
             HALO_STR=6.5, HALO_EXT=3.0, HALO_SIGMA=0.90,
             STAR_STR_MIN=3.6, STAR_STR_MAX=8.0)

VARIANTS = [
    # star shape variants on top of the s2 glow power
    ("k1", dict(STAR_ARM=0.20, STAR_ARM_LEN=1.7,
                STAR_CORE_MIN=0.014, STAR_CORE_MAX=0.020,
                STAR_CORE_FOCUS=0.026)),
    ("k2", dict(STAR_ARM=0.14, STAR_ARM_LEN=1.4,
                STAR_CORE_MIN=0.016, STAR_CORE_MAX=0.022,
                STAR_CORE_FOCUS=0.028)),
    ("k3", dict(STAR_ARM=0.26, STAR_ARM_LEN=2.1,
                STAR_CORE_MIN=0.013, STAR_CORE_MAX=0.019,
                STAR_CORE_FOCUS=0.024)),
]


def load(name):
    path = os.path.join(PROJ, name + ".py")
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def render(V18, name, glowonly=False):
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
    sc.cycles.samples = 64
    sc.cycles.use_denoising = True
    V18.V17.auto_frame(state["objs"])
    cam = state["objs"]["cam"]
    loc, rot, osc = cam.location.copy(), cam.rotation_euler.copy(), cam.data.ortho_scale
    V18.set_state_v18(state, 90.0)
    V18.apply_level(state, 1.0)
    V18.set_star_phase(state, 0.25)
    if glowonly:
        V18.hide_shells(state, True)
    cam.location, cam.rotation_euler, cam.data.ortho_scale = loc, rot, osc
    bpy.context.view_layer.update()
    sc.render.filepath = os.path.join(OUT, name + ".png")
    bpy.ops.render.render(write_still=True)
    print("PROBE", name)


def main():
    os.makedirs(OUT, exist_ok=True)
    V18 = load("build_shell_v18_glow")
    BASE = dict(V18.P)
    for name, ovr in VARIANTS:
        V18.P.clear(); V18.P.update(BASE); V18.P.update(POWER); V18.P.update(ovr)
        render(V18, "%s_full" % name)
        V18.P.clear(); V18.P.update(BASE); V18.P.update(POWER); V18.P.update(ovr)
        render(V18, "%s_glowonly" % name, glowonly=True)
    print("DONE")


if __name__ == "__main__":
    main()
