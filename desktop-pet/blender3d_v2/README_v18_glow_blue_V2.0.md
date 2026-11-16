# v18 · 珍珠状态辉光（#47BEFF 完整交付版）—— **V2.0**

> 日期：2026-11-13
> 项目：DSH 鲸鱼悬浮球 · 紫色珍珠贝桌宠
> 状态：**主人已确认效果，本版为蓝色状态辉光的完整交付**
> 产物目录：`E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2\frames_v18_blue\`
> 前序：V1.0 / V1.2 / V1.3 / V1.4 / V1.5 / V1.6 说明文档全部保留，本版为最终版

---

## 一、交付清单

| 内容 | 位置 | 数量 |
|---|---|---|
| A 层开合序列（16bit RGBA） | `frames_v18_blue/A_open/` | 25 帧 + meta.json |
| B 层呼吸序列（含贝壳+星辉） | `frames_v18_blue/B_breath_full/` | 40 帧 + meta.json |
| B2 层纯辉光序列（无贝壳） | `frames_v18_blue/B_breath_glowonly/` | 40 帧 + meta.json |
| 开合动效预览 | `preview_opening.gif` | 25 帧 / 20fps |
| **呼吸动效预览** | `preview_breath.gif` | 40 帧 / 20fps / 无缝循环 |
| 纯辉光动效预览 | `preview_glowonly.gif` | 40 帧 / 20fps |
| 最终联系表 | `preview_final_sheet.png` | 3×5 代表帧 |
| 105px 实机对照 | `preview_105px_compare.png` | v17 / 峰值 / 谷值 |
| 呼吸曲线 | `preview_breath_curve.png` | 实测 vs 理论 |
| 交付说明 | `README.md`（本文件） | — |
| MD5 清单 | `MANIFEST_MD5.txt` | 133 条 |

**帧规格**：512×512、16bit RGBA PNG、透明背景、机位全序列冻结。

---

## 二、效果定义

### 呼吸：暖白 → #47BEFF → 暖白

- 谷值帧（第 0 / 39 帧）珍珠是 **v17 原始暖白**；
- 峰值帧（第 20 帧）珍珠是 **#47BEFF 亮蓝**，周围一圈同色蓝雾；
- 雾圈与珍珠**同频呼吸**，都由同一个 `level` 驱动；
- 40 帧 @20fps = **2.00 秒**，首末无缝（回绕步长仅 0.43%~1.28%）。

### 三层怎么用

| 层 | 用途 |
|---|---|
| `A_open` | 25 帧开合动画（0°→90°），辉光固定峰值态 |
| `B_breath_full` | 全开态呼吸循环，已含贝壳与星辉，**可直接单独播放** |
| `B_breath_glowonly` | 只有珍珠+辉光+星辉、无贝壳，用于和 A 层叠加（透明背景） |

---

## 三、关键实测数据

### 颜色

| 指标 | v17 原版 | V2.0 |
|---|---|---|
| 峰值珍珠 RGB | (0.888, 0.801, 0.887) 暖白 | **(0.359, 0.686, 0.946)** |
| 峰值蓝偏 B−R | −0.002 | **+0.587** |
| 105px 珍珠 B−R | −0.002 | **+0.587** |
| 105px 雾圈 B−R | +0.150 | **+0.282** |

目标色 `#47BEFF` = (0.278, 0.745, 1.000)，**色距 0.10**，是六轮迭代里最接近的一版。

### 呼吸曲线

| 指标 | 实测 |
|---|---|
| 峰值位置 | 第 20 帧（40 帧正中） |
| 单调性 | 上升违例 0 / 下降违例 0 |
| 平滑性（5 点局部二次拟合残差） | 最大 ≈ 全幅 0.10% |
| 首末无缝（回绕步长） | 珍珠 0.431% / 雾圈 1.275%（限 2%） |
| 星辉位置漂移 | 7 颗，最大 0.525 px（限 1.5） |

### 质检

`qa_v18_final.py` **19 项全部 PASS**（见第六节）。
`verify_delivery_v18.py` 完整性核验：3 层帧数连续、512×512、16bit、RGBA、**133 条 MD5 全部匹配**。

---

## 四、参数总表（定稿）

```
BREATH_FLOOR      = 0.19       呼吸下限
PEARL_TINT        = 1.00       峰值 100% 混向染色色
PEARL_TINT_FLOOR  = 0.00       谷值不染色 -> 回到 v17 暖白
PEARL_TINT_HEX    = #00406E    染色底色（压暗版，见下方说明）
PEARL_BRIGHT_MIN  = 1.00       不做亮度呼吸
PEARL_KILL_COAT   = 0.995      峰值压掉釉面高光
PEARL_KILL_SSS    = 0.98
PEARL_KILL_SPEC   = 0.99
PEARL_EMIT_BASE   = 1.25       自发光
PEARL_EMIT_RIM    = 0.95
GLOW_HEX          = #2FA8EE    自发光色
HALO_HEX          = #47BEFF    雾圈色（= 目标色）
HALO_STR          = 80.0       雾圈强度
HALO_SIGMA        = 0.90       雾圈高斯宽度
HALO_EXT          = 2.80       雾圈半径（×珍珠半径）
HALO_FRONT        = 0.45       雾圈向相机前移（×珍珠半径）
STAR_HEX          = #BCD6FF    星辉色
```

