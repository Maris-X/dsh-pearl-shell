# -*- coding: utf-8 -*-
"""v18b-19 定稿前最后一验：海浪蓝 + 本体亮度呼吸，谷/峰对比。

用最终参数（#00629E 染色 / emit 0.55+0.45 / BRIGHT_MIN 0.62 / floor 0.23）
渲 level=0（基线）、0.23（谷）、1.0（峰）三帧，检查：
  - 峰值是否还是海浪蓝而不是灰蓝
  - 谷/峰蓝色增量是否落在 20~30%
  - 亮度呼吸肉眼是否看得出来
"""
import importlib.util
import os

import bpy

PROJ = r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"
OUT = os.path.join(PROJ, "renders", "v18e_probe")
LEVELS = [0.0, 0.23, 0.5, 1.0]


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
    sc = bpy.context.scene
    prefs = bpy.context.preferences.addons['cycles'].preferences
    prefs.compute_device_type = 'OPTIX'
    prefs.get_devices()
    for d in prefs.devices:
        d.use = (d.type == 'OPTIX')
    sc.render.resolution_x = 512
    sc.render.resolution_y = 512
    sc.render.film_transparent = True
    sc.render.image_settings.file_format = 'PNG'
    sc.render.image_settings.color_mode = 'RGBA'
    sc.render.image_settings.color_depth = '16'
    sc.render.engine = 'CYCLES'
    sc.cycles.device = 'GPU'
    sc.cycles.samples = 64
    sc.cycles.use_denoising = True
    sc.cycles.denoiser = 'OPENIMAGEDENOISE'
    V18.V17.auto_frame(state["objs"])
    cam = state["objs"]["cam"]
    loc, rot, osc = cam.location.copy(), cam.rotation_euler.copy(), cam.data.ortho_scale
    for lv in LEVELS:
        V18.set_state_v18(state, 90.0)
        V18.apply_level(state, lv)
        V18.set_star_phase(state, 0.0 if lv < 0.5 else 0.5)
        cam.location, cam.rotation_euler, cam.data.ortho_scale = loc, rot, osc
        bpy.context.view_layer.update()
        sc.render.filepath = os.path.join(OUT, "final_lv%03d.png" % int(lv * 100))
        bpy.ops.render.render(write_still=True)
        print("PROBE final", lv)
    print("DONE")


if __name__ == "__main__":
    main()
