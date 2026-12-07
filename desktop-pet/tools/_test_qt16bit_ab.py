# -*- coding: utf-8 -*-
"""对比两种加载路径，看 16bit 在缩放阶段保精度能带来多少收益。

方案A（现状）: QImage -> convertToFormat(ARGB32_Premultiplied) -> scaled(96) -> 画
方案B（16bit）: QImage(RGBA64)        -> scaled(96, Smooth)      -> 画

两者最终都画到 8bit 画布（窗口本身就是 8bit），
差别只在"缩放到 96px 时用的是 16bit 还是 8bit 数据"。
"""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])

D16 = r"E:\DSH_Chat\DSH_Common\dsh-shell-floatingball\desktop-pet\blender3d_v2\frames_v17_16bit"
D8 = r"E:\DSH_Chat\DSH_Common\dsh-shell-floatingball\desktop-pet\blender3d_v2\frames_v17"
OUT = r"E:\DSH_Chat\DSH_Common\dsh-shell-floatingball\_design"
TARGET = 96


def render(src_path, keep16, label):
    """模拟真实绘制：把帧缩到 TARGET 并画到 TARGET 画布上。"""
    img = QImage(src_path)
    if img.isNull():
        raise RuntimeError("载入失败 " + src_path)
    if not keep16:
        img = img.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
        fmt = "ARGB32"
    else:
        fmt = "RGBA64"

    canvas = QImage(TARGET, TARGET, QImage.Format.Format_ARGB32_Premultiplied)
    canvas.fill(Qt.GlobalColor.transparent)
    p = QPainter(canvas)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.drawImage(
        QRectF(0, 0, TARGET, TARGET),
        img,
        QRectF(0, 0, img.width(), img.height()),
    )
    p.end()
    print("%-10s 源格式=%-8s" % (label, fmt))
    return canvas


def analyze(canvas, label):
    """把画布转 PIL 分析台阶。"""
    from PIL import Image
    buf = canvas.convertToFormat(QImage.Format.Format_RGBA8888)
    im = Image.frombytes("RGBA", (TARGET, TARGET), bytes(buf.constBits()))
    px = im.load()
    # 找不透明的珍珠区域：取中间偏下
    # 逐行统计台阶（只在 alpha>200 的连续段内算）
    worst = 0
    total = 0
    cnt = 0
    for y in range(40, 80):
        vals = []
        for x in range(20, 80):
            r, g, b, a = px[x, y]
            if a < 200:
                vals.append(None)
            else:
                vals.append(round(0.2126 * r + 0.7152 * g + 0.0722 * b, 2))
        s = 0
        run = []
        for i in range(len(vals)):
            if vals[i] is None:
                if len(run) >= 3:
                    lengths = []
                    ss = 0
                    for j in range(1, len(run) + 1):
                        if j == len(run) or abs(run[j] - run[ss]) > 0.5:
                            lengths.append(j - ss)
                            ss = j
                    total += sum(lengths)
                    cnt += len(lengths)
                    worst = max(worst, max(lengths))
                run = []
            else:
                run.append(vals[i])
    avg = total / max(1, cnt)
    print("  %-18s 台阶: 平均 %.2f px  最长 %d px" % (label, avg, worst))
    return im, avg, worst


print("=== 全开帧 shell_24 ===")
p16 = os.path.join(D16, "shell_24.png")
p8 = os.path.join(D8, "shell_24.png")

cA = render(p8, False, "方案A")
imA, aA, wA = analyze(cA, "A: 8bit源+降8bit")

cB = render(p16, True, "方案B")
imB, aB, wB = analyze(cB, "B: 16bit源缩放")

# 对比图：放大 6 倍并排
from PIL import Image
big = Image.new("RGB", (TARGET * 6 * 2 + 20, TARGET * 6), (255, 255, 255))


def flat(im):
    bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
    bg.alpha_composite(im)
    return bg.convert("RGB")


big.paste(flat(imA).resize((TARGET * 6, TARGET * 6), Image.NEAREST), (0, 0))
big.paste(flat(imB).resize((TARGET * 6, TARGET * 6), Image.NEAREST), (TARGET * 6 + 20, 0))
p = os.path.join(OUT, "_16bit_ab_test.png")
big.save(p)
print("\nsaved", p, "  左=方案A(8bit)  右=方案B(16bit缩放)")

print("\n=== 结论 ===")
if wB < wA:
    print("方案B 最长台阶 %d < 方案A %d，16bit 缩放确实有改善" % (wB, wA))
elif wB == wA:
    print("两者最长台阶相同（%d），但在 96px 这种小尺寸下缩放本身已足够平滑" % wA)
else:
    print("方案B 反而更差（%d vs %d），说明瓶颈不在位深" % (wB, wA))
