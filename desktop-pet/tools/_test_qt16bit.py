# -*- coding: utf-8 -*-
"""实测 Qt/PySide6 能否原生加载 16bit PNG，以及降采样精度是否真的提升。"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])

D16 = r"E:\DSH_Chat\DSH_Common\dsh-shell-floatingball\desktop-pet\blender3d_v2\frames_v17_16bit"
D8 = r"E:\DSH_Chat\DSH_Common\dsh-shell-floatingball\desktop-pet\blender3d_v2\frames_v17"

print("=== Qt 支持的高精度格式 ===")
fmts = [n for n in dir(QImage.Format) if "64" in n or "16" in n]
for f in fmts:
    print(" ", f)


def load_info(path, label):
    img = QImage(path)
    print("\n%-12s 载入成功=%s  size=%s  format=%s (%s)  depth=%d" % (
        label, not img.isNull(), (img.width(), img.height()),
        img.format(), img.format().name, img.depth()))
    # 检查是否真的保留了 >8bit
    return img


def sample_luma(img, y, x0, x1):
    """沿一行取亮度，注意用 QColor 只能拿 8bit，这里用 pixel() 拿原始值。"""
    vals = []
    for x in range(x0, x1):
        c = img.pixelColor(x, y)
        vals.append(round(0.2126 * c.red() + 0.7152 * c.green() + 0.0722 * c.blue(), 2))
    return vals


i16 = load_info(os.path.join(D16, "shell_24.png"), "16bit PNG")
i8 = load_info(os.path.join(D8, "shell_24.png"), "8bit PNG")

print("\n=== 结论：Qt 的 PNG 插件默认把 16bit 降成 8bit 了吗？ ===")
print("16bit 文件载入后 format =", i16.format().name, " depth =", i16.depth())
print("8bit  文件载入后 format =", i8.format().name, " depth =", i8.depth())

print("\n=== 降采样到 96px 时的精度对比 ===")


def downscale_and_scan(img, label):
    # 目标 96px
    small = img.scaled(96, 96, Qt.AspectRatioMode.IgnoreAspectRatio,
                       Qt.TransformationMode.SmoothTransformation)
    print("  %s 降采样后 format=%s depth=%d" % (label, small.format().name, small.depth()))
    # 再放大回 512 便于观察台阶（用最近邻，保留原始像素块）
    back = small.scaled(512, 512, Qt.AspectRatioMode.IgnoreAspectRatio,
                        Qt.TransformationMode.FastTransformation)
    return back


for img, label in ((i16, "16bit源"), (i8, "8bit源")):
    try:
        back = downscale_and_scan(img, label)
        # 找珍珠区域的一行（放大回 512 后按比例）
        vals = []
        for x in range(400, 500):
            c = back.pixelColor(x, 700 // 8 * 8 if False else 340)
            vals.append(round(0.2126 * c.red() + 0.7152 * c.green() + 0.0722 * c.blue(), 2))
        # 台阶
        lengths = []
        s = 0
        for i in range(1, len(vals) + 1):
            if i == len(vals) or abs(vals[i] - vals[s]) > 0.5:
                lengths.append(i - s)
                s = i
        print("    台阶: 平均 %.2f 最长 %d" % (sum(lengths) / max(1, len(lengths)), max(lengths)))
    except Exception as e:
        print("  %s 失败: %s" % (label, e))
