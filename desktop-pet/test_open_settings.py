# -*- coding: utf-8 -*-
"""无头自检：模拟「右键菜单 → 设置」的完整路径。

重点验证 2026-10-17 修的坑：
  在 QMenu.exec() 返回后直接 QDialog.exec() 会卡死；
  现在改成 QTimer.singleShot(0, ...) + show()（非模态），必须不阻塞。
"""
from __future__ import annotations

import os
import sys
import traceback

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication  # noqa: E402

from core import PetConfig  # noqa: E402
import pet as petmod  # noqa: E402


class FakeClient:
    port = 2584
    state = "IDLE"
    online = True
    progress = None
    latest: dict = {}

    def bubble_title(self):
        return ""


def main() -> int:
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    cfg = PetConfig.load(__import__("core").config_path())
    try:
        ball = petmod.WhaleBall(cfg, FakeClient())
    except Exception:
        print("[FAIL] WhaleBall 构造抛异常")
        traceback.print_exc()
        return 1
    print("[OK] WhaleBall 构造成功")

    try:
        ball._open_settings()
    except Exception:
        print("[FAIL] _open_settings 抛异常")
        traceback.print_exc()
        return 1
    print("[OK] _open_settings 返回（未阻塞）")

    # 跑一轮事件循环，让 singleShot 生效
    captured = {}

    def snapshot_then_quit():
        captured["dlg"] = ball._settings_dlg
        app.quit()

    QTimer.singleShot(400, snapshot_then_quit)
    app.exec()
    print("[OK] 事件循环正常退出（说明没有被模态窗卡住）")

    dlg = captured.get("dlg")
    if dlg is None:
        print("[FAIL] 设置窗口没有创建")
        return 1
    print("[OK] 设置窗口已创建, visible =", dlg.isVisible())

    # 再点一次：应当复用同一个窗口而不是再开一个
    ball._settings_dlg = dlg
    ball._open_settings()

    def snapshot2():
        captured["dlg2"] = ball._settings_dlg
        app.quit()

    QTimer.singleShot(300, snapshot2)
    app.exec()
    print("[OK] 二次打开复用同窗口:", captured.get("dlg2") is dlg)

    # 模拟保存（accepted 应触发 _apply_config，且窗口引用被清空）
    try:
        dlg.sp_size.setValue(64)
        dlg._save()          # 内部会 accept()
    except Exception:
        print("[FAIL] 保存抛异常")
        traceback.print_exc()
        return 1

    def snapshot3():
        captured["after_save"] = ball._settings_dlg
        app.quit()

    QTimer.singleShot(300, snapshot3)
    app.exec()
    print("[OK] 保存后球径 =", cfg.ball_size, "| 窗口引用已清空:", captured.get("after_save") is None)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
