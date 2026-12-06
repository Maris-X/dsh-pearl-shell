# 珍珠贝悬浮球 · dsh-pearl-shell

> 把 [DeepSeek Harness](https://github.com/deepseek-ai) 的会话状态变成一颗**浮在桌面上的珍珠贝**：
> 空闲时合着，干活时张开露出珍珠，珍珠的颜色和光晕跟着状态走。

![三种状态](docs/images/states.png)

一个 DSH 插件。宿主侧是 JS（`index.js`），网页侧是设置页（`client.js`），桌面球是一个独立的
Python/Qt 小程序（`desktop-pet/`）——因为 DSH 宿主窗口没有开放「无边框 / 透明 / 永远置顶」，
网页里的东西没法浮在别的应用上面。

| | |
|---|---|
| 状态可视化 | 7 种状态：空闲 / 思考 / 进行中 / 等待确认 / 完成 / 出错 / 未连接 |
| 形态 | 空闲合上、活跃张开；完成或出错 10 分钟后自己合上 |
| 呼吸辉光 | 张开且闪烁时，B 层辉光帧以 2.6s 为周期呼吸，外圈光晕同频，另有随机星辉 |
| 进度环 | 外圈进度环显示当前任务进度 |
| 气泡 | 显示「正在做什么」，自动淡出 |
| 提示音 | 完成 / 出错 / 等待确认三种，可换自定义音效、可分别调音量 |
| 断连态 | 连不上 DSH 时整颗球压暗变灰，像「暂不可用」的按钮 |
| 设置页 | DSH 设置里点开，参数实时同步给桌面球，不发重启 |
| 单实例 | 用命名互斥量防多开；宿主重启/退出时自己也跟着收放 |

## 状态与配色

| 状态 | 含义 | 珍珠色 | 灯的节奏 |
|---|---|---|---|
| `IDLE` | 空闲 | 绿 `#3ABF7C` | 常亮，壳合上 |
| `THINKING` / `WORKING` | 思考 / 干活 | 蓝 `#3B9BF0` | 闪 2.2s |
| `WAITING` | 等你确认 | 橙 `#F2A52E` | 闪 0.85s |
| `SUCCESS` | 完成 | 绿 `#3ABF7C` | 常亮 |
| `ERROR` | 出错 | 红 `#E84B55` | 常亮 |
| `DISCONNECTED` | 连不上 DSH | 灰 `#525356` | 整球灰化 |

优先级：`WAITING 60 > WORKING 50 > THINKING 40 > ERROR 30 > SUCCESS 20`；
完成后仍按 `activeWindowMs`（默认 5 分钟）保留显示。

## 环境要求

- **Windows 10 / 11**（桌面球依赖 Win32 命名互斥量做单实例，目前只支持 Windows）
- **DSH**：能加载第三方插件的桌面版（宿主侧依赖 `@deepseek-ai/cordis`）
- **只想用设置页 / 状态接口**：不需要 Python
- **要跑桌面球**：Python 3.10+、PySide6、PyInstaller（或直接下 [Releases](../../releases) 里的打包版）

## 安装

详细步骤（含 `package.json` 配置片段、常见坑）见 **[INSTALL.md](INSTALL.md)**。三步概览：

1. 把仓库放进 DSH 的 profile 插件目录
   `%DSH_HOME%\profiles\desktop\vendor\dsh-pearl-shell\`
2. 在 `%DSH_HOME%\profiles\desktop\package.json` 的 `dependencies` 里加一行
   `"dsh-pearl-shell": "link:E:/DSH/profiles/desktop/vendor/dsh-pearl-shell"`
3. **重启 DSH**，设置页里就会出现「珍珠贝悬浮球」

> 插件 id、设置页路径、桌面球 exe 路径都写在宿主侧代码里，改完必须重启 DSH 才生效。

## 配置

改设置最省事的是 DSH 设置页里的「珍珠贝悬浮球」分组；也可以直接写 `cordis.patch.yml`：

```yaml
- id: pearl-shell
  name: dsh-pearl-shell
  config:
    enabled: true              # 总开关
    includeSubagents: false    # 子代理会话是否也算
    activeWindowMs: 300000     # 完成后保留显示多久（0 = 立即回静息）
    debugLog: true             # 保留最近 100 条事件
```

桌面球相关的键（全部 24 个键见 [INSTALL.md](INSTALL.md#配置项全表)）：

| 键 | 默认 | 说明 |
|---|---|---|
| `petEnabled` | `true` | 显示桌面球 |
| `petSize` | `70` | 直径（28~256，1px 步长） |
| `petShowLamp` | `true` | 状态光晕 |
| `petShowProgress` | `true` | 进度环 |
| `petShowBubble` | `true` | 气泡提示 |
| `petSoundEnabled` | `true` | 状态提示音 |
| `petSoundOnSuccess` / `petSoundOnError` / `petSoundOnWaiting` | `true` | 三种音效分别开关 |
| `petSoundSuccessVolume` / `ErrorVolume` / `WaitingVolume` | `1` | 每种音效自己的音量（再乘总音量） |
| `petSoundSuccessFile` / `ErrorFile` / `WaitingFile` | `""` | 自定义音效路径（空 = 内置） |

## 桌面球怎么用

- **拖动**：按住球体直接拖，位置自动记住（换显示器/分辨率会自动拉回屏幕内）
- **左键单击**：打开状态面板（当前状态、端口、进度）
- **右键**：菜单里有常用开关、设置、隐藏、退出
- **托盘图标**：左键显示/隐藏，右键菜单同上
- **设置**：右键 → 设置…，改完保存会立刻回写给插件，也会推给 DSH 设置页

## 目录结构

```
pearl-shell/
├── index.js              宿主侧：状态归约、配置、/state 与 /config 路由
├── client.js             网页侧：DSH 设置页分组
├── cordis.patch.yml      插件补丁层
├── package.json
└── desktop-pet/          桌面球（Python + PySide6）
    ├── pet.py            主窗口：绘制顺序、拖拽、右键菜单、托盘
    ├── core.py           状态机、配置读写、DSH 端口扫描与配置回写
    ├── shell_anim.py     序列帧播放器（A 层开合 + B 层呼吸辉光）
    ├── shell.py          贝壳静态绘制 / 断连灰底（素材缺失时兜底）
    ├── art.py            光晕、进度环、灰阶映射等绘制件
    ├── sound.py          提示音（winsound + 预缩放缓存）
    ├── settings_ui.py    设置对话框
    ├── preview_ui.py     设置页里的状态预览
    ├── panel_ui.py       左键点开的状态面板
    ├── bubble.py         气泡
    ├── anim/             动画素材（105px 高清帧，A 层 250 张 + B 层 160 张 + 星辉）
    ├── sounds/           三个内置音效（统一 -19.5 LUFS）
    ├── blender3d_v2/     Blender 渲染工程（重新生成素材用）
    └── test_*.py         17 个离屏单测
```

## 从源码构建桌面球

```bash
cd desktop-pet
python -m pip install PySide6 pyinstaller
python -m PyInstaller pet.spec --noconfirm          # onedir，产物在 dist/
powershell -ExecutionPolicy Bypass -File _pack_anim.ps1   # 把 anim/ 和 sounds/ 拷到 exe 旁边
```

产物是 `dist/DSH珍珠贝悬浮球/`，整个目录放到 `desktop-pet/dist/` 下，宿主会自己拉起它；
也可以双击 exe 单独运行。

> 构建产物不进仓库，仓库里只有源码和素材（约 48 MB 的 PNG 帧）。
>
> `_pack_anim.ps1` 和 `_swap_dist.ps1` 是作者本机的发布脚本，默认路径指向作者的目录；
> 想复用可以设 `PEARL_SHELL_PET`（源码目录）、`PEARL_SHELL_BUILD`（构建输出）、
> `PEARL_SHELL_DIST`（线上插件目录）覆盖，`_swap_dist.ps1 -DryRun` 只打印解析后的路径、不改任何东西。

## 测试

```bash
cd desktop-pet
python test_center_frames.py     # 闭合态重心是否居中
python test_disconnected_state.py # 断连灰化
python test_config_push.py       # 本机设置回写插件
python test_settings_layout.py   # 设置窗可拉/可滚/不挤
...
```

全部是 `QT_QPA_PLATFORM=offscreen` 离屏测试，不弹窗、不抢互斥量。

## 已知限制

- 桌面球仅 Windows（单实例用的是 Win32 命名互斥量）
- DSH 本地端口每次启动都变，桌面球会主动扫回环端口找它
- 桌面球 exe 不进仓库；不想自己打包就下 [Releases](../../releases) 里的压缩包
- 素材是 105px 为基准预生成的，球径改很大时会被放大（想更清晰要按新尺寸重渲）

## 开发与发布

- `main` 是**发布线**：只接收能给人用的提交，每个版本打一个 tag（`v0.2.1`）。
- `dev` 是**开发线**：日常改动先落这里，改完、测完再合回 `main`。
- 你自己 clone 下来默认拿到的就是 `main`，也就是稳定版；想看正在进行的东西就 `git switch dev`。

## 许可

[BSD-3-Clause](LICENSE)
