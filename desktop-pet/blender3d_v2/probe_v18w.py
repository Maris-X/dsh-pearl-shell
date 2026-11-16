# -*- coding: utf-8 -*-
"""v18b-17 海浪蓝偏灰的修法。

现象：iso 探针确认——#0077BE 在 v17 强光下渲染出来是「灰蓝」，不是蓝。
原因：本体受五灯强力照射，本色亮度被顶高，Khronos PBR Neutral 对高亮部分去饱和，
      于是红绿被拉起来，蓝色独木难支 -> 灰。

三条修法各试一档（全部 GPU，3 秒/帧）：
  s1  把染色色压暗（#00568C）：低亮度蓝在同样光照下仍保持饱和
  s2  压暗 + 白光通道压得更狠（coat/sss/spec 0.95/0.85/0.9）
  s3  #0077BE 但把自发光换成更亮的蓝、同时降低漫反射亮度（bright min 0.85 起）
"""
import importlib.util
import os

import bpy

PROJ = r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"
OUT = os.path.join(PROJ, "renders", "v18d_probe")

VARIANTS = [
    ("s1_dark", dict(PEARL_TINT=0.95, PEARL_TINT_HEX="#00568C",
                     PEARL_BRIGHT_MIN=1.0)),
    ("s2_dark_kill", dict(PEARL_TINT=0.95, PEARL_TINT_HEX="#00568C",
                          PEARL_KILL_COAT=0.95, PEARL_KILL_SSS=0.85,
                          PEARL_KILL_SPEC=0.90, PEARL_BRIGHT_MIN=1.0)),
    ("s3_emit", dict(PEARL_TINT=0.92, PEARL_TINT_HEX="#00629E",
                     PEARL_EMIT_BASE=0.90, PEARL_EMIT_RIM=0.70,
                     GLOW_HEX="#0E7FC9", PEARL_BRIGHT_MIN=1.0)),
]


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
    prefs = bpy.context.preferences.addons['cycles'].preferences
    prefs.compute_device_type = 'OPTIX'
    prefs.get_devices()
    for d in prefs.devices:
        d.use = (d.type == 'OPTIX')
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
        sc.cycles.device = 'GPU'
        sc.cycles.samples = 48
        sc.cycles.use_denoising = True
        sc.cycles.denoiser = 'OPENIMAGEDENOISE'
        V18.V17.auto_frame(state["objs"])
        cam = state["objs"]["cam"]
        loc, rot, osc = cam.location.copy(), cam.rotation_euler.copy(), cam.data.ortho_scale
        for lv in (0.23, 1.0):
            V18.set_state_v18(state, 90.0)
            V18.apply_level(state, lv)
            V18.set_star_phase(state, 0.0 if lv < 0.5 else 0.5)
            cam.location, cam.rotation_euler, cam.data.ortho_scale = loc, rot, osc
            bpy.context.view_layer.update()
            sc.render.filepath = os.path.join(OUT, "%s_lv%03d.png" % (name, int(lv * 100)))
            bpy.ops.render.render(write_still=True)
            print("PROBE", name, lv)
    print("DONE")


if __name__ == "__main__":
    main()
