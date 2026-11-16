# 紫色珍珠贝 · v11（收尾版：壳体再加厚一档 + 内壁纹理加强）

日期：2026-11-10 · 脚本 `build_shell_v11.py` · 场景 `white_shell_v11.blend` · 渲染器 **Cycles CPU 128 samples + OIDN 降噪**

## 1. 针对这轮 4 点

| 你的话 | 这版怎么改 |
|---|---|
| 对比 v10 的变化：T_MAX 0.058→0.066、T_EDGE 0.024→0.032、LIP_INSET 0.020、RIM_BULGE 0.016；内壁生长纹 0.20→0.30、颗粒 bump 0.40→0.55、mottle 0.28→0.36 | 珍珠质感再稍微粗糙一点 | 珍珠 roughness **0.19 → 0.26**，coat 0.22 → 0.12（coat roughness 0.10 → 0.18）：高光更柔、范围更收，不再是抛光珠 |
| 壳体太光滑、没有磨砂颗粒感 | 新增 `add_grain()`：**一个高频噪声同时驱动 ①细颗粒 Bump ②粗糙度起伏**（外表面 0.45~0.93，内表面 0.38~0.86），再叠 `mottle` 反照率斑驳（噪声 scale 60/65，外 32%、内 28%）。磨砂感来自"粗糙度在颗粒尺度上不均匀"，不是贴图 |
| 顶端接缝太细太薄 | **壳厚度 T_EDGE 0.005 → 0.024**（近 5 倍），且边缘从"平切面"改成 **4 段圆弧卷边**（`RIM_BULGE 0.014`），截面投影从 ~3px 变成有体积的圆唇；唇口材质换回**壳体本色系**（#8C74BA，只比外表面亮一点点），不再是浅色描边 |
| 内表面太平滑没层次 | 内表面生长纹 bump strength 0.07 → **0.20**、颗粒 bump 0.30、mottle 0.28，粗糙度起伏也拉开 → 光照下能看到纹理带来的明暗层次 |

另外：
- 生长纹在靠近壳顶（umo）处会挤成一团，加了 `center_fade=(0.22,0.46)` 让它在该处淡出，闭合态底面不再有漩涡状纹路
- 上一版把降噪开得比较猛，细颗粒会被 OIDN 抹平（实测高频能量 0.0014，几乎等于没有）；这版把颗粒做粗做够、采样提到 128，实测高频能量回到 **0.0079**（3.5 倍），降噪后仍然看得到

## 2. 量化

| 状态 | mean | p1 | p99 | 饱和度 | 过曝% | 死黑% |
|---|---|---|---|---|---|---|
| 闭合 | 0.4545 | — | 0.7474 | 0.4363 | 0.00 | 0.00 |
| 半开 | 0.4994 | — | 0.7782 | 0.4139 | 0.00 | 0.00 |
| 全开 | 0.6170 | — | 0.9487 | 0.3302 | 0.00 | 0.00 |

## 3. 交付

- 三态透明 PNG 768²：`renders/v11_white_closed_000.png` / `_half_045.png` / `_open_090.png`
- 全开态 **原生 96px**：`renders/v11_open_96px.png`
- 三态 96px 检查（×4 最近邻）：`renders/v11_96px_check.png`
- 调前(v9) / 调后(v11)：`renders/v11_before_after.png`
- 白底/深底：`renders/v11_on_white.png` / `v11_on_dark.png`
- 合版：`renders/v11_white_three_states.png`，量化：`material_qa_v10.json`

## 4. 可调旋钮（下一轮如果还想推）

- 颗粒更粗/更细、更明显/更收：`build()` 里 `grain=dict(bump_strength=..., bump_distance=..., scale=...)` 与 `mottle=(scale, amount, hex)`
- 生长纹疏密/深浅：`relief=dict(waves=19.0, ..., strength=...)`
- 壳缘厚度：`S["T_EDGE"]`（0.024）、卷边圆弧凸度 `S["RIM_BULGE"]`（0.014）、口沿带宽 `S["LIP_INSET"]`（0.016）
- 珍珠：`pearl_mat()` 的 Roughness 0.26 / Coat 0.12
- 复现：`DSH_FAST=1 DSH_ENGINE=cycles DSH_CY_SAMPLES=128 blender -b --factory-startup -P build_shell_v10.py`（三态约 55 秒）

## 5. 回滚

v9/v8/v7/v6 产物全部未覆盖；v6 锁定备份在 `_backup/v6_locked_2026-11-10/`。25 帧序列仍是 v7 素材，等你确认后重渲。

