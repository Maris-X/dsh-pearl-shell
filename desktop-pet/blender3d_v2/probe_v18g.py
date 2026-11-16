# -*- coding: utf-8 -*-
"""v18b 呼吸谷值标定：强辉光下 0.21 还够不够「最暗 ~25%」，还是得往上调。"""
import importlib.util
import os

import bpy

PROJ = r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"
OUT = os.path.join(PROJ, "renders", "v18b_probe")
LEVELS = [0.17, 0.19, 1.00]


def load(name):
    path = os.path.join(PROJ, name + ".py")
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    os.makedirs(OUT, exist_ok=True)
    V18 = load("build_shell_v18_glow")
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
    for lv in LEVELS:
        V18.set_state_v18(state, 90.0)
        V18.apply_level(state, lv)
        V18.set_star_phase(state, 0.25)
        cam.location, cam.rotation_euler, cam.data.ortho_scale = loc, rot, osc
        bpy.context.view_layer.update()
        sc.render.filepath = os.path.join(OUT, "lv_%03d.png" % int(lv * 100))
        bpy.ops.render.render(write_still=True)
        print("LV", lv)
    print("DONE")


if __name__ == "__main__":
    main()
