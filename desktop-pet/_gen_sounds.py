# -*- coding: utf-8 -*-
"""把三段提示音归一化响度、转成 WAV（可重跑）。

为什么要这一步：
  · 原始素材的积分响度差很多（示例素材 -20.9 / -20.6 / -11.7 LUFS），
    直接播出来「等待确认」会明显比另外两个吵；
  · 播放层只吃 WAV，运行时再转就得依赖外部解码器。

做法（两遍，线性增益，不做动态压缩）：
  1. 先做「立体声→单声道、44.1k、16bit」的转换，量出转换后的积分响度 I；
  2. 再按 (目标 - I) 施加一次线性体积增益。

用法：
    python _gen_sounds.py success.ogg error.ogg waiting.ogg
    python _gen_sounds.py --target -19.5 a.wav b.wav c.wav

ffmpeg 从 $FFMPEG 或 PATH 里找。产物写到 sounds/{success,error,waiting}.wav。
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys

TARGET_LUFS = -19.5
HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(HERE, "sounds")
KINDS = ("success", "error", "waiting")

_I_RE = re.compile(r"I:\s+(-?\d+(?:\.\d+)?)\s+LUFS")
_PEAK_RE = re.compile(r"Peak:\s+(-?\d+(?:\.\d+)?)\s+dBFS")


def find_ffmpeg() -> str | None:
    env = os.environ.get("FFMPEG")
    if env and os.path.isfile(env):
        return env
    return shutil.which("ffmpeg")


def _run(ffmpeg: str, args: list[str]) -> str:
    p = subprocess.run([ffmpeg, "-hide_banner", "-nostats", *args],
                       capture_output=True, text=True, encoding="utf-8", errors="ignore")
    return (p.stdout or "") + (p.stderr or "")


def measure(ffmpeg: str, path: str) -> tuple[float, float]:
    """返回 (积分响度 LUFS, 真峰值 dBFS)。"""
    text = _run(ffmpeg, ["-i", path, "-af", "ebur128=peak=true", "-f", "null", "-"])
    lufs = _I_RE.findall(text)
    peak = _PEAK_RE.findall(text)
    return (float(lufs[-1]) if lufs else 0.0), (float(peak[-1]) if peak else 0.0)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="提示音归一化")
    ap.add_argument("sources", nargs="*", help="三个源文件：完成 / 出错 / 等待")
    ap.add_argument("--target", type=float, default=TARGET_LUFS, help="目标积分响度（默认 -19.5）")
    args = ap.parse_args(argv)

    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        print("找不到 ffmpeg：装一个，或用 $FFMPEG 指定路径")
        return 1
    if not args.sources:
        print(__doc__)
        return 0
    if len(args.sources) != len(KINDS):
        print("需要正好 %d 个源文件（%s）" % (len(KINDS), " / ".join(KINDS)))
        return 1

    os.makedirs(OUT_DIR, exist_ok=True)
    print("目标响度 %.1f LUFS" % args.target)
    print("%-8s %10s %10s %8s  %s" % ("音效", "原始 LUFS", "成品 LUFS", "峰值", "增益"))
    for kind, src in zip(KINDS, args.sources):
        if not os.path.isfile(src):
            print("%-8s 源文件不存在: %s" % (kind, src))
            return 1
        tmp = os.path.join(OUT_DIR, "_tmp_%s.wav" % kind)
        out = os.path.join(OUT_DIR, "%s.wav" % kind)
        # 第一遍：统一格式（立体声 -> 单声道会掉约 3~4 dB，必须量出来再补）
        _run(ffmpeg, ["-y", "-i", src, "-ac", "1", "-ar", "44100", "-c:a", "pcm_s16le", tmp])
        i0, _p0 = measure(ffmpeg, tmp)
        gain = round(args.target - i0, 2)
        # 第二遍：线性增益
        _run(ffmpeg, ["-y", "-i", tmp, "-af", "volume=%.2fdB" % gain,
                      "-ac", "1", "-ar", "44100", "-c:a", "pcm_s16le", out])
        os.remove(tmp)
        i1, p1 = measure(ffmpeg, out)
        print("%-8s %10.1f %10.1f %8.1f  %+.2f dB" % (kind, i0, i1, p1, gain))
    print("\n产物：", OUT_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
