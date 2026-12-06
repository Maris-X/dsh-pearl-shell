# -*- coding: utf-8 -*-
"""设置窗口（2026-11-16 与 DSH 网页设置页对齐）。

主人要的项：
  - 总开关、随会话统计子代理、调试日志（和网页端同名的三项）
  - 悬浮球开关、球径（1px 步长）、光晕/进度环/气泡开关
  - 状态音效：总开关、总音量，每个事件可单独换音频文件 + 单独音量 + 试听
  - 版本号显示（取插件 package.json，和网页端同一个数）
  - 调试信息（当前端口、状态、连接是否正常）

只读写本地 pet-config.json，不碰 DSH 的数据；保存后由 pet.py 回写插件，
所以两个设置界面看到的是同一份配置。
"""
from __future__ import annotations

import os
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QGuiApplication
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

import art
from core import LAMP_RULES, STATE_LABEL, PetConfig, app_version, config_path
from preview_ui import PreviewPanel

# 三个状态音效：kind, 界面名, 开关字段, 文件字段, 音量字段
SOUND_ROWS = (
    ("success", "任务完成", "sound_on_success", "sound_success_file", "sound_success_volume"),
    ("error", "出错", "sound_on_error", "sound_error_file", "sound_error_volume"),
    ("waiting", "等待确认", "sound_on_waiting", "sound_waiting_file", "sound_waiting_volume"),
)

# 设置页里预览球的固定尺寸（逻辑像素）。
# 刻意**不跟随**「悬浮球大小」：那个值可调 28~256，跟着变会把窗口撑大再缩回，
# 控件跟着跳位。预览的职责是看状态色和动画，不是量尺寸。
PREVIEW_BALL_SIZE = 96


