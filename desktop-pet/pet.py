# -*- coding: utf-8 -*-
"""DSH 鲸鱼悬浮球 —— 主窗口。

设计要点：
- 窗口透明无边框、永远置顶、不在任务栏显示（Tool 窗口）。
- 白底圆角方块 + 深蓝鲸鱼（造型对齐网页版 WHALE_SVG）。
- 指示灯画在白底左上角内。
- 进度环画在方块外侧一圈。
- 拖动用全局坐标，可跨整个桌面。
- 灯色切换用插值渐变（不跳变），闪烁用正弦。
"""
from __future__ import annotations

import math
import os
import subprocess
import sys
import time

from PySide6.QtCore import QPoint, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QFont,
    QGuiApplication,
    QIcon,
    QMouseEvent,
    QPainter,
    QPixmap,
)
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon, QWidget

import art
from bubble import Bubble
from core import (
    DEFAULT_PORT,
    LAMP_RULES,
    SOUND_FOR_STATE,
    STATE_LABEL,
    PetConfig,
    StateClient,
    app_dir,
    config_path,
)
from sound import SoundPlayer

RING_WIDTH_RATIO = 0.045   # 进度环粗细 / 球尺寸

# 重启时传给新进程的参数：让它知道「别因为互斥量已被占用就退出，等一会儿再接管」。
RESTART_FLAG = "--restart"
# 新进程等旧进程释放互斥量的最长时长 / 重试间隔（秒）。
RESTART_WAIT_SECONDS = 8.0
RESTART_POLL_INTERVAL = 0.15


def _log_exc(where: str, exc: BaseException) -> None:
    """把异常写进 pet-error.log。

    exe 是 console=False（无控制台），`print` 的输出在打包后**完全看不见**，
    之前「右键设置卡死」查不出原因就是因为异常被 try/except 静默吞掉了。
    日志写在 exe 同目录，方便随时取。
    """
    import traceback
    from datetime import datetime

    try:
        from core import app_dir

        path = app_dir() / "pet-error.log"
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(f"\n[{datetime.now().isoformat(timespec='seconds')}] {where}\n")
            fh.write("".join(traceback.format_exception(type(exc), exc, exc.__traceback__)))
    except Exception:
        # 连日志都写不了也不能再抛
        pass


def _force_show(widget) -> None:
    """把窗口从「创建了但 HWND 不可见」的状态里拉出来。

    背景（2026-10-18 实测确认）：宿主 `index.js` 曾用
    `spawn(exe, [], { windowsHide: true })` 拉起本程序。Windows 会用
    `STARTUPINFO.wShowWindow = SW_HIDE` 启动子进程，Qt 随后创建的新顶层窗口
    会继承这个隐藏状态：`QWidget.isVisible()` 返回 True，但 HWND 的
    `WS_VISIBLE` 没置位 → 用户看到「点设置没反应」，且不抛异常、日志里什么都没有。

    宿主侧已经改成不加 windowsHide（真正的修法）。这里再补一次显式
    `ShowWindow(SW_SHOW)`，让程序即使被别的启动方式以隐藏态拉起也能正常开窗。
    这是防御层，不是掩盖问题：宿主侧根因已单独修复。
    """
    if sys.platform != "win32":
        return
    try:
        import ctypes

        hwnd = int(widget.winId())
        if not hwnd:
            return
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        SW_SHOW = 5
        user32.ShowWindow(hwnd, SW_SHOW)
        user32.SetForegroundWindow(hwnd)
    except Exception as e:
        _log_exc("force_show failed", e)


def _acquire_single_instance(wait_seconds: float = 0.0, name: str = "Global\\DSHWhaleBallSingleton"):
    """拿一个本机唯一互斥量，挡住第二个悬浮球进程。

    宿主插件重载/重试时可能把 exe 拉起两次（实测出现过两个球）。
    这里用 Windows 命名互斥量，进程退出内核自动释放，不用清理文件。
    非 Windows 或调用失败时返回一个占位对象，保持「不阻塞启动」。

    `wait_seconds > 0` 时进入「重启接管」模式：如果互斥量已被占用，
    不立刻退出，而是隔一会儿重试，直到旧进程退出、把互斥量让出来。
    用于右键菜单「重启悬浮球」—— 不这样的话，新进程一启动就会被
    「已有实例」挡住，结果新旧两个都没了，球凭空消失。
    """
    try:
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW.restype = wintypes.HANDLE
        kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        ERROR_ALREADY_EXISTS = 183

        deadline = time.monotonic() + max(0.0, wait_seconds)
        while True:
            handle = kernel32.CreateMutexW(None, False, name)
            if not handle:
                # 创建失败时不阻塞启动，交给后面自己判断
                return object()
            if ctypes.get_last_error() != ERROR_ALREADY_EXISTS:
                return handle
            # 已有实例在跑：这个 handle 指向别人的互斥量，先还回去
            kernel32.CloseHandle(handle)
            if time.monotonic() >= deadline:
                return None
            time.sleep(RESTART_POLL_INTERVAL)
    except Exception:
        return object()


