# -*- coding: utf-8 -*-
"""v18b-8 修正呼吸方向：峰值必须「更蓝且更亮」，谷值暗而淡。

问题：v1.3 在峰值把 Coat/SSS/Spec 压掉做深蓝，结果峰值比谷值更暗
（实测珍珠 luma 谷 0.383 > 峰 0.321），呼吸看起来是「变暗」而不是「变亮」。
同时 HALO_HEX 换成深钴蓝后 Rec.709 亮度掉了 3 倍，内环辉光增量变负。

本探针扫 3 组：保留一部分白光通道 + 用更强的蓝色自发光把峰值顶亮，
并比较 luma 谷/峰（应 <1）与 B-R 谷/峰（应 0.2~0.3）。
"""
import importlib.util
import os

import bpy

PROJ = r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"
OUT = os.path.join(PROJ, "renders", "v18c_probe")

VARIANTS = [
    ("p1", dict(PEARL_TINT=1.00, PEARL_TINT_FLOOR=0.55,
                PEARL_KILL_COAT=0.90, PEARL_KILL_SSS=0.00, PEARL_KILL_SPEC=0.80,
                PEARL_EMIT_BASE=1.20, PEARL_EMIT_RIM=0.90,
                GLOW_HEX="#1E4FD8", HALO_HEX="#3D6BFF", HALO_STR=9.0)),
    ("p2", dict(PEARL_TINT=1.00, PEARL_TINT_FLOOR=0.62,
                PEARL_KILL_COAT=0.92, PEARL_KILL_SSS=0.20, PEARL_KILL_SPEC=0.85,
                PEARL_EMIT_BASE=1.60, PEARL_EMIT_RIM=1.10,
                GLOW_HEX="#1B47C8", HALO_HEX="#3D6BFF", HALO_STR=10.0)),
    ("p3", dict(PEARL_TINT=1.00, PEARL_TINT_FLOOR=0.70,
                PEARL_KILL_COAT=0.95, PEARL_KILL_SSS=0.40, PEARL_KILL_SPEC=0.90,
                PEARL_EMIT_BASE=1.00, PEARL_EMIT_RIM=0.70,
                GLOW_HEX="#173FB0", HALO_HEX="#2C58DC", HALO_STR=10.0)),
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
            V18.set_star_phase(state, 0.5)
            cam.location, cam.rotation_euler, cam.data.ortho_scale = loc, rot, osc
            bpy.context.view_layer.update()
            sc.render.filepath = os.path.join(OUT, "%s_lv%03d.png" % (name, int(lv * 100)))
            bpy.ops.render.render(write_still=True)
            print("PROBE", name, lv)
    print("DONE")


if __name__ == "__main__":
    main()
