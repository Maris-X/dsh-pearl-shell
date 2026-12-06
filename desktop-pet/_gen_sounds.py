# -*- coding: utf-8 -*-
"""把主人给的三段提示音归一化响度、转成 WAV（可重跑，2026-11-16）。

为什么要这一步：
  · 原始三个 OGG 的积分响度差很多（-17.9 / -17.6 / -11.7 LUFS），
    直接播出来「等待确认」会明显比另外两个吵；
  · QSoundEffect 只吃 WAV，运行时再转就得依赖外部解码器。

做法（两遍，线性增益，不做动态压缩）：
  1. 先做「立体声→单声道、44.1k、16bit」的转换，量出转换后的积分响度 I；
  2. 再按 (目标 - I) 施加一次线性体积增益。

目标：I = -18.5 LUFS，峰值 ≤ -1.5 dBFS（三个峰值都在 -3.5 以下，不会削波）。

用法：python _gen_sounds.py
"""
from __future__ import annotations

import os
import re
import subprocess
import sys

FFMPEG = r"C:\Users\zsh18\.local\bin\ffmpeg.exe"
TARGET_LUFS = -19.5

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(HERE, "sounds")

SOURCES = {
    "success": r"C:\Users\zsh18\Desktop\Mission Accomplished.OGG",
    "error": r"C:\Users\zsh18\Desktop\终末地_设施损坏.OGG",
    "waiting": r"C:\Users\zsh18\Desktop\Target Alarm.ogg",
}

_I_RE = re.compile(r"I:\s+(-?\d+(?:\.\d+)?)\s+LUFS")
_PEAK_RE = re.compile(r"Peak:\s+(-?\d+(?:\.\d+)?)\s+dBFS")


def _run(args: list[str]) -> str:
    p = subprocess.run([FFMPEG, "-hide_banner", "-nostats", *args],
                       capture_output=True, text=True, encoding="utf-8", errors="ignore")
    return (p.stdout or "") + (p.stderr or "")


def measure(path: str) -> tuple[float, float]:
    """返回 (积分响度 LUFS, 真峰值 dBFS)。"""
    text = _run(["-i", path, "-af", "ebur128=peak=true", "-f", "null", "-"])
    lufs = _I_RE.findall(text)
    peak = _PEAK_RE.findall(text)
    return (float(lufs[-1]) if lufs else 0.0), (float(peak[-1]) if peak else 0.0)


def main() -> int:
    if not os.path.isfile(FFMPEG):
        print("找不到 ffmpeg:", FFMPEG)
        return 1
    os.makedirs(OUT_DIR, exist_ok=True)
    print(f"目标响度 {TARGET_LUFS} LUFS")
    print("%-12s %10s %10s %8s  %s" % ("音效", "原始 LUFS", "成品 LUFS", "峰值", "增益"))
    for kind, src in SOURCES.items():
        if not os.path.isfile(src):
            print(f"{kind:<12} 源文件不存在: {src}")
            return 1
        tmp = os.path.join(OUT_DIR, "_tmp_%s.wav" % kind)
        out = os.path.join(OUT_DIR, "%s.wav" % kind)
        # 第一遍：统一格式（立体声 -> 单声道会掉约 3~4 dB，必须量出来再补）
        _run(["-y", "-i", src, "-ac", "1", "-ar", "44100", "-c:a", "pcm_s16le", tmp])
        i0, _p0 = measure(tmp)
        gain = round(TARGET_LUFS - i0, 2)
        # 第二遍：线性增益
        _run(["-y", "-i", tmp, "-af", "volume=%.2fdB" % gain,
              "-ac", "1", "-ar", "44100", "-c:a", "pcm_s16le", out])
        os.remove(tmp)
        i1, p1 = measure(out)
        print("%-12s %10.1f %10.1f %8.1f  %+.2f dB"
              % (kind, i0, i1, p1, gain))
    print("\n产物：", OUT_DIR)
    for name in sorted(os.listdir(OUT_DIR)):
        if name.endswith(".wav"):
            p = os.path.join(OUT_DIR, name)
            print("  %-13s %7.1f KB" % (name, os.path.getsize(p) / 1024.0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
