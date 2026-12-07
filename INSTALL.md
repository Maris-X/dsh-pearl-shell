# 安装与配置

本文假设你已经装了 **DeepSeek Harness 桌面版**，并且能找到它的数据目录（下文记为 `%DSH_HOME%`，
也就是 DSH 安装目录；不确定的话在 DSH 设置里能看到）。

---

## 一、安装插件本体

### 0. 最省事的方式（推荐）

**方式 A · 让 AI 帮你装。** 把这段整段复制给 AI 助手：

> 帮我在 DeepSeek Harness（DSH）里安装插件 `dsh-shell-floatingball`：
> 打开 DSH → 插件 → 添加插件，粘贴包名 `dsh-shell-floatingball` 安装；装完重启一次 DSH。
> 然后确认三件事：设置页出现「珍珠贝悬浮球」分组、桌面出现珍珠贝悬浮球、
> `http://127.0.0.1:<当前端口>/plugins/dsh-shell-floatingball/state` 返回 JSON。
> 桌面球是插件首次启动时自动从 GitHub Releases 下载的（约 75 MB）；
> 如果没出现，按 README 里「如果自动下载失败」那一节手动放一次。

**方式 B · 自己在 DSH 里粘包名。** 在 **插件 → 添加插件** 里粘一个包名就行，
剩下的事（放进 vendor、登记依赖、建 Junction）都由 DSH 自己做：

```
dsh-shell-floatingball
```

装完**重启一次 DSH**。

**方式 C · 从仓库装。** 把上面的包名换成 `github:Maris-X/dsh-shell-floatingball`。

下面 1~3 步是手动安装，只在你想改源码、或者 DSH 的自动安装出问题时才需要看。

### 1. 把仓库放进插件目录

```powershell
# 挑一个位置 clone，然后放进 profile 的 vendor 目录
git clone https://github.com/Maris-X/dsh-shell-floatingball.git
Copy-Item -Recurse .\dsh-shell-floatingball "$env:DSH_HOME\profiles\desktop\vendor\dsh-shell-floatingball"
```

目录名必须是 **`dsh-shell-floatingball`**（和 `package.json` 里的 `name` 一致）。

### 2. 在 profile 里登记

编辑 `%DSH_HOME%\profiles\desktop\package.json`，在 `dependencies` 里加一行：

```json
"dsh-shell-floatingball": "link:D:/DSH/profiles/desktop/vendor/dsh-shell-floatingball"
```

注意：

- 用**正斜杠**更稳（`D:/...`），反斜杠要写成 `D:\\...`
- `link:` 后面是**绝对路径**，指向第 1 步放仓库的位置
- 有些 DSH 版本还需要在 `node_modules` 里建一个指向同一目录的 Junction（没有就别建，重启后看日志）：

```powershell
cmd /c mklink /J "$env:DSH_HOME\profiles\desktop\node_modules\dsh-shell-floatingball" `
              "$env:DSH_HOME\profiles\desktop\vendor\dsh-shell-floatingball"
