# -*- coding: utf-8 -*-
"""提示音播放（2026-11-16 重写）。

和旧版的区别：
  · 旧版是 `winsound.Beep` 现场合成的三声电子音，**没法换音色、没法调音量**；
  · 新版播真实音频文件（`sounds/{success,error,waiting}.wav`），
    支持用户自定义文件、支持每个音效单独音量、支持总音量。

为什么用 `winsound` + WAV，而不是 QtMultimedia：
  Qt 的音频后端要拖进 Qt6Multimedia + FFmpeg 插件（几十 MB），
  而 `winsound` 是标准库、零体积；音量通过「预先生成一份按比例缩放好的 WAV」
  实现（`_scaled()`），缩放结果按 5% 一档缓存，切音量不会重新算。

为什么自定义文件要先转 WAV：
  `winsound` 只吃 WAV。选文件时用 ffmpeg 转一次（`import_audio()`），
  顺手把响度归一化到 -19.5 LUFS，跟内置三个音效同一个响度基准 ——
  否则用户挑来的文件可能比另外两个响一大截。
"""
from __future__ import annotations

import array
import hashlib
import os
import re
import subprocess
import sys
import threading
import time
import wave

try:
    import winsound
except ImportError:  # pragma: no cover - 非 Windows
    winsound = None  # type: ignore[assignment]

KINDS = ("success", "error", "waiting")
# 内置音效的统一响度（由 _gen_sounds.py 归一化到同一个值）
TARGET_LUFS = -19.5

# ── 播放不依赖任何音频库的兜底音（老配方，资源缺失时才用）───────────────
_BEEP_RECIPES: dict[str, list[tuple[int, int, int]]] = {
    "success": [(880, 90, 20), (1320, 130, 0)],
    "error": [(440, 130, 25), (300, 200, 0)],
    "waiting": [(1000, 70, 60), (1000, 70, 0)],
}

_I_RE = re.compile(r"I:\s+(-?\d+(?:\.\d+)?)\s+LUFS")


def sounds_dir() -> str:
    """音效目录：打包态在 exe 同级 sounds/，源码态在脚本同级 sounds/。"""
    if getattr(sys, "frozen", False):
        base = os.path.dirname(os.path.abspath(sys.executable))
    else:
        base = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, "sounds")


def default_sound(kind: str) -> str:
    return os.path.join(sounds_dir(), "%s.wav" % kind)


def _ffmpeg() -> str | None:
    """找一个可用的 ffmpeg（自定义音频要先转 WAV）。"""
    cand = os.path.join(os.path.expanduser("~"), ".local", "bin", "ffmpeg.exe")
    if os.path.isfile(cand):
        return cand
    for name in ("ffmpeg.exe", "ffmpeg"):
        for d in os.environ.get("PATH", "").split(os.pathsep):
            p = os.path.join(d, name)
            if os.path.isfile(p):
                return p
    return None


def _measure_lufs(path: str, ffmpeg: str) -> float | None:
    try:
        p = subprocess.run(
            [ffmpeg, "-hide_banner", "-nostats", "-i", path,
             "-af", "ebur128=peak=true", "-f", "null", "-"],
            capture_output=True, text=True, encoding="utf-8", errors="ignore")
        found = _I_RE.findall((p.stdout or "") + (p.stderr or ""))
        return float(found[-1]) if found else None
    except Exception:
        return None


def import_audio(src: str, kind: str = "custom") -> tuple[str | None, str]:
    """把用户挑的音频转成可播放的 WAV，并归一化响度。

    返回 (wav_path | None, 说明文本)。说明文本直接给用户看。
    """
    src = os.path.abspath(src)
    if not os.path.isfile(src):
        return None, "文件不存在"
    out_dir = os.path.join(sounds_dir(), "custom")
    try:
        os.makedirs(out_dir, exist_ok=True)
    except Exception as e:
        return None, "无法创建目录：%s" % e

    stem = os.path.splitext(os.path.basename(src))[0]
    tag = hashlib.md5(src.encode("utf-8")).hexdigest()[:6]
    out = os.path.join(out_dir, "%s_%s_%s.wav" % (kind, stem, tag))

    ff = _ffmpeg()
    if ff is None:
        # 没有 ffmpeg：只接受现成的 WAV（不归一化，照样能播）
        if src.lower().endswith(".wav"):
            return src, "已使用该 WAV（没找到 ffmpeg，未做响度归一化）"
        return None, "找不到 ffmpeg，只能选 .wav 文件"

    tmp = out + ".tmp.wav"
    try:
        subprocess.run(
            [ff, "-hide_banner", "-nostats", "-y", "-i", src,
             "-ac", "1", "-ar", "44100", "-c:a", "pcm_s16le", tmp],
            capture_output=True, timeout=30)
        if not os.path.isfile(tmp):
            return None, "转换失败（可能是无法解码的格式）"
        lufs = _measure_lufs(tmp, ff)
        gain = 0.0
        if lufs is not None:
            gain = round(TARGET_LUFS - lufs, 2)
            # 别把静音文件放大成噪音
            if gain > 24.0:
                gain = 24.0
        subprocess.run(
            [ff, "-hide_banner", "-nostats", "-y", "-i", tmp,
             "-af", "volume=%.2fdB" % gain,
             "-ac", "1", "-ar", "44100", "-c:a", "pcm_s16le", out],
            capture_output=True, timeout=30)
    except Exception as e:
        return None, "转换异常：%s" % e
    finally:
        try:
            if os.path.isfile(tmp):
                os.remove(tmp)
        except Exception:
            pass
    if not os.path.isfile(out):
        return None, "转换没有产出文件"
    return out, "已转换并归一化响度（%+.1f dB）" % gain


