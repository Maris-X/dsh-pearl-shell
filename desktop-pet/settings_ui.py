# -*- coding: utf-8 -*-
"""设置窗口。

主人要的项：
  - 悬浮球开关（显示/隐藏）
  - 状态音效选择（总开关、音量、三种分项）
  - 球大小（可调）
  - 指示灯、进度环、气泡开关
  - 调试信息（当前端口、状态、连接是否正常）

只读写本地 pet-config.json，不碰 DSH 的数据。
"""
from __future__ import annotations

import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

import art
from core import LAMP_RULES, STATE_LABEL, PetConfig, config_path
from preview_ui import PreviewPanel


class SettingsDialog(QDialog):
    def __init__(self, cfg: PetConfig, client, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.cfg = cfg
        self.client = client
        self.setWindowTitle("小鲸鱼设置")
        self.setMinimumWidth(420)
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 12)
        root.setSpacing(10)

        # ── 显示 ──
        gb_show = QGroupBox("显示")
        f1 = QFormLayout(gb_show)
        f1.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)

        self.cb_lamp = QCheckBox("珍珠显示状态颜色（闪烁由状态决定）")
        self.cb_lamp.setChecked(bool(cfg.show_lamp))
        f1.addRow(self.cb_lamp)

        self.cb_progress = QCheckBox("显示进度环")
        self.cb_progress.setChecked(bool(cfg.show_progress))
        f1.addRow(self.cb_progress)

        self.cb_bubble = QCheckBox("显示气泡提示")
        self.cb_bubble.setChecked(bool(cfg.show_bubble))
        f1.addRow(self.cb_bubble)

        self.sp_size = QSpinBox()
        self.sp_size.setRange(28, 256)
        self.sp_size.setSingleStep(2)
        self.sp_size.setSuffix(" px")
        self.sp_size.setValue(int(cfg.ball_size or 75))
        f1.addRow("悬浮球大小", self.sp_size)
        # 拖动尺寸时预览跟着变，直观看到这个尺寸下贝壳的清晰度
        self.sp_size.valueChanged.connect(self._on_size_preview)
        root.addWidget(gb_show)

        # ── 提示音 ──
        gb_sound = QGroupBox("状态提示音")
        f2 = QFormLayout(gb_sound)
        self.cb_sound = QCheckBox("启用提示音")
        self.cb_sound.setChecked(bool(cfg.sound_enabled))
        f2.addRow(self.cb_sound)

        self.sp_vol = QDoubleSpinBox()
        self.sp_vol.setRange(0.0, 1.0)
        self.sp_vol.setSingleStep(0.05)
        self.sp_vol.setDecimals(2)
        self.sp_vol.setValue(float(cfg.sound_volume or 0.6))
        f2.addRow("音量", self.sp_vol)

        self.cb_s_success = QCheckBox("任务完成时")
        self.cb_s_success.setChecked(bool(getattr(cfg, "sound_on_success", True)))
        f2.addRow(self.cb_s_success)

        self.cb_s_error = QCheckBox("出错时")
        self.cb_s_error.setChecked(bool(getattr(cfg, "sound_on_error", True)))
        f2.addRow(self.cb_s_error)

        self.cb_s_waiting = QCheckBox("等待确认时")
        self.cb_s_waiting.setChecked(bool(getattr(cfg, "sound_on_waiting", True)))
        f2.addRow(self.cb_s_waiting)

        # 试听
        row_prev = QHBoxLayout()
        for kind, label in (("success", "试听：完成"), ("error", "试听：出错"), ("waiting", "试听：等待")):
            b = QPushButton(label)
            b.clicked.connect(lambda _=False, k=kind: self._preview(k))
            row_prev.addWidget(b)
        holder = QWidget()
        holder.setLayout(row_prev)
        f2.addRow("试听", holder)
        root.addWidget(gb_sound)

        # ── 状态预览（2026-11-05 主人要求）──
        # 用和桌面球完全同一套绘制代码渲染，所见即所得；
        # 可以手动切状态、模拟进度、一键走完一轮任务看动画。
        gb_prev = QGroupBox("状态预览（模拟 harness 工作状态）")
        v_prev = QVBoxLayout(gb_prev)
        self.preview = PreviewPanel(ball_size=max(75, int(cfg.ball_size or 75)))
        self.preview.view.set_show_glow(bool(cfg.show_lamp))
        self.preview.view.set_show_progress(bool(cfg.show_progress))
        self.preview.view.set_ball_size(max(48, int(cfg.ball_size or 75)))
        v_prev.addWidget(self.preview)
        root.addWidget(gb_prev)

        # 预览建好之后再绑定开关联动（之前那几个控件先建、后连，顺序不能反）
        self.cb_lamp.toggled.connect(self.preview.view.set_show_glow)
        self.cb_progress.toggled.connect(self.preview.view.set_show_progress)

        # ── 调试 ──
        gb_dbg = QGroupBox("连接（调试）")
        f3 = QFormLayout(gb_dbg)
        self.lb_port = QLabel("-")
        self.lb_state = QLabel("-")
        self.lb_online = QLabel("-")
        f3.addRow("DSH 端口", self.lb_port)
        f3.addRow("当前状态", self.lb_state)
        f3.addRow("连接", self.lb_online)
        root.addWidget(gb_dbg)

        # ── 按钮 ──
        row_btn = QHBoxLayout()
        row_btn.addStretch(1)
        btn_cancel = QPushButton("取消")
        btn_cancel.clicked.connect(self.reject)
        btn_ok = QPushButton("保存")
        btn_ok.setDefault(True)
        btn_ok.clicked.connect(self._save)
        row_btn.addWidget(btn_cancel)
        row_btn.addWidget(btn_ok)
        root.addLayout(row_btn)

        self._refresh_debug()

    def _preview(self, kind: str) -> None:
        try:
            from sound import SoundPlayer
            SoundPlayer().play(kind)
        except Exception:
            pass

    def _on_size_preview(self, value: int) -> None:
        """球径改动时同步预览尺寸（预览本身有最小尺寸，太小的按最小显示）。"""
        try:
            self.preview.view.set_ball_size(max(48, int(value)))
        except Exception:
            pass

    def _refresh_debug(self) -> None:
        try:
            self.lb_port.setText(str(getattr(self.client, "port", "-")))
            state = self.client.state
            self.lb_state.setText(STATE_LABEL.get(state, state))
            self.lb_online.setText("已连接" if self.client.online else "未连接（正在自动查找 DSH）")
        except Exception:
            pass

    def _save(self) -> None:
        c = self.cfg
        c.show_lamp = self.cb_lamp.isChecked()
        c.show_progress = self.cb_progress.isChecked()
        c.show_bubble = self.cb_bubble.isChecked()
        c.ball_size = int(self.sp_size.value())

        c.sound_enabled = self.cb_sound.isChecked()
        c.sound_volume = float(self.sp_vol.value())
        c.sound_on_success = self.cb_s_success.isChecked()
        c.sound_on_error = self.cb_s_error.isChecked()
        c.sound_on_waiting = self.cb_s_waiting.isChecked()

        c.save(config_path())
        self.accept()