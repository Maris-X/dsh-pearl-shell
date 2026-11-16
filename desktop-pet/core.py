# -*- coding: utf-8 -*-
"""DSH 鲸鱼悬浮球（桌面版）。

一个独立小窗口：透明、置顶、可在整个桌面拖动。
状态与进度从 DSH 的本地接口读取，纯只读，不写任何 DSH 数据。

与 maid-whale 的区别：不打包图片素材，鲸鱼由代码绘制；
状态灯/进度环全部实时渲染，皮肤见 skins/ 目录。
"""
from __future__ import annotations

import json
import math
import os
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# ── 状态定义 ──────────────────────────────────────────────────────────────
# 灯规则（主人要求）：
#   无对话/已完成  -> 常亮绿
#   有对话在跑     -> 闪烁蓝
#   等待宿主选择   -> 快闪橙黄
#   出错无法继续   -> 常亮红
LAMP_RULES: dict[str, tuple[tuple[int, int, int], int]] = {
    # state: (RGB, 闪烁周期毫秒; 0 = 常亮)
    "IDLE": ((0x3A, 0xBF, 0x7C), 0),
    "SUCCESS": ((0x3A, 0xBF, 0x7C), 0),
    "THINKING": ((0x3B, 0x9B, 0xF0), 2200),
    "WORKING": ((0x3B, 0x9B, 0xF0), 2200),
    "WAITING": ((0xF2, 0xA5, 0x2E), 850),
    "ERROR": ((0xE8, 0x4B, 0x55), 0),
    "DISCONNECTED": ((0x8A, 0x99, 0xAD), 0),
}

STATE_LABEL = {
    "IDLE": "空闲",
    "THINKING": "思考中",
    "WORKING": "执行中",
    "WAITING": "等你确认",
    "SUCCESS": "完成",
    "ERROR": "出错了",
    "DISCONNECTED": "未连接",
}

# 哪些状态该响提示音（对应 Web 版的三种音色）
SOUND_FOR_STATE = {
    "SUCCESS": "success",
    "ERROR": "error",
    "WAITING": "waiting",
}

DEFAULT_PORT = 2584
POLL_INTERVAL = 0.6  # 秒

# ── 渲染动画常量（桌面球与设置页预览共用，改一处两边同步）──────────────
FRAME_INTERVAL_MS = 33        # 30fps
LAMP_INTERPOLATION = 0.22     # 灯色每帧向目标色靠拢的比例
RING_WIDTH_RATIO = 0.045      # 进度环粗细 / 球尺寸
RING_GAP_RATIO = 0.026        # 进度环与球体的间距 / 球尺寸
SHIMMER_SPEED = 0.42          # 流光扫一圈所需秒数的倒数

# 珍珠蚌开合：哪些状态算「正在干活」/「该张开」
SHELL_BUSY_STATES = frozenset({"THINKING", "WORKING", "WAITING"})
SHELL_OPEN_STATES = frozenset(
    {"THINKING", "WORKING", "WAITING", "ERROR", "SUCCESS", "QUIET"}
)
SHELL_OPEN_STEP = 0.085       # 每帧向目标值靠拢的比例，约 0.4s 走完
SHELL_IDLE_CLOSE_MS = 10 * 60 * 1000  # 完成后 10 分钟无新任务 -> 合上


