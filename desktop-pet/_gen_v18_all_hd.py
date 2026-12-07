# -*- coding: utf-8 -*-
r"""把 v18 四色（蓝/绿/橙/红）素材统一预生成成 105px 8bit 运行时素材。

处理内容（每色）：
  A_open 25 帧  -> anim/hd/105/{色}_normal/00..24.png
  A_open 派生 dim -> anim/hd/105/{色}_dim/00..24.png（62% 不透明度）
  B_breath_full 40 帧 -> anim/breath/105/{色}_normal/00..39.png

构图对齐（关键，蓝版已验证）：
  v18 渲染时 auto_frame 把画面收紧到贝壳边缘，贝壳占 512 画布的 83.6%；
  v17 只占 58.3%。直接缩到 105 会大 1.43 倍，切状态时贝壳会「啪」地缩放。
  所以统一缩到 73px 再居中贴进 105px 画布，使贝壳宽度对齐 v17 的 61px。

算法（与 v17 的 anim/hd 一致）：
  512x512 16bit RGBA -> Mitchell 降到 73x73 -> 居中贴 105x105
  -> 局部对比增强 0.70 -> 8bit + Bayer4x4 抖色

星辉：三色素材本身已无星辉（STAR_COUNT=0），蓝版也已用 nostar 重渲版。

用法：
  E:\University\Python\Environments\Common\Scripts\python.exe _gen_v18_all_hd.py
"""
import importlib.util
import json
import os
import sys
import time

import numpy as np

PROJ = r"E:\DSH_Chat\DSH_Common\dsh-shell-floatingball\desktop-pet"
V18DIR = os.path.join(PROJ, "blender3d_v2")
ANIM = os.path.join(PROJ, "anim")

SIZE = 105
ALIGN_PX = 73
DIM_FACTOR = 0.62

# 色名 -> (A 层源目录, B 层源目录)
# 绿色 A 层用 v2（glow_level=0.78 常亮档，2026-11-15 重渲），B 层仍用原版：
# 绿色对应 IDLE/SUCCESS，LAMP_RULES 里 period=0，运行时根本不会碰 B 层，
# 所以 B 层不需要跟着重渲，保留原样即可。
COLORS = {
    "blue": (os.path.join(V18DIR, "frames_v18_blue"),
             os.path.join(V18DIR, "frames_v18_blue_nostar")),
    "green": (os.path.join(V18DIR, "frames_v18_green_v2"),
              os.path.join(V18DIR, "frames_v18_green")),
    "orange": (os.path.join(V18DIR, "frames_v18_orange"),
               os.path.join(V18DIR, "frames_v18_orange")),
    "red": (os.path.join(V18DIR, "frames_v18_red"),
            os.path.join(V18DIR, "frames_v18_red")),
}


def load_gen():
    spec = importlib.util.spec_from_file_location(
        "gen", os.path.join(PROJ, "_gen_hd_frames.py"))
    gen = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gen)
    return gen


def paste_center(small, canvas_px):
    h, w = small.shape[:2]
    out = np.zeros((canvas_px, canvas_px, 4), dtype=np.float64)
    y0 = (canvas_px - h) // 2
    x0 = (canvas_px - w) // 2
    out[y0:y0 + h, x0:x0 + w, :] = small
    return out


def convert(src_path, dst_path, gen):
    img = gen.read_png16(src_path)
    small = gen.resample_mitchell(img, ALIGN_PX, ALIGN_PX)
    canvas = paste_center(small, SIZE)
    boosted = gen.local_contrast_boost(canvas)
    arr8 = gen.to_8bit_dithered(boosted, amp=0.7)
    gen.save_png8(arr8, dst_path)


def make_dim_dir(src_dir, dim_dir):
    from PIL import Image
    os.makedirs(dim_dir, exist_ok=True)
    files = sorted(f for f in os.listdir(src_dir)
                   if f.endswith(".png") and f[:-4].isdigit())
    for name in files:
        im = Image.open(os.path.join(src_dir, name)).convert("RGBA")
        a = np.asarray(im).astype(np.float64)
        a[:, :, 3] = a[:, :, 3] * DIM_FACTOR
        Image.fromarray(np.clip(a + 0.5, 0, 255).astype(np.uint8), "RGBA").save(
            os.path.join(dim_dir, name))


