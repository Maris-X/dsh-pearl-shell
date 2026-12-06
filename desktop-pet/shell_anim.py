# -*- coding: utf-8 -*-
"""像素贝壳序列帧播放器（2026-11-05，方案 A）。

不再在运行时对平面图做拉伸/压扁/旋转，也不再逐帧重绘珍珠：
  - make_sequence.py 离线生成 9 帧开合序列；
  - 运行时只按帧号贴图，12fps 推进，像素画不会被实时插值糊掉；
  - 每套调色板（白/蓝/绿/橙/红 × 正常/闪烁暗）都是完整帧，
    珍珠颜色来自原素材的亮度映射，不额外画圆、不盖光晕；
  - 画面四周留 10% 白边（素材占 80%），解决图案贴边问题。

素材布局：
  anim/frames/{palette}_{normal|dim}/00.png ... 24.png
  anim/frames/meta.json

高于 8bit 的素材（16bit PNG）会在载入时就地降位到 8bit，降位时加有序抖色
（Bayer 4x4）把渐变台阶打散，避免大面积柔和高光出现色带。抖色只在载入时
做一次，绘制路径保持纯贴图，不额外增加每帧开销。
"""
from __future__ import annotations

import json
import math
import os
import random
import time
from collections import OrderedDict

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter

import art

# 4x4 Bayer 抖动矩阵：载入高精度素材时用来打散 8bit 渐变台阶
_BAYER4 = (
    (0, 8, 2, 10),
    (12, 4, 14, 6),
    (3, 11, 1, 9),
    (15, 7, 13, 5),
)


def _dither_scale(amp: float = 1.0) -> list[float]:
    """预计算 4x4 抖色偏移表（单位：8bit 色阶）。"""
    return [((v + 0.5) / 16.0 - 0.5) * amp for row in _BAYER4 for v in row]


def _image_is_hidpi(img: QImage) -> bool:
    """判断 Qt 载入的图是否保留了高于 8bit 的精度。"""
    return img.format() in (
        QImage.Format.Format_RGBA64,
        QImage.Format.Format_RGBA64_Premultiplied,
        QImage.Format.Format_RGBX64,
        QImage.Format.Format_Grayscale16,
        QImage.Format.Format_RGBA16FPx4,
        QImage.Format.Format_RGBA16FPx4_Premultiplied,
        QImage.Format.Format_RGBX16FPx4,
    )


def _scale_on_64(img: QImage, px: int) -> QImage:
    """在 16bit 画布上缩放，保住高精度，供后续抖色降位使用。"""
    c = QImage(px, px, QImage.Format.Format_RGBA64_Premultiplied)
    c.fill(Qt.GlobalColor.transparent)
    p = QPainter(c)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.drawImage(
        QRectF(0, 0, px, px),
        img,
        QRectF(0, 0, img.width(), img.height()),
    )
    p.end()
    return c


def _hidpi_to_argb32(img: QImage, amp: float = 1.0) -> QImage:
    """把 16bit 图降位到 ARGB32_Premultiplied，途中加抖色。

    RGBA64 内存布局（小端）：R0 R1 G0 G1 B0 B1 A0 A1，每通道 16bit。
    抖色加在"降位深"这一步，把相邻 8bit 色阶之间要形成的平台阶打散成
    极细微的噪点，视觉上恢复成连续渐变。
    """
    w, h = img.width(), img.height()
    src = img
    if src.format() not in (QImage.Format.Format_RGBA64_Premultiplied,
                            QImage.Format.Format_RGBA64):
        src = src.convertToFormat(QImage.Format.Format_RGBA64_Premultiplied)
    elif src.format() == QImage.Format.Format_RGBA64:
        src = src.convertToFormat(QImage.Format.Format_RGBA64_Premultiplied)

    raw = bytes(src.constBits())
    stride = src.bytesPerLine()
    table = _dither_scale(amp)

    out = bytearray(w * h * 4)
    for y in range(h):
        rowbase = y * stride
        orow = y * w * 4
        brow = (y & 3) * 4
        for x in range(w):
            o = rowbase + x * 8
            a16 = raw[o + 6] | (raw[o + 7] << 8)
            if a16 == 0:
                continue                      # 全透明：保持 0
            r16 = raw[o] | (raw[o + 1] << 8)
            g16 = raw[o + 2] | (raw[o + 3] << 8)
            b16 = raw[o + 4] | (raw[o + 5] << 8)

            d = table[brow + (x & 3)]
            r = int(r16 * 255.0 / 65535.0 + d + 0.5)
            g = int(g16 * 255.0 / 65535.0 + d + 0.5)
            b = int(b16 * 255.0 / 65535.0 + d + 0.5)
            a = int(a16 * 255.0 / 65535.0 + 0.5)
            q = orow + x * 4
            # ARGB32 小端：B G R A
            out[q] = 0 if b < 0 else (255 if b > 255 else b)
            out[q + 1] = 0 if g < 0 else (255 if g > 255 else g)
            out[q + 2] = 0 if r < 0 else (255 if r > 255 else r)
            out[q + 3] = 0 if a < 0 else (255 if a > 255 else a)

    return QImage(bytes(out), w, h, QImage.Format.Format_ARGB32_Premultiplied).copy()