```

### 3. 重启 DSH

宿主侧代码（`index.js` / `cordis.patch.yml`）只在启动时加载，改完不重启不生效。
重启后进入 **设置**，应该能看到「珍珠贝悬浮球」分组；接口也可以自测：

```powershell
# 端口每次启动都变，先在设置页或日志里找到当前端口
curl http://127.0.0.1:<端口>/plugins/dsh-shell-floatingball/state
```

返回 JSON 就说明宿主侧起来了。

---

## 二、装桌面球（可选）

桌面球是独立进程，不装也能用设置页和状态接口。

### 方式 A：用打包好的（推荐给只是试试的人）

1. 去 [Releases](https://github.com/Maris-X/dsh-shell-floatingball/releases) 挑**带 `win64.zip` 附件**的那一版
   （没有附件的版本只有源码，里面不含桌面球），下载它的 `…-win64.zip`
2. 解压到 `...\vendor\dsh-shell-floatingball\desktop-pet\dist\DSH珍珠贝悬浮球\`
3. 重启 DSH（或右键托盘 → 退出后重开）

> 插件只判断这个文件夹和 exe 在不在，不校验版本号。其实多数时候你**不需要手动做这一步**：
> 插件第一次启动时会自己下载并解压；只有公司网络拦 GitHub 之类的情况下才需要手动放。

目录里应该长这样：

```
desktop-pet\dist\DSH珍珠贝悬浮球\
├── DSH珍珠贝悬浮球.exe
├── _internal\
├── anim\
├── sounds\
└── pet-config.json        ← 第一次启动自动生成
```

### 方式 B：自己构建

```powershell
cd vendor\dsh-shell-floatingball\desktop-pet
python -m pip install PySide6 pyinstaller
python -m PyInstaller pet.spec --noconfirm
powershell -ExecutionPolicy Bypass -File _pack_anim.ps1
# 产物在 desktop-pet\dist\DSH珍珠贝悬浮球\
```

构建需要 Python 3.10+；`_pack_anim.ps1` 负责把 `anim\` 和 `sounds\` 拷到 exe 旁边
（素材在 exe 同级目录，不在 `_internal` 里）。

### 方式 C：只跑源码，不打包

```powershell
cd vendor\dsh-shell-floatingball\desktop-pet
python pet.py
```

调试够用；但源码模式没有单实例互斥量的完整保护，建议调试时先退出正式版。

---

## 三、配置项全表

设置页能改的都在这里；也可以直接写进 `cordis.patch.yml` 的 `config`。

| 键 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `enabled` | bool | `true` | 总开关，关掉后球停摆（`/state` 仍可访问） |
| `soundEnabled` | bool | `true` | 提示音总开关 |
| `soundVolume` | 0~1 | `0.6` | 提示音总音量 |
| `soundOnSuccess` | bool | `true` | 完成时响 |
| `soundOnError` | bool | `true` | 出错时响 |
| `soundOnWaiting` | bool | `true` | 等待确认时响 |
| `activeWindowMs` | ms | `300000` | 完成后仍显示多久（0 = 立即回静息） |
| `includeSubagents` | bool | `false` | 子代理会话算不算 |
| `debugLog` | bool | `true` | 保留最近 100 条事件 |
| `petEnabled` | bool | `true` | 显示桌面球 |
| `petSize` | 28~256 | `70` | 球的直径（1px 步长） |
| `petShowLamp` | bool | `true` | 状态光晕 |
| `petShowProgress` | bool | `true` | 进度环 |
| `petShowBubble` | bool | `true` | 气泡 |
| `petSoundEnabled` | bool | `true` | 桌面球提示音 |
| `petSoundOnSuccess` | bool | `true` | 完成音 |
| `petSoundOnError` | bool | `true` | 出错音 |
| `petSoundOnWaiting` | bool | `true` | 等待音 |
| `petSoundSuccessVolume` | 0~1 | `1` | 完成音音量（再乘总音量） |
| `petSoundErrorVolume` | 0~1 | `1` | 出错音音量 |
| `petSoundWaitingVolume` | 0~1 | `1` | 等待音音量 |
| `petSoundSuccessFile` | string | `""` | 自定义完成音（空 = 内置） |
| `petSoundErrorFile` | string | `""` | 自定义出错音 |
| `petSoundWaitingFile` | string | `""` | 自定义等待音 |

自定义音效直接从设置页「选择…」挑文件即可：桌面球会用 ffmpeg（如果在 PATH 里）
转成 WAV 并归一化到 -19.5 LUFS，然后拷进 `sounds/custom/`。

---

## 四、排错

**设置页里没有「珍珠贝悬浮球」**

- `package.json` 的 `dependencies` 键名要正好是 `dsh-shell-floatingball`
- 目录名要和包名一致
- 改完必须重启 DSH；只看 `vendor` 里的 JS 有没有改是不够的

**桌面球不出现**

- 看 `...\vendor\dsh-shell-floatingball\desktop-pet\dist\DSH珍珠贝悬浮球\` 里有没有 exe
- 看 exe 同级有没有 `pet-error.log`（右键盘 → 退出 → 重开，日志会追加）
- 宿主日志里搜 `dsh-shell-floatingball`，会有「未找到桌面球 exe」「桌面球已启动 pid=…」这类记录

**球在跑但看不见**

- 位置可能落在屏幕外（换过显示器/分辨率）；删掉 `pet-config.json` 里的 `x`/`y`
  或整个文件，重启后会自动回到右下角

**改了球径/颜色没反应**

- 设置页的改动会推给桌面球，但如果桌面球没在跑，就只存在插件里；
  启动桌面球时会先把自己本机配置推回去

**端口对不上**

- 桌面球不写死端口：它扫回环端口找 `/plugins/dsh-shell-floatingball/state`，
  找不到就把自己显示成灰色的「未连接」
