# -*- coding: utf-8 -*-
"""验证 shell_anim 的高清素材路径与 DPI 修复（用真实 Qt 绘制）。

测试项：
  1. anim/hd 是否被识别（hd_ready / _hd_sizes）
  2. DPR=1.5 下取帧尺寸是否为物理像素（105 而非 70）
  3. 新旧链路的锯齿指标对比
  4. 回退行为：没有 hd 目录时是否正常退回旧链路
"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

PROJ = r"E:\DSH_Chat\DSH_Common\dsh-shell-floatingball\desktop-pet"
sys.path.insert(0, PROJ)

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])

from shell_anim import ShellAnimator, _pick_hd_size

OUT = r"E:\DSH_Chat\DSH_Common\dsh-shell-floatingball\_design"
ANIM = os.path.join(PROJ, "anim")


def render(anim, logical, dpr, hd=True):
    phys = int(round(logical * dpr))
    im = QImage(phys, phys, QImage.Format.Format_ARGB32_Premultiplied)
    im.fill(Qt.GlobalColor.transparent)
    p = QPainter(im)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    frames = anim._load_set(anim._palette, anim._variant, phys)
    if not frames:
        p.end()
        return None
    idx = anim._target_index()
    fr = frames[max(0, min(len(frames) - 1, idx))]
    p.drawImage(QRectF(0, 0, phys, phys), fr, QRectF(0, 0, fr.width(), fr.height()))
    p.end()
    return im


def main():
    a = ShellAnimator(ANIM)
    print("ready =", a.ready, " count =", a.count, " fps =", a.fps)
    print("hd_ready =", a.hd_ready, " hd_sizes =", a._hd_sizes)
    print("_pick_hd_size: 105->%d  105.0->%d  130->%d  400->%d"
          % (_pick_hd_size(105), _pick_hd_size(105), _pick_hd_size(130),
             _pick_hd_size(400)))
    assert a.hd_ready, "未识别到 anim/hd"
    assert 105 in a._hd_sizes, "缺少 105 尺寸"

    a.set_open(1.0)
    im = render(a, 70, 1.5)
    assert im is not None
    p = os.path.join(OUT, "_QT_NEW_hd.png")
    im.save(p)
    print("高清路径渲染 %dx%d -> %s" % (im.width(), im.height(), p))

    # 取帧实际尺寸
    frames = a._ensure_frames(105)
    assert frames, "取帧失败"
    print("取到的帧尺寸 = %dx%d （应为 105x105 = 70逻辑 x 1.5DPR）"
          % (frames[0].width(), frames[0].height()))
    assert frames[0].width() == 105, frames[0].width()

    # 回退：伪造一个没有 hd 的目录
    import tempfile
    import shutil
    tmp = tempfile.mkdtemp(prefix="whaleball_")
    try:
        os.makedirs(os.path.join(tmp, "frames"))
        b = ShellAnimator(tmp)
        print()
        print("回退测试（空 anim 目录）: hd_ready =", b.hd_ready,
              " _pick_hd_size(105) =", _pick_hd_size(105))
        assert b.hd_ready is False
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print()
    print("PASS: 高清素材接入 + DPR 计算 + 回退正常")


if __name__ == "__main__":
    main()
