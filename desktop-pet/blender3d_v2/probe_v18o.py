# -*- coding: utf-8 -*-
"""v18b-9 恒定克莱因蓝 + 只让「辉光」呼吸。

前两组探针的教训：珍珠本体在峰值变深蓝（IKB 本身很暗），而谷值是浅白蓝，
于是量出来的 luma「谷 > 峰」，呼吸方向反了。

正确做法：**本体始终保持克莱因蓝（tint 恒定，不跟 level 变）**，
让 Emission 强度与柔光承担呼吸 —— 峰值是「蓝得更亮」，谷值是「蓝得发闷」，
luma 单调上升，同时色相全程是克莱因蓝。
"""
import importlib.util
import os

import bpy

PROJ = r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"
OUT = os.path.join(PROJ, "renders", "v18c_probe")

VARIANTS = [
    # 恒定深蓝 + 自发光呼吸，白光通道压一次（不随 level 变）
    ("c1", dict(PEARL_TINT=1.00, PEARL_TINT_FLOOR=1.00,
                PEARL_KILL_COAT=0.85, PEARL_KILL_SSS=0.70, PEARL_KILL_SPEC=0.75,
                PEARL_EMIT_BASE=2.20, PEARL_EMIT_RIM=1.40,
                GLOW_HEX="#2A5BE8", HALO_HEX="#4E86FF", HALO_STR=11.0)),
    ("c2", dict(PEARL_TINT=1.00, PEARL_TINT_FLOOR=1.00,
                PEARL_KILL_COAT=0.90, PEARL_KILL_SSS=0.80, PEARL_KILL_SPEC=0.85,
                PEARL_EMIT_BASE=3.00, PEARL_EMIT_RIM=2.00,
                GLOW_HEX="#2A5BE8", HALO_HEX="#4E86FF", HALO_STR=13.0)),
]
LEVELS = [0.16, 0.5, 1.0]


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
        # 关键：让白光压制不随 level 变（恒定压一次）
        V18.P["PEARL_KILL_FOLLOW_LEVEL"] = 0.0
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
