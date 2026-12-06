# -*- coding: utf-8 -*-
"""DSH 珍珠贝悬浮球 —— 主窗口。

设计要点：
- 窗口透明无边框、永远置顶、不在任务栏显示（Tool 窗口）。
- 白底圆角方块 + 深蓝珍珠贝（造型对齐网页版 WHALE_SVG）。
- 指示灯画在白底左上角内。
- 进度环画在方块外侧一圈。
- 拖动用全局坐标，可跨整个桌面。
- 灯色切换用插值渐变（不跳变），闪烁用正弦。
"""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import time

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QFont,
    QGuiApplication,
    QIcon,
    QMouseEvent,
    QPainter,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon, QWidget

import art
import shell
from shell_anim import ShellAnimator
from bubble import Bubble
from core import (
    DEFAULT_PORT,
    LAMP_RULES,
    RING_GAP_RATIO,
    RING_WIDTH_RATIO,
    SOUND_FOR_STATE,
    STATE_LABEL,
    PetConfig,
    ShellState,
    StateClient,
    app_dir,
    config_path,
)
from sound import SoundPlayer

# 重启时传给新进程的参数：让它知道「别因为互斥量已被占用就退出，等一会儿再接管」。
RESTART_FLAG = "--restart"
# 新进程等旧进程释放互斥量的最长时长 / 重试间隔（秒）。
RESTART_WAIT_SECONDS = 8.0
RESTART_POLL_INTERVAL = 0.15


