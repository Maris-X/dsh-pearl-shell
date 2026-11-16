# -*- coding: utf-8 -*-
"""v18b-10 定型：本体恒定克莱因蓝 + 只让外圈柔光呼吸。

前几轮探针的教训（写进注释，避免以后再踩）：
1. 只靠 Emission 加蓝 -> 红绿压不下去，永远是浅天蓝，到不了 IKB。
2. 加本体染色（MixRGB 压 Base Color）能到 IKB，但若染色跟着 level 变，
   谷值是浅白蓝、峰值是深钴蓝，luma「谷 > 峰」，呼吸方向反了。
3. 若本体恒定深蓝、只让 Emission 强呼吸，则峰值自发光过强，
   Khronos PBR Neutral 会把高光去饱和 -> 峰值反而洗成浅蓝（c1/c2 就是这样）。
结论：**本体恒定 IKB（tint=1.0, floor=1.0, 白光压制恒定）**，
       自发光只留很弱的一档做「从内部透出」，
       呼吸的可见亮度交给 halo（它在珍珠轮廓外侧的环带，不受本体色调映射影响）。
"""
import importlib.util
import os

import bpy

PROJ = r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"
OUT = os.path.join(PROJ, "renders", "v18c_probe")

COMMON = dict(
    PEARL_TINT=1.00, PEARL_TINT_FLOOR=1.00,
    PEARL_KILL_FOLLOW_LEVEL=0.0,
    PEARL_KILL_COAT=0.85, PEARL_KILL_SSS=0.70, PEARL_KILL_SPEC=0.75,
    HALO_HEX="#3F79FF",
)
VARIANTS = [
    ("g1", dict(PEARL_EMIT_BASE=0.35, PEARL_EMIT_RIM=0.30,
                HALO_STR=12.0, HALO_SIGMA=0.90)),
    ("g2", dict(PEARL_EMIT_BASE=0.55, PEARL_EMIT_RIM=0.45,
                HALO_STR=16.0, HALO_SIGMA=1.00)),
    ("g3", dict(PEARL_EMIT_BASE=0.20, PEARL_EMIT_RIM=0.20,
                HALO_STR=20.0, HALO_SIGMA=1.05)),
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
        V18.P.clear(); V18.P.update(BASE); V18.P.update(COMMON); V18.P.update(ovr)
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
