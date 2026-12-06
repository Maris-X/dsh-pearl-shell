# -*- coding: utf-8 -*-
"""配置回写链路的离线校验（2026-11-16）。

主人报的 bug：桌宠设置里把球径 70 → 65，重启 DSH 之后又变回 70。
根因：插件每次启动把自己的配置推给桌宠，而本地改动只写 pet-config.json，
从没回写过插件。修法见 core.StateClient.push_config / pet._push_config。

本文件校验（全离线，不碰真插件）：
1. remote_patch() 的键名/取值与插件 schema 对齐；
2. PetConfig 存取能保住 ball_size 和 push_pending（跨重启不丢）；
3. push_config 真的发出 PATCH，body 正确、成功返回 True；
4. 插件不在（端口不通 / 返回 4xx）时返回 False，不抛异常；
5. push_pending=True 时 apply_remote 不该被无条件信任的那一点，
   由 pet 侧的分支保证（这里只校验标记本身能落盘）。

用法：python test_config_push.py
"""
from __future__ import annotations

import json
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import core

fails: list[str] = []


class _Handler(BaseHTTPRequestHandler):
    """假的插件 /config 路由：记录收到的 PATCH，按 mode 返回 200/400。"""

    mode = "ok"
    seen: list[dict] = []

    def log_message(self, *args):   # 静音
        pass

    def do_PATCH(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(n).decode("utf-8"))
        type(self).seen.append(body)
        if type(self).mode == "bad":
            self.send_response(400)
            self.end_headers()
            self.wfile.write(b'{"error":"nope"}')
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps({"ok": True}).encode("utf-8"))


def _serve(handler):
    srv = HTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  {name:<46} {'OK' if ok else 'FAIL'}{('  ' + detail) if detail else ''}")
    if not ok:
        fails.append(name + (": " + detail if detail else ""))


def main() -> int:
    print("── 1) remote_patch 键名/取值 ──")
    cfg = core.PetConfig()
    cfg.ball_size = 65
    cfg.show_lamp = False
    p = cfg.remote_patch()
    want = {"petEnabled", "petSoundEnabled", "petShowLamp", "petShowProgress",
            "petShowBubble", "petSize", "soundVolume",
            "petSoundOnSuccess", "petSoundOnError", "petSoundOnWaiting",
            "petSoundSuccessVolume", "petSoundErrorVolume", "petSoundWaitingVolume",
            "petSoundSuccessFile", "petSoundErrorFile", "petSoundWaitingFile",
            "includeSubagents", "debugLog"}
    check("键集合与插件 schema 一致", set(p) == want, str(sorted(set(p) ^ want)))
    # 2026-11-16：主人要求 1px 步长，奇数不再被规整
    check("奇数 65 原样保留（1px 步长）", p["petSize"] == 65, str(p["petSize"]))
    check("布尔项跟着本机开关", p["petShowLamp"] is False)
    cfg.ball_size = 70
    check("默认 70 原样透传", cfg.remote_patch()["petSize"] == 70)
    cfg.ball_size = 27
    check("低于下限 28 被抬到 28", cfg.remote_patch()["petSize"] == 28)
    cfg.ball_size = 300
    check("超过上限 256 被压到 256", cfg.remote_patch()["petSize"] == 256)

    print("── 2) 配置存取（跨重启不丢）──")
    cfg.ball_size = 65      # 上一节把值改乱了，这里复位
    cfg.push_pending = True
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "pet-config.json"
        cfg.push_pending = True
        cfg.save(path)
        back = core.PetConfig.load(path)
        check("ball_size 落盘可读回", back.ball_size == 65, str(back.ball_size))
        check("push_pending 落盘可读回", back.push_pending is True)
        cfg.push_pending = False
        cfg.save(path)
        check("清标记后读回是 False", core.PetConfig.load(path).push_pending is False)

    print("── 3) push_config 真发 PATCH ──")
    srv = _serve(_Handler)
    port = srv.server_address[1]
    client = core.StateClient(port)
    _Handler.seen.clear()
    _Handler.mode = "ok"
    ok = client.push_config({"petSize": 66, "petShowLamp": True})
    check("返回 True", ok is True)
    check("body 是预期 patch",
          bool(_Handler.seen) and _Handler.seen[-1] == {"petSize": 66, "petShowLamp": True},
          str(_Handler.seen[-1] if _Handler.seen else None))

    print("── 4) 失败路径不抛异常 ──")
    _Handler.mode = "bad"
    bad = client.push_config({"petSize": 66})
    check("插件返回 400 -> False", bad is False)
    dead = core.StateClient(1).push_config({"petSize": 66}, timeout=0.4)
    check("端口不通 -> False", dead is False)
    check("空 patch -> False", client.push_config({}) is False)
    srv.shutdown()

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
