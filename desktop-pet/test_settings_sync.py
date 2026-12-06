# -*- coding: utf-8 -*-
"""设置界面对齐与保存链路的离线校验（2026-11-16）。

背景：主人反馈「右键打开的设置界面和 harness 里的设置界面不同步，差的版本有点多」。
这里把「两边必须是同一份配置」这件事变成可跑的断言：

1. 插件 schema（client.js 的 CONFIG_DEFAULTS）里的**桌面球相关键**，
   每一个都能从桌宠设置页回写（core.PetConfig.remote_patch）；
   web 独有的浏览器提示音键则明确列出来，不要求桌宠认识。
2. 设置页保存后，cfg 里的值跟界面上的值一致（含 1px 球径、每音效音量/文件）。
3. 版本号能读到（与 package.json 同一个数）。

用法：python test_settings_sync.py
"""
from __future__ import annotations

import os
import re
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

import core  # noqa: E402
import settings_ui  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
CLIENT_JS = os.path.join(HERE, "..", "client.js")

# 只属于浏览器那一半的键：桌宠不需要认识它们
#   enabled        = 插件总开关（整块插件停用），桌宠只有自己的 petEnabled
#   soundEnabled / soundOn*  = 浏览器那侧的进程提示音
WEB_ONLY = {"enabled", "soundEnabled", "soundOnSuccess", "soundOnError",
            "soundOnWaiting"}

fails: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  {name:<46} {'OK' if ok else 'FAIL'}{('  ' + detail) if detail else ''}")
    if not ok:
        fails.append(name + (": " + detail if detail else ""))


def client_keys() -> set[str]:
    with open(CLIENT_JS, encoding="utf-8") as fh:
        text = fh.read()
    m = re.search(r"var CONFIG_DEFAULTS = \{(.*?)\n    \};", text, re.S)
    if not m:
        return set()
    return set(re.findall(r"^\s*(\w+):", m.group(1), re.M))


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)   # noqa: F841

    print("── 1) 两个设置界面的键对齐 ──")
    keys = client_keys()
    check("读到 client.js 的配置键", len(keys) >= 20, "%d 个" % len(keys))
    patch = set(core.PetConfig().remote_patch())
    missing = keys - WEB_ONLY - patch
    check("桌面球相关键都能从设置页回写", not missing, str(sorted(missing)))
    extra = patch - keys
    check("回写的键插件都认识", not extra, str(sorted(extra)))
    check("web 独有键仍存在（浏览器提示音）", WEB_ONLY <= keys,
          str(sorted(WEB_ONLY - keys)))

    print("── 2) 版本号 ──")
    ver = core.app_version()
    pkg = os.path.join(HERE, "..", "package.json")
    want = ""
    if os.path.isfile(pkg):
        import json
        want = str(json.load(open(pkg, encoding="utf-8")).get("version") or "")
    check("版本号与 package.json 一致", bool(ver) and ver == want, "%s / %s" % (ver, want))

    print("── 3) 设置页保存 ──")
    tmpdir = tempfile.mkdtemp()
    settings_ui.config_path = lambda: __import__("pathlib").Path(tmpdir) / "pet-config.json"
    try:
        cfg = core.PetConfig()
        cfg.ball_size = 70
        dlg = settings_ui.SettingsDialog(cfg, type("C", (), {"port": 1, "state": "IDLE",
                                                             "online": True})())
        check("球径控件按 1px 步长", dlg.sp_size.singleStep() == 1,
              "step=%d" % dlg.sp_size.singleStep())
        check("初始球径来自配置", dlg.sp_size.value() == 70, str(dlg.sp_size.value()))
        # 三个音效各有一组 开关/文件/音量/试听
        check("三个音效行都在", set(dlg._snd_vol) == {"success", "error", "waiting"},
              str(sorted(dlg._snd_vol)))

        dlg.sp_size.setValue(65)                     # 奇数，验证不再被规整
        dlg.sl_vol.setValue(55)
        dlg._snd_vol["error"].setValue(40)
        dlg._snd_file["waiting"] = r"E:\tmp\custom_waiting.wav"
        dlg.cb_enabled.setChecked(True)
        dlg.cb_subagents.setChecked(True)
        dlg.cb_debuglog.setChecked(False)
        dlg._save()

        check("球径 65 原样存下（1px）", cfg.ball_size == 65, str(cfg.ball_size))
        check("总音量 0.55", abs(cfg.sound_volume - 0.55) < 1e-6, "%.2f" % cfg.sound_volume)
        check("出错音效音量 0.40", abs(cfg.sound_error_volume - 0.40) < 1e-6,
              "%.2f" % cfg.sound_error_volume)
        check("等待音效文件被记住", cfg.sound_waiting_file.endswith("custom_waiting.wav"),
              cfg.sound_waiting_file)
        check("子代理开关跟随界面", cfg.include_subagents is True)
        check("调试日志开关跟随界面", cfg.debug_log is False)

        import json
        saved = json.load(open(os.path.join(tmpdir, "pet-config.json"), encoding="utf-8"))
        check("写盘内容与内存一致", saved["ball_size"] == 65 and
              abs(saved["sound_error_volume"] - 0.40) < 1e-6,
              "ball_size=%s" % saved["ball_size"])
    finally:
        import shutil
        shutil.rmtree(tmpdir, ignore_errors=True)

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