class SettingsDialog(QDialog):
    def __init__(self, cfg: PetConfig, client, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.cfg = cfg
        self.client = client
        self._version = app_version()
        self.setWindowTitle("小鲸鱼设置  ·  v%s" % self._version)
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)

        # 音效控件的引用表（kind -> 控件），保存/试听时统一读
        self._snd_check: dict[str, QCheckBox] = {}
        self._snd_file: dict[str, str] = {}
        self._snd_name: dict[str, QLabel] = {}
        self._snd_vol: dict[str, QSlider] = {}
        self._snd_vol_label: dict[str, QLabel] = {}

        # 2026-11-16 主人反馈：窗口拉不动、宽度一缩就全挤在一起。
        # 根因是内容总高已经超过屏幕（约 975px），QDialog 的尺寸完全由布局
        # 撑开，既没法缩小也没法滚动。改法：内容放进 QScrollArea，
        # 外框只保留「滚动区 + 底部按钮」两层，这样高度可以随便拉，
        # 不够高就出竖向滚动条；宽度由内容最小宽度兜住，不会被挤扁。
        outer = QVBoxLayout(self)
        outer.setContentsMargins(10, 10, 10, 8)
        outer.setSpacing(8)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)

        content = QWidget()
        root = QVBoxLayout(content)
        root.setContentsMargins(4, 4, 4, 4)
        root.setSpacing(10)

        # ── 基本（与网页端「基本」「高级」组对齐）──
        gb_basic = QGroupBox("基本")
        f0 = QFormLayout(gb_basic)
        f0.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)

        self.cb_enabled = QCheckBox("启用悬浮球")
        self.cb_enabled.setToolTip("对应插件里的 petEnabled：关掉只隐藏桌面球，托盘还能唤起")
        self.cb_enabled.setChecked(bool(cfg.enabled))
        f0.addRow(self.cb_enabled)

        self.cb_subagents = QCheckBox("随会话统计子代理")
        self.cb_subagents.setChecked(bool(getattr(cfg, "include_subagents", False)))
        f0.addRow(self.cb_subagents)

        self.cb_debuglog = QCheckBox("保留调试日志")
        self.cb_debuglog.setChecked(bool(getattr(cfg, "debug_log", True)))
        f0.addRow(self.cb_debuglog)
        root.addWidget(gb_basic)

        # ── 显示 ──
        gb_show = QGroupBox("显示")
        f1 = QFormLayout(gb_show)
        f1.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)

        self.cb_lamp = QCheckBox("显示状态光晕")
        self.cb_lamp.setChecked(bool(cfg.show_lamp))
        f1.addRow(self.cb_lamp)

        self.cb_progress = QCheckBox("显示进度环")
        self.cb_progress.setChecked(bool(cfg.show_progress))
        f1.addRow(self.cb_progress)

        self.cb_bubble = QCheckBox("显示气泡提示")
        self.cb_bubble.setChecked(bool(cfg.show_bubble))
        f1.addRow(self.cb_bubble)

        # 1px 步长（2026-11-16 主人要求）：插件 schema 已同步去掉 step(2)
        self.sp_size = QSpinBox()
        self.sp_size.setRange(28, 256)
        self.sp_size.setSingleStep(1)
        self.sp_size.setSuffix(" px")
        self.sp_size.setValue(int(cfg.ball_size or 70))
        f1.addRow("悬浮球大小", self.sp_size)
        root.addWidget(gb_show)

        # ── 状态提示音 ──
        gb_sound = QGroupBox("状态提示音")
        v2 = QVBoxLayout(gb_sound)

        self.cb_sound = QCheckBox("启用提示音")
        self.cb_sound.setChecked(bool(cfg.sound_enabled))
        v2.addWidget(self.cb_sound)

        row_vol = QHBoxLayout()
        row_vol.addWidget(QLabel("总音量"))
        self.sl_vol = QSlider(Qt.Orientation.Horizontal)
        self.sl_vol.setRange(0, 100)
        self.sl_vol.setSingleStep(5)
        self.sl_vol.setValue(int(round(float(cfg.sound_volume or 0.6) * 100)))
        self.lb_vol = QLabel("%d%%" % self.sl_vol.value())
        self.lb_vol.setMinimumWidth(42)
        self.sl_vol.valueChanged.connect(lambda v: self.lb_vol.setText("%d%%" % v))
        row_vol.addWidget(self.sl_vol, 1)
        row_vol.addWidget(self.lb_vol)
        v2.addLayout(row_vol)

        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setColumnStretch(2, 1)
        for row, (kind, label, on_key, file_key, vol_key) in enumerate(SOUND_ROWS):
            cb = QCheckBox(label)
            cb.setChecked(bool(getattr(cfg, on_key, True)))
            self._snd_check[kind] = cb
            grid.addWidget(cb, row, 0)

            btn_pick = QPushButton("选择…")
            btn_pick.setFixedWidth(66)
            btn_pick.setToolTip("选一个音频文件；会转成 WAV 并对齐响度")
            btn_pick.clicked.connect(lambda _=False, k=kind: self._pick_sound(k))
            grid.addWidget(btn_pick, row, 1)

            path = str(getattr(cfg, file_key, "") or "")
            self._snd_file[kind] = path
            name = QLabel(self._file_label(path))
            name.setToolTip(path or "内置音效")
            name.setStyleSheet("color: #666;")
            self._snd_name[kind] = name
            grid.addWidget(name, row, 2)

            sl = QSlider(Qt.Orientation.Horizontal)
            sl.setRange(0, 100)
            sl.setSingleStep(5)
            sl.setValue(int(round(float(getattr(cfg, vol_key, 1.0) or 0.0) * 100)))
            sl.setFixedWidth(110)
            sl.setToolTip("这个音效自己的音量（在总音量基础上再乘）")
            self._snd_vol[kind] = sl
            grid.addWidget(sl, row, 3)

            lb = QLabel("%d%%" % sl.value())
            lb.setMinimumWidth(40)
            sl.valueChanged.connect(lambda v, l=lb: l.setText("%d%%" % v))
            grid.addWidget(lb, row, 4)

            btn_reset = QPushButton("默认")
            btn_reset.setFixedWidth(52)
            btn_reset.setToolTip("恢复内置音效")
            btn_reset.clicked.connect(lambda _=False, k=kind: self._reset_sound(k))
            grid.addWidget(btn_reset, row, 5)

            btn_play = QPushButton("试听")
            btn_play.setFixedWidth(56)
            btn_play.clicked.connect(lambda _=False, k=kind: self._preview(k))
            grid.addWidget(btn_play, row, 6)
        v2.addLayout(grid)

        self.lb_snd_hint = QLabel("自定义音频会转成 WAV 并把响度对齐到内置音效（-19.5 LUFS）")
        self.lb_snd_hint.setStyleSheet("color: #888; font-size: 11px;")
        v2.addWidget(self.lb_snd_hint)
        root.addWidget(gb_sound)

        # ── 状态预览（2026-11-05 主人要求）──
        # 用和桌面球完全同一套绘制代码渲染，所见即所得；
        # 可以手动切状态、模拟进度、一键走完一轮任务看动画。
        #
        # 2026-11-15 修 BUG：预览尺寸原本跟着「悬浮球大小」联动，
        # 拖尺寸滑块时预览变大会把整个设置窗口撑大、控件全部位移，看着像跳变。
        # 现在预览固定成一个尺寸，只表达「状态与动画」，不表示实际球径。
        gb_prev = QGroupBox("状态预览（模拟 harness 工作状态）")
        v_prev = QVBoxLayout(gb_prev)
        self.preview = PreviewPanel(ball_size=PREVIEW_BALL_SIZE)
        self.preview.view.set_show_glow(bool(cfg.show_lamp))
        self.preview.view.set_show_progress(bool(cfg.show_progress))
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
        # 版本号：取插件 package.json，和网页端显示的是同一个数
        lb_ver = QLabel("版本 v%s" % self._version)
        lb_ver.setStyleSheet("color: #888; font-size: 11px;")
        row_btn.addWidget(lb_ver)
        row_btn.addStretch(1)
        btn_cancel = QPushButton("取消")
        btn_cancel.clicked.connect(self.reject)
        btn_ok = QPushButton("保存")
        btn_ok.setDefault(True)
        btn_ok.clicked.connect(self._save)
        row_btn.addWidget(btn_cancel)
        row_btn.addWidget(btn_ok)

        # 内容装进滚动区，按钮固定在底部（滚动时不动）
        scroll.setWidget(content)
        outer.addWidget(scroll, 1)
        outer.addLayout(row_btn)
        self._scroll = scroll
        self._content = content

        self._refresh_debug()
        self._place()

    def _place(self) -> None:
        """给个合理的初始尺寸，同时兜住上下限。

        2026-11-16 主人反馈：窗口拉到很长时不让调、宽度一缩就挤压。
        这里明确三件事：
          · 初始高度按内容算（内容 803 + 底部按钮 ≈ 883），
            但不超过「屏幕可用高度 - 80」，也不超过 900；
          · 最小高度 380（再矮就交给滚动条；不许无限矮）；
          · 最小宽度由内容自己算（音效那一行 6 个控件），
            所以宽度不会被挤成一条缝，横向也不出滚动条。
        """
        try:
            scr = QGuiApplication.primaryScreen()
            avail = scr.availableGeometry() if scr else None
        except Exception:
            avail = None
        hint = self._content.sizeHint()
        min_w = max(430, min(760, hint.width() + 40))
        # 默认高度：优先一屏显示完整内容（内容实测 803 + 底部按钮 ≈ 883）；
        # 但最多 900，别搞成整块屏。放不下才出滚动条（主人要的滑块）。
        need_h = hint.height() + 80
        avail_h = int(avail.height() - 80) if avail else 900
        self.setMinimumSize(min_w, 380)
        self.resize(min_w, max(420, min(need_h, avail_h, 900)))

    # ── 音效：显示 / 选文件 / 恢复内置 / 试听 ──
    @staticmethod
    def _file_label(path: str) -> str:
        if not path:
            return "内置"
        return os.path.basename(path) or path

    def _pick_sound(self, kind: str) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "选择提示音", "", "音频文件 (*.wav *.ogg *.mp3 *.m4a *.flac);;所有文件 (*.*)")
        if not path:
            return
        from sound import import_audio

        try:
            self.setCursor(Qt.CursorShape.WaitCursor)
            wav, msg = import_audio(path, kind)
        finally:
            self.unsetCursor()
        if not wav:
            QMessageBox.warning(self, "没法用这个文件", msg)
            return
        self._snd_file[kind] = wav
        self._snd_name[kind].setText(self._file_label(wav))
        self._snd_name[kind].setToolTip(wav)
        self.lb_snd_hint.setText(msg)

    def _reset_sound(self, kind: str) -> None:
        self._snd_file[kind] = ""
        self._snd_name[kind].setText("内置")
        self._snd_name[kind].setToolTip("内置音效")
        self.lb_snd_hint.setText("已恢复内置音效")

    def _preview(self, kind: str) -> None:
        """试听：用界面上**当前**的设置播，而不是配置里存的那份。"""
        try:
            from sound import SoundPlayer

            sp = SoundPlayer()
            sp.volume = self.sl_vol.value() / 100.0
            sp.set_file(kind, self._snd_file.get(kind, ""))
            sp.set_kind_volume(kind, self._snd_vol[kind].value() / 100.0)
            sp.play(kind, force=True)
        except Exception:
            pass

    def _on_size_preview(self, value: int) -> None:
        """（已停用）球径不再联动预览。

        2026-11-15：主人要求预览不跟随「悬浮球大小」。
        保留这个方法只为兼容旧调用点，实际是空操作。
        """
        return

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
        # 基本（与网页端同名项）
        c.enabled = self.cb_enabled.isChecked()
        c.include_subagents = self.cb_subagents.isChecked()
        c.debug_log = self.cb_debuglog.isChecked()

        c.show_lamp = self.cb_lamp.isChecked()
        c.show_progress = self.cb_progress.isChecked()
        c.show_bubble = self.cb_bubble.isChecked()
        c.ball_size = int(self.sp_size.value())     # 1px 步长，不再规整偶数

        c.sound_enabled = self.cb_sound.isChecked()
        c.sound_volume = self.sl_vol.value() / 100.0
        for kind, _label, on_key, file_key, vol_key in SOUND_ROWS:
            setattr(c, on_key, self._snd_check[kind].isChecked())
            setattr(c, file_key, self._snd_file.get(kind, ""))
            setattr(c, vol_key, self._snd_vol[kind].value() / 100.0)

        c.save(config_path())
        self.accept()