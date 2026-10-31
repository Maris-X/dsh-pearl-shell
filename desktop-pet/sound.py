# -*- coding: utf-8 -*-
"""提示音：用 Windows 自带 beep / 正弦波合成三种短音，不需要任何音频文件。

- success：上行两音（880 -> 1320 Hz）
- error  ：下行两音（440 -> 300 Hz）
- waiting：双短音（1000 Hz 两下）

在后台线程播放，绝不阻塞 UI。
"""
from __future__ import annotations

import math
import struct
import sys
import threading
import time

# 只在 Windows 上可用；其他平台静默降级
try:
    import winsound
except ImportError:  # pragma: no cover
    winsound = None  # type: ignore[assignment]


def _beep(freq: int, ms: int) -> None:
    if not winsound:
        return
    try:
        winsound.Beep(int(freq), int(ms))
    except Exception:
        pass


_RECIPES: dict[str, list[tuple[int, int, int]]] = {
    # 音色: [(频率Hz, 时长ms, 之后静默ms)]
    "success": [(880, 90, 20), (1320, 130, 0)],
    "error": [(440, 130, 25), (300, 200, 0)],
    "waiting": [(1000, 70, 60), (1000, 70, 0)],
}


class SoundPlayer:
    def __init__(self) -> None:
        self.enabled = True
        self.volume = 0.6
        self._lock = threading.Lock()
        self._last_play = 0.0

    def play(self, kind: str) -> None:
        if not self.enabled or not winsound:
            return
        recipe = _RECIPES.get(kind)
        if not recipe:
            return
        # 去抖：250ms 内不重复播放
        now = time.monotonic()
        with self._lock:
            if now - self._last_play < 0.25:
                return
            self._last_play = now
        threading.Thread(target=self._run, args=(recipe,), daemon=True).start()

    def _run(self, recipe: list[tuple[int, int, int]]) -> None:
        # winsound.Beep 无法调音量；音量仅用于内部记录/未来的合成实现。
        for freq, ms, gap in recipe:
            _beep(freq, ms)
            if gap:
                time.sleep(gap / 1000.0)

    @staticmethod
    def available() -> bool:
        return winsound is not None