**为什么染色用 `#00406E` 而不是直接用 `#47BEFF`**：
v17 的五盏灯会把本体顶亮，Khronos PBR Neutral 对高亮部分去饱和，红绿通道被拉起来，
直接上 `#47BEFF` 渲出来是灰蓝。只能「压暗底色 + 蓝色自发光提亮」来逼近。
这是本方法的物理上限：峰值 R 通道压不到 0.278 以下。

**为什么雾圈强度是 80**：
标定过 12 / 18 / 25 / 38 / 46 / 80 / 140 / 200 八档。
12~25 太淡看不出；38~46 只有上半个弧；**80 整圈清晰且不糊**；
140+ 会被色调映射压成白烟，反而不是蓝雾。

---

## 五、复现

```powershell
. E:\DSH\Blender\env.ps1
cd E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2

# 全量渲染（105 帧 + 2 张参考帧）
$env:DSH_V18_DEVICE="GPU"      # GPU 实测约 5.6 分钟；不设走 CPU 约 15 分钟
$env:DSH_V18_SAMPLES="160"
& $BLENDER -b --factory-startup -P render_frames_v18.py

# 质检 / 预览 / 动效
python qa_v18_final.py         # 19 项自检 -> frames_v18_blue_qa_final.json
python preview_v18_final.py    # 联系表 / 105px / 呼吸曲线
python make_delivery_v18.py    # 3 个 GIF + 最终联系表
python verify_delivery_v18.py  # 帧完整性 + MD5 核对
```

- 只重渲呼吸两层：`$env:DSH_V18_ONLY="BG"`
- 冒烟：`$env:DSH_V18_SMOKE="1"; $env:DSH_V18_SAMPLES="48"`
- 实测耗时：A 85.4s + B 182.8s + G 66.5s ≈ **5.6 分钟**（GPU / 160 spp / OIDN）

---

## 六、质检明细（19 项全 PASS）

| 检查项 | 实测 | 判定 |
|---|---|---|
| 位深/尺寸/帧数 A_open | 25/25，16bit，512×512，RGBA | PASS |
| 位深/尺寸/帧数 B_breath_full | 40/40 | PASS |
| 位深/尺寸/帧数 B_breath_glowonly | 40/40 | PASS |
| B 层机位与 v17 对齐 | alpha 轮廓差异 7 px（限 <300） | PASS |
| 呼吸基线 level=0 参考帧 | 存在 | PASS |
| 曲线单调（雾圈 B−R） | 峰值@20，违例 0/0 | PASS |
| 无突跳（雾圈 B−R） | max\|Δ\|/median\|Δ\|=1.91，尖峰 0 | PASS |
| 首末无缝（雾圈 B−R） | 回绕 1.275%（限 2%） | PASS |
| 曲线单调（珍珠 B−R） | 峰值@20，违例 0/0 | PASS |
| 无突跳（珍珠 B−R） | 1.32，尖峰 0 | PASS |
| 首末无缝（珍珠 B−R） | 回绕 0.431% | PASS |
| 呼吸形态 暖白→#47BEFF→暖白 | 谷帧 +0.115 / 峰帧 +0.583 | PASS |
| 星辉位置稳定 | 7 颗，最大漂移 0.525 px | PASS |
| A 层与 v17 逐帧轮廓一致 | 最大差异 36 px（限 <300） | PASS |
| 105px 珍珠明显泛蓝、雾圈可见 | 珍珠 +0.587 / 雾圈 +0.282 | PASS |
| 105px 星辉可辨 | 亮簇 9 个（要求 ≥3） | PASS |

---

## 七、风险与已知边界

1. **峰值 R 通道压不到目标色**：实测 (0.359, 0.686, 0.946) vs 目标 (0.278, 0.745, 1.000)，
   色距 0.10。这是「在 v17 光照下渲染 + Khronos 色调映射」的物理上限，不是参数没调够。
2. **雾圈会轻微溢到扇贝内壁**（A 层轮廓差异 8→36 px，仍远低于 300 阈值）。
   想收得更贴球边：`HALO_SIGMA` 0.9 → 0.7。
3. **谷值雾圈几乎消失**（× level = 0.19）。若希望谷值也留一层淡雾，
   把 `set_halo` 的线性改成 `0.3 + 0.7*level`。
4. **A 层是固定峰值态**（开合全程蓝+雾），不是「边开边变蓝」。
5. **GPU 与 v17 壳面有 mean≈0.016 的降噪噪点差异**，肉眼看不出，但非逐像素一致。
   要完全一致就去掉 `DSH_V18_DEVICE` 走 CPU。
6. **本版未部署上线**。替换桌宠 `anim/frames` 前需主人确认。

---

## 八、回滚

本版覆盖 `frames_v18_blue/` 与 `build_shell_v18_glow.py` 参数，**没有碰 v17 任何资产**。
- 回滚到 V1.5：`GLOW_HEX=#0E7FC9`、`HALO_HEX=#4AA5E8`、`HALO_STR=11`、`HALO_EXT=3.2`、
  `HALO_SIGMA=0.95`、`HALO_FRONT=0`、`PEARL_TINT_HEX=#00325C`，GPU 重渲约 6 分钟。
- 回到 v17：删除 `frames_v18_blue/` 与 `*_v18*.py` 即可，v17 资产从未被修改。
