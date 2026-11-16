# -*- coding: utf-8 -*-
"""v18 parameter sweep: render several glow variants of the OPEN state at 96 spp,
plus a v17 baseline WITHOUT any glow, so the shell can be compared 1:1."""
import importlib.util
import json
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


VARIANTS = [
    # name, dict of P overrides
    ("A_base_only", dict(PEARL_EMIT_BASE=0.0, PEARL_EMIT_RIM=0.0, HALO_STR=0.0,
                         STAR_COUNT=0)),
    ("B_subtle", dict(PEARL_EMIT_BASE=0.010, PEARL_EMIT_RIM=0.075, HALO_STR=0.22)),
    ("C_mid", dict(PEARL_EMIT_BASE=0.020, PEARL_EMIT_RIM=0.135, HALO_STR=0.34)),
    ("D_halo_only", dict(PEARL_EMIT_BASE=0.0, PEARL_EMIT_RIM=0.0, HALO_STR=0.40)),
]


def setup_scene():
    sc = bpy.context.scene
    sc.render.resolution_x = 512
    sc.render.resolution_y = 512
    sc.render.film_transparent = True
    sc.render.image_settings.file_format = 'PNG'
    sc.render.image_settings.color_mode = 'RGBA'
    sc.render.image_settings.color_depth = '16'
    sc.render.engine = 'CYCLES'
    sc.cycles.device = 'CPU'
    sc.cycles.samples = 96
    sc.cycles.use_denoising = True
    return sc


def render_state(V18, variant, deg=90.0, level=1.0, stars=True,
                 glowonly=False, name="x"):
    state = V18.build_v18(with_stars=stars, glow=True)
    sc = setup_scene()          # AFTER build(): build resets image settings to 8bit
    V18.V17.auto_frame(state["objs"])
    cam = state["objs"]["cam"]
    loc, rot, osc = cam.location.copy(), cam.rotation_euler.copy(), cam.data.ortho_scale
    V18.set_state_v18(state, deg)
    V18.apply_level(state, level)
    V18.set_star_phase(state, 0.25)
    if glowonly:
        V18.hide_shells(state, True)
    cam.location, cam.rotation_euler, cam.data.ortho_scale = loc, rot, osc
    bpy.context.view_layer.update()
    path = os.path.join(OUT, name + ".png")
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    print("SWEEP", name)
    return path


def main():
    os.makedirs(OUT, exist_ok=True)
    V18 = load("build_shell_v18_glow")
    BASE = dict(V18.P)          # every variant starts from the same baseline

    # 0) v17 baseline, no glow at all, same camera / samples
    V18.P.clear(); V18.P.update(BASE)
    render_state(V18, None, deg=90.0, level=0.0, stars=False,
                 name="Z_v17_baseline")

    for name, ovr in VARIANTS:
        V18.P.clear(); V18.P.update(BASE); V18.P.update(ovr)
        render_state(V18, ovr, deg=90.0, level=1.0, stars=True,
                     name=name + "_full")
        V18.P.clear(); V18.P.update(BASE); V18.P.update(ovr)
        render_state(V18, ovr, deg=90.0, level=1.0, stars=True,
                     glowonly=True, name=name + "_glowonly")
    print("DONE")


if __name__ == "__main__":
    main()
