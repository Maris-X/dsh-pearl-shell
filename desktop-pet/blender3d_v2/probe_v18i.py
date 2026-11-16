# -*- coding: utf-8 -*-
"""v18b-3 最终标定：base=1.20/rim=0.90 下，找让谷/峰落回 0.20~0.30 的 floor。"""
import importlib.util
import os

import bpy

PROJ = r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"
OUT = os.path.join(PROJ, "renders", "v18b_probe")
FLOORS = [0.10, 0.13, 0.15]


def load(name):
    path = os.path.join(PROJ, name + ".py")
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    os.makedirs(OUT, exist_ok=True)
    V18 = load("build_shell_v18_glow")
    V18.P.update(dict(PEARL_EMIT_BASE=1.20, PEARL_EMIT_RIM=0.90,
                      PEARL_EMIT_POWER=1.4))
    for fl in FLOORS:
        V18.P["BREATH_FLOOR"] = fl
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
        for lv in (fl, 1.0):
            V18.set_state_v18(state, 90.0)
            V18.apply_level(state, lv)
            V18.set_star_phase(state, 0.25)
            cam.location, cam.rotation_euler, cam.data.ortho_scale = loc, rot, osc
            bpy.context.view_layer.update()
            sc.render.filepath = os.path.join(OUT, "fl%03d_lv%03d.png" % (int(fl * 100), int(lv * 100)))
            bpy.ops.render.render(write_still=True)
            print("FL", fl, lv)
    print("DONE")


if __name__ == "__main__":
    main()
