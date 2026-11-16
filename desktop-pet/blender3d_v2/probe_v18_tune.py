# -*- coding: utf-8 -*-
"""橙 / 红 峰值帧微调探针 —— 只负责渲染（Blender 自带 Python 没有 PIL/numpy）。

橙色任务表提示：压暗底色后容易「土黄」，若发土就把 TINT 的 R 往下压（#5C3C00 方向）。
红色任务表提示：Khronos 压高光会让 HALO 变白/变粉，遇到就往**下降** HALO_STR。

渲染结果写 renders/v18_tune/<tag>.png，测量与拼图由 measure_v18_tune.py 完成。
用法：blender -b --factory-startup -P probe_v18_tune.py
"""
import importlib.util
import json
import os

import bpy

PROJ = r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"
OUT = os.path.join(PROJ, "renders", "v18_tune")
BLUE_DIR = os.path.join(PROJ, "frames_v18_blue")

PAL = {
    "green": dict(tint="#005437", glow="#31BF7C", halo="#49D493", hs=80.0),
    "orange": dict(tint="#6A4900", glow="#F2AD2E", halo="#FFC13C", hs=60.0),
    "red": dict(tint="#660025", glow="#E84F55", halo="#FF5C67", hs=80.0),
}

VARIANTS = [
    ("orange", "o5_glow_nob2", {"GLOW_HEX": "#EE9A00",
                                "PEARL_TINT_HEX": "#543500",
                                "HALO_HEX": "#FFB81C"}, "orange GLOW→#EE9A00"),
    ("orange", "o6_glow_deep", {"GLOW_HEX": "#F09A00",
                                "PEARL_TINT_HEX": "#503200",
                                "HALO_HEX": "#FFB400"}, "orange GLOW→#F09A00"),
    ("red", "r4_glow_g0b", {"GLOW_HEX": "#E83040",
                            "PEARL_TINT_HEX": "#5A0018"}, "red GLOW→#E83040"),
    ("red", "r5_glow_deep", {"GLOW_HEX": "#E02434",
                             "PEARL_TINT_HEX": "#540014",
                             "HALO_HEX": "#FF4A55"}, "red GLOW→#E02434"),
    ("green", "g1_default", {}, "green 默认"),
    ("green", "g2_glow_norb", {"GLOW_HEX": "#00BF6E",
                               "PEARL_TINT_HEX": "#00512F"}, "green GLOW→#00BF6E"),
]


def load(name):
    path = os.path.join(PROJ, name + ".py")
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(BLUE_DIR, "A_open", "meta.json"), encoding="utf-8") as fh:
        cam_meta = json.load(fh)["camera"]

    V18 = load("build_shell_v18_glow")
    for color, tag, over, note in VARIANTS:
        p = PAL[color]
        V18.P.update({
            "PEARL_TINT_HEX": over.get("PEARL_TINT_HEX", p["tint"]),
            "GLOW_HEX": over.get("GLOW_HEX", p["glow"]),
            "HALO_HEX": over.get("HALO_HEX", p["halo"]),
            "HALO_STR": over.get("HALO_STR", p["hs"]),
            "PEARL_EMIT_BASE": over.get("PEARL_EMIT_BASE", 1.25),
            "PEARL_EMIT_RIM": over.get("PEARL_EMIT_RIM", 0.95),
            "STAR_COUNT": 0,
        })
        bpy.ops.wm.read_factory_settings(use_empty=True)
        state = V18.build_v18(with_stars=False, glow=True)
        sc = bpy.context.scene
        sc.render.resolution_x = sc.render.resolution_y = 512
        sc.render.film_transparent = True
        sc.render.image_settings.file_format = 'PNG'
        sc.render.image_settings.color_mode = 'RGBA'
        sc.render.image_settings.color_depth = '16'
        sc.render.engine = 'CYCLES'
        prefs = bpy.context.preferences.addons['cycles'].preferences
        prefs.compute_device_type = 'OPTIX'
        prefs.get_devices()
        for d in prefs.devices:
            d.use = (d.type == 'OPTIX')
        sc.cycles.device = 'GPU'
        sc.cycles.samples = 160
        sc.cycles.use_denoising = True
        cam = state["objs"]["cam"]
        cam.location = tuple(cam_meta["location"])
        cam.rotation_euler = tuple(cam_meta["rotation_euler"])
        cam.data.ortho_scale = cam_meta["ortho_scale"]
        V18.hide_shells(state, False)
        V18.set_state_v18(state, 90.0)
        V18.apply_level(state, 1.0)
        bpy.context.view_layer.update()
        path = os.path.join(OUT, tag + ".png")
        sc.render.filepath = path
        bpy.ops.render.render(write_still=True)
        print("RENDERED", tag, note)
    print("DONE")


if __name__ == "__main__":
    main()
