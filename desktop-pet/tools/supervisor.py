# -*- coding: utf-8 -*-
"""桌面悬浮球进程管理（宿主侧）。

职责：
  1. 启动：DSH 起来后，若配置允许，自动拉起 DSH珍珠贝悬浮球.exe
  2. 停止：DSH 退出时结束它（不留孤儿进程）
  3. 看护：进程意外退出后按退避策略重启

设计约束：
- DSH 可能被强杀，来不及跑清理逻辑 → exe 侧有「父进程看护」兜底
  （见 pet.py 的 parent-watchdog）
- 不能用 ctx.effect 挂清理（DSH 重载 profile 时会执行 effect disposer，
  但这里要的是"随 DSH 进程退出"而不是"随条目重载"）
"""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from pathlib import Path

# exe 相对插件目录的候选路径（源码态 / 安装态都要能找到）
EXE_CANDIDATES = [
    "desktop-pet/dist/DSH珍珠贝悬浮球/DSH珍珠贝悬浮球.exe",
    "pet/DSH珍珠贝悬浮球.exe",
    "DSH珍珠贝悬浮球.exe",
]


def find_exe(plugin_dir: Path) -> Path | None:
    for rel in EXE_CANDIDATES:
        candidate = (plugin_dir / rel).resolve()
        if candidate.is_file():
            return candidate
    return None


class PetSupervisor:
    """管理桌面球进程。线程安全，任何时候 stop() 都会杀掉子进程。"""

    def __init__(self, exe: Path, logger=None) -> None:
        self.exe = exe
        self.logger = logger
        self._proc: subprocess.Popen | None = None
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._enabled = True

    # ── 生命周期 ──
    def start(self) -> None:
        if not self.exe.is_file():
            self._log(f"exe 不存在，跳过自动启动: {self.exe}")
            return
        self._thread = threading.Thread(target=self._loop, name="whale-pet-supervisor", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._kill()

    def set_enabled(self, enabled: bool) -> None:
        """配置里的 petEnabled 变化时调用。"""
        self._enabled = bool(enabled)
        if not self._enabled:
            self._kill()

    # ── 内部 ──
    def _log(self, msg: str) -> None:
        try:
            if self.logger is not None:
                self.logger.info?.(f"[dsh-shell-floatingball/pet] {msg}")
        except Exception:
            pass

    def _kill(self) -> None:
        with self._lock:
            proc = self._proc
            self._proc = None
        if proc is None:
            return
        try:
            if proc.poll() is None:
                # 先礼后兵：terminate 给它机会写配置，5 秒不退再 kill
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
        except Exception:
            pass

    def _spawn(self) -> None:
        try:
            flags = 0
            if sys.platform == "win32":
                # 独立进程组，避免 Ctrl+C / 控制台信号一并打死它
                flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
                flags |= getattr(subprocess, "DETACHED_PROCESS", 0)
            proc = subprocess.Popen(
                [str(self.exe)],
                cwd=str(self.exe.parent),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL,
                creationflags=flags,
                close_fds=True,
            )
            with self._lock:
                self._proc = proc
            self._log(f"已启动 pid={proc.pid}")
        except Exception as exc:
            self._log(f"启动失败: {exc}")

    def _alive(self) -> bool:
        with self._lock:
            proc = self._proc
        if proc is None:
            return False
        return proc.poll() is None

    def _loop(self) -> None:
        backoff = 2.0
        while not self._stop.is_set():
            if self._enabled and not self._alive():
                self._spawn()
                backoff = 2.0
            # 活着就 3 秒探一次；刚挂过则退避
            self._stop.wait(3.0 if self._alive() else backoff)
            if not self._alive() and backoff < 30.0:
                backoff = min(30.0, backoff * 1.6)