class SoundPlayer:
    """播提示音：总音量 × 单音效音量，支持自定义文件。"""

    def __init__(self, base_dir: str | None = None) -> None:
        self.enabled = True
        self.volume = 0.6                      # 总音量 0..1
        self.kind_volume = {k: 1.0 for k in KINDS}
        self.files = {k: "" for k in KINDS}    # 空 = 用内置 sounds/<kind>.wav
        self.base_dir = base_dir or sounds_dir()
        self._lock = threading.Lock()
        self._last_play = 0.0
        self._cache: dict[tuple[str, int], str] = {}

    # ── 配置 ──
    def set_file(self, kind: str, path: str) -> None:
        self.files[kind] = str(path or "")

    def set_kind_volume(self, kind: str, value: float) -> None:
        self.kind_volume[kind] = max(0.0, min(1.0, float(value)))

    def source_for(self, kind: str) -> str:
        """该音效实际要播的文件（自定义优先，其次内置）。"""
        custom = self.files.get(kind) or ""
        if custom and os.path.isfile(custom):
            return custom
        return os.path.join(self.base_dir, "%s.wav" % kind)

    # ── 播放 ──
    def play(self, kind: str, force: bool = False) -> None:
        """播一个提示音。force=True 用于「试听」，跳过防抖与开关。"""
        if not winsound:
            return
        if not force and not self.enabled:
            return
        src = self.source_for(kind)
        if not os.path.isfile(src):
            if not force:
                threading.Thread(target=self._beep, args=(kind,), daemon=True).start()
            return
        if not force:
            now = time.monotonic()
            with self._lock:
                if now - self._last_play < 0.25:
                    return
                self._last_play = now
        gain = 1.0 if force else max(0.0, min(1.0, self.volume * self.kind_volume.get(kind, 1.0)))
        path = self._scaled(src, gain)
        try:
            winsound.PlaySound(
                path,
                winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT,
            )
        except Exception:
            self._beep(kind)

    # ── 音量 = 预缩放 WAV ──
    def _scaled(self, src: str, gain: float) -> str:
        """按音量生成缩放后的 WAV（5% 一档，缓存在 sounds/_cache）。"""
        if gain >= 0.98:
            return src
        step = max(1, int(round(gain * 20)))     # 1..19
        key = (src, step)
        hit = self._cache.get(key)
        if hit and os.path.isfile(hit):
            return hit
        cache_dir = os.path.join(self.base_dir, "_cache")
        try:
            os.makedirs(cache_dir, exist_ok=True)
        except Exception:
            return src
        name = "%s_%02d.wav" % (os.path.splitext(os.path.basename(src))[0],
                                step)
        dst = os.path.join(cache_dir, name)
        if os.path.isfile(dst):
            self._cache[key] = dst
            return dst
        try:
            self._scale_wav(src, dst, step / 20.0)
        except Exception:
            return src
        self._cache[key] = dst
        return dst

    @staticmethod
    def _scale_wav(src: str, dst: str, gain: float) -> None:
        with wave.open(src, "rb") as r:
            params = r.getparams()
            frames = r.readframes(r.getnframes())
        if params.sampwidth != 2:
            raise ValueError("只支持 16bit PCM")
        buf = array.array("h")
        buf.frombytes(frames)
        for i in range(len(buf)):
            buf[i] = int(buf[i] * gain)
        with wave.open(dst, "wb") as w:
            w.setparams(params)
            w.writeframes(buf.tobytes())

    def _beep(self, kind: str) -> None:
        recipe = _BEEP_RECIPES.get(kind)
        if not recipe or not winsound:
            return
        for freq, ms, gap in recipe:
            try:
                winsound.Beep(int(freq), int(ms))
            except Exception:
                return
            if gap:
                time.sleep(gap / 1000.0)

    @staticmethod
    def available() -> bool:
        return winsound is not None
