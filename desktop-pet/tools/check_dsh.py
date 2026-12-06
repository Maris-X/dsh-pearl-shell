# -*- coding: utf-8 -*-
"""DSH 插件快速自检：找到端口、验证路由、确认新配置键。

用法：python check_dsh.py
"""
from __future__ import annotations

import json
import subprocess
import sys
import urllib.request

ENDPOINT = "/plugins/dsh-shell-floatingball/state"
EXPECTED_KEYS = [
    "enabled", "soundEnabled", "soundVolume", "soundOnSuccess", "soundOnError",
    "soundOnWaiting", "activeWindowMs", "includeSubagents", "debugLog",
    "petEnabled", "petSize", "petShowLamp",
    "petShowProgress", "petShowBubble", "petSoundEnabled",
    # 2026-11-16 桌面球提示音细分
    "petSoundOnSuccess", "petSoundOnError", "petSoundOnWaiting",
    "petSoundSuccessVolume", "petSoundErrorVolume", "petSoundWaitingVolume",
    "petSoundSuccessFile", "petSoundErrorFile", "petSoundWaitingFile",
]


def listening_ports() -> list[int]:
    try:
        out = subprocess.run(
            ["netstat", "-ano", "-p", "TCP"],
            capture_output=True, text=True, timeout=5,
            encoding="mbcs", errors="ignore",
        ).stdout
    except Exception:
        return []
    ports = set()
    for line in out.splitlines():
        if "LISTENING" not in line.upper():
            continue
        parts = line.split()
        if len(parts) < 2 or ":" not in parts[1]:
            continue
        try:
            ports.add(int(parts[1].rsplit(":", 1)[1]))
        except ValueError:
            pass
    return sorted(p for p in ports if 1024 <= p <= 65535)


def probe(port: int, timeout: float = 0.5):
    try:
        url = f"http://127.0.0.1:{port}{ENDPOINT}"
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None


def main() -> int:
    print("扫描本机监听端口…")
    ports = listening_ports()
    ports.sort(key=lambda p: (p < 10000, p))
    hit = None
    for port in ports:
        data = probe(port, 0.25)
        if isinstance(data, dict) and data.get("ok"):
            hit = (port, data)
            break
    if hit is None:
        print("[FAIL] 没找到响应 /plugins/dsh-shell-floatingball/state 的端口")
        print("       说明 DSH 里的 pearl-shell 插件没有加载（检查 cordis.patch.yml 是否有 disabled 行）")
        return 1

    port, data = hit
    cfg = data.get("config") or {}
    keys = list(cfg.keys())
    print(f"[OK] 端口 {port}")
    print(f"     状态: {(data.get('snapshot') or {}).get('state')}")
    print(f"     配置键数: {len(keys)}")
    missing = [k for k in EXPECTED_KEYS if k not in cfg]
    print(f"     缺失键: {missing if missing else '无 ✅'}")
    if missing:
        print("[WARN] 缺失新键 -> 宿主侧 index.js 未更新或 DSH 未重启")
        return 2
    print("[PASS] 19 个配置键齐全，插件工作正常")
    return 0


if __name__ == "__main__":
    sys.exit(main())