class ShellState:
    """开合状态机 + 灯色/亮度/流光相位。

    2026-11-05 把桌面球（pet.py）和设置页预览（preview_ui.py）里
    各写一份的同名逻辑抽到这里：两边行为必须完全一致，
    否则「预览和真机不一样」这种问题会反复出现。

    只做纯计算，不依赖 Qt 控件；调用方每帧调一次 advance() 然后读属性。
    """

    def __init__(self, state: str = "DISCONNECTED") -> None:
        start = LAMP_RULES.get(state, LAMP_RULES["DISCONNECTED"])[0]
        self._lamp_cur: list[float] = [float(start[0]), float(start[1]), float(start[2])]
        self._lamp_phase = 0.0
        self._shimmer_phase = 0.0
        self._open_ratio = 0.0
        self._last_active_at = time.monotonic()

    # ── 每帧推进 ──
    def advance(self, state: str, dt_ms: float = FRAME_INTERVAL_MS) -> None:
        rgb, period = LAMP_RULES.get(state, LAMP_RULES["DISCONNECTED"])
        step = LAMP_INTERPOLATION
        for i in range(3):
            self._lamp_cur[i] += (rgb[i] - self._lamp_cur[i]) * step

        if period > 0:
            self._lamp_phase = (self._lamp_phase + dt_ms / period) % 1.0
        else:
            self._lamp_phase = (self._lamp_phase + 0.05) % 1.0

        self._shimmer_phase = (self._shimmer_phase + dt_ms / 1000.0 * SHIMMER_SPEED) % 1.0
        self._advance_shell(state)

    def _advance_shell(self, state: str) -> None:
        now = time.monotonic()
        if state in SHELL_BUSY_STATES:
            # 正在干活：刷新活跃时间，张开
            self._last_active_at = now
            want_open = 1.0
        elif state in SHELL_OPEN_STATES:
            # 终态：张开但不刷新时间戳，10 分钟后自然合上
            want_open = 1.0
        elif (now - self._last_active_at) * 1000.0 < SHELL_IDLE_CLOSE_MS:
            want_open = 1.0
        else:
            want_open = 0.0

        delta = want_open - self._open_ratio
        if abs(delta) <= SHELL_OPEN_STEP:
            self._open_ratio = want_open
        else:
            self._open_ratio += SHELL_OPEN_STEP if delta > 0 else -SHELL_OPEN_STEP
        self._open_ratio = max(0.0, min(1.0, self._open_ratio))

    # ── 只读属性 ──
    @property
    def color(self) -> tuple[int, int, int]:
        return (int(self._lamp_cur[0]), int(self._lamp_cur[1]), int(self._lamp_cur[2]))

    @property
    def open_ratio(self) -> float:
        return self._open_ratio

    @open_ratio.setter
    def open_ratio(self, value: float) -> None:
        """仅供预览跳转/测试直接设置，正常跑不要用它。"""
        self._open_ratio = max(0.0, min(1.0, float(value)))

    @property
    def shimmer_phase(self) -> float:
        return self._shimmer_phase

    def alpha(self, state: str) -> float:
        """灯/珍珠的闪烁亮度：常亮状态返回 1.0。"""
        _rgb, period = LAMP_RULES.get(state, LAMP_RULES["DISCONNECTED"])
        if period <= 0:
            return 1.0
        s = (math.sin(self._lamp_phase * 2.0 * math.pi - math.pi / 2.0) + 1.0) / 2.0
        return 0.30 + 0.70 * s

    @staticmethod
    def is_steady(state: str) -> bool:
        """该状态是否「常亮」（周期 0，不闪烁）。

        2026-11-15：珍珠辉光要区分两种状态——
          · 常亮（IDLE/SUCCESS 绿、ERROR 红、DISCONNECTED）：珍珠固定一档亮度，
            不呼吸，外圈光晕也恒定；
          · 闪烁（THINKING/WORKING 蓝、WAITING 橙）：珍珠呼吸，外圈光晕跟着呼吸同频。
        桌面球（pet.py）与设置页预览（preview_ui.py）共用这一份判定，
        避免两边对同一状态给出不同表现。
        """
        return LAMP_RULES.get(state, LAMP_RULES["DISCONNECTED"])[1] <= 0

    def rewind_idle(self, minutes: float = 11.0) -> None:
        """把最后活跃时间往前拨，用于预览「10 分钟后自动合上」。"""
        self._last_active_at = time.monotonic() - minutes * 60.0


