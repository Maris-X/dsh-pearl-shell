<div align="center">
  <img src="icon.svg" alt="珍珠贝悬浮球" width="120">

# dsh-shell-floatingball · 珍珠贝悬浮球

**把 DeepSeek Harness 的会话状态，变成一颗浮在桌面上的珍珠贝。**

<img alt="许可证" src="https://img.shields.io/badge/license-BSD--3--Clause-263146?style=flat-square">
<img alt="平台" src="https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-4b6fff?style=flat-square">
<img alt="依赖" src="https://img.shields.io/badge/runtime-PySide6-2f6f4f?style=flat-square">
<img alt="插件版本" src="https://img.shields.io/github/v/release/Maris-X/dsh-shell-floatingball?sort=semver&label=plugin&color=f0a441&style=flat-square">
<img alt="npm" src="https://img.shields.io/npm/v/dsh-shell-floatingball?label=npm&color=cb3837&style=flat-square">

<br>

<a href="#快速开始"><img alt="安装" src="https://img.shields.io/badge/⬇_安装-一条命令-2f6f4f?style=for-the-badge"></a>
<a href="INSTALL.md"><img alt="安装说明" src="https://img.shields.io/badge/安装-三分钟-4b6fff?style=for-the-badge"></a>

</div>

<div align="center">

> 空闲时合着，干活时张开露出珍珠；珍珠的颜色和外圈光晕跟着会话状态走。
> 装好之后你**不用盯着窗口**——眼角扫一眼桌面就知道 DSH 是在干活、在等你确认、还是出错了。

</div>

---

## 目录