def _dither_amp_for(px: int) -> float:
    """按目标像素数选抖色强度。

    实测：大尺寸上抖色能明显打散渐变台阶；但显示尺寸很小时，抖色本身
    会变成可见的颗粒噪点，反而更脏。所以小尺寸不抖，只靠 16bit 缩放
    的精度优势就够（70px 下最长色带从 6 降到 5，96px 下从 12 降到 7）。
    """
    if px >= 192:
        return 1.0
    if px >= 128:
        return 0.7
    return 0.0


# ── 高清素材（anim_hd）──────────────────────────────────────────────────
# 由 _gen_hd_frames.py 离线预生成：Mitchell-Netravali 降采样 + 局部对比增强，
# 已经按「球体真实物理像素」尺寸出好 8bit PNG，运行时**不需要再做任何缩放**。
#
# 为什么离线而不是运行时算：
#   打包环境（PyInstaller）里没有 numpy，运行时做卷积只能纯 Python 逐像素，
#   实测 105x105 单帧约 0.5s，25 帧首帧会明显卡顿；而帧序列是静态素材，
#   同样的输入永远得到同样的输出，没有任何理由每次启动重算。
_HD_SIZES = (105, 144, 180, 240, 384)


def _pick_hd_size(phys_px: int, sizes=None) -> int:
    """选最接近且不小于目标物理像素的已生成尺寸（放大不如缩小清晰）。"""
    pool = tuple(sizes) if sizes else _HD_SIZES
    for s in pool:
        if s >= phys_px:
            return s
    return pool[-1]


# 预生成帧最多允许放大这么多倍来凑目标尺寸。
# 超过就宁可回退到 16bit 原始素材链路：105px 帧放到 384px 是 3.66x，
# 放大后的糊度还不如直接拿 384 源帧 1:1 绘制。
_HD_MAX_UPSCALE = 1.67


# ── 呼吸辉光层（anim/breath）─────────────────────────────────────────────
# v18 珍珠状态辉光：40 帧独立呼吸循环（暖白 -> 状态色 -> 暖白），全开态播放。
#
# 为什么单独一层而不是烘进开合序列：
#   开合序列 25 帧 @12fps 一轮 2 秒，呼吸周期会被锁死在这个长度；
#   拆成独立层后，呼吸周期的快慢可以随时改，不用重渲素材。
_BREATH_FADE_S = 0.45      # 从静态全开帧淡入呼吸循环的过渡时长
_BREATH_PERIOD_S = 2.6     # 一轮呼吸的秒数（素材 40 帧 @20fps = 2.0s，这里放慢到 2.6s 更「悠悠」）

# 素材里辉光 level 的下限（v18 的 BREATH_FLOOR=0.19）：
# 谷值不是全黑，还留 19% 亮度，否则像灯坏了在闪。
_BREATH_FLOOR = 0.19
# 「常亮状态」（LAMP_RULES 里 period=0 的状态，如 IDLE/SUCCESS 绿、ERROR 红）
# 不呼吸，运行时直接用 A 层开合帧的固定辉光。
#
# 这个值 **不改运行时行为**，它是交给设计组重渲绿色 A 层时的目标辉光强度：
# 0.78 ≈ 峰值(1.0)与谷值(0.19)之间约 70% 的位置。
# 参考：绿色珍珠纯度（G-(R+B)/2）峰值 19.8、谷值 -33.3，
#       落在 level 0.78 那帧约 1.6，level 0.83 那帧约 5.4。
_BREATH_STEADY_LEVEL = 0.78
# 呼吸时外圈光晕的亮度区间（跟着珍珠同一条曲线）。
# 谷值别压到 0：光晕整个消失会显得球在闪断，留 0.35 还有一圈淡光。
_BREATH_GLOW_MIN = 0.35
_BREATH_GLOW_MAX = 1.0


