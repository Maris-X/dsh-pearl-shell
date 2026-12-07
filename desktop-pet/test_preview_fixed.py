# -*- coding: utf-8 -*-
"""Verify the settings dialog: preview size must NOT follow the size slider."""

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, r"E:\DSH_Chat\DSH_Common\dsh-shell-floatingball\desktop-pet")

from PySide6.QtWidgets import QApplication

app = QApplication([])

import settings_ui
from core import PetConfig, config_path


class FakeClient:
    """Minimal stand-in for StateClient (the dialog only reads debug labels)."""

    def __init__(self):
        self.port = 2238
        self.state = "IDLE"
        self.online = True


print("PREVIEW_BALL_SIZE =", settings_ui.PREVIEW_BALL_SIZE)

cfg = PetConfig.load(config_path())
dlg = settings_ui.SettingsDialog(cfg, FakeClient())
dlg.adjustSize()
dlg.show()
app.processEvents()

w0, h0 = dlg.width(), dlg.height()
pv0 = dlg.preview.size()
print("dialog initial size = %dx%d  preview=%dx%d" % (w0, h0, pv0.width(), pv0.height()))

sizes = [28, 64, 96, 160, 200, 256]
diffs = []
pv_diffs = []
for s in sizes:
    dlg.sp_size.setValue(s)
    app.processEvents()
    w, h = dlg.width(), dlg.height()
    pv = dlg.preview.size()
    diffs.append((w - w0, h - h0))
    pv_diffs.append((pv.width() - pv0.width(), pv.height() - pv0.height()))
    print("sp_size=%-3d -> dialog %dx%d (Δ%+d,%+d)  preview %dx%d"
          % (s, w, h, w - w0, h - h0, pv.width(), pv.height()))

ok = all(d == (0, 0) for d in diffs) and all(d == (0, 0) for d in pv_diffs)
print("RESULT:", "PASS - 预览不跟随球径，窗口尺寸恒定" if ok else "FAIL - 窗口尺寸发生跳变")
sys.exit(0 if ok else 1)
