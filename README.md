# DSH 珍珠贝悬浮球插件 · dsh-pearl-shell

一个 [DeepSeek Harness](https://github.com/deepseek-ai) 插件：把 DSH 会话的实时状态，
翻译成一个**浮在所有窗口之上的桌面悬浮球**，外加网页内悬浮球、状态提示音和进度显示。

> 珍珠蚌造型：空闲时合上，任务进行中张开露出珍珠；珍珠颜色跟随状态变化
> （蓝=进行中 / 橙=等待确认 / 绿=完成 / 红=出错）。

## 两个半边

| 半边 | 文件 | 生效方式 |
| --- | --- | --- |
| **宿主侧** | `index.js` | 装进 DSH 插件目录后重启 DSH |
| **网页侧** | `client.js` | 装好后刷新页面（支持 HMR 热重载） |
| **桌面球**（可选） | `desktop-pet/` → PyInstaller 打包 | 打包后可执行文件放 `desktop-pet/dist/` 下 |

**桌面球是可选组件。** 只想要网页里的球，把 `petEnabled` 关掉即可，不需要 Python 环境。

> 为什么桌面球必须是独立进程：DSH 宿主窗口没有开放「无边框 / 透明 / 永远置顶」的
> 窗口能力，网页球只能待在页面里，没法浮在所有应用之上。

## 安装

### 1. 装插件本体

```bash
# 方式一：插件市场装（如果已上架）
# 方式二：本地开发
git clone https://github.com/Maris-X/dsh-pearl-shell.git
cd dsh-pearl-shell
```

把整个目录放到 DSH 的插件目录下（例如 `$DSH_HOME/profiles/desktop/node_modules/dsh-pearl-shell/`），
并确保它在 profile 的 bundles 列表里。改完 `index.js` 需要**重启 DSH**。

### 2. 桌面球（可选）

需要 Python 3.10+ 和 PySide6：

```bash
cd desktop-pet
python -m pip install PySide6 pyinstaller
python -m PyInstaller pet.spec --noconfirm    # onedir 模式
# 产物：dist/DSH珍珠贝悬浮球/DSH珍珠贝悬浮球.exe
```

把产物放到 `desktop-pet/dist/` 下，`index.js` 会自动找到并拉起它。
也可以直接双击 exe 单独运行。

> ⚠️ 构建产物不在仓库里。仓库只含源码和动画素材。

## 配置

在 DSH 的设置页里能找到「珍珠贝悬浮球」分组，或在 `cordis.patch.yml` 里写：

```yaml
- id: pearl-shell
  name: dsh-pearl-shell
  config:
    enabled: true
    position: right-bottom    # right-bottom / left-bottom / right-top / left-top
    includeSubagents: true
    webBallEnabled: false
    petEnabled: true
    petSize: 96               # 桌面球直径（28~256）
    petShowLamp: true         # 珍珠显示状态颜色
    petShowProgress: true     # 外圈进度环
    petShowBubble: true       # 气泡提示
    petSoundEnabled: true     # 状态提示音
```

## 状态机

`IDLE / THINKING / WORKING / WAITING / SUCCESS / ERROR / DISCONNECTED`

- 优先级 `activePriority`：`WAITING 60 > WORKING 50 > THINKING 40 > ERROR 30 > SUCCESS 20`
- 终态余温 `activeWindowMs`（默认 5 分钟）：超过窗口回 IDLE
- 悬浮球开合：活跃状态张开；完成/出错后 **10 分钟**无新任务则合上

## 目录结构

```
pearl-shell/
├── index.js              宿主侧：状态归约、配置、/state 与 /config 路由
├── client.js             客户端：网页内悬浮球 + 提示音 + 设置页
├── package.json          插件清单
├── cordis.patch.yml      补丁层
└── desktop-pet/          桌面球（Python + PySide6）
    ├── pet.py            主窗口：几何、绘制顺序、交互
    ├── core.py           配置、状态机（ShellState）、DSH 端口扫描
    ├── shell_anim.py     序列帧播放器（只贴图，不做实时变形）
    ├── shell.py          代码绘制版贝壳（素材缺失时的兜底）
    ├── art.py            进度环、状态光晕等基础绘制
    ├── settings_ui.py    设置对话框
    ├── preview_ui.py     设置页里的状态预览（与真机同一套绘制）
    ├── panel_ui.py       状态面板
    ├── bubble.py         气泡提示
    ├── sound.py          提示音
    ├── make_sequence.py  离线生成开合序列帧 → anim/frames/
    ├── anim/             动画素材（源图 + 生成的帧）
    ├── tools/            排查/构建辅助脚本（不参与打包）
    └── test_*.py         离屏测试
```

## 动画素材

开合动画是**离线预生成的序列帧**，运行时只按帧贴图，不做实时几何变换：

```bash
cd desktop-pet
python make_sequence.py     # 重新生成 anim/frames/（10 套调色板 × 9 帧）
```

- `anim/frames/{white,blue,green,orange,red}_{normal,dim}/00..08.png`
- 每套调色板都有「正常 / 闪烁暗」两版，运行时按状态和闪烁相位切换
- 想换造型：替换 `anim/` 里的源图，再跑一次 `make_sequence.py`

## 测试

```bash
cd desktop-pet
python test_shell_anim.py      # 序列帧、留白、四色调色板、逐帧推进
python test_shell_ball.py      # 圆球不裁切、开合状态机、状态色
python test_outline_ring.py    # 进度环描边、流光、颜色方向
python test_settings_dialog.py # 设置页构造与读写
```

全部是 `QT_QPA_PLATFORM=offscreen` 离屏测试，不弹窗口、不抢互斥量。

宿主侧的测试：

```bash
node test-bug004.mjs
```

> 宿主依赖（`@deepseek-ai/*`）只在已安装目录能解析，测试脚本会把源码临时拷过去再 import。

## 已知限制

- 桌面球只能在 Windows 上跑（用了 Win32 命名互斥量做单实例）
- DSH 的本地端口每次启动都会变，桌面球会主动扫描回环端口
- 桌面球 exe 不进仓库，需要自己打包

## 许可

BSD-3-Clause