# ── 随机星辉（运行时用 QPainter 画，不占素材）──────────────────────────
# 需求：星辉随机出现在画面内某处，从无到有（浅→深→浅），只在呼吸时出现。
#
# 为什么用 sprite 而不是每帧算高斯：
#   打包环境没有 numpy，逐像素算柔光太慢。预烘焙一张 48x48 的星辉贴图，
#   运行时只需 drawImage 缩放 + setOpacity，纯合成，开销可忽略。
#
# 为什么生命周期独立于呼吸帧：
#   呼吸帧是固定 40 帧循环，如果星辉绑在帧上，位置就固定了（那还是"不随机"）。
#   这里用真实时间驱动，每颗星有自己的出生/消亡时刻，播多久都不会重复。
_SPARKLE_MAX_ACTIVE = 7        # 同时最多几颗（主人要求"数量稍微多一点"）
_SPARKLE_SPAWN_S = 0.26        # 平均多久冒一颗
_SPARKLE_LIFE = (0.85, 1.75)   # 单颗寿命范围（秒）
# sprite 缩放半径（物理像素，105px 口径），每颗在区间内随机。
# 注意 sprite 是 48x48，实际亮核只占中间部分，所以画出来要比"想要的星点"大几倍。
# 主人反馈上一版（4.0~7.0）偏大，这里整体收一档：上限 6.0 -> 5.0。
_SPARKLE_RADIUS = (2.4, 5.4)
_SPARKLE_PEAK = (0.75, 1.0)    # 峰值不透明度
# 可出现区域（相对画面比例）：贝壳上瓣内腔。
# 实测贝壳本体 bbox 在 105px 画布上约 (22,21)-(82,83)，珍珠在中心偏下。
# 若范围放宽到 (0.18,0.40,0.82,0.86)，星辉会飘到贝壳外的白底上，看起来像脏点，
# 所以这里只取上瓣内腔：x 0.27~0.74、y 0.25~0.55，避开珍珠与贝壳边缘。
_SPARKLE_REGION = (0.27, 0.25, 0.74, 0.55)
# 呼吸强度低于这个值时不再生成新星：没在呼吸就不该冒星
_SPARKLE_MIN_BREATH = 0.35


class _Sparkle:
    """一颗星辉。level() 走 sin 半波：0 → 1 → 0，即「由浅到深再到浅」。"""

    __slots__ = ("x", "y", "r", "life", "age", "peak")

    def __init__(self, x, y, r, life, peak):
        self.x, self.y, self.r = x, y, r
        self.life, self.age, self.peak = life, 0.0, peak

    def level(self) -> float:
        if self.age <= 0.0 or self.age >= self.life:
            return 0.0
        return math.sin(math.pi * self.age / self.life) * self.peak

    def alive(self) -> bool:
        return self.age < self.life


class _SparkleField:
    """管理一批星辉的出生与消亡。所有坐标用 0..1 归一化，绘制时再乘尺寸。"""

    def __init__(self, seed: int | None = None) -> None:
        self._rng = random.Random(seed if seed is not None else random.randrange(1 << 30))
        self._items: list[_Sparkle] = []
        self._acc = 0.0
        self._last = time.monotonic()

    def reset(self) -> None:
        self._items.clear()
        self._acc = 0.0
        self._last = time.monotonic()

    def advance(self, breath_level: float) -> None:
        now = time.monotonic()
        dt = max(0.0, min(0.25, now - self._last))   # 卡顿时别让星辉瞬移
        self._last = now

        for s in self._items:
            s.age += dt
        self._items = [s for s in self._items if s.alive()]

        # 只在呼吸够强时补充新星
        if breath_level < _SPARKLE_MIN_BREATH:
            return
        self._acc += dt
        if self._acc < _SPARKLE_SPAWN_S:
            return
        self._acc = 0.0
        if len(self._items) >= _SPARKLE_MAX_ACTIVE:
            return

        x0, y0, x1, y1 = _SPARKLE_REGION
        self._items.append(_Sparkle(
            x=self._rng.uniform(x0, x1),
            y=self._rng.uniform(y0, y1),
            r=self._rng.uniform(*_SPARKLE_RADIUS),
            life=self._rng.uniform(*_SPARKLE_LIFE),
            peak=self._rng.uniform(*_SPARKLE_PEAK),
        ))

    def draw(self, p: "QPainter", sprite, cx: float, cy: float, size: float) -> None:
        """在 (cx,cy) 为中心、边长 size 的方框内绘制星辉。坐标是逻辑像素。"""
        if sprite is None or not self._items:
            return
        x0, y0 = cx - size / 2.0, cy - size / 2.0
        p.save()
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
        for s in self._items:
            lv = s.level()
            if lv <= 0.01:
                continue
            px = x0 + s.x * size
            py = y0 + s.y * size
            half = s.r
            p.setOpacity(min(1.0, lv))
            p.drawImage(
                QRectF(px - half, py - half, half * 2.0, half * 2.0),
                sprite,
                QRectF(0, 0, sprite.width(), sprite.height()),
            )
        p.setOpacity(1.0)
        p.restore()


PALETTES = {
    "white": (255, 255, 255),
    "blue": (59, 155, 240),
    "green": (52, 190, 120),
    "orange": (235, 145, 40),
    "red": (230, 70, 70),
}


