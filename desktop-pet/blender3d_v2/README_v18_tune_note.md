# v18 三色色值微调记录（已采用）

> 日期：2026-11-15
> 状态：**已采用**，三色已按调优色值重渲并重新质检（16 项全 PASS）
> 目的：修正峰帧珍珠"发浅/偏琥珀"的问题

---

## 一、根因

三色的峰帧珍珠都偏浅。测量发现根因不在 TINT，而在**自发光色 `GLOW_HEX` 的"非主色通道"**：

sRGB 编码会把低值抬得很厉害。以橙色 `#F2AD2E` 为例，它的 B = 0.18（线性），
但叠加到已接近饱和的珍珠亮度后，最终 B 通道落在 **0.41** —— 于是"橙"变成"琥珀"。

**压暗 TINT 几乎无效**：实测橙 TINT 从 `#6A4900` 压到 `#5C3C00`，
峰帧只从 `#F3B769` 挪到 `#F3B55F`。**真正有效的是把 GLOW 的那个通道直接砍到 0。**

## 二、实测对照（参数 vs 峰帧珍珠色 vs 目标色）

| 变体 | 参数 | 峰帧珍珠 | 目标色 | 色距 |
|---|---|---|---|---|
| orange 原推导值 | `GLOW=#F2AD2E` `TINT=#6A4900` | `#F3B769` | `#F2A52E` | 0.243 |
| orange TINT 加深 | `TINT=#5C3C00` | `#F3B55F` | | 0.235 |
| **orange 采用** | `GLOW=#EE9A00` `TINT=#543500` `HALO=#FFB81C` | **`#F2A54C`** | | **0.118** |
| red 原推导值 | `GLOW=#E84F55` `TINT=#660025` | `#F0606A` | `#E84B55` | 0.120 |
| **red 采用** | `GLOW=#E83040` `TINT=#5A0018` | **`#F04355`** | | **0.044** |
| green 原推导值 | `GLOW=#31BF7C` `TINT=#005437` | `#5FDD9F` | `#3ABF7C` | 0.253 |
| **green 采用** | `GLOW=#00BF6E` `TINT=#00512F` | **`#47DC90`** | | **0.148** |

对照已上线的蓝色版：峰帧 `#59B1F3` vs 目标 `#47BEFF`，色距 **0.098**。
调优后三色的色距（0.118 / 0.044 / 0.148）与蓝色版同一水平。

## 三、副作用核查

| 担心 | 实测 |
|---|---|
| 压 GLOW 通道会不会让辉光变脏/发灰 | 没有。雾圈色相不变，只是略微变淡，105px 下仍可辨 |
| 会不会破坏呼吸曲线 | 没有。三种色的曲线仍是峰值@20、单调无违例、首末无缝 <1% |
| 会不会破坏谷值暖白 | 没有。谷帧主色通道差 +0.029 / +0.060 / +0.105，仍接近 v17 暖白 |
| 红色会不会变成报警灯 | 没有。任务表建议的降 `HALO_STR` 没用上，80 档下雾圈仍是红的 |

## 四、当前参数（最终）

```
green : PEARL_TINT_HEX #00512F  GLOW_HEX #00BF6E  HALO_HEX #49D493  HALO_STR 80
orange: PEARL_TINT_HEX #543500  GLOW_HEX #EE9A00  HALO_HEX #FFB81C  HALO_STR 60
red   : PEARL_TINT_HEX #5A0018  GLOW_HEX #E83040  HALO_HEX #FF5C67  HALO_STR 80
```

只改了这三组 HEX（+橙色 `HALO_STR`），机位 / FLOOR / 几何 / 采样全部沿用蓝色版。

## 五、探针复现

```powershell
. E:\DSH\Blender\env.ps1
cd E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2
& $BLENDER -b --factory-startup -P probe_v18_tune.py     # 渲染候选单帧
python measure_v18_tune.py                               # 测色 + 拼图
```

产物在 `renders/v18_tune/`（`sheet_tune.png`、`compare_default_vs_tuned.png`），
不进交付目录。
