# -*- coding: utf-8 -*-
"""v18 halo tuning probe: same frame, several halo strengths, 64 spp."""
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


VARIANTS = [
    ("h1", dict(HALO_STR=2.10, HALO_SIGMA=0.86, HALO_EXT=2.60)),
    ("h2", dict(HALO_STR=4.40, HALO_SIGMA=0.62, HALO_EXT=2.40)),
    ("h3", dict(HALO_STR=7.00, HALO_SIGMA=0.52, HALO_EXT=2.10)),
]


def render(V18, name, glowonly=False):
    state = V18.build_v18(with_stars=True, glow=True)
    sc = bpy.context.scene
    V18.V17.auto_frame(state["objs"])
    cam = state["objs"]["cam"]
    loc, rot, osc = cam.location.copy(), cam.rotation_euler.copy(), cam.data.ortho_scale
    V18.set_state_v18(state, 90.0)
    V18.apply_level(state, 1.0)
    V18.set_star_phase(state, 0.25)
    if glowonly:
        V18.hide_shells(state, True)
    cam.location, cam.rotation_euler, cam.data.ortho_scale = loc, rot, osc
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
    bpy.context.view_layer.update()
    sc.render.filepath = os.path.join(OUT, name + ".png")
    bpy.ops.render.render(write_still=True)
    print("HALO", name)


def main():
    V18 = load("build_shell_v18_glow")
    BASE = dict(V18.P)
    for name, ovr in VARIANTS:
        V18.P.clear(); V18.P.update(BASE); V18.P.update(ovr)
        render(V18, "H_%s_full" % name)
        V18.P.clear(); V18.P.update(BASE); V18.P.update(ovr)
        render(V18, "H_%s_glowonly" % name, glowonly=True)
    print("DONE")


if __name__ == "__main__":
    main()
