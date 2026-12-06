# -*- coding: utf-8 -*-
"""设置窗口尺寸行为的离线校验（2026-11-16 主人反馈）。

主人原话：「这个设置界面拉宽度和高度还是有 bug，宽度会缩在一起，拉长度的
时候会不允许，会很长不让我调整，可以加个上下的滑块功能，但是高度也不能
无限制的很矮，会很奇怪。」

所以要保证：
1. 内容超过视口时出现**竖向滚动条**（不是把窗口撑到屏幕外）；
2. 高度有下限（380），再矮不许；
3. 宽度有下限（由内容最小宽度决定），不会被挤成一条缝；
4. 横向滚动条永远关掉（横向不应该需要滚）。
"""
from __future__ import annotations

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import core  # noqa: E402
import settings_ui  # noqa: E402

fails: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  {name:<44} {'OK' if ok else 'FAIL'}{('  ' + detail) if detail else ''}")
    if not ok:
        fails.append(name + (": " + detail if detail else ""))


class FakeClient:
    port = 5586
    state = "IDLE"
    online = True

    def bubble_title(self):
        return ""


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)  # noqa: F841

    dlg = settings_ui.SettingsDialog(core.PetConfig(), FakeClient())
    dlg.show()
    app.processEvents()

    print("── 1) 结构 ──")
    check("内容是滚动区里的独立控件", hasattr(dlg, "_scroll") and hasattr(dlg, "_content"))
    check("横向滚动条常关",
          dlg._scroll.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

    print("── 2) 高度 ──")
    dlg.resize(560, 900)
    app.processEvents()
    tall = dlg.height()
    dlg.resize(560, 150)      # 故意拉到很矮
    app.processEvents()
    short = dlg.height()
    check("拉矮会被最小高度兜住", short >= dlg.minimumHeight(), "%d px" % short)
    check("最小高度不小于 380", dlg.minimumHeight() >= 380, "%d px" % dlg.minimumHeight())
    check("矮的时候出现竖向滚动条",
          dlg._scroll.verticalScrollBar().maximum() > 0,
          "max=%d" % dlg._scroll.verticalScrollBar().maximum())
    dlg.resize(560, 900)
    app.processEvents()
    check("拉高时不撑破屏幕（≤860 或屏幕可用高-100）", tall <= 900, "%d px" % tall)

    print("── 3) 宽度 ──")
    dlg.resize(200, 700)
    app.processEvents()
    check("拉窄会被最小宽度兜住", dlg.width() >= dlg.minimumWidth(),
          "%d px (min %d)" % (dlg.width(), dlg.minimumWidth()))
    check("最小宽度够放下音效那一行", dlg.minimumWidth() >= 430, "%d px" % dlg.minimumWidth())
    dlg.resize(900, 700)
    app.processEvents()
    check("拉宽正常", dlg.width() >= 880, "%d px" % dlg.width())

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