# ── 配置读写 ──────────────────────────────────────────────────────────────
@dataclass
class PetConfig:
    enabled: bool = True
    sound_enabled: bool = True
    sound_volume: float = 0.6
    sound_on_success: bool = True
    sound_on_error: bool = True
    sound_on_waiting: bool = True
    show_lamp: bool = True
    show_progress: bool = True
    show_bubble: bool = True
    bubble_ttl_ms: int = 4000
    ball_size: int = 96   # 2026-11-05 主人要求默认调大（原 50 偏小，看不清珍珠蚌细节）
    position: str = "right-bottom"  # 四角之一
    port: int = DEFAULT_PORT
    x: int | None = None  # 自由坐标（优先于 position）
    y: int | None = None

    @classmethod
    def load(cls, path: Path) -> "PetConfig":
        cfg = cls()
        try:
            if path.is_file():
                raw = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    for k, v in raw.items():
                        if hasattr(cfg, k):
                            setattr(cfg, k, v)
        except Exception:
            pass
        return cfg

    def apply_remote(self, remote: dict | None) -> bool:
        """把 DSH 设置页传来的配置合并进来。

        只管「外观/开关」这类跨机器一致的项；**位置和端口**属于本机状态，
        绝不被远端覆盖（否则每次同步都会被拽回默认角落）。

        返回 True 表示有变化、需要重绘。
        """
        if not isinstance(remote, dict):
            return False
        before = (
            self.enabled,
            self.sound_enabled,
            self.show_lamp,
            self.show_progress,
            self.show_bubble,
            self.ball_size,
        )
        # 键名映射：DSH 配置键 -> 本机字段
        mapping = {
            "petEnabled": "enabled",
            "petSoundEnabled": "sound_enabled",
            "petShowLamp": "show_lamp",
            "petShowProgress": "show_progress",
            "petShowBubble": "show_bubble",
        }
        for src, dst in mapping.items():
            if src in remote:
                setattr(self, dst, bool(remote[src]))
        if "petSize" in remote:
            try:
                size = int(round(float(remote["petSize"])))
            except (TypeError, ValueError):
                size = self.ball_size
            self.ball_size = max(28, min(256, size))

        after = (
            self.enabled,
            self.sound_enabled,
            self.show_lamp,
            self.show_progress,
            self.show_bubble,
            self.ball_size,
        )
        return before != after

    def save(self, path: Path) -> None:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            data = {k: getattr(self, k) for k in self.__dataclass_fields__}
            path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass


