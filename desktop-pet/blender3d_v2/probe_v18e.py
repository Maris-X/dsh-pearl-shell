# -*- coding: utf-8 -*-
"""v18b 强辉光探针：一次渲几个强度档，量 105px 下的珍珠蓝偏和星辉可见度。

用户反馈：上一版辉光/星辉太淡，要「明显泛蓝」。这一步就是找强度。
"""
import importlib.util
import os
import sys

import bpy

PROJ = r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"
OUT = os.path.join(PROJ, "renders", "v18b_probe")


def load(name):
    path = os.path.join(PROJ, name + ".py")
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


VARIANTS = [
    # name, overrides
    ("s1", dict(PEARL_EMIT_BASE=0.16, PEARL_EMIT_RIM=0.55, PEARL_EMIT_POWER=1.7,
                HALO_STR=4.2, HALO_EXT=2.9, HALO_SIGMA=0.82,
                STAR_STR_MIN=2.2, STAR_STR_MAX=5.0,
                STAR_CORE_MIN=0.016, STAR_CORE_MAX=0.023,
                STAR_CORE_FOCUS=0.029, STAR_ARM=0.40)),
    ("s2", dict(PEARL_EMIT_BASE=0.30, PEARL_EMIT_RIM=0.90, PEARL_EMIT_POWER=1.4,
                HALO_STR=6.5, HALO_EXT=3.0, HALO_SIGMA=0.90,
                STAR_STR_MIN=3.6, STAR_STR_MAX=8.0,
                STAR_CORE_MIN=0.019, STAR_CORE_MAX=0.027,
                STAR_CORE_FOCUS=0.034, STAR_ARM=0.45)),
    ("s3", dict(PEARL_EMIT_BASE=0.48, PEARL_EMIT_RIM=1.30, PEARL_EMIT_POWER=1.2,
                HALO_STR=9.5, HALO_EXT=3.2, HALO_SIGMA=0.98,
                STAR_STR_MIN=5.0, STAR_STR_MAX=11.0,
                STAR_CORE_MIN=0.022, STAR_CORE_MAX=0.030,
                STAR_CORE_FOCUS=0.038, STAR_ARM=0.50)),
]


def setup(sc, samples=64):
    sc.render.resolution_x = 512
    sc.render.resolution_y = 512
    sc.render.film_transparent = True
    sc.render.image_settings.file_format = 'PNG'
    sc.render.image_settings.color_mode = 'RGBA'
    sc.render.image_settings.color_depth = '16'
    sc.render.engine = 'CYCLES'
    sc.cycles.device = 'CPU'
    sc.cycles.samples = samples
    sc.cycles.use_denoising = True


def render(V18, name, glowonly=False, level=1.0):
    state = V18.build_v18(with_stars=True, glow=True)
    sc = bpy.context.scene
    setup(sc)
    V18.V17.auto_frame(state["objs"])
    cam = state["objs"]["cam"]
    loc, rot, osc = cam.location.copy(), cam.rotation_euler.copy(), cam.data.ortho_scale
    V18.set_state_v18(state, 90.0)
    V18.apply_level(state, level)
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
        V18.P.clear(); V18.P.update(BASE); V18.P.update(ovr)
        render(V18, "%s_full" % name)
        V18.P.clear(); V18.P.update(BASE); V18.P.update(ovr)
        render(V18, "%s_glowonly" % name, glowonly=True)
    print("DONE")


if __name__ == "__main__":
    main()
