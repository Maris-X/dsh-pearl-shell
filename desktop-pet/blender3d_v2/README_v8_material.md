# 紫色珍珠贝 · v8 材质/光照重做（第一轮：闭合+半开+全开 试样）

日期：2026-11-10 · 脚本：`build_shell_v8.py` · 场景：`white_shell_v8.blend`
**几何一枚参数没动**（所有 S 里的轮廓/碗深/厚度/珍珠半径与锁定版 v6 完全一致，只新增了一个顶点色属性供材质做渐变）。

## 1. 这版针对你提的 5 个问题做了什么

| 问题 | 处理 |
|---|---|
| ① 整体发灰、紫色不纯 | 换 **色彩管理**：AgX → **Khronos PBR Neutral**（保饱和、不压高光）；基色整体提亮提饱和（内 #E4D2FF→#B18FDC 渐变，外 #836CB4→#C4B0EA 渐变）；关掉 metallic（金属感是发灰的元凶之一） |
| ② 珍珠发灰没质感 | 基色改 **#FAF2E2 乳白暖调**、IOR 1.62、rough 0.075、coat 0.30、**SSS 0.32（暖半径 1.4/0.95/0.75）**、thin film 320nm；新增掠射暖白珠光 |
| ③ 内表面假白条纹 | 三道一起下手：内表面 rough 0.44→**0.56**、**Coat 0.10→0**、Specular 0.34→**0.26**；主光换小面积（3.0→2.2）且位置更侧，避开在肋凸起上形成条状镜面。现在内表面是柔和渐变，没有白色硬条 |
| ④ 光照太平没体积 | 重搭三点光：Key 560W/2.2 从左上偏前、Fill 26W 从右下（只提暗部）、**Rim 400W 从后上方**勾轮廓、环境光降到 0.16；Fill 压到 Key 的 1/20，主光方向明确 |
| ⑤ 缺珠光质感 | 每个壳体材质都有 `Layer Weight(Facing) → 混向浅紫白`（掠射珠光）+ thin film 380~520nm；**边缘唇口**用独立材质（#F6EEFF→#FFFFFF、coat 0.30）＋外表面靠近边缘的径向渐变（0.84 之后转 #C4B0EA→#E2D5F8）＝一圈亮边 |

新增：`nacre` 顶点色属性存"归一化壳半径 t"（0=碗心，1=边缘），内表面渐变是"中心亮→外缘略深"的柔和径向渐变，
外表面是"主体紫→边缘亮"的亮边渐变；因为存在网格里，所以跟着模型转、不受开合角度影响。

## 2. 自检（对应你的 8 条清单）

| # | 项 | 结果 |
|---|---|---|
| 1 | 紫是否干净通透 | 平均饱和度 **0.405**（闭合）/ 0.366（半开）/ 0.262（全开，含珍珠与亮边拉低）；无灰雾 |
| 2 | 珍珠乳白暖调/通透 | 基色 #FAF2E2 + SSS 0.32 + coat；高光是柔和椭圆不是硬块 |
| 3 | 内表面白硬条 | **已消失**（内表面 rough 0.56 + 去 coat + 主光角度），只有柔和渐变 |
| 4 | 主光方向/立体感 | 明确从左上来的暖主光，右下深紫、左上高光 |
| 5 | 边缘亮边 | 唇口独立材质 + 外表面径向亮边渐变，白底/深底都能勾出轮廓 |
| 6 | 过曝/死黑 | **clipped 0.00~0.03%**，p99=0.862/0.973，**black 0.00%**，p1=0.107~0.182 |
| 7 | 白底/深底 | `renders/v8_on_white.png` / `v8_on_dark.png` 都过 |
| 8 | 96px | `renders/v8_96px_check.png`：剪影清楚、珍珠看得见、深底有亮边勾线 |

色彩管理实测生效：`COLORMGMT Khronos PBR Neutral`（Blender 5.2 有该 view transform）。

## 3. 本轮交付文件

- 三态透明 PNG（768²，RGBA）：`renders/v8_white_closed_000.png`、`v8_white_half_045.png`、`v8_white_open_090.png`
- 前后对比：`renders/v8_before_after.png`（v7 vs v8，闭合+全开）
- 白底/深底合成：`renders/v8_on_white.png`、`renders/v8_on_dark.png`
- 96px 检查：`renders/v8_96px_check.png`
- 量化：`material_qa_v8.json`
- 脚本/场景：`build_shell_v8.py`、`white_shell_v8.blend`

## 4. 快速迭代入口

`DSH_FAST=1 blender -b --factory-startup -P build_shell_v8.py` → 只渲三态（约 5 s），
材质/光照改完可以秒看。全部参数集中在 `build()` 的材质块 + `setup_lights()` + `setup_render()` 的色彩管理。
25 帧序列等你确认材质后再重渲（`render_frames.py` 会直接复用 v8 的材质）。