# ── 与 DSH 通信 ───────────────────────────────────────────────────────────
class StateClient:
    """轮询 DSH 的 /plugins/dsh-whale-ball/state。

    DSH 的端口**每次启动都会变**（实测见过 2584 / 7486 / 10501 / 13434），
    所以不能写死端口。策略：
      1. 先用配置里的端口试；
      2. 连不上就自动扫描本机回环端口，找到第一个能应答 whale-ball 的；
      3. 断线后定期重扫，跟随 DSH 重启。
    只连 127.0.0.1，绝不访问远程地址。
    """

    # 扫描范围：DSH 桌面版实测落在这个区间
    SCAN_RANGE = range(2000, 20001, 1)
    SCAN_BATCH = 400          # 每轮探测的端口数，避免一次开太多连接

    def __init__(self, port: int) -> None:
        self.port = int(port)
        self.latest: dict[str, Any] = {}
        self.online = False
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._known_ports: list[int] = [int(port)]
        self._scan_cursor = 0
        self._fail_streak = 0

    def start(self) -> None:
        self._thread = threading.Thread(target=self._loop, name="dsh-state-poll", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def set_port(self, port: int) -> None:
        self.port = int(port)
        if self.port not in self._known_ports:
            self._known_ports.insert(0, self.port)

    # ── 单次探测 ──
    def _probe(self, port: int, timeout: float = 0.35) -> dict[str, Any] | None:
        try:
            url = f"http://127.0.0.1:{port}/plugins/dsh-whale-ball/state"
            req = urllib.request.Request(url, headers={"Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            if isinstance(data, dict) and data.get("ok"):
                return data
        except Exception:
            return None
        return None

    # 端口扫描策略：优先用系统 API 拿到「本机所有正在监听的端口」，
    # 只测这些端口。盲扫 2 万个端口又慢又容易误伤。
    def _listening_ports(self) -> list[int]:
        """返回本机所有处于 LISTEN 状态的回环端口（按可能性排序）。"""
        ports: set[int] = set()
        try:
            import psutil  # type: ignore
            for conn in psutil.net_connections(kind="tcp"):
                if conn.status == "LISTEN" and conn.laddr:
                    ip = getattr(conn.laddr, "ip", "")
                    if ip in ("127.0.0.1", "0.0.0.0", "::", "::1"):
                        ports.add(int(conn.laddr.port))
            return sorted(ports)
        except Exception:
            pass
        # 没有 psutil：退回解析 netstat（Windows 自带）
        try:
            out = subprocess.run(
                ["netstat", "-ano", "-p", "TCP"],
                capture_output=True, text=True, timeout=3,
                encoding="mbcs", errors="ignore",
            ).stdout
            for line in out.splitlines():
                if "LISTENING" not in line.upper():
                    continue
                parts = line.split()
                if len(parts) < 2:
                    continue
                local = parts[1]
                if ":" not in local:
                    continue
                try:
                    port = int(local.rsplit(":", 1)[1])
                except ValueError:
                    continue
                if 1024 <= port <= 65535:
                    ports.add(port)
        except Exception:
            pass
        return sorted(ports)

    def _find_port(self) -> bool:
        """扫描找 DSH。命中后记住端口，后续不再扫。"""
        for port in list(self._known_ports):
            data = self._probe(port)
            if data is not None:
                self.port = port
                self.latest = data
                self.online = True
                return True

        candidates = self._listening_ports()
        # 优先测 10000 以上的高位端口（DSH 桌面版实测落在这里）
        candidates.sort(key=lambda p: (p < 10000, p))
        for port in candidates:
            if self._stop.is_set():
                return False
            if port in self._known_ports:
                continue
            data = self._probe(port, timeout=0.20)
            if data is not None:
                self.port = port
                self.latest = data
                self.online = True
                if port not in self._known_ports:
                    self._known_ports.insert(0, port)
                return True
        return False

    def _loop(self) -> None:
        while not self._stop.is_set():
            data = self._probe(self.port, timeout=1.0)
            if data is not None:
                self.latest = data
                self.online = True
                self._fail_streak = 0
            else:
                self.online = False
                self._fail_streak += 1
                # 连续失败 3 次（约 2 秒）就开始找新端口
                if self._fail_streak >= 3:
                    self._find_port()
                    self._fail_streak = 0
            self._stop.wait(POLL_INTERVAL)

    # ── 派生信息 ──
    @property
    def state(self) -> str:
        if not self.online:
            return "DISCONNECTED"
        snap = self.latest.get("snapshot") or {}
        name = str(snap.get("state") or "IDLE").upper()
        return name if name in LAMP_RULES else "DISCONNECTED"

    @property
    def progress(self) -> tuple[int, int] | None:
        snap = self.latest.get("snapshot") or {}
        prog = snap.get("progress")
        if not isinstance(prog, dict):
            return None
        try:
            total = int(prog.get("total") or 0)
            done = int(prog.get("completed") or 0)
        except (TypeError, ValueError):
            return None
        return (done, total) if total > 0 else None

    @property
    def title(self) -> str:
        snap = self.latest.get("snapshot") or {}
        return str(snap.get("title") or "")

    @property
    def detail(self) -> str:
        snap = self.latest.get("snapshot") or {}
        return str(snap.get("detail") or "")

    def bubble_title(self) -> str:
        """气泡显示什么。

        主人的要求：运行中的任务显示**对话名字**，不要显示工作区目录名。

        优先级：
          1. 对话标题（后端新加的 sessionTitle）
          2. 当前任务的 payload 文案（如「正在执行命令」）
          3. 状态中文名兜底
        """
        snap = self.latest.get("snapshot") or {}
        state = self.state

        conv = str(snap.get("sessionTitle") or "").strip()
        project = str(snap.get("project") or "").strip()
        message = str(snap.get("title") or "").strip()

        # 对话标题不能和项目名一样（后端可能回退成项目名，这里再挡一次）
        if conv and conv != project:
            return conv

        if message:
            return message

        if conv:
            return conv
        return STATE_LABEL.get(state, state)


# ── 路径 ──────────────────────────────────────────────────────────────────
def app_dir() -> Path:
    """兼容开发态与 PyInstaller 打包态。"""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent


def config_path() -> Path:
    return app_dir() / "pet-config.json"


def skins_dir() -> Path:
    return app_dir() / "skins"