| 开始使用 | 弄明白它 | 其它 |
| :--- | :--- | :--- |
| [下载](#下载)<br />[这是什么](#这是什么)<br />[**快速开始**](#快速开始)<br />[安装之后](#安装之后) | [状态与配色](#状态与配色)<br />[界面](#界面)<br />[配置](#配置)<br />[它是怎么动起来的](#它是怎么动起来的) | [已知边界](#已知边界)<br />[从源码构建](#从源码构建)<br />[测试](#测试)<br />[开发与贡献](#开发与贡献)<br />[许可证](#许可证) |

## 下载

<div align="center">

### ⬇️ [**装插件 → 桌面球自动就位**](#快速开始)

**插件本体在仓库 / npm 里；桌面球（75 MB 的 Python 运行时 + 动画素材）由插件首次启动时自动取回**

</div>

| 产物 | 说明 | 从哪里拿 |
| :--- | :--- | :--- |
| **插件本体** | `index.js` / `client.js` / `cordis.patch.yml`，几十 KB | npm 包 `dsh-shell-floatingball`，或本仓库 `main` 分支 |
| **桌面球** | Windows 免安装包（不用装 Python） | **不用你手动下**，插件首次启动时自动下载并解压 |
| **源码** | 桌面球的 Python 源码 + 动画素材 | 本仓库 `desktop-pet/` |

三种装法都在[快速开始](#快速开始)：让 AI 照提示词装、在 DSH 里粘一行、命令行。**推荐 npm 包名**
（`dsh-shell-floatingball`），版本号可追溯、升级也简单。

只有自动下载失败（公司网络拦 GitHub 之类）时才需要手动放一次，做法见
[快速开始 → 如果自动下载失败](#如果自动下载失败)。手动下载入口是
[Releases 列表](https://github.com/Maris-X/dsh-shell-floatingball/releases)——
挑**带 `win64.zip` 附件**的那一版即可，插件认的是解压出来的文件夹，不是版本号。

> 为什么分两处：桌面球是 75 MB 的 PyInstaller 产物，塞进 git 或 npm 包会让每次安装都背上这份体积；
> 插件本体只有几十 KB，适合跟着代码走。

## 这是什么

一个 DSH 插件。它把「DSH 现在在干什么」翻译成一颗桌面上的珍珠贝：

- **合上** = 空闲，没什么事
- **张开 + 珍珠发光** = 在思考 / 在干活，珍珠是蓝色，闪 2.2 秒一轮
- **张开 + 橙色** = 等你确认（批准工具调用那种），闪得更快，0.85 秒一轮
- **绿 / 红常亮** = 刚干完 / 出错了
- **整球灰掉** = 连不上 DSH

同一套状态也会出现在 DSH 设置页里（`设置 → 珍珠贝悬浮球`），改参数实时同步给桌面球，不用重启。

技术上它分两半：宿主侧是普通 DSH 插件（JS，注册 `/plugins/dsh-shell-floatingball/state` 路由），桌面侧是一个独立的 Python/Qt 小程序。之所以要独立进程，是因为 DSH 宿主窗口没有开放「无边框 / 透明 / 永远置顶」，网页里做不出能浮在别的应用上的东西。

## 快速开始

**装插件就完事。** 桌面球（75 MB 的二进制）会在插件第一次启动时自己下载，你不用手动放文件。
下面三条路挑一条，效果完全一样。

### 方式一：让 AI 帮你装（最省事）

把下面这段话整段复制给你正在用的 AI 助手（DSH 里的、Claude、ChatGPT 都行），它会照着做完：

> 帮我在 DeepSeek Harness（DSH）里安装插件 `dsh-shell-floatingball`：
> 打开 DSH → 插件 → 添加插件，粘贴包名 `dsh-shell-floatingball` 安装；
> 装完重启一次 DSH，然后确认三件事——设置页里出现「珍珠贝悬浮球」分组、
> 桌面上出现珍珠贝悬浮球、`http://127.0.0.1:<当前端口>/plugins/dsh-shell-floatingball/state` 返回 JSON。
> 桌面球是插件首次启动时自动从 GitHub Releases 下载的（约 75 MB）；
> 如果它没出现，按项目 README 里「如果自动下载失败」那一节手动放一次。

装完想自己再核一遍，也是这三件事（设置页分组 / 桌面有球 / `/state` 返回 JSON）。

### 方式二：在 DSH 里粘一行

打开 DSH → **插件** → **添加插件**，粘贴这一行，点安装：

```
github:Maris-X/dsh-shell-floatingball
```

或者用 npm 包名（代码与仓库同一份，看你在哪边方便）：

```
dsh-shell-floatingball
```

### 方式三：命令行

```bash
dsh plugin --profile <你的 profile> add github:Maris-X/dsh-shell-floatingball
#   或：dsh plugin --profile <你的 profile> add dsh-shell-floatingball
```

命令行的 `--profile` 要填宿主实际用的名字（常见是 `web` 或 `desktop`）。
**注意**：桌面版 DSH 的 profile 由应用自己管，命令装进去的不会出现在桌面端，请用上面的「添加插件」。

然后**重启一次 DSH**。就完了。

重启后插件发现 `desktop-pet/dist/` 里没有桌面球，会自己去 Releases 拉那份 75 MB 的包，
解压好再把它拉起来——**只用等一次**，之后每次启动都是秒开。
耗时看网速：实测直连 44 秒（中间一次连接超时、自带重试兜住了）、走代理 111 秒；
下载期间球还没出来是正常的。过程中可以在 DSH 日志里看到
`桌面球未安装，正在从 Releases 下载` 和 `桌面球已就位`。

球出来之后，建议去设置页把 **球的大小** 和 **提示音** 调成你喜欢的；球可以用鼠标直接拖，位置会记住。

> **为什么不在插件包里直接带球？** 75 MB 的 PyInstaller 产物塞进 npm 包会让每次安装都背上这份体积，
> 而且它只在 Windows 上有用。按需下载对 macOS / 只想用设置页的人都更划算。

### 如果自动下载失败

公司网络拦 GitHub、下载超时之类的情况，手动放一次就行（放好之后插件不会再下载）：

1. 打开 [Releases](https://github.com/Maris-X/dsh-shell-floatingball/releases)，挑**带 `win64.zip` 附件**的那一版
   （列表里没附件的版本只有源码，没有桌面球），下载它的 `…-win64.zip`
2. 解压出来的 `DSH珍珠贝悬浮球\` 整个文件夹放到
   `<DSH 安装目录>\profiles\<profile>\vendor\dsh-shell-floatingball\desktop-pet\dist\`（没有 `dist` 就建一个）
3. 重启 DSH

放对之后路径长这样：

```
...\desktop-pet\dist\DSH珍珠贝悬浮球\DSH珍珠贝悬浮球.exe
```

> 插件只检查这个文件夹在不在、里面有没有 exe，不校验版本号，所以放哪一版都能被认出来。
> 想确认放对了，重启后看 DSH 日志有没有 `桌面球已就位`。

如果你有代理，也可以在启动 DSH 前设好 `HTTPS_PROXY`（例如 `http://127.0.0.1:7897`）——
插件调的是系统自带的 `curl.exe`，它会自己认这个环境变量，自动下载就能走代理成功。

### 只想要设置页，不装桌面球？

完全可以。只装插件、不管桌面球，球不出现也不影响任何东西，设置页照常工作，
状态还能通过 `http://127.0.0.1:<端口>/plugins/dsh-shell-floatingball/state` 读到。

## 安装之后

- **拖动**：按住球体拖，位置自动记住（换分辨率会自动拉回屏幕内）
- **左键单击**：打开状态面板（当前状态、DSH 端口、进度）
- **右键**：常用开关、设置、隐藏、退出
- **托盘图标**：左键显示/隐藏，右键菜单同上
- **设置**：右键 → 设置…，改完保存会立刻回写给插件，也同步到 DSH 设置页

## 状态与配色

| 状态 | 含义 | 珍珠色 | 灯 | 动作 |
| :--- | :--- | :--- | :--- | :--- |
| `IDLE` | 空闲 | 绿 `#3ABF7C` | 常亮 | 壳合上 |
| `THINKING` / `WORKING` | 思考 / 干活 | 蓝 `#3B9BF0` | 闪 2.2s | 张开，辉光呼吸 |
| `WAITING` | 等你确认 | 橙 `#F2A52E` | 闪 0.85s | 张开，闪得快 |
| `SUCCESS` | 完成 | 绿 `#3ABF7C` | 常亮 | 张开 |
| `ERROR` | 出错 | 红 `#E84B55` | 常亮 | 张开 |
| `DISCONNECTED` | 连不上 DSH | 灰 `#525356` | — | 整球灰化，像不可用的按钮 |

优先级：`WAITING 60 > WORKING 50 > THINKING 40 > ERROR 30 > SUCCESS 20`。
完成/出错后默认再亮 5 分钟（`activeWindowMs`），之后自己合上。

## 界面

三种状态（真实绘制结果，不是修图）：

![三种状态](docs/images/states.png)

DSH 设置页里的分组（桌面球和网页端共用同一套配置）：

<img src="docs/images/settings.png" alt="设置页" width="420">

## 配置

最省事的地方是 DSH 设置页；也可以直接写 `cordis.patch.yml`：

```yaml
- id: pearl-shell
  name: dsh-shell-floatingball
  config:
    enabled: true              # 总开关
    includeSubagents: false    # 子代理会话是否也算
    activeWindowMs: 300000     # 完成/出错后保留显示多久（0 = 立即回静息）
    debugLog: true             # 保留最近 100 条事件，排查用
```

桌面球相关（全部 24 个键见 [INSTALL.md](INSTALL.md) 的「配置项全表」）：

| 键 | 默认 | 说明 |
| :--- | :--- | :--- |
| `petEnabled` | `true` | 显示桌面球 |
| `petSize` | `70` | 直径，28~256，1px 一步 |
| `petShowLamp` | `true` | 状态光晕 |
| `petShowProgress` | `true` | 任务进度环 |
| `petShowBubble` | `true` | 气泡提示 |
| `petSoundEnabled` | `true` | 状态提示音总开关 |
| `petSoundOnSuccess` / `OnError` / `OnWaiting` | `true` | 三种音效分别开关 |
| `petSoundSuccessVolume` / `ErrorVolume` / `WaitingVolume` | `1` | 每种音效自己的音量（再乘总音量） |
| `petSoundSuccessFile` / `ErrorFile` / `WaitingFile` | `""` | 自定义音效路径（空 = 内置） |

## 它是怎么动起来的

素材是**两层**，运行时相乘：

```
屏幕显示 = A 层开合帧（25 帧 / 20fps，固定辉光）
         + B 层纯辉光帧（40 帧）× 连续亮度 0.19~1.0
```

为什么拆两层：一套序列帧只能承载一条时间曲线。开合要 1.25 秒，呼吸要 2.6 秒；
烤在同一个序列里，呼吸就被锁死成开合周期了。拆开之后，开合归开合，呼吸归呼吸，两条曲线互不干扰。

另外两件事：

- **常亮状态不走呼吸层**。呼吸层是给「闪烁」用的，常亮状态（`period <= 0`）直接用 A 层，不闪。
- **闭合态按重心对齐**。渲染机位是按全开态锁定的，闭壳时蚌体整体上移 13px；运行时按每帧的 alpha 质心补一个平移，让图案始终钉在圆心。

## 已知边界

- **只支持 Windows**。单实例用的是 Win32 命名互斥量，透明分层窗口也是 Windows 的做法。
- **球径改很大时会糊**。素材基准是 105px，130px 以上是放大出来的；想更清晰得按新尺寸重渲。
- **DSH 端口每次都变**。桌面球会扫回环端口找它，扫的瞬间（启动后 1~2 秒）状态可能显示为断开。
- **桌面球不在 git 里**。75 MB 的二进制放 Release，源码在 `desktop-pet/`，要自己打包看[从源码构建](#从源码构建)。
- **提示音用的是 winsound**。自定义音效会被转成 44.1kHz 单声道 WAV，并统一对齐到 -19.5 LUFS（三个内置音效也是这个响度）。

## 从源码构建

```bash
cd desktop-pet
python -m pip install PySide6 pyinstaller
python -m PyInstaller pet.spec --noconfirm                  # onedir，产物在 dist_new/
powershell -ExecutionPolicy Bypass -File _pack_anim.ps1      # 把 anim/ 和 sounds/ 拷到 exe 旁边
```

产物是 `dist_new\DSH珍珠贝悬浮球\`，整个文件夹放到 `desktop-pet\dist\` 下即可。

> `_pack_anim.ps1` 和 `_swap_dist.ps1` 是作者本机的发布脚本，默认路径指向作者的目录；
> 想复用可以设 `PEARL_SHELL_PET` / `PEARL_SHELL_BUILD` / `PEARL_SHELL_DIST` 覆盖，
> `_swap_dist.ps1 -DryRun` 只打印解析后的路径、不改任何东西。

## 测试

17 个离屏单测，不弹窗、不抢互斥量、不需要显示器：

```bash
cd desktop-pet
python test_shell_ball.py        # 状态→颜色映射
python test_center_frames.py     # 闭合态是否真的居中
python test_disconnected_state.py # 断连灰化
python test_config_push.py       # 本机设置回写插件
python test_settings_layout.py   # 设置窗能拉宽、能压矮、有滚动条
...
```

## 开发与贡献

- `main` 是**发布线**：只接收能给人用的提交，每个版本打一个 tag。
- `dev` 是**开发线**：日常改动先落这里，测完再合回 `main`。

发现 bug 或者想要新功能，用 [Issue 模板](https://github.com/Maris-X/dsh-shell-floatingball/issues/new/choose) 提，
带上版本号、DSH 版本和 `pet-error.log` 会快很多。

## 许可证

[BSD-3-Clause](LICENSE) © 2026 Maris-X

第三方组件保留各自条款，详见 [LICENSE](LICENSE)。