class WhaleBall(QWidget):
    def __init__(self, cfg: PetConfig, client: StateClient) -> None:
        super().__init__()
        self.cfg = cfg
        self.client = client

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setWindowTitle("DSH 鲸鱼悬浮球")
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self._apply_size()

        # 灯：当前色与目标色分离，用于渐变
        start = LAMP_RULES["DISCONNECTED"][0]
        self._lamp_cur: tuple[float, float, float] = (float(start[0]), float(start[1]), float(start[2]))
        self._lamp_target = start
        self._lamp_phase = 0.0
        self._last_state = ""

        # 拖动
        self._dragging = False
        self._grab = QPoint()
        self._press_pos = QPoint()

        # 动画 30fps
        self._anim = QTimer(self)
        self._anim.timeout.connect(self._tick)
        self._anim.start(33)

        # 气泡与提示音
        self._bubble = Bubble()
        self._bubble.setStyleSheet("")
        self._panel = None
        self._sound = SoundPlayer()
        self._sound.enabled = bool(cfg.sound_enabled)
        self._sound.volume = float(cfg.sound_volume or 0.6)
        self._seen_sound_seq = None
        self._last_remote: dict | None = None
        self._last_panel_sig = ""
        self._tray: QSystemTrayIcon | None = None
        self._settings_dlg = None

        self._restore_position()
        self._setup_tray()
        self._watch_screens()

    def _watch_screens(self) -> None:
        """监听显示器变化，随时把球拉回可见区域。

        拔掉副屏 / 改分辨率 / 切主屏时，旧坐标可能落在屏幕外，
        表现就是「进程在跑、有声音、但看不到球」（2026-11-01 实际发生）。
        """
        try:
            app = QGuiApplication.instance()
            if app is None:
                return
            for signal in (app.primaryScreenChanged, app.screenAdded, app.screenRemoved):
                signal.connect(self._on_screens_changed)
        except Exception as e:
            _log_exc("watch screens failed", e)

    # ── 托盘：隐藏球之后还能找回来 ──
    def _setup_tray(self) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        try:
            pix = QPixmap(self.width(), self.height())
            pix.fill(Qt.GlobalColor.transparent)
            self.render(pix)
            self._tray = QSystemTrayIcon(QIcon(pix), self)
            self._tray.setToolTip("DSH 鲸鱼悬浮球")
            tray_menu = QMenu()
            show_act = tray_menu.addAction("显示 / 隐藏悬浮球")
            show_act.triggered.connect(self.toggle_visibility)
            cfg_act = tray_menu.addAction("设置…")
            cfg_act.triggered.connect(self._open_settings)
            tray_menu.addSeparator()
            quit_act = tray_menu.addAction("退出")
            quit_act.triggered.connect(self._quit_app)
            self._tray.setContextMenu(tray_menu)
            self._tray.activated.connect(self._on_tray_activated)
            self._tray.show()
        except Exception as e:
            _log_exc("tray failed", e)

    def _on_tray_activated(self, reason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.toggle_visibility()

    def toggle_visibility(self) -> None:
        if self.isVisible():
            self.hide_to_tray()
        else:
            # 显示前先确保在屏幕内：否则「显示」了也还是看不见（2026-11-01 实测坑）。
            self._snap_back_into_screen()
            self.show()
            self.raise_()

    def hide_to_tray(self) -> None:
        """隐藏球；若托盘不可用则不允许隐藏，避免找不回来。"""
        if self._tray is None:
            _log_exc("tray unavailable on hide", RuntimeError("托盘不可用，已取消隐藏"))
            return
        self.hide()

    def _quit_app(self) -> None:
        self._save_position()
        if self._tray is not None:
            self._tray.hide()
        QApplication.quit()

    def _restart_app(self) -> None:
        """重启悬浮球：拉起一个新进程，然后退出自己。

        三处坑（都在这里处理掉，别删注释）：
        1. **互斥量**：`Global\\DSHWhaleBallSingleton` 还在自己手里，新进程如果直接启动
           会判定「已有实例」并安静退出 → 新旧都没了。所以给新进程传 `--restart`，
           它会在 main() 里等这个互斥量被释放（最多 RESTART_WAIT_SECONDS 秒）。
        2. **绝不能加 windowsHide**：那会给新进程的 STARTUPINFO 塞 SW_HIDE，
           让 Qt 新窗口全部继承隐藏态（BUG-001 的教训，2026-10-18 踩过）。
        3. **先保存位置**：否则拖动后没松手就重启，位置会丢。
        """
        self._save_position()
        try:
            if getattr(sys, "frozen", False):
                # 打包态：sys.executable 就是 exe 本身
                args = [sys.executable, RESTART_FLAG]
            else:
                # 源码态：python pet.py --restart
                args = [sys.executable, os.path.abspath(__file__), RESTART_FLAG]
            subprocess.Popen(
                args,
                cwd=str(app_dir()),
                close_fds=True,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except Exception as e:
            _log_exc("restart failed", e)
            return
        if self._tray is not None:
            self._tray.hide()
        # 先让事件循环转一圈，确保新进程真的起来了，再退出自己
        QTimer.singleShot(120, QApplication.quit)

    # ── 尺寸 ──
    def _apply_size(self) -> None:
        """窗口边长 = 白底边长 + 投影预留 ×2。"""
        size = int(self.cfg.ball_size or 50)
        size = max(28, min(256, size))
        self.cfg.ball_size = size
        total = int(round(size + self._shadow_pad() * 2))
        self.setFixedSize(total, total)

    @property
    def _size(self) -> int:
        return int(self.cfg.ball_size or 50)

    def _accent_color(self, state: str) -> QColor:
        rgb, _ = LAMP_RULES.get(state, LAMP_RULES["DISCONNECTED"])
        return QColor(rgb[0], rgb[1], rgb[2], 235)

    # ── 位置 ──
    def _restore_position(self) -> None:
        scr = QGuiApplication.primaryScreen()
        geo = scr.availableGeometry() if scr else None
        if geo is None:
            return
        if self.cfg.x is not None and self.cfg.y is not None:
            self.move(int(self.cfg.x), int(self.cfg.y))
            # ⚠️ 保存的坐标可能来自另一套显示器配置（拔掉副屏 / 改了分辨率 /
            # 笔记本换过外接屏），直接 move 会把球送到屏幕外面：进程在跑、
            # 提示音会响、设置页显示「已连接」，但桌面上就是看不见。
            # 2026-11-01 实测：pet-config.json 存着 x=2486，而屏幕只有 1707 宽。
            self._snap_back_into_screen()
            return
        size = self._size
        margin = 24
        mapping = {
            "right-bottom": (geo.right() - size - margin, geo.bottom() - size - margin),
            "left-bottom": (geo.left() + margin, geo.bottom() - size - margin),
            "right-top": (geo.right() - size - margin, geo.top() + margin),
            "left-top": (geo.left() + margin, geo.top() + margin),
        }
        x, y = mapping.get(self.cfg.position, mapping["right-bottom"])
        self.move(int(x), int(y))

    def _on_screens_changed(self, *_args) -> None:
        """显示器增删 / 主屏切换 / 分辨率变化时，把球拉回可见区域。

        不监听这个的话，拔掉副屏球就留在屏幕外了，只能手动改配置或重启。
        """
        try:
            self._snap_back_into_screen()
        except Exception as e:
            _log_exc("screens changed failed", e)

    def _save_position(self) -> None:
        pt = self.pos()
        self.cfg.x = pt.x()
        self.cfg.y = pt.y()
        self.cfg.save(config_path())

    # ── 动画 ──
    def _tick(self) -> None:
        state = self.client.state if self.cfg.enabled else "IDLE"
        rgb, period = LAMP_RULES.get(state, LAMP_RULES["DISCONNECTED"])

        self._lamp_target = rgb
        # 颜色插值：30fps、系数 0.22，约 0.25s 平滑到位（不跳变）
        step = 0.22
        self._lamp_cur = (
            self._lamp_cur[0] + (rgb[0] - self._lamp_cur[0]) * step,
            self._lamp_cur[1] + (rgb[1] - self._lamp_cur[1]) * step,
            self._lamp_cur[2] + (rgb[2] - self._lamp_cur[2]) * step,
        )

        if period > 0:
            self._lamp_phase = (self._lamp_phase + 33.0 / period) % 1.0
        else:
            self._lamp_phase = (self._lamp_phase + 0.05) % 1.0

        self._sync_remote_config()
        self._handle_sound()
        self._refresh_panel_if_needed()
        self._last_state = state
        self.update()

    def _refresh_panel_if_needed(self) -> None:
        """面板开着时，状态/标题/进度变了才重排内容。"""
        panel = getattr(self, "_panel", None)
        if panel is None or not panel.isVisible():
            return
        sig = self._panel_signature()
        if sig == getattr(self, "_last_panel_sig", ""):
            return
        self._last_panel_sig = sig
        try:
            panel.refresh(self.client)
            panel.reposition(self.mapToGlobal(QPoint(0, 0)), self.width(), self.height())
        except Exception:
            pass

    # ── 从 DSH 设置页同步配置 ──
    def _sync_remote_config(self) -> None:
        """读 /state 里的 config，把样式/开关同步过来。

        只在值真的变化时才动窗口尺寸，避免每帧重排。
        """
        remote = self.client.latest.get("config")
        if not isinstance(remote, dict):
            return
        if remote == self._last_remote:
            return
        self._last_remote = dict(remote)
        try:
            if self.cfg.apply_remote(remote):
                self._sound.enabled = bool(self.cfg.sound_enabled)
                self._apply_size()
                self._snap_back_into_screen()
                self._sync_floating_windows()
                # 远端说关掉桌面球 -> 只隐藏，不退出（托盘还能唤起）
                if not self.cfg.enabled:
                    self.hide()
                elif not self.isVisible():
                    self.show()
        except Exception as e:
            _log_exc("remote config failed", e)

    # ── 提示音 ──
    def _handle_sound(self) -> None:
        """比较 soundSeq：变大才响，避免重复。"""
        try:
            seq = int(self.client.latest.get("soundSeq") or 0)
        except (TypeError, ValueError):
            return
        if self._seen_sound_seq is None:
            # 首次只记录基线，不补响历史事件
            self._seen_sound_seq = seq
            return
        if seq <= self._seen_sound_seq:
            return
        self._seen_sound_seq = seq
        # 取最新一条事件决定音色
        events = self.client.latest.get("events") or []
        kind = ""
        if isinstance(events, list) and events:
            newest = events[0]
            if isinstance(newest, dict):
                kind = str(newest.get("sound") or newest.get("kind") or "")
        if not kind:
            kind = SOUND_FOR_STATE.get(self.client.state, "")
        self._sound.enabled = bool(self.cfg.sound_enabled)
        if kind:
            self._sound.play(kind)
        # 顺带弹气泡
        self.show_bubble()

    # ── 气泡 ──
    def show_bubble(self) -> None:
        if not self.cfg.show_bubble:
            return
        title = self.client.bubble_title()
        if not title:
            return
        try:
            self._bubble.set_text(title)
            self._bubble.show_near(self.mapToGlobal(QPoint(0, 0)), self.width(), self.height())
            self._bubble.hold(int(getattr(self.cfg, "bubble_ttl_ms", 4000) or 4000))
        except Exception:
            pass

    def _lamp_alpha(self, state: str) -> float:
        _rgb, period = LAMP_RULES.get(state, LAMP_RULES["DISCONNECTED"])
        if period <= 0:
            return 1.0
        s = (math.sin(self._lamp_phase * 2.0 * math.pi - math.pi / 2.0) + 1.0) / 2.0
        return 0.30 + 0.70 * s

    # ── 绘制 ──
    def paintEvent(self, _ev) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        state = self.client.state if self.cfg.enabled else "IDLE"
        content = float(self._size)          # 白底方块边长
        # ⚠️ BUG-007（2026-11-04）：旧写法
        #     total = content + shadow_pad*2;  pad = shadow_pad + ring_w + 0.5
        #   ① pad 只加在左上，白底在窗口里偏右下 2.75px；
        #   ② 环是按「边长」画的，环心跟着偏，半径 38.6px 又大于窗口半宽 37px
        #      → 右侧和下侧被窗边裁掉，桌面球上就是「进度环下方、右侧缺一块」。
        # 现在：白底严格居中于窗口，环以同一个圆心画，半径再夹一次到窗口内。
        total = float(self.width())
        pad = (total - content) / 2.0
        cx = cy = total / 2.0

        ring_w = max(1.6, content * RING_WIDTH_RATIO)
        # 环要圈住白底方块的四个角，所以半径至少是「半对角线 + 间距」
        ring_gap = max(2.0, content * 0.040)
        ring_r = content / 2.0 * math.sqrt(2.0) + ring_gap
        # 夹一次：保证整圈（含画笔宽度）都落在窗口内，任何尺寸都不会再被裁
        max_r = total / 2.0 - ring_w / 2.0 - 2.0
        if max_r > 0:
            ring_r = min(ring_r, max_r)

        # 进度环（圈住白色方块，圆心与白底同心）
        prog = self.client.progress if self.cfg.show_progress else None
        if prog:
            done, total_n = prog
            ratio = (done / total_n) if total_n else 0.0
            art.draw_ring(p, ratio, self._accent_color(state), cx, cy, ring_r, ring_w)

        # 白底圆角方块 + 深蓝鲸鱼（含多层灰色渐变投影）
        face = content
        art.draw_face(p, pad, pad, face, radius_ratio=0.30)
        # 鲸鱼整体略微下移（主人要求「整体往下移一点」）
        art.draw_whale(p, pad + face / 2.0, pad + face / 2.0 + face * 0.045, face, scale=1.0)

        # 指示灯：白底左上角，**再往内收**，不贴边
        if self.cfg.show_lamp:
            alpha = self._lamp_alpha(state)
            r, g, b = (int(c) for c in self._lamp_cur)
            d = max(2.6, face * 0.11)
            # 边距 = 灯外径 × 2.0，明显离开圆角边框
            margin = d * 2.0
            art.draw_lamp(p, QColor(r, g, b), alpha, pad + margin, pad + margin, d)

        # 进度数字（方块内底部小字）
        if prog:
            done, total_n = prog
            p.setPen(QColor(0x2B, 0x3A, 0x52, 225))
            f = QFont()
            f.setPointSizeF(max(5.0, content * 0.115))
            f.setBold(True)
            p.setFont(f)
            p.drawText(
                QRectF(pad, pad + face * 0.74, face, face * 0.24),
                Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
                f"{done}/{total_n}",
            )

    def _shadow_pad(self) -> float:
        """白底到窗口边的留白（像素）。

        三个约束取最大值：
        1. 投影外扩：最外层阴影外扩 20%，留 24% 保证不会被窗口裁掉；
        2. 保底 12px；
        3. **进度环**：环要圈住白底四个角，半径至少是「半对角线 + 间距」，
           再算上环的画笔宽度——旧版没算这一项，环直接被窗边切掉
           （BUG-007，2026-11-04）。
        """
        size = float(self._size)
        ring_w = max(1.6, size * RING_WIDTH_RATIO)
        ring_gap = max(2.0, size * 0.040)
        # 环外沿相对白底中心需要的半径 + 画笔半宽 + 3px 安全余量。
        # 3px 是留给人像素取整的：窗口边长要取整，取整会「少给」半像素，
        # 安全余量太小的话某些尺寸下环还是会被压缩一点点。
        ring_need = size / 2.0 * math.sqrt(2.0) + ring_gap + ring_w / 2.0 + 3.0 - size / 2.0
        return max(12.0, size * 0.24, ring_need)

    # ── 跟随：球一动，面板/气泡跟着走 ──
    def moveEvent(self, ev) -> None:
        super().moveEvent(ev)
        self._sync_floating_windows()

    def resizeEvent(self, ev) -> None:
        super().resizeEvent(ev)
        self._sync_floating_windows()

    def _sync_floating_windows(self, refresh: bool = False) -> None:
        """把面板和气泡重新贴到球旁边（移动/缩放都会触发）。

        refresh=False 时只挪位置，不重排内容 —— 拖动时每帧都会调用，
        重排内容会卡。
        """
        anchor = self.mapToGlobal(QPoint(0, 0))
        try:
            panel = getattr(self, "_panel", None)
            if panel is not None and panel.isVisible():
                panel.set_ball_size(self._size)
                if refresh:
                    panel.refresh(self.client)
                panel.reposition(anchor, self.width(), self.height())
        except Exception:
            pass
        try:
            bubble = getattr(self, "_bubble", None)
            if bubble is not None and bubble.isVisible():
                bubble.reposition(anchor, self.width(), self.height())
        except Exception:
            pass

    # ── 交互 ──
    def mousePressEvent(self, ev: QMouseEvent) -> None:
        if ev.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            self._press_pos = self.pos()
            self._grab = ev.globalPosition().toPoint() - self.frameGeometry().topLeft()
        elif ev.button() == Qt.MouseButton.RightButton:
            # 右键不开拖动，只用于打开设置
            ev.accept()

    def mouseMoveEvent(self, ev: QMouseEvent) -> None:
        if not self._dragging:
            return
        target = ev.globalPosition().toPoint() - self._grab
        # 边界回弹：不允许球被拖出屏幕可用区
        self.move(self._clamped_point(target))

    def _clamped_point(self, pt: QPoint) -> QPoint:
        """把目标坐标夹到当前屏幕的可用区内（考虑任务栏）。"""
        scr = QGuiApplication.screenAt(pt) or self.screen() or QGuiApplication.primaryScreen()
        geo = scr.availableGeometry() if scr else None
        if geo is None:
            return pt
        max_x = geo.right() - self.width() + 1
        max_y = geo.bottom() - self.height() + 1
        x = max(geo.left(), min(pt.x(), max_x))
        y = max(geo.top(), min(pt.y(), max_y))
        return QPoint(x, y)

    def _snap_back_into_screen(self) -> None:
        """松手/改尺寸后把球拉回屏幕内。"""
        cur = self.pos()
        fixed = self._clamped_point(cur)
        if fixed != cur:
            self.move(fixed)

    def mouseReleaseEvent(self, ev: QMouseEvent) -> None:
        if ev.button() == Qt.MouseButton.RightButton:
            # 右键：弹出功能菜单（含开关、设置、隐藏、退出）
            if not self._dragging:
                self._show_menu(ev.globalPosition().toPoint())
            return
        if ev.button() != Qt.MouseButton.LeftButton:
            return
        was_dragging = self._dragging
        self._dragging = False
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        if not was_dragging:
            return
        moved = (self.pos() - self._press_pos).manhattanLength()
        if moved < 4:
            # 左键单击：打开/关闭状态对话框（和网页版一致）
            self._toggle_panel()
        else:
            self._snap_back_into_screen()
            self._save_position()

    # ── 左键面板（对话框）──
    def _toggle_panel(self) -> None:
        try:
            if self._panel is not None and self._panel.isVisible():
                self._panel.hide()
                return
            from panel_ui import StatusPanel

            if self._panel is None:
                self._panel = StatusPanel(self.cfg, self)
            self._panel.refresh(self.client)
            self._panel.show_near(self.mapToGlobal(QPoint(0, 0)), self.width(), self.height())
            self._last_panel_sig = self._panel_signature()
        except Exception as e:
            _log_exc("panel failed", e)

    def _panel_signature(self) -> str:
        """面板内容签名，用于判断要不要重排。"""
        prog = self.client.progress
        return "|".join(
            [
                self.client.state,
                str(self.client.bubble_title()),
                f"{prog[0]}/{prog[1]}" if prog else "",
            ]
        )

    def _show_menu(self, global_pos: QPoint) -> None:
        """右键菜单：状态信息 + 常用开关 + 设置 + 退出。"""
        state = self.client.state
        menu = QMenu(self)
        title = STATE_LABEL.get(state, state)
        prog = self.client.progress
        if prog:
            title += f"  {prog[0]}/{prog[1]}"
        act = menu.addAction(f"状态：{title}")
        act.setEnabled(False)
        conv = self.client.bubble_title()
        if conv:
            t = menu.addAction(conv)
            t.setEnabled(False)
        menu.addSeparator()

        settings_act = menu.addAction("设置…")

        # ── 开关区（之前菜单里有，重新加回来）──
        lamp_act = menu.addAction("显示状态指示灯")
        lamp_act.setCheckable(True)
        lamp_act.setChecked(bool(self.cfg.show_lamp))
        prog_act = menu.addAction("显示进度环")
        prog_act.setCheckable(True)
        prog_act.setChecked(bool(self.cfg.show_progress))
        bubble_act = menu.addAction("显示气泡提示")
        bubble_act.setCheckable(True)
        bubble_act.setChecked(bool(self.cfg.show_bubble))
        sound_act = menu.addAction("提示音")
        sound_act.setCheckable(True)
        sound_act.setChecked(bool(self.cfg.sound_enabled))

        menu.addSeparator()
        hide_act = menu.addAction("隐藏悬浮球")
        restart_act = menu.addAction("重启悬浮球")
        menu.addSeparator()
        quit_act = menu.addAction("退出悬浮球")

        chosen = menu.exec(global_pos)
        if chosen is None:
            return
        if chosen is settings_act:
            self._open_settings()
            return
        if chosen is lamp_act:
            self.cfg.show_lamp = lamp_act.isChecked()
        elif chosen is prog_act:
            self.cfg.show_progress = prog_act.isChecked()
        elif chosen is bubble_act:
            self.cfg.show_bubble = bubble_act.isChecked()
        elif chosen is sound_act:
            self.cfg.sound_enabled = sound_act.isChecked()
            self._sound.enabled = self.cfg.sound_enabled
        elif chosen is hide_act:
            self.hide_to_tray()
            return
        elif chosen is restart_act:
            self._restart_app()
            return
        elif chosen is quit_act:
            self._save_position()
            QApplication.quit()
            return
        self.cfg.save(config_path())
        self.update()

    def _open_settings(self) -> None:
        """打开设置窗口（延迟到当前菜单的模态循环完全退出后）。

        坑（2026-10-17 实测）：在 `QMenu.exec()` 刚返回的那一刻直接开
        `QDialog.exec()`，第二个模态循环会接在第一个的尾巴上；在无边框 +
        置顶 + Tool 窗口上，Qt 会把弹窗的鼠标抓取留在菜单上，
        表现就是「点了设置没反应，整个球卡死」。
        所以这里先单次定时器排到下一轮事件循环，再开窗。
        """
        QTimer.singleShot(0, self._open_settings_now)

    def _open_settings_now(self) -> None:
        try:
            from settings_ui import SettingsDialog

            # 已经开着就抬到前面，不重复创建
            if self._settings_dlg is not None:
                self._settings_dlg.show()
                self._settings_dlg.raise_()
                self._settings_dlg.activateWindow()
                _force_show(self._settings_dlg)
                return
            dlg = SettingsDialog(self.cfg, self.client, None)
            dlg.setModal(False)
            dlg.accepted.connect(self._apply_config)
            dlg.finished.connect(self._on_settings_closed)
            self._settings_dlg = dlg
            dlg.show()
            dlg.raise_()
            dlg.activateWindow()
            _force_show(dlg)
        except Exception as e:
            _log_exc("settings failed", e)

    def _on_settings_closed(self, _result: int) -> None:
        self._settings_dlg = None

    def _apply_config(self) -> None:
        """设置保存后立即生效，不需要重启。"""
        self._sound.enabled = bool(self.cfg.sound_enabled)
        self._sound.volume = float(self.cfg.sound_volume or 0.6)
        self._apply_size()
        self._snap_back_into_screen()
        # 尺寸变了：面板/气泡要跟着重排
        self._sync_floating_windows()
        self.update()

    def _clamp_into_screen(self) -> None:
        """兼容旧调用：等同于 _snap_back_into_screen。"""
        self._snap_back_into_screen()


def main() -> int:
    app = QApplication(sys.argv)
    # 关键：必须关掉「最后一个窗口关闭就退出」。
    # 设置对话框一关，Qt 会认为最后一个窗口没了 → 整个进程退出 → 悬浮球凭空消失。
    # 退出改由右键菜单「退出悬浮球」显式触发。
    app.setQuitOnLastWindowClosed(False)

    # 单实例：宿主可能因为重载/重试把 exe 拉起两次，出现两个球。
    # 用本机命名互斥量挡住后来者（Windows 内核对象，进程退出自动释放）。
    #
    # 右键「重启悬浮球」会带 RESTART_FLAG 拉起新进程：这时旧进程还攥着互斥量，
    # 新进程必须等它退出、把互斥量让出来，否则一启动就被判「已有实例」而安静退出，
    # 结果新旧两个都没了（球凭空消失）。所以带 flag 时进入等待重试模式。
    restarting = RESTART_FLAG in sys.argv
    holder = _acquire_single_instance(RESTART_WAIT_SECONDS if restarting else 0.0)
    if holder is None:
        return 0

    cfg = PetConfig.load(config_path())
    client = StateClient(cfg.port or DEFAULT_PORT)
    client.start()

    ball = WhaleBall(cfg, client)
    ball.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
