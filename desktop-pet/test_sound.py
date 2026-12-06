# -*- coding: utf-8 -*-
"""提示音链路的离线校验（2026-11-16）。

检查：
1. 内置三个 WAV 都在，而且**响度已经对齐**（-19.5 LUFS ±1）；
2. 音量是「预缩放 WAV」实现的：峰值按比例下降，且结果有缓存；
3. 自定义文件优先于内置；自定义文件缺失时退回内置；
4. `import_audio()` 能把外部音频转成 WAV 并把响度拉到同一基准。

用法：python test_sound.py
"""
from __future__ import annotations

import array
import math
import os
import sys
import tempfile
import wave

import sound

fails: list[str] = []
TARGET = sound.TARGET_LUFS


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  {name:<44} {'OK' if ok else 'FAIL'}{('  ' + detail) if detail else ''}")
    if not ok:
        fails.append(name + (": " + detail if detail else ""))


def peak_of(path: str) -> int:
    with wave.open(path, "rb") as r:
        frames = r.readframes(r.getnframes())
    a = array.array("h")
    a.frombytes(frames)
    return max((abs(v) for v in a), default=0)


def write_tone(path: str, amp: int, seconds: float = 1.0, rate: int = 44100) -> None:
    n = int(rate * seconds)
    buf = array.array("h")
    for i in range(n):
        v = int(amp * math.sin(2 * math.pi * 440 * i / rate))
        buf.append(v)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(buf.tobytes())


def main() -> int:
    print("── 1) 内置音效存在且响度一致 ──")
    ff = sound._ffmpeg()
    for kind in sound.KINDS:
        p = sound.default_sound(kind)
        ok = os.path.isfile(p)
        detail = "%.1f KB" % (os.path.getsize(p) / 1024.0) if ok else p
        if ok and ff:
            lufs = sound._measure_lufs(p, ff)
            if lufs is not None:
                detail += "  %.1f LUFS" % lufs
                ok = abs(lufs - TARGET) <= 1.0
        check("内置 %s.wav" % kind, ok, detail)

    print("── 2) 音量 = 预缩放 WAV ──")
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "tone.wav")
        write_tone(src, 20000)
        dst = os.path.join(tmp, "tone_half.wav")
        sound.SoundPlayer._scale_wav(src, dst, 0.5)
        p0, p1 = peak_of(src), peak_of(dst)
        ratio = (p1 / p0) if p0 else 0.0
        check("半音量后峰值约 0.5 倍", abs(ratio - 0.5) < 0.02, "%.3f" % ratio)

        sp = sound.SoundPlayer(base_dir=tmp)
        sp.set_file("success", src)
        sp.set_kind_volume("success", 0.5)
        sp.volume = 1.0
        hit = sp._scaled(src, 0.5)
        check("缩放结果落盘可复用", os.path.isfile(hit) and hit != src, os.path.basename(hit))
        check("按步进缓存同一文件", sp._scaled(src, 0.5) == hit)
        check("满音量直接播原文件", sp._scaled(src, 1.0) == src)

    print("── 3) 自定义文件优先 / 缺失回退 ──")
    sp = sound.SoundPlayer()
    builtin = sp.source_for("error")
    check("没设置时用内置", builtin.endswith("error.wav") and os.path.isfile(builtin))
    sp.set_file("error", r"E:\no\such\file.wav")
    check("自定义文件不存在 -> 回退内置", sp.source_for("error") == builtin)

    print("── 4) 外部音频导入并归一化 ──")
    if not ff:
        print("  （没有 ffmpeg，跳过）")
    else:
        with tempfile.TemporaryDirectory() as tmp:
            # 关键：把输出目录指到临时目录，别把测试产物写进工程的 sounds/custom
            # （2026-11-16 踩过：测试文件被打包进线上 dist）
            orig_dir = sound.sounds_dir
            sound.sounds_dir = lambda: tmp
            try:
                loud = os.path.join(tmp, "loud.wav")
                write_tone(loud, 32000, seconds=2.0)      # 很响的测试音
                wav, msg = sound.import_audio(loud, "success")
                ok = bool(wav) and os.path.isfile(wav or "")
                detail = msg
                if ok:
                    lufs = sound._measure_lufs(wav, ff)
                    detail += "  %.1f LUFS" % lufs if lufs is not None else ""
                    ok = lufs is not None and abs(lufs - TARGET) <= 1.5
                check("导入后响度对齐到 -19.5", ok, detail)
            finally:
                sound.sounds_dir = orig_dir

    print()
    if fails:
        print(f"结果：{len(fails)} 项失败")
        for f in fails:
            print("  -", f)
        return 1
    print("结果：全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