def _nearest_palette(color: QColor) -> str:
    """按灯色挑一套调色板；「不是状态色」的低饱和色一律走白珍珠。

    2026-11-16 修 P0：断连态旧色灰蓝 (138,153,173) 的通道差是 35，
    过不了 `max-min<18` 的判白线，于是被归到 *blue* —— 断连时珍珠发蓝光，
    看着像在干活。这里补一条饱和度判据：HSV 的 S（(max-min)/max）低于 0.35
    就不当状态色，灰、白、黑灰都落在这里，直接返回 white。
    真状态色的 S 都远高于这条线：蓝 0.75、绿 0.73、橙 0.83、红 0.70，不会误伤。
    """
    r, g, b = color.red(), color.green(), color.blue()
    hi = max(r, g, b)
    lo = min(r, g, b)
    if hi - lo < 18:
        return "white"
    # 饱和度（HSV 里的 S）低于 0.35 就不是状态色：灰、白、黑灰、旧断连灰蓝
    # （138,153,173 的 S 只有 0.20）都按白珍珠走。
    if hi > 0 and (hi - lo) / float(hi) < 0.35:
        return "white"
    best, dist = "blue", 1 << 60
    for name, (pr, pg, pb) in PALETTES.items():
        if name == "white":
            continue
        d = (r - pr) ** 2 + (g - pg) ** 2 + (b - pb) ** 2
        if d < dist:
            best, dist = name, d
    return best


# ── 断连（DISCONNECTED）的「不可用」外观 ────────────────────────────────
# 2026-11-16 主人要求：断连时按「白色空闲态」显示，但整颗球调暗调灰，
# 像不可用的按钮；外圈阴影也变黑灰（那个由 core.LAMP_RULES 的黑灰色
# 走 art.draw_glow 直接得到，这里只管球体本身）。
#
# 为什么要逐像素重映射、不能只盖一层半透明灰：
#   白珍珠这套素材的蚌壳本身是**淡紫罗兰**的，盖灰只能把紫降一点饱和度，
#   实测球面平均通道差还有 21，看着仍是「暗紫色」而不是灰。
#   所以直接算亮度重映射（映射表见 art.disabled_gray），RGB 取同一个值 → 真去色。


def _disabled_frame(img: QImage) -> QImage:
    """把一帧转成「不可用」的灰阶：去色 + 压暗 + 收对比。

    直接操作 ARGB32 字节，打包环境没有 numpy 也能跑。
    只改 RGB，alpha 一律保留 —— 轮廓和抗锯齿原样，不会啃掉边缘。
    """
    src = img.convertToFormat(QImage.Format.Format_ARGB32)   # 直通 alpha
    w, h = src.width(), src.height()
    stride = src.bytesPerLine()
    data = bytearray(src.constBits())
    for y in range(h):
        base = y * stride
        for x in range(w):
            i = base + x * 4                      # 内存里是 B,G,R,A
            b = data[i]
            g = data[i + 1]
            r = data[i + 2]
            lum = (r * 77 + g * 150 + b * 29) >> 8
            v = art.disabled_gray(lum)
            data[i] = v
            data[i + 1] = v
            data[i + 2] = v
    out = QImage(bytes(data), w, h, stride, QImage.Format.Format_ARGB32)
    return out.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)


