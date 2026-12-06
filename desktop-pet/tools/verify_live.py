# -*- coding: utf-8 -*-
"""端到端自检：验证 DSH 侧 /state 真的在跟随会话状态。

用法：
  python verify_live.py [port]

无参时自动扫描本机监听端口找 DSH。
检查项：
  1. /state 可达
  2. snapshot.phase 不是 "no-session"（说明 reducer 在工作）
  3. config 里 19 个键齐全
  4. 可选：连发两次看 updatedAt 是否在变
"""
from __future__ import annotations

import json
import sys
import time
import urllib.request

EXPECTED_KEYS = [
    "enabled", "soundEnabled", "soundVolume", "soundOnSuccess", "soundOnError",
    "soundOnWaiting", "activeWindowMs", "includeSubagents", "debugLog",
    "petEnabled", "petSize", "petShowLamp",
    "petShowProgress", "petShowBubble", "petSoundEnabled",
    # 2026-11-16 桌面球提示音细分（每个事件独立开关/文件/音量）
    "petSoundOnSuccess", "petSoundOnError", "petSoundOnWaiting",
    "petSoundSuccessVolume", "petSoundErrorVolume", "petSoundWaitingVolume",
    "petSoundSuccessFile", "petSoundErrorFile", "petSoundWaitingFile",
]

PATH = "/plugins/dsh-shell-floatingball/state"


def listening_ports() -> list[int]:
    import subprocess

    ports: set[int] = set()
    try:
        out = subprocess.run(
            ["netstat", "-ano", "-p", "TCP"],
            capture_output=True, text=True, timeout=5,
            encoding="mbcs", errors="ignore",
        ).stdout
        for line in out.splitlines():
            if "LISTENING" not in line.upper():
                continue
            parts = line.split()
            if len(parts) < 2 or ":" not in parts[1]:
                continue
            try:
                port = int(parts[1].rsplit(":", 1)[1])
            except ValueError:
                continue
            if 1024 <= port <= 65535:
                ports.add(port)
    except Exception:
        pass
    return sorted(ports)


def probe(port: int) -> dict | None:
    try:
        url = f"http://127.0.0.1:{port}{PATH}"
        with urllib.request.urlopen(url, timeout=1.2) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return data if isinstance(data, dict) and data.get("ok") else None
    except Exception:
        return None


def main() -> int:
    if len(sys.argv) > 1:
        candidates = [int(sys.argv[1])]
    else:
        candidates = [p for p in listening_ports() if p >= 10000]
        candidates.sort(reverse=True)

    hit = None
    for port in candidates:
        data = probe(port)
        if data is not None:
            hit = (port, data)
            break

    if hit is None:
        print("[FAIL] 没有找到可用的 DSH 实例（/state 全都不通）")
        return 1

    port, data = hit
    snap = data.get("snapshot") or {}
    cfg = data.get("config") or {}
    print(f"[OK] DSH 端口 = {port}")
    print(f"     state  = {snap.get('state')}")
    print(f"     phase  = {snap.get('phase')}")
    print(f"     title  = {snap.get('title')}")
    print(f"     log 条数 = {len(data.get('log') or [])}")

    missing = [k for k in EXPECTED_KEYS if k not in cfg]
    if missing:
        print(f"[FAIL] 配置缺键: {missing}")
        return 1
    print(f"[PASS] {len(EXPECTED_KEYS)} 个配置键齐全")

    if snap.get("phase") == "no-session":
        print("[WARN] phase=no-session：宿主还没收到任何 session/event。"
              "如果此时 DSH 正在跑对话，说明订阅没生效。")
    else:
        print("[PASS] reducer 已在工作（phase 不是 no-session）")

    # 两次采样，看 updatedAt 是否推进（说明 handler 每次都在重算）
    t1 = snap.get("updatedAt")
    time.sleep(1.2)
    again = probe(port)
    t2 = ((again or {}).get("snapshot") or {}).get("updatedAt")
    if t1 and t2 and t2 > t1:
        print("[PASS] /state 每次请求都在刷新（updatedAt 推进）")
    else:
        print(f"[WARN] updatedAt 没推进: {t1} -> {t2}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
