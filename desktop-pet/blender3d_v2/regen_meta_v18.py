# -*- coding: utf-8 -*-
"""补写 / 修复 v18 三层的 meta.json。

背景：A_open 的帧在第一次全量渲染时就出好了（A 层辉光固定 level=1.0，
不受 BREATH_FLOOR 标定影响），但第二次「只重渲 B/G」时把 A 的 meta.json
写成了空 frames。本脚本不重渲任何一帧，只按真实渲染日志与真实参数重建 meta。

- A 层的逐帧耗时取自 renders/v18_render.log 里第一次全量的原始记录；
- 相机 / 渲染设置 / 辉光参数从 B_breath_full/meta.json 原样继承（同一份构建）；
- 写完做一次一致性校验：帧文件齐全、meta 与磁盘帧数一致。
"""
import io
import json
import os
import re

PROJ = r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"
ROOT = os.path.join(PROJ, "frames_v18_blue")
LOG = os.path.join(PROJ, "renders", "v18_render.log")
N_A, N_B = 25, 40


def smoothstep01(u):
    u = max(0.0, min(1.0, u))
    return u * u * (3.0 - 2.0 * u)


def read_a_times():
    times = {}
    if not os.path.exists(LOG):
        return times
    raw = open(LOG, "rb").read()
    text = None
    for enc in ("utf-16", "utf-8", "gbk"):
        try:
            text = raw.decode(enc)
            break
        except Exception:
            continue
    if text is None:
        return times
    pat = re.compile(r"^A (\d\d) theta=\s*(-?[\d.]+)\s+([\d.]+)s\s*$")
    for line in text.splitlines():
        m = pat.match(line.strip())
        if m:
            times[int(m.group(1))] = float(m.group(3))
    return times


def main():
    b_meta = json.load(io.open(os.path.join(ROOT, "B_breath_full", "meta.json"),
                               encoding="utf-8"))
    camera_meta = b_meta["camera"]
    render_meta = b_meta["render"]
    glow_meta = b_meta["glow_params"]
    times = read_a_times()

    frames = []
    for i in range(N_A):
        theta = 90.0 * smoothstep01(i / (N_A - 1.0))
        frames.append({
            "index": i,
            "file": "%02d.png" % i,
            "theta_deg": round(theta, 4),
            "u": round(i / (N_A - 1.0), 6),
            "smoothstep": round(smoothstep01(i / (N_A - 1.0)), 6),
            "glow_level": 1.0,
            "stars": False,
            "render_seconds": times.get(i),
        })
    a_meta = {
        "version": "v18-blue",
        "layer": "A_open",
        "count": N_A,
        "fps_reference": 20,
        "easing": "smoothstep",
        "theta_formula": "theta_i = 90 * smoothstep(i/24), i = 0..24",
        "theta_range": [0.0, 90.0],
        "glow": "fixed level 1.0 (no breathing in this layer)",
        "stars": False,
        "camera": camera_meta,
        "render": render_meta,
        "glow_params": glow_meta,
        "timing": {"total_seconds": round(sum(t for t in times.values()
                                               if t is not None), 2),
                   "source": "renders/v18_render.log (第一次全量)"},
        "frames": frames,
    }
    with io.open(os.path.join(ROOT, "A_open", "meta.json"), "w",
                 encoding="utf-8") as fh:
        json.dump(a_meta, fh, ensure_ascii=False, indent=1)
    print("A_open/meta.json rewritten, frames=%d, timed=%d"
          % (len(frames), len(times)))

    # G 层补齐逐帧索引（原来只有 levels）
    levels = b_meta["levels"]
    g_frames = [{"index": i, "file": "%02d.png" % i, "theta_deg": 90.0,
                 "glow_level": levels[i]} for i in range(N_B)]
    g_path = os.path.join(ROOT, "B_breath_glowonly", "meta.json")
    g_meta = json.load(io.open(g_path, encoding="utf-8"))
    g_meta["frames"] = g_frames
    with io.open(g_path, "w", encoding="utf-8") as fh:
        json.dump(g_meta, fh, ensure_ascii=False, indent=1)
    print("B_breath_glowonly/meta.json frames=%d" % len(g_frames))

    # ---- 校验：磁盘帧数 / meta 帧数 / 位深 ----
    import struct
    ok = True
    for layer, want in (("A_open", N_A), ("B_breath_full", N_B),
                        ("B_breath_glowonly", N_B)):
        d = os.path.join(ROOT, layer)
        pngs = sorted(f for f in os.listdir(d) if f.endswith(".png"))
        meta = json.load(io.open(os.path.join(d, "meta.json"), encoding="utf-8"))
        depths = set()
        for f in pngs:
            with open(os.path.join(d, f), "rb") as fh:
                depths.add(struct.unpack(">IIBB", fh.read(33)[16:26])[2])
        good = (len(pngs) == want == meta["count"] == len(meta["frames"])
                and depths == {16})
        ok = ok and good
        print("%-20s pngs=%d count=%d meta_frames=%d depth=%s -> %s"
              % (layer, len(pngs), meta["count"], len(meta["frames"]),
                 sorted(depths), "OK" if good else "BAD"))
    print("ALL META OK" if ok else "META MISMATCH")


if __name__ == "__main__":
    main()
