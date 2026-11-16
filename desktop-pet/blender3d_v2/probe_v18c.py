# -*- coding: utf-8 -*-
"""v18 look check: render the CURRENT parameter set at the OPEN state,
full + glow-only, plus 96-run sample renders for the numeric checks."""
import importlib.util
import os

import bpy

PROJ = r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"
OUT = os.path.join(PROJ, "renders", "v18_probe")


def load(name):
    path = os.path.join(PROJ, name + ".py")
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def setup_scene(samples=96):
    sc = bpy.context.scene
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
    return sc


def render(V18, name, deg=90.0, level=1.0, stars=True, glowonly=False,
           v17_only=False):
    state = V18.build_v18(with_stars=stars, glow=not v17_only)
    sc = setup_scene()
    V18.V17.auto_frame(state["objs"])
    cam = state["objs"]["cam"]
    loc, rot, osc = cam.location.copy(), cam.rotation_euler.copy(), cam.data.ortho_scale
    V18.set_state_v18(state, deg)
    if not v17_only:
        V18.apply_level(state, level)
        V18.set_star_phase(state, 0.25)
    if glowonly:
        V18.hide_shells(state, True)
    cam.location, cam.rotation_euler, cam.data.ortho_scale = loc, rot, osc
    bpy.context.view_layer.update()
    sc.render.filepath = os.path.join(OUT, name + ".png")
    bpy.ops.render.render(write_still=True)
    print("LOOK", name)


def main():
    os.makedirs(OUT, exist_ok=True)
    V18 = load("build_shell_v18_glow")
    render(V18, "N_v17_baseline", stars=False, v17_only=True)
    render(V18, "N_default_full")
    render(V18, "N_default_glowonly", glowonly=True)
    render(V18, "N_default_full_lvl025", level=0.25)
    render(V18, "N_default_full_closed", deg=0.0)
    print("DONE")


if __name__ == "__main__":
    main()