def _anim_dir() -> str:
    """动画素材目录：打包态在 exe 同级 anim/，源码态在脚本同级 anim/。"""
    import os

    if getattr(sys, "frozen", False):
        base = os.path.dirname(os.path.abspath(sys.executable))
    else:
        base = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, "anim")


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
        self.setWindowTitle("DSH 珍珠贝悬浮球")
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self._apply_size()

        # 灯色插值、开合状态机、流光相位统一由 core.ShellState 管，
        # 与设置页预览共用同一份逻辑（2026-11-05 抽离，避免两边行为漂移）。
        self._shell = ShellState("DISCONNECTED")
        self._last_state = ""

        # 珍珠蚌动画（素材驱动）：素材放 exe 同级的 anim/ 目录。
        # 找不到素材时 _shell_anim 为 None，paintEvent 里会退回代码绘制版本。
        try:
            self._shell_anim: ShellAnimator | None = ShellAnimator(_anim_dir())
            if not self._shell_anim.ready:
                _log_exc("anim not ready", RuntimeError(f"素材不完整: {_anim_dir()}"))
                self._shell_anim = None
        except Exception as e:
            _log_exc("anim load failed", e)
            self._shell_anim = None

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
        self._sync_sound_config()
        self._seen_sound_seq = None
        self._last_remote: dict | None = None
        self._pushing = False   # 正在把本机配置回写插件（防重入）
        self._push_attempts = 0  # 本轮回写已重试次数（超上限就放弃，别卡住远端同步）
        self._push_result: bool | None = None  # 工作线程回传结果，由 _tick 在主线程收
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
            self._tray.setToolTip("DSH 珍珠贝悬浮球")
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
        size = int(self.cfg.ball_size or 96)
        size = max(28, min(256, size))
        self.cfg.ball_size = size
        total = int(round(size + self._shadow_pad() * 2))
        self.setFixedSize(total, total)

    @property
    def _size(self) -> int:
        return int(self.cfg.ball_size or 96)

    # 注：旧的 _accent_color() 已于 2026-11-04 移除。
    # 现在描边环、光晕、指示灯统一用「灯的当前插值色 + 当前亮度」，
    # 三处同源，才不会出现「灯闪了但环不闪」的割裂感。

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
        # 灯色插值 / 开合状态机 / 流光相位：全部交给 core.ShellState
        # （与设置页预览共用同一份，改一处两边同步）。
        self._shell.advance(state)

        self._sync_remote_config()
        # 回写插件的结果（工作线程写的）在这里收口，保证在 GUI 线程处理
        if self._push_result is not None:
            ok, self._push_result = self._push_result, None
            self._finish_push(ok)
        self._handle_sound()
        self._refresh_panel_if_needed()
        self._last_state = state
        self.update()

    def _refresh_panel_if_needed(self) -> None:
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
        # 本机还有没推上去的改动：先推本机值，这一轮不要被插件覆盖
        # （否则「改完立刻重启」那一瞬间又会被打回旧值）。
        if self.cfg.push_pending:
            self._push_config()
            return
        if remote == self._last_remote:
            return
        self._last_remote = dict(remote)
        try:
            if self.cfg.apply_remote(remote):
                self._sync_sound_config()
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
        self._sync_sound_config()
        if kind:
            self._sound.play(kind)
        # 顺带弹气泡
        self.show_bubble()

    def _sync_sound_config(self) -> None:
        """把配置里的音效开关/音量/自定义文件喂给播放器。

        2026-11-16：每个事件有独立开关、独立文件、独立音量，
        所以每次播之前都同步一遍（成本就是几个字段赋值）。
        """
        sp = self._sound
        sp.enabled = bool(self.cfg.sound_enabled)
        sp.volume = float(self.cfg.sound_volume or 0.6)
        for kind, file_key, vol_key in (
            ("success", "sound_success_file", "sound_success_volume"),
            ("error", "sound_error_file", "sound_error_volume"),
            ("waiting", "sound_waiting_file", "sound_waiting_volume"),
        ):
            sp.set_file(kind, str(getattr(self.cfg, file_key, "") or ""))
            sp.set_kind_volume(kind, float(getattr(self.cfg, vol_key, 1.0) or 0.0))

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
        """闪烁亮度：直接问 ShellState，保证与预览同源。"""
        return self._shell.alpha(state)

    # ── 绘制 ──
    def paintEvent(self, _ev) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        state = self.client.state if self.cfg.enabled else "IDLE"
        content = float(self._size)          # 球体直径
        # 窗口 = 球体 + 四周均匀留白。球体与所有装饰严格同心，
        # BUG-007 就是「留白只加在左上 + 从边长反推圆心」导致被裁的。
        total = float(self.width())
        pad = (total - content) / 2.0
        cx = cy = total / 2.0
        ball_r = content / 2.0

        ring_w = max(1.6, content * RING_WIDTH_RATIO)
        ring_gap = max(1.5, content * 0.026)

        # 状态色 + 亮度一次算好：光晕、珍珠、进度环三处共用同一份，
        # 这样珍珠变色/闪烁时，光晕和进度环会同步跟着变。
        lamp_alpha = self._lamp_alpha(state)
        lamp_rgb = self._shell.color
        accent = QColor(lamp_rgb[0], lamp_rgb[1], lamp_rgb[2])

        # 球的物理像素直径：珍珠取帧和光晕呼吸相位都用这一个值，保证同频。
        try:
            dpr = float(p.device().devicePixelRatio())
        except Exception:
            dpr = 1.0
        phys = max(1, int(round(content * (dpr if dpr > 0 else 1.0))))

        # 常亮状态（IDLE/SUCCESS 绿、ERROR 红）= 不呼吸；闪烁状态（蓝/橙）= 呼吸。
        # 2026-11-15：珍珠呼吸和外圈光晕必须共用同一条曲线，否则「各闪各的」。
        # 先把珍珠的色/开合喂给播放器，再算光晕 —— 这样光晕和珍珠用的是
        # 同一帧、同一调色板的相位，不会出现「换色那一帧错位」。
        anim = self._shell_anim
        glow_a = lamp_alpha
        disabled = state == "DISCONNECTED"
        if anim is not None and anim.ready:
            anim.set_disabled(disabled)
            pearl_color = accent if self.cfg.show_lamp else QColor(255, 255, 255)
            pearl_alpha = lamp_alpha if self.cfg.show_lamp else 1.0
            anim.set_glow(pearl_color, pearl_alpha)
            anim.set_open(self._shell.open_ratio)
            anim.set_steady(ShellState.is_steady(state))
            if self.cfg.show_lamp:
                # 只影响外圈光晕；珍珠亮度仍走 lamp_alpha（保持 normal/dim 判定）
                glow_a = anim.glow_alpha(lamp_alpha, phys)

        # ── 1) 状态色光晕：中心实、往外渐隐到 100% 透明 ──
        # 半径取到窗口边界，alpha 在边界前已降到 0，不会被窗口切出硬边。
        # 「显示状态光晕」开关关掉时这层不画，但珍珠该亮还是亮（状态还得看得出来）。
        if self.cfg.show_lamp:
            art.draw_glow(p, accent, glow_a, cx, cy, total / 2.0)

        # ── 2) 圆形球体白底（断连时用灰底，见 shell.draw_ball_face）──
        shell.draw_ball_face(p, cx, cy, ball_r, disabled)

        # ── 3) 珍珠蚌：预生成的序列帧（方案 A）──
        # 开合全部离线烘成帧，运行时不拉伸/不重绘珍珠，只按帧贴图。
        if anim is not None and anim.ready:
            # 序列帧内部已经留好 10% 白边，这里直接按球体直径贴图。
            anim.draw(p, cx, cy, content)
        else:
            # 素材缺失时退回代码绘制的贝壳（保证还能看，不至于空白）
            shell.draw_shell(p, cx, cy, ball_r, self._shell.open_ratio, accent, lamp_alpha)

        # 注：断连的「不可用」外观不在这里盖蒙版了 —— 2026-11-16 改成
        # 素材层面去色（shell_anim.set_disabled / _disabled_frame）+ 灰底，
        # 一层遮罩只能压低饱和度，紫壳还是紫的（实测通道差 21）。

        # ── 4) 圆弧式进度环：贴球体圆周，未完成淡、完成深、带流光 ──
        prog = self.client.progress if self.cfg.show_progress else None
        if prog:
            done, total_n = prog
            ratio = (done / total_n) if total_n else 0.0
            arc_r = ball_r + ring_gap + ring_w / 2.0
            art.draw_arc_ring(
                p, ratio, accent, cx, cy, arc_r, ring_w,
                shimmer_phase=self._shell.shimmer_phase,
            )

        # 进度数字徽标已于 2026-11-05 按主人要求移除：
        # 右下角那个 "0/6" 圆徽标和圆球视觉不协调，进度只保留外圈进度环。

    def _shadow_pad(self) -> float:
        """白底到窗口边的留白（像素）。

        **均匀留白**（四边相等），球体严格居中：光晕 / 进度弧 / 蚌
        都以中心为基准对称展开，不会再出现 BUG-007 那种偏移。

        圆形球体比原来的方块省空间（没有四角），留白只需装下：
        1. **圆弧进度环**：球体外侧，半径 = 球半径 + 间距 + 线宽；
        2. **状态色光晕**：球体外那一圈要留可见带宽，
           否则光晕全被球体盖住、只剩 1~2px 边；
        3. 保底 12px，小尺寸别把球憋死。
        """
        size = float(self._size)
        ring_w = max(1.6, size * RING_WIDTH_RATIO)
        ring_gap = max(2.0, size * RING_GAP_RATIO)
        need_ring = ring_gap + ring_w + 2.0
        # 光晕在球体外侧的可见带宽
        glow_band = max(7.0, size * 0.20)
        return max(12.0, need_ring + glow_band)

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

        # ── 开关区 ──
        # 注：2026-11-05 起球体改成珍珠蚌，左上角那颗指示灯已经去掉，
        # 原来的「显示状态指示灯」实际控制的是**球外那圈状态色光晕**，
        # 所以菜单文案跟着改准，配置键仍沿用 show_lamp（保持向后兼容）。
        lamp_act = menu.addAction("显示状态光晕")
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
        # 右键菜单改的开关也算本机改动，同样回写插件
        self._push_config(fresh=True)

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

    # ── 把本机改动写回插件 ──
    def _push_config(self, fresh: bool = False) -> None:
        """本地改完外观立刻 PATCH 回插件，两边保持同一个值。

        2026-11-16 主人报的 bug：桌宠设置里把球径 70 → 65，重启 DSH 之后又变回
        70。根因是**插件每次启动都会把自己的配置推给桌宠**（_sync_remote_config
        → apply_remote），而本地改动只写进了 pet-config.json，从没往上回过。
        这里补上回写通道；失败（插件没在跑）就留 push_pending 标记，
        下次连上时补推，先推本机值再接受插件推送，避免又被覆盖回去。
        """
        if self._pushing:
            return
        if fresh:
            self._push_attempts = 0
        self._pushing = True
        self._push_attempts += 1
        patch = self.cfg.remote_patch()
        if not self.cfg.push_pending:
            # 只在第一次置标记时写盘，重试时不要反复写配置
            self.cfg.push_pending = True
            self.cfg.save(config_path())
        client = self.client

        def run() -> None:
            # 注意：这里在子线程里，**不能**碰 Qt（QTimer.singleShot 在无事件循环的
            # 线程里不会触发，2026-11-16 实测 pending 一直清不掉）。
            # 只把结果写进普通属性，交回主线程的 _tick 收。
            self._push_result = client.push_config(patch, timeout=1.2)

        threading.Thread(target=run, name="push-config", daemon=True).start()

    def _finish_push(self, ok: bool) -> None:
        self._pushing = False
        if ok:
            self._push_attempts = 0
            if self.cfg.push_pending:
                self.cfg.push_pending = False
                self.cfg.save(config_path())
            return
        # 连续失败（插件没跑 / 值被拒）就放弃这一轮，清标记让远端配置能正常下发；
        # 否则会一直卡在「等本机推送」，连网页端改开关都不生效了。
        if self._push_attempts >= 6:
            self._push_attempts = 0
            if self.cfg.push_pending:
                self.cfg.push_pending = False
                self.cfg.save(config_path())
                _log_exc("push config gave up", RuntimeError("回写插件连续失败 6 次"))

    def _apply_config(self) -> None:
        """设置保存后立即生效，不需要重启。"""
        self._sync_sound_config()
        self._apply_size()
        self._snap_back_into_screen()
        # 尺寸变了：面板/气泡要跟着重排
        self._sync_floating_windows()
        self.update()
        # 关键：把这次改动同步给插件，否则下次启动会被插件里的旧值覆盖
        self._push_config(fresh=True)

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
