# -*- coding: utf-8 -*-
"""v18b-6 往更深的克莱因蓝压：提高染色、压低自发光，避免被照成亮蓝。"""
import importlib.util
import os

import bpy

PROJ = r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"
OUT = os.path.join(PROJ, "renders", "v18c_probe")

VARIANTS = [
    ("d1", dict(PEARL_TINT=1.00, PEARL_TINT_FLOOR=0.85,
                PEARL_EMIT_BASE=0.55, PEARL_EMIT_RIM=0.85,
                GLOW_HEX="#1B47C8")),
    ("d2", dict(PEARL_TINT=1.00, PEARL_TINT_FLOOR=0.92,
                PEARL_EMIT_BASE=0.35, PEARL_EMIT_RIM=1.10,
                GLOW_HEX="#173FB0")),
    ("d3", dict(PEARL_TINT=0.96, PEARL_TINT_FLOOR=0.88,
                PEARL_EMIT_BASE=0.70, PEARL_EMIT_RIM=1.30,
                GLOW_HEX="#1F4ACB", HALO_STR=8.0)),
]
LEVELS = [0.16, 1.0]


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
        sc.cycles.device = 'CPU'
        sc.cycles.samples = 48
        sc.cycles.use_denoising = True
        V18.V17.auto_frame(state["objs"])
        cam = state["objs"]["cam"]
        loc, rot, osc = cam.location.copy(), cam.rotation_euler.copy(), cam.data.ortho_scale
        for lv in LEVELS:
            V18.set_state_v18(state, 90.0)
            V18.apply_level(state, lv)
            V18.set_star_phase(state, 0.25)
            cam.location, cam.rotation_euler, cam.data.ortho_scale = loc, rot, osc
            bpy.context.view_layer.update()
            sc.render.filepath = os.path.join(OUT, "%s_lv%03d.png" % (name, int(lv * 100)))
            bpy.ops.render.render(write_still=True)
            print("PROBE", name, lv)
    print("DONE")


if __name__ == "__main__":
    main()
