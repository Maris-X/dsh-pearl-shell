# -*- coding: utf-8 -*-
"""v18 蓝色完整版 · 交付前完整性核验。

只读。逐帧检查：位深 / 尺寸 / 通道数 / alpha 是否存在 / 帧号连续；
再核对 meta.json 与 md5 清单。输出一份可直接贴进交付说明的报告。
"""
import hashlib
import json
import os
import struct

PROJ = r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"
ROOT = os.path.join(PROJ, "frames_v18_blue")
LAYERS = [("A_open", 25), ("B_breath_full", 40), ("B_breath_glowonly", 40)]


def png_header(path):
    with open(path, "rb") as fh:
        head = fh.read(33)
    assert head[:8] == b"\x89PNG\r\n\x1a\n", "not a png"
    w, h = struct.unpack(">II", head[16:24])
    depth = head[24]
    ctype = head[25]
    return w, h, depth, ctype


def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    ok = True
    lines = []
    for layer, expect in LAYERS:
        d = os.path.join(ROOT, layer)
        files = sorted(f for f in os.listdir(d) if f.endswith(".png"))
        nums = [int(os.path.splitext(f)[0]) for f in files]
        cont = nums == list(range(expect))
        sizes, depths, ctypes = set(), set(), set()
        for f in files:
            w, h, depth, ctype = png_header(os.path.join(d, f))
            sizes.add((w, h))
            depths.add(depth)
            ctypes.add(ctype)
        good = (len(files) == expect and cont and sizes == {(512, 512)}
                and depths == {16} and ctypes == {6})
        ok &= good
        lines.append("%s: %d/%d 帧  连续=%s  尺寸=%s  位深=%s  通道=%s  %s"
                     % (layer, len(files), expect, cont, sorted(sizes),
                        sorted(depths), sorted(ctypes),
                        "OK" if good else "FAIL"))
        meta_path = os.path.join(d, "meta.json")
        if os.path.exists(meta_path):
            m = json.load(open(meta_path, encoding="utf-8"))
            lines.append("    meta: count=%s frames=%s breath_floor=%s"
                         % (m.get("count"), len(m.get("frames", []) or []),
                            m.get("breath_floor")))
        else:
            lines.append("    meta: MISSING")
            ok = False

    # md5 清单核对（每行：md5  相对路径  [字节数]）
    man = os.path.join(ROOT, "MANIFEST_MD5.txt")
    listed, missing, mismatch = 0, [], []
    if os.path.exists(man):
        for line in open(man, encoding="utf-8-sig"):
            line = line.rstrip("\r\n")
            if not line.strip():
                continue
            parts = line.split("  ")
            h, rel = parts[0].strip(), parts[1].strip()
            full = os.path.join(PROJ, rel)
            listed += 1
            if not os.path.exists(full):
                missing.append(rel)
                continue
            if md5(full) != h:
                mismatch.append(rel)
        lines.append("MANIFEST_MD5: %d 条  缺失 %d  不符 %d"
                     % (listed, len(missing), len(mismatch)))
        for rel in missing[:3]:
            lines.append("    缺失: %s" % rel)
        for rel in mismatch[:3]:
            lines.append("    不符: %s" % rel)
        if missing or mismatch:
            ok = False
    else:
        lines.append("MANIFEST_MD5: MISSING")
        ok = False

    print("\n".join(lines))
    print("===== %s =====" % ("INTEGRITY OK" if ok else "INTEGRITY FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
