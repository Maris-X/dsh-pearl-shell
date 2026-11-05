# -*- coding: utf-8 -*-
"""把 _grab_region.py 输出（stdin 的 run-length 文本）还原成 PNG（纯标准库 zlib+struct）。"""
import struct
import sys
import zlib


def main(path, w, h):
    text = sys.stdin.read()
    rows = [ln for ln in text.split("\n") if ln.strip()]
    assert len(rows) == h, f"rows={len(rows)} expected={h}"
    raw = bytearray()
    for ln in rows:
        raw.append(0)  # filter type 0
        n = 0
        for run in ln.split("|"):
            cnt, rgba = run.split(":")
            r, g, b, a = (int(v) for v in rgba.split(","))
            raw += bytes((r, g, b, a)) * int(cnt)
            n += int(cnt)
        assert n == w, f"row width {n} != {w}"

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    with open(path, "wb") as fh:
        fh.write(png)
    print(f"wrote {path} ({w}x{h}, {len(png)} bytes)")


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]))
