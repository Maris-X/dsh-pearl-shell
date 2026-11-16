# -*- coding: utf-8 -*-
"""v18b-27 雾圈要「看得见」：强度再上一个量级。

前几组 s1~s3 峰值下雾圈仍然很淡。原因：halo 的发光片在珍珠中心深度，
被托盘和扇贝挡住一大半，真正露出来的只有珍珠轮廓外一小圈，
而且底色是亮的紫色扇面，蓝色雾要压过它必须足够亮。
这轮把强度从 26~44 提到 80~200，并对比 105px。
"""
import importlib.util
import os

import bpy

PROJ = r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"
OUT = os.path.join(PROJ, "renders", "v18g_probe")

COMMON = dict(
    GLOW_HEX="#2FA8EE", HALO_HEX="#47BEFF",
    PEARL_TINT_HEX="#00406E", PEARL_TINT=1.00, PEARL_TINT_FLOOR=0.0,
    PEARL_BRIGHT_MIN=1.0, PEARL_KILL_FOLLOW_LEVEL=1.0,
    PEARL_KILL_COAT=0.995, PEARL_KILL_SSS=0.98, PEARL_KILL_SPEC=0.99,
    PEARL_EMIT_BASE=1.25, PEARL_EMIT_RIM=0.95,
    HALO_EXT=3.2, HALO_SIGMA=0.85,
)
VARIANTS = [
    ("h80", dict(HALO_STR=80.0)),
    ("h140", dict(HALO_STR=140.0)),
    ("h200", dict(HALO_STR=200.0)),
]
LEVELS = [0.19, 1.0]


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
            sc.render.filepath = os.path.join(OUT, "%s_lv%03d.png" % (name, int(lv * 100)))
            bpy.ops.render.render(write_still=True)
            print("PROBE", name, lv)
    print("DONE")


if __name__ == "__main__":
    main()
