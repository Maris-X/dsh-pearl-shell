# -*- coding: utf-8 -*-
"""无头自检：能不能构造 + 显示设置窗口。

用法：
  QT_QPA_PLATFORM=offscreen python test_settings_dialog.py
不打屏（不弹窗），只验证构造、显示、以及各控件读写是否抛异常。
"""
from __future__ import annotations

import os
import sys
import traceback

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from core import PetConfig  # noqa: E402
import settings_ui  # noqa: E402


class FakeClient:
    port = 2584
    state = "IDLE"
    online = True
    progress = None


def main() -> int:
    app = QApplication(sys.argv)
    cfg = PetConfig.load(__import__("core").config_path())
    try:
        dlg = settings_ui.SettingsDialog(cfg, FakeClient(), None)
    except Exception:
        print("[FAIL] SettingsDialog 构造抛异常:")
        traceback.print_exc()
        return 1
    print("[OK] SettingsDialog 构造成功")
    dlg.show()
    app.processEvents()
    print("[OK] show() 后 isVisible =", dlg.isVisible(), "size =", dlg.size().width(), "x", dlg.size().height())
    try:
        dlg.cb_lamp.setChecked(False)
        dlg.cb_lamp.setChecked(True)
        dlg.sp_size.setValue(66)
        # 2026-12-06 起音量控件从 QDoubleSpinBox(sp_vol) 换成 QSlider(sl_vol)，取值 0~100
        dlg.sl_vol.setValue(42)
        dlg._refresh_debug()
        print("[OK] 控件读写正常, 当前球径 =", dlg.sp_size.value())
    except Exception:
        print("[FAIL] 控件读写抛异常:")
        traceback.print_exc()
        return 1
    dlg.close()
    app.processEvents()
    print("[OK] 关闭正常")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
