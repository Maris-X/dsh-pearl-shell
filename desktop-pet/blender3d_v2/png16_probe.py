# -*- coding: utf-8 -*-
"""Minimal 16-bit RGBA PNG reader (PIL can't handle RGBA16) + banding metric.

Reads the IHDR/IDAT, undoes the scanline filters, returns uint16 RGBA.
Used only to *measure* banding; nothing here touches the renders.
"""
import struct
import zlib

import numpy as np

CHANNELS = {0: 1, 2: 3, 4: 2, 6: 4}


def read_png16(path):
    with open(path, "rb") as fh:
        data = fh.read()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    pos = 8
    idat = b""
    w = h = depth = ctype = None
    while pos < len(data):
        ln = struct.unpack(">I", data[pos:pos + 4])[0]
        typ = data[pos + 4:pos + 8]
        body = data[pos + 8:pos + 8 + ln]
        pos += 12 + ln
        if typ == b"IHDR":
            w, h, depth, ctype = struct.unpack(">IIBB", body[:10])
        elif typ == b"IDAT":
            idat += body
        elif typ == b"IEND":
            break
    assert depth == 16, "expected 16-bit, got %s" % depth
    ch = CHANNELS[ctype]
    raw = zlib.decompress(idat)
    bpp = ch * 2                      # bytes per pixel
    stride = w * bpp
    out = np.zeros((h, stride), dtype=np.uint8)
    prev = np.zeros(stride, dtype=np.int32)
    off = 0
    for y in range(h):
        f = raw[off]
        off += 1
        line = np.frombuffer(raw[off:off + stride], dtype=np.uint8).astype(np.int32)
        off += stride
        if f == 0:
            cur = line
        elif f == 1:                  # Sub
            cur = line.copy()
            for i in range(bpp, stride):
                cur[i] = (cur[i] + cur[i - bpp]) & 0xFF
        elif f == 2:                  # Up
            cur = (line + prev) & 0xFF
        elif f == 3:                  # Average
            cur = line.copy()
            for i in range(stride):
                a = cur[i - bpp] if i >= bpp else 0
                cur[i] = (cur[i] + ((a + prev[i]) >> 1)) & 0xFF
        elif f == 4:                  # Paeth
            cur = line.copy()
            for i in range(stride):
                a = cur[i - bpp] if i >= bpp else 0
                b = prev[i]
                c = prev[i - bpp] if i >= bpp else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                cur[i] = (cur[i] + pr) & 0xFF
        else:
            raise ValueError("bad filter %d" % f)
        out[y] = cur.astype(np.uint8)
        prev = cur
    arr = out.reshape(h, w, ch * 2)
    arr16 = arr.view(">u2").astype(np.uint16)
    return arr16


def longest_plateau(lum, mask, levels):
    """Longest run of identical quantised luminance inside `mask` (px)."""
    q = np.clip(np.round(lum / 65535.0 * levels).astype(np.int32), 0, levels)
    longest = 0
    for row in range(q.shape[0]):
        rr, mm = q[row], mask[row]
        if mm.sum() < 20:
            continue
        run = 1
        for k in range(1, len(rr)):
            if mm[k] and mm[k - 1] and rr[k] == rr[k - 1]:
                run += 1
                longest = max(longest, run)
            else:
                run = 1
    return longest


def metric(path16, path8, levels=256):
    from PIL import Image
    a16 = read_png16(path16).astype(np.float64) / 65535.0
    a8 = np.asarray(Image.open(path8).convert("RGBA")).astype(np.float64) / 255.0
    res = {}
    for tag, a in (("16bit", a16), ("8bit", a8)):
        al = a[..., 3] > 0.5
        L = 0.2126 * a[..., 0] + 0.7152 * a[..., 1] + 0.0722 * a[..., 2]
        reg = L[380:560, 255:475]
        m = al[380:560, 255:475]
        vals = reg[m]
        src = 65535.0 if tag == "16bit" else 255.0
        q = np.round(vals * src).astype(np.int64)
        res[tag] = {
            "unique_levels_in_pearl": int(len(np.unique(q))),
            "longest_plateau_px_256levels": longest_plateau(L * 65535.0, al, levels),
        }
    return res


if __name__ == "__main__":
    import os
    PROJ = r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"
    p16 = os.path.join(PROJ, "frames_v17_16bit", "shell_24.png")
    p8 = os.path.join(PROJ, "frames_v17", "shell_24.png")
    r = metric(p16, p8)
    for k, v in r.items():
        print(k, v)
