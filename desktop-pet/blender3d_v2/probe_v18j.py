# -*- coding: utf-8 -*-
"""v18b-4 克莱因蓝试色：3 档 tint/发光组合，只渲峰值帧，快速看颜色。

不渲全量，就是为了先给主人看样张再决定。
"""
import importlib.util
import os

import bpy

PROJ = r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"
OUT = os.path.join(PROJ, "renders", "v18c_probe")

VARIANTS = [
    # name, overrides
    ("k_b0", dict(PEARL_TINT=0.88, PEARL_TINT_HEX="#0B2FA8",
                  GLOW_HEX="#1E4FD8", PEARL_EMIT_BASE=1.35,
                  PEARL_EMIT_RIM=0.55)),
    ("k_b1", dict(PEARL_TINT=0.95, PEARL_TINT_HEX="#002FA7",
                  GLOW_HEX="#173FB0", PEARL_EMIT_BASE=1.00,
                  PEARL_EMIT_RIM=0.40)),
    ("k_b2", dict(PEARL_TINT=0.80, PEARL_TINT_HEX="#1237B8",
                  GLOW_HEX="#2A5BE8", PEARL_EMIT_BASE=1.60,
                  PEARL_EMIT_RIM=0.70)),
]


def load(name):
    path = os.path.join(PROJ, name + ".py")
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def render(V18, name, level=1.0):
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
    V18.apply_level(state, level)
    V18.set_star_phase(state, 0.25)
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
        render(V18, name + "_peak", 1.0)
        V18.P.clear(); V18.P.update(BASE); V18.P.update(ovr)
        render(V18, name + "_min", 0.16)
    print("DONE")


if __name__ == "__main__":
    main()
