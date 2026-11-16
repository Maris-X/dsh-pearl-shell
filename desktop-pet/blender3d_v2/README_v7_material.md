# 紫色珍珠贝 · v7 — 材质版 + 25 帧全序列

日期：2026-11-10 · 建模脚本：`build_shell_v7.py` · 帧脚本：`render_frames.py` · 场景：`white_shell_v7.blend`
**v6 造型已锁定并备份**：`_backup/v6_locked_2026-11-10/`（61 文件 / 13.05 MB，含 `manifest.json` 逐文件 md5）

## 1. 造型（沿用锁定的 v6，未改几何）

两瓣对称（镜像偏差 2.98e-08）、宽扇形 宽/高 1.40、壳体厚 0.664（≈壳宽 49%）、珍珠半径 0.278（直径 ≈ 壳宽 41%）、
底部带对称小啾啾；相机 18° 俯视 + 自动取景。几何一枚参数没动。

## 2. 材质（Principled BSDF，三个壳体材质 + 一个珍珠材质）

按模型部位分了三个材质槽（`material_index` 由几何自动判定：外表面=normal·Y 朝外、内表面=朝内、口沿带=平坦着色的那圈面）：

| 材质 | 用在哪 | 关键参数 |
|---|---|---|
| `Shell_Outer` | 外表面 | 基色 #8A7A9D（深一点、偏紫灰）、rough 0.62、metallic 0.04、coat 0.08、SSS 0.09 |
| `Shell_InnerNacre` | 内表面（珠光） | 基色 #C2A8DC（浅紫罗兰）、rough 0.36、metallic 0.09、coat 0.18、**thin film 430nm**、SSS 0.15 |
| `Shell_Lip` | 边缘唇口那圈 | 基色 #EFE6FB（浅紫白）、rough 0.22、metallic 0.16、coat 0.34、thin film 520nm |
| `PearlNacre` | 珍珠 | 基色 #F8F1E4（乳白暖调）、rough 0.105、IOR 1.55、coat 0.40、thin film 300nm、SSS 0.15 |

- **珠光/掠射增亮**：每个材质都挂了 `Layer Weight(Facing) → ColorRamp(基色→浅紫白) → Base Color`，
  掠射角自然泛出浅紫白珠光——小尺寸下"贝壳感"主要靠这一条。
- **透光感**：Principled 的 Subsurface（Weight 0.09~0.15，Radius 偏紫，Scale 0.035），不是塑料的地方在这。
- **发光**：没做（按你的要求留到后续单独立项）；珍珠材质已经把 coat/thin film/SSS 都留好口子，后面接自发光只是加一个 emission 混合。

## 3. 25 帧全序列

| 项 | 值 |
|---|---|
| 帧数 / 帧率 | **25 帧** / 20 fps |
| 分辨率 | 512×512，RGBA 透明背景 |
| 角度 | θ = 0 → 90°，**smoothstep 缓入缓出**（缓动表在 `frames/meta.json`） |
| 相机 | 正交 + 18° 俯视，**全序列固定**（自动取景，各帧零切边） |
| 画布余量 | 轨道像素 bbox union 37/37/30/31 px（左右 7.2%，上下 5.9%/6.1%） |
| 产物 | `frames/shell_00.png … shell_24.png` + `frames/meta.json`（4.77 MB） |
| 预览 | `renders/v7_opening_preview.gif`（256px 循环）、`v7_sequence_contact.png`（5×5 联系表）、`v7_sequence_96px_x4.png` |

透明度实测：`sequence_qa.json` 里每帧 alpha bbox 都在画布内，无裁切。

## 4. 自检

| 项 | 数值 |
|---|---|
| 闭合态中央带/两侧亮度比 | 1.005（无黑缝） |
| 珍珠越界像素（0°→90° 每 10°） | **0** |
| 珍珠露出 | ≤50° 全藏；60° 露 151px；70° 1838；80° 4234；90° 6977 |
| **插件第三方体检**（dsh-blender-plugin `audit_scene`，self_intersect=true） | **verdict=pass**：3 物体 / 124960 tris / 开边 0 / 非流形 0 / 退化面 0 / 孤立点 0 / **自交 0** / 法线朝外 3-of-3 / `clean=true` |
| 材质槽 | 前瓣、后瓣各 3 槽（Outer/Inner/Lip），珍珠 1 槽 |

## 5. 插件通道（已修好）

- 原因：插件启动时没探测到 `E:\Blender5.2.1\...\blender.exe`（不在默认路径），且 addon 没装进 Blender 用户脚本目录。
- 处理：① 写 `~/.dsh/dsh-blender.config.json`（**需重启 DSH 才对插件进程生效**）；② 手工把插件自带 addon
  `dsh_blender_bridge` 复制进 `E:\DSH\Blender\userConfig\5.2\scripts\addons\`（落在 E 盘）；③ `blender_viewport op=launch` 拉起 GUI Blender 并自动 Connect。
- 结果：`doctor` = **通道健康（TCP + ping + bpy 往返都通）**，`audit_scene` 直接可用；GUI 里现在开着 `white_shell_v7.blend`。

## 6. 下一步

1. 你看这版材质/配色 OK 吗？可调项：紫的浓淡、内表面更透/更哑、唇口高光更强/更柔、珍珠更亮/更暖。
2. 确认后我把帧接进桌宠（替换 `anim/frames` 的素材、按 25 帧改 meta、重启进程后实机校验）——**这一步按约定要先经你同意再动线上素材**。