class ShellAnimator:
    """按 open_ratio 播放预生成的开合序列帧。素材缺失时 ready=False。"""
    def __init__(self, anim_dir: str) -> None:
        self.dir = anim_dir
        self.frames_dir = os.path.join(anim_dir, "frames")
        # 高清素材目录：anim/hd/{size}/{palette}_{variant}/NN.png
        # 存在时优先使用（已按物理像素预生成，运行时零缩放）。
        self.hd_dir = os.path.join(anim_dir, "hd")
        # 呼吸辉光层：anim/breath/{size}/{palette}_{variant}/NN.png（帧数独立于开合序列）
        self.breath_dir = os.path.join(anim_dir, "breath")
        self.count = 0
        self.fps = 12
        self._meta: dict = {}
        self._cache: OrderedDict[tuple[str, str], list[QImage]] = OrderedDict()
        self._frames: list[QImage] | None = None
        self._loaded_key: tuple[str, str] | None = None
        self._palette = "white"
        self._variant = "normal"
        self._glow = QColor(0x3B, 0x9B, 0xF0)
        self._glow_alpha = 1.0
        self._open = 0.0
        self._idx = 0
        self._started = False
        self._last_step = 0.0
        self._load_meta()
        self._hd_sizes = self._scan_hd_sizes()
        # 呼吸层状态
        self._breath_sizes = self._scan_size_dirs(self.breath_dir)
        self._breath_cache: dict[tuple[str, str, int], list[QImage] | None] = {}
        self._breath_frames: list[QImage] | None = None
        self._breath_key: tuple[str, str, int] | None = None
        self._breath_enter_at: float | None = None
        self._breath_idx = 0
        # 常亮 / 闪烁（由调用方按当前状态设置）；辉光计划缓存
        self._steady = False
        self._plan_mode = "none"
        self._plan_level = 0.0
        self._plan_at: float | None = None
        self._plan_phys = 0
        self._plan_steady: bool | None = None
        # 随机星辉：sprite 目录 + 每色缓存 + 星辉场
        self.sparkle_dir = os.path.join(anim_dir, "sparkle")
        self._sparkle_cache: dict[str, QImage | None] = {}
        self._sparkles = _SparkleField()
        # 断连「不可用」外观：灰阶帧缓存（按 palette/variant/phys/帧号索引）
        self._disabled = False
        self._gray_cache: dict[tuple, QImage] = {}
        # 逐帧「重心对齐」偏移缓存（2026-12-06）：key=(模式,palette,variant,phys,帧号)
        self._offset_cache: dict[tuple, tuple[float, float]] = {}

    @staticmethod
    def _scan_size_dirs(root: str) -> list[int]:
        """扫描 root 下「纯数字且含子目录」的尺寸目录（升序）。"""
        try:
            if not os.path.isdir(root):
                return []
            sizes = []
            for name in os.listdir(root):
                if name.isdigit():
                    sub = os.path.join(root, name)
                    if os.path.isdir(sub) and any(
                            os.path.isdir(os.path.join(sub, d)) for d in os.listdir(sub)):
                        sizes.append(int(name))
            return sorted(sizes)
        except Exception:
            return []

    def _scan_hd_sizes(self) -> list[int]:
        """扫描 anim/hd 下已生成的尺寸目录（升序）。空列表表示没有高清素材。"""
        return self._scan_size_dirs(self.hd_dir)

    @property
    def hd_ready(self) -> bool:
        return bool(self._hd_sizes)

    @property
    def breath_ready(self) -> bool:
        return bool(self._breath_sizes)

    def _sparkle_sprite(self, palette: str) -> QImage | None:
        """按调色板取星辉 sprite（每色带淡淡的状态色）。

        找不到对应色时依次回退 blue、white，最后返回 None（不画星辉）。
        """
        if palette in self._sparkle_cache:
            return self._sparkle_cache[palette]
        img = None
        for name in (palette, "blue", "white"):
            p = os.path.join(self.sparkle_dir, "sparkle_%s.png" % name)
            if os.path.isfile(p):
                cand = QImage(p)
                if not cand.isNull():
                    img = cand.convertToFormat(
                        QImage.Format.Format_ARGB32_Premultiplied)
                    break
        self._sparkle_cache[palette] = img
        return img

    def _load_meta(self) -> None:
        path = os.path.join(self.frames_dir, "meta.json")
        if not os.path.isfile(path):
            return
        try:
            with open(path, encoding="utf-8") as fh:
                self._meta = json.load(fh)
            self.count = int(self._meta.get("count", 0))
            self.fps = max(1, int(self._meta.get("fps", 12)))
        except Exception:
            self.count = 0

    @property
    def ready(self) -> bool:
        return self.count > 0 and os.path.isdir(self.frames_dir)

    # ── 状态 ──
    def set_open(self, ratio: float) -> None:
        self._open = max(0.0, min(1.0, float(ratio)))
        target = self._target_index()
        if not self._started:
            # 首次 set_open 直接落到当前目标：启动时已经是打开态就别补播
            # 一整段开合；之后的 0↔1 变化才走动画。
            self._idx = target
            self._started = True

    @property
    def open_ratio(self) -> float:
        return self._open

    def set_glow(self, color: QColor, alpha: float) -> None:
        """设置珍珠状态色与闪烁亮度；接口名保留。"""
        self._glow = QColor(color)
        self._glow_alpha = max(0.0, min(1.0, float(alpha)))
        if self._disabled:
            # 断连：永远用白色空闲态那套素材，再走灰阶（见 _disabled_frame）
            palette, variant = "white", "normal"
        else:
            palette = _nearest_palette(self._glow)
            variant = "normal" if self._glow_alpha >= 0.62 else "dim"
        if (palette, variant) != (self._palette, self._variant):
            self._palette, self._variant = palette, variant
            self._frames = None

    def set_disabled(self, flag: bool) -> None:
        """断连「不可用」外观开关：按白色空闲态显示，整颗球去色压暗。

        与 set_steady 一样，由调用方按当前状态告诉播放器——
        状态语义留在 core.LAMP_RULES，绘制代码不自己猜。
        """
        flag = bool(flag)
        if flag == self._disabled:
            return
        self._disabled = flag
        self._gray_cache.clear()
        if flag and (self._palette, self._variant) != ("white", "normal"):
            self._palette, self._variant = "white", "normal"
            self._frames = None

    def _target_index(self) -> int:
        return max(0, min(self.count - 1, int(round(self._open * (self.count - 1)))))

    # ── 素材 ──
    def _load_hd_set(self, palette: str, variant: str, phys: int) -> list[QImage] | None:
        """从 anim/hd/{size}/{palette}_{variant}/ 载入已预生成的高清帧。

        这些帧已经是 8bit、已经按物理像素尺寸出好，**不需要任何缩放**，
        直接读入即可绘制。找不到对应尺寸时返回 None，由调用方回退。
        """
        if not self._hd_sizes:
            return None
        size = _pick_hd_size(phys, self._hd_sizes)
        # 目标尺寸远大于已有预生成尺寸时，放大还不如走 16bit 源素材链路清晰，
        # 直接放弃高清路径（返回 None 让调用方回退）。
        if size * _HD_MAX_UPSCALE < phys:
            return None
        base = os.path.join(self.hd_dir, str(size))
        folder = os.path.join(base, "%s_%s" % (palette, variant))
        if not os.path.isdir(folder):
            return None
        images: list[QImage] = []
        for i in range(self.count):
            img = QImage(os.path.join(folder, "%02d.png" % i))
            if img.isNull():
                return None
            if img.format() != QImage.Format.Format_ARGB32_Premultiplied:
                img = img.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
            images.append(img)
        return images or None

    def _load_breath_set(self, palette: str, variant: str, phys: int) -> list[QImage] | None:
        """载入呼吸辉光层。帧数由目录内实际文件数决定（v18 蓝色是 40 帧），
        与开合序列的 self.count（25）无关，所以单独一套加载逻辑。"""
        if not self._breath_sizes:
            return None
        key = (palette, variant, phys)
        if key in self._breath_cache:
            return self._breath_cache[key]
        size = _pick_hd_size(phys, self._breath_sizes)
        folder = os.path.join(self.breath_dir, str(size), "%s_%s" % (palette, variant))
        if not os.path.isdir(folder):
            self._breath_cache[key] = None
            return None
        names = sorted(f for f in os.listdir(folder)
                       if f.endswith(".png") and f[:-4].isdigit())
        if not names:
            self._breath_cache[key] = None
            return None
        images: list[QImage] = []
        for name in names:
            img = QImage(os.path.join(folder, name))
            if img.isNull():
                self._breath_cache[key] = None
                return None
            if img.format() != QImage.Format.Format_ARGB32_Premultiplied:
                img = img.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
            images.append(img)
        self._breath_cache[key] = images
        return images

    def _load_set(self, palette: str, variant: str, px: int) -> list[QImage] | None:
        """载入一套帧，直接产出 px 见方的 8bit 帧。

        优先级：
          1. anim/hd 预生成高清素材（已按物理像素出好，零缩放）
          2. 旧链路：高精度素材走「16bit 画布缩放 -> 抖色降位」
        """
        key = (palette, variant, px)
        if key in self._cache:
            self._cache.move_to_end(key)
            return self._cache[key]

        images = self._load_hd_set(palette, variant, px)
        if images is not None:
            self._cache[key] = images
            while len(self._cache) > 4:
                self._cache.popitem(last=False)
            return images

        folder = os.path.join(self.frames_dir, f"{palette}_{variant}")
        amp = _dither_amp_for(px)
        images: list[QImage] = []
        for i in range(self.count):
            path = os.path.join(folder, f"{i:02d}.png")
            img = QImage(path)
            if img.isNull():
                images = []
                break
            if _image_is_hidpi(img):
                scaled = _scale_on_64(img, px)
                if amp > 0.0:
                    images.append(_hidpi_to_argb32(scaled, amp))
                else:
                    # 小尺寸不抖色：让 Qt 平滑降位，避免颗粒噪点
                    images.append(scaled.convertToFormat(
                        QImage.Format.Format_ARGB32_Premultiplied))
            else:
                img = img.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
                if img.width() != px or img.height() != px:
                    img = img.scaled(
                        px, px,
                        Qt.AspectRatioMode.IgnoreAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                images.append(img)
        if not images:
            return None
        self._cache[key] = images
        while len(self._cache) > 4:
            self._cache.popitem(last=False)
        return images

    def _ensure_frames(self, px: int) -> list[QImage] | None:
        key = (self._palette, self._variant, px)
        if self._frames is not None and self._loaded_key == key:
            return self._frames
        frames = self._load_set(self._palette, self._variant, px)
        if frames is None and (self._palette, self._variant) != ("white", "normal"):
            # 调色板缺失时退回白珍珠，保证还能显示
            frames = self._load_set("white", "normal", px)
        self._frames = frames
        self._loaded_key = key if frames is not None else None
        return frames

    def _breath_frames_for(self, phys: int) -> list[QImage] | None:
        """载入（并缓存）当前调色板的呼吸帧；没有呼吸素材时返回 None。"""
        if not self._breath_sizes:
            return None
        key = (self._palette, phys)
        if self._breath_key != key:
            self._breath_frames = self._load_breath_set(self._palette, "normal", phys)
            self._breath_key = key
            self._breath_enter_at = None
        return self._breath_frames

    def _breath_frame(self, phys: int) -> QImage | None:
        """取当前应显示的呼吸辉光帧；没有呼吸素材时返回 None。

        进入时机：只在**完全张开**（open_ratio >= 0.999）时接上呼吸层。
        起始帧取曲线的峰值帧（n//2），因为 A 层最后一帧是「固定峰值辉光」，
        两者亮度一致 → 切换时不会跳变；之后按时间往下走，回到峰值即完成一轮。

        忽略 normal/dim 变体：呼吸是连续效果，若跟着 lamp 闪烁在
        normal/dim 之间来回切，会像卡帧。呼吸层始终用 normal 帧。
        """
        frames = self._breath_frames_for(phys)
        if not frames:
            return None
        n = len(frames)
        now = time.monotonic()
        if self._breath_enter_at is None:
            self._breath_enter_at = now
        peak = n // 2
        fps = n / _BREATH_PERIOD_S
        step = int((now - self._breath_enter_at) * fps)
        return frames[(peak + step) % n]

    def _breath_level(self) -> float:
        """当前呼吸强度 0..1（与素材同一条 cos 曲线），供星辉与外圈光晕使用。

        注意相位：接入点是峰值帧（素材第 n/2 帧），对应曲线 u=0.5，
        所以这里要在时间推出来的 u 上加 0.5，否则星辉和实际亮度对不上。
        """
        if self._breath_enter_at is None:
            return 0.0
        u = ((time.monotonic() - self._breath_enter_at) / _BREATH_PERIOD_S
             + 0.5) % 1.0
        return 0.5 * (1.0 - math.cos(2.0 * math.pi * u))

    # ── 辉光计划：外圈光晕与珍珠共用同一份亮度 ──
    def set_steady(self, steady: bool) -> None:
        """告诉播放器「当前状态是常亮还是闪烁」（由 core.ShellState.is_steady 判定）。

        常亮 → 珍珠固定一档亮度，不呼吸；
        闪烁 → 珍珠呼吸，外圈光晕跟着同一相位摆动。
        """
        self._steady = bool(steady)

    def _update_breath_plan(self, phys: int) -> None:
        """算出本帧「该用哪种辉光」，同一帧内重复调用复用缓存。

        pet.py 的绘制顺序是「先画外圈光晕、再画珍珠」，两边都要用同一个亮度，
        所以这里把结果缓存下来；4ms 内重复调用直接返回，不会把呼吸相位推快。
        """
        now = time.monotonic()
        if (self._plan_at is not None and now - self._plan_at < 0.004
                and self._plan_phys == phys and self._plan_steady == self._steady):
            return
        self._plan_at = now
        self._plan_phys = phys
        self._plan_steady = self._steady

        mode, level = "none", 0.0
        # 常亮状态（IDLE/SUCCESS 绿、ERROR 红）不呼吸：直接用 A 层开合帧。
        #
        # 为什么不在运行时调暗成「峰谷之间 70%」：
        #   A 层是「固定强度辉光」的静态层，要它变淡就重渲素材 —— 交给设计组做
        #   （绿色 A 层按 _BREATH_STEADY_LEVEL 重渲）。运行时再叠一层调暗，
        #   重渲交付后会变成「双重调暗」，反而更糊。
        #   这条边界也让代码保持最小改动：不为了绕过一个素材问题加补偿逻辑。
        if self._open >= 0.999 and self._glow_alpha > 0.0 and self._breath_sizes:
            if not self._steady and self._breath_frames_for(phys):
                mode = "breath"
                # 刚进入呼吸时先把相位起跑点定在这一刻（_breath_level 会算出
                # u=0.5 即峰值），这样「光晕」和「珍珠」从同一帧、同一亮度开始，
                # 不会出现第一帧珍珠在峰值、光晕还在谷值的错位。
                if self._breath_enter_at is None:
                    self._breath_enter_at = now
                level = self._breath_level()
        if mode == "none":
            # 离开全开态 / 常亮状态 → 重置呼吸相位，下次进入重新从峰值接入
            self._breath_enter_at = None
        self._plan_mode = mode
        self._plan_level = level

    def glow_alpha(self, base_alpha: float, phys: int) -> float:
        """外圈光晕该用多大亮度：呼吸时跟着珍珠的相位，其它情况沿用原值。

        参数：
          base_alpha - 原本由 lamp 闪烁算出来的亮度；
          phys       - 球的物理像素直径（与珍珠取帧用的是同一个值）。

        呼吸时不再「各闪各的」，改成和珍珠同一条曲线
        （谷值 _BREATH_GLOW_MIN → 峰值 _BREATH_GLOW_MAX）。
        pet.py 的绘制顺序是「先画外圈光晕、再画珍珠」，所以这里要先算好，
        结果缓存进 _plan_*，紧接着 draw() 复用同一份，不会把相位推快。
        """
        self._update_breath_plan(phys)
        if self._plan_mode != "breath":
            return base_alpha
        a = _BREATH_GLOW_MIN + (_BREATH_GLOW_MAX - _BREATH_GLOW_MIN) * self._plan_level
        return max(0.0, min(1.0, a))

    # ── 居中补偿（2026-12-06）───────────────────────────────────────────
    def _frame_offset(self, key: tuple, idx: int, frame: QImage) -> tuple[float, float]:
        """算这一帧要让「重心」落到画面正中的偏移（单位：帧像素）。

        主人反馈：壳体合上时图案偏上、不在球心。
        实测（105px 白珍珠）：闭合帧 alpha 质心 y=39.4，画布中心 52.5，
        **高了 13.1px**；全开帧 52.0 本来就居中。根因是素材渲染机位按
        「全开态」auto_frame 锁死，闭壳时蚌体整体上移，机位却没跟着调。

        做法：不重渲素材，逐帧量出 alpha 质心、补一个平移量，
        动画过程中重心始终钉在中心（25 帧从 +12.6 平滑收到 0）。
        每帧只算一次，结果按 (模式/palette/variant/phys/帧号) 缓存。
        """
        ck = (key, idx)
        hit = self._offset_cache.get(ck)
        if hit is not None:
            return hit
        try:
            img = frame.convertToFormat(QImage.Format.Format_ARGB32)
            w, h = img.width(), img.height()
            stride = img.bytesPerLine()
            data = bytes(img.constBits())
            # 采样步长 2：质心精度 ±0.1px，成本降到 1/4
            sx = sy = sw = 0.0
            for y in range(0, h, 2):
                base = y * stride
                for x in range(0, w, 2):
                    a = data[base + x * 4 + 3]      # ARGB32 内存序 B,G,R,A
                    if a > 8:
                        sx += x * a
                        sy += y * a
                        sw += a
            if sw <= 0:
                off = (0.0, 0.0)
            else:
                off = ((w - 1) / 2.0 - sx / sw, (h - 1) / 2.0 - sy / sw)
        except Exception:
            off = (0.0, 0.0)
        if len(self._offset_cache) > 512:
            self._offset_cache.clear()
        self._offset_cache[ck] = off
        return off

    # ── 播放 ──
    def draw(self, p: QPainter, cx: float, cy: float, size: float) -> None:
        """在 (cx, cy) 处画一个直径约 size 的球面图案（size 为**逻辑像素**）。

        关键（2026-11-11 修复块状锯齿）：
          窗口在 1.5x DPI 屏幕上会被 Qt 放大 1.5 倍。旧代码按逻辑像素 size
          取帧（如 70px），再由 Qt 最近邻拉到 105 物理像素 → 每个逻辑像素
          变成 2~3 个物理像素的色块，肉眼就是硬锯齿。
          现在按**物理像素**（size * devicePixelRatio）取帧并开启平滑绘制，
          帧与屏幕像素 1:1，不再有任何额外重采样。

        高清素材（anim/hd/{size}/...）已按物理像素离线预生成，
        运行时直接贴图，不做缩放。
        """
        if not self.ready:
            return
        size = float(max(1.0, size))

        dpr = 1.0
        try:
            dpr = float(p.device().devicePixelRatio())
        except Exception:
            dpr = 1.0
        if dpr <= 0.0:
            dpr = 1.0
        phys = int(round(size * dpr))
        phys = max(1, min(2048, phys))

        target = self._target_index()
        if target != self._idx:
            now = time.monotonic()
            if now - self._last_step >= 1.0 / self.fps:
                self._idx += 1 if target > self._idx else -1
                self._last_step = now

        frames = self._ensure_frames(phys)
        if not frames:
            return
        frame = frames[max(0, min(len(frames) - 1, self._idx))]

        # 辉光编排：常亮状态钉在稳态帧；闪烁状态在全开后接呼吸层。
        # 2026-11-15 修：之前只看「全开 + 亮灯」就呼吸，导致绿色 IDLE
        # （LAMP_RULES 里 period=0 的常亮状态）也在呼吸 —— 主人报的问题 1。
        self._update_breath_plan(phys)
        if self._plan_mode == "breath":
            frame = self._breath_frame(phys) or frame
        picture = self._plan_mode == "breath"

        # 断连「不可用」：白珍珠帧过一遍灰阶映射（去色 + 压暗）。
        # 按帧号缓存，静态停留时只算一次；开合动画期间最多 25 张。
        if self._disabled:
            key = (self._palette, self._variant, phys, self._idx)
            gray = self._gray_cache.get(key)
            if gray is None:
                gray = _disabled_frame(frame)
                if len(self._gray_cache) > 64:
                    self._gray_cache.clear()
                self._gray_cache[key] = gray
            frame = gray

        p.save()
        # 贴图目标用逻辑坐标（Qt 自行乘以 DPR），源图已是物理像素尺寸，
        # 二者相等 → 1:1 映射，不会再有最近邻放大。
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        # 居心补偿（2026-12-06）：按这一帧的 alpha 质心把图案钉到画面中心，
        # 闭合态（质心高 13px）与开合中段都会被拉回正中。
        mode = "breath" if picture else "shell"
        # 呼吸层用 B 层自己的帧号做 key，别拿 A 层的 idx 串味
        fidx = self._breath_idx if picture else self._idx
        ox, oy = self._frame_offset((mode, self._palette, self._variant, phys),
                                    fidx, frame)
        k = size / float(frame.width() or 1)
        p.drawImage(
            QRectF(cx - size / 2.0 + ox * k, cy - size / 2.0 + oy * k, size, size),
            frame,
            QRectF(0, 0, frame.width(), frame.height()),
        )

        # ── 随机星辉 ──
        # 只在呼吸时才有；常亮状态不呼吸，也就不冒星。
        # 星辉画在珍珠图层之上、进度环之下，加法混合所以是「发光」而非「贴片」。
        if picture:
            self._sparkles.advance(self._plan_level)
            self._sparkles.draw(p, self._sparkle_sprite(self._palette),
                                cx, cy, size)
        else:
            self._sparkles.reset()
        p.restore()
