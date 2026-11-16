# -*- coding: utf-8 -*-
"""v18 quick probe: render a handful of states at low samples to tune the glow."""
import importlib.util
import math
import os
import sys

import bpy

PROJ = r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"
OUT = os.path.join(PROJ, "renders", "v18_probe")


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
    V18.V17.auto_frame(state["objs"])          # frozen framing
    cam = state["objs"]["cam"]
    loc, rot, osc = cam.location.copy(), cam.rotation_euler.copy(), cam.data.ortho_scale
    print("PROBE_CAMERA", {"loc": list(loc), "rot": list(rot), "ortho": osc})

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

    shots = [
        ("open_level100", 90.0, 1.0, False),
        ("open_level100_nostar", 90.0, 1.0, True),
        ("open_level025", 90.0, 0.25, False),
        ("half_level100", 45.0, 1.0, False),
        ("closed_level100", 0.0, 1.0, False),
    ]
    for name, deg, level, hide_star in shots:
        V18.set_state_v18(state, deg)
        V18.apply_level(state, level)
        V18.set_star_phase(state, 0.0)
        for s in state["stars"]:
            s["obj"].hide_render = hide_star
        cam.location, cam.rotation_euler, cam.data.ortho_scale = loc, rot, osc
        bpy.context.view_layer.update()
        sc.render.filepath = os.path.join(OUT, name + ".png")
        bpy.ops.render.render(write_still=True)
        print("PROBE", name)

    # glow-only layer, shells hidden
    V18.hide_shells(state, True)
    for s in state["stars"]:
        s["obj"].hide_render = False
    V18.set_state_v18(state, 90.0)
    V18.apply_level(state, 1.0)
    cam.location, cam.rotation_euler, cam.data.ortho_scale = loc, rot, osc
    bpy.context.view_layer.update()
    sc.render.filepath = os.path.join(OUT, "glowonly_level100.png")
    bpy.ops.render.render(write_still=True)
    print("PROBE glowonly")
    print("DONE")


if __name__ == "__main__":
    main()
