# -*- coding: utf-8 -*-
"""v18b-2 珍珠本体泛蓝强度：整体缩放改造后，重新找「跟探针 k2 一样蓝」的那一档。

说明：探针 k2 时用的是旧公式（strength = rim*facing^p + (base+rim*level)），
level=1 时等效 base≈1.2；改造为整体乘 level 后，同样的 base 参数看起来只有一半蓝。
这里按正确公式重扫 base。
"""
import importlib.util
import os

import bpy

PROJ = r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"
OUT = os.path.join(PROJ, "renders", "v18b_probe")

VARIANTS = [
    ("b06", dict(PEARL_EMIT_BASE=0.60, PEARL_EMIT_RIM=0.90)),
    ("b09", dict(PEARL_EMIT_BASE=0.90, PEARL_EMIT_RIM=0.90)),
    ("b12", dict(PEARL_EMIT_BASE=1.20, PEARL_EMIT_RIM=0.90)),
]
LEVELS = [1.0, 0.17]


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
            sc.render.filepath = os.path.join(OUT, "%s_lv%03d.png" % (name, int(lv * 100)))
            bpy.ops.render.render(write_still=True)
            print("PROBE", name, lv)
    print("DONE")


if __name__ == "__main__":
    main()