def list_frames(d):
    """列出目录里的帧文件，返回 [(源文件名, 输出文件名), ...] 按帧号升序。

    两种命名都要认（2026-11-15 踩过）：
      · `00.png`      —— 蓝/橙/红 的 A 层与所有 B 层
      · `shell_00.png` —— 绿色 v2 重渲（设计组习惯带 shell_ 前缀）
    之前只认纯数字，导致绿色 v2 的 25 帧一个都读不到、A 层输出 0 帧。
    """
    out = []
    for f in os.listdir(d):
        if not f.endswith(".png"):
            continue
        stem = f[:-4]
        num = None
        if stem.isdigit():
            num = int(stem)
        elif stem.lower().startswith("shell_") and stem[6:].isdigit():
            num = int(stem[6:])
        if num is not None:
            out.append((num, f))
    out.sort()
    # 输出名统一成 NN.png，与播放器读取格式一致
    return [(src, "%02d.png" % num) for num, src in out]


def do_color(gen, color):
    a_src_root, b_src_root = COLORS[color]
    a_dir = os.path.join(a_src_root, "A_open")
    b_dir = os.path.join(b_src_root, "B_breath_full")

    out_hd = os.path.join(ANIM, "hd", str(SIZE))
    out_br = os.path.join(ANIM, "breath", str(SIZE))
    normal_dir = os.path.join(out_hd, "%s_normal" % color)
    dim_dir = os.path.join(out_hd, "%s_dim" % color)
    breath_dir = os.path.join(out_br, "%s_normal" % color)

    if not os.path.isdir(a_dir):
        print("  !! 缺 A 层源:", a_dir)
        return None
    if not os.path.isdir(b_dir):
        print("  !! 缺 B 层源:", b_dir)
        return None

    os.makedirs(normal_dir, exist_ok=True)
    os.makedirs(breath_dir, exist_ok=True)

    t0 = time.time()
    a_files = list_frames(a_dir)
    for src, dst in a_files:
        convert(os.path.join(a_dir, src), os.path.join(normal_dir, dst), gen)
    ta = time.time() - t0

    t0 = time.time()
    b_files = list_frames(b_dir)
    for src, dst in b_files:
        convert(os.path.join(b_dir, src), os.path.join(breath_dir, dst), gen)
    tb = time.time() - t0

    t0 = time.time()
    make_dim_dir(normal_dir, dim_dir)
    td = time.time() - t0

    print("  %-7s A %2d 帧 %.1fs | B %2d 帧 %.1fs | dim %2d 帧 %.1fs"
          % (color, len(a_files), ta, len(b_files), tb, len(a_files), td))
    return len(a_files), len(b_files)


def main():
    gen = load_gen()
    print("v18 四色 -> %dpx 画布（内容 %dpx，对齐 v17 构图）" % (SIZE, ALIGN_PX))
    print()
    total = {}
    for color in ("blue", "green", "orange", "red"):
        r = do_color(gen, color)
        if r:
            total[color] = r

    meta = {
        "version": "v18-all",
        "colors": list(total.keys()),
        "algorithm": "Mitchell to %dpx + center-paste to %dpx + contrast 0.70 + Bayer4x4"
                     % (ALIGN_PX, SIZE),
        "size": SIZE,
        "align_px": ALIGN_PX,
        "dim_factor": DIM_FACTOR,
        "stars": "runtime",
        "counts": {k: {"A": v[0], "B": v[1]} for k, v in total.items()},
        "note": "星辉由运行时生成；B 层呼吸 40 帧，A 层开合 25 帧",
    }
    os.makedirs(os.path.join(ANIM, "hd", str(SIZE)), exist_ok=True)
    with open(os.path.join(ANIM, "hd", str(SIZE), "v18_all_meta.json"),
              "w", encoding="utf-8") as fh:
        json.dump(meta, fh, ensure_ascii=False, indent=1)

    print()
    print("完成:", ", ".join("%s(A%d/B%d)" % (k, v[0], v[1]) for k, v in total.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
