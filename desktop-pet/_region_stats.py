# -*- coding: utf-8 -*-
"""统计 _grab_region.py 输出（stdin 的 run-length 文本）的颜色分布。

用途：判断一块屏幕区域里「到底有没有东西」。
桌面背景是纯色，截出来只有 1 个颜色；有窗口内容则颜色数明显变多。
不依赖 PIL / 不改任何东西，只读。
"""
import sys
from collections import Counter


def main() -> None:
    text = sys.stdin.read()
    rows = [ln for ln in text.split("\n") if ln.strip()]
    if not rows:
        print("NO ROWS")
        return
    counter: Counter[str] = Counter()
    w = h = 0
    for ln in rows:
        n = 0
        for run in ln.split("|"):
            cnt, rgba = run.split(":")
            counter[rgba] += int(cnt)
            n += int(cnt)
        w = n
        h += 1
    total = w * h
    print(f"size={w}x{h} total={total} distinct={len(counter)}")
    for col, cnt in counter.most_common(8):
        print(f"  {col}  x{cnt}  ({100.0 * cnt / total:.1f}%)")


if __name__ == "__main__":
    main()
