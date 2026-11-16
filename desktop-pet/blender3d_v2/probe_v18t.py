# -*- coding: utf-8 -*-
"""v18b-14 定型标定：以 level=0 为无辉光参考，量真实呼吸占比。

口径问题的来龙去脉：
  * Rec.709 luma 里蓝权重只有 0.0722，克莱因蓝的呼吸在 luma 上几乎不显影；
  * 环带绝对 B 值又混了背景/托盘，谷峰比失真。
 唯一干净的算法：同一像素、三帧作差 ——
      ratio = (B(level=floor) - B(level=0)) / (B(level=1) - B(level=0))
  这直接就是「最暗那一刻的辉光占峰值辉光的比例」，正是任务书要的 20~30%。
"""
import importlib.util
import os

import bpy

PROJ = r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"
OUT = os.path.join(PROJ, "renders", "v18c_probe")

FINAL = dict(
    PEARL_TINT=1.00, PEARL_TINT_FLOOR=1.00,
    PEARL_KILL_FOLLOW_LEVEL=0.0,
    PEARL_KILL_COAT=0.85, PEARL_KILL_SSS=0.70, PEARL_KILL_SPEC=0.75,
    PEARL_EMIT_BASE=0.40, PEARL_EMIT_RIM=0.30,
    GLOW_HEX="#2A5BE8", HALO_HEX="#3F79FF",
    HALO_SIGMA=0.95, HALO_EXT=3.20, HALO_POW=1.0, HALO_STR=8.0,
)
LEVELS = [0.0, 0.24, 1.0]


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
    V18.P.clear(); V18.P.update(BASE); V18.P.update(FINAL)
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
        sc.render.filepath = os.path.join(OUT, "fin_lv%03d.png" % int(lv * 100))
        bpy.ops.render.render(write_still=True)
        print("PROBE fin", lv)
    print("DONE")


if __name__ == "__main__":
    main()
