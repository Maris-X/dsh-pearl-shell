# 珍珠贝悬浮球插件 —— 新对话接续说明

> 新开一个对话时，让它先读这个文件，就能立刻接着干活。
> 最后更新：**2026-11-01 22:40**（BUG-006 屏幕外不可见已修并自愈验证；Git 最新 `f58e774`）

---

## ✅ 当前状态（2026-11-01 22:40 实测，全部正常）

| 项 | 值 |
| --- | --- |
| `/state` | `WORKING`（正常跟随） |
| 配置键 | **20**（含 `activeWindowMs=300000`） |
| 桌面球 | exe **2090213 B**（2026-11-01 22:23:01，含右键「重启悬浮球」+ 屏幕外自愈） |
| 球窗口 | rect `1632,944`，`visible=True`，在屏幕内 |
| `pet-error.log` | 不存在（无异常） |
| Git | https://github.com/Maris-X/dsh-shell-floatingball ，最新提交 `f58e774` |

**已修完的 BUG：001 / 002 / 003 / 004 / 005 / 006 全部已修并验证，当前无已知待修项。**

> ⚠️ **推 GitHub 走代理**：直连会 `Recv failure: Connection was reset`。
> 用 `git -c http.proxy=http://127.0.0.1:7897 -c https.proxy=http://127.0.0.1:7897 push`，
> 或先 `git config --global http.proxy http://127.0.0.1:7897` 一次配好。

---

## ⚠️ 路径纠正（非常重要，2026-11-01 发现）

**真实生效位置是 `E:\DSH\profiles\desktop\vendor\dsh-shell-floatingball\`，不是 `node_modules\`。**

`profile\package.json` 里写着：

```json
"dsh-shell-floatingball": "link:E:/DSH/profiles/desktop/vendor/dsh-shell-floatingball"
```

也就是说 `node_modules\dsh-shell-floatingball` 只是个 **link（快捷方式）**。
往 `node_modules` 里拷文件能生效（链接会写到 vendor），但：

- **删除/改名要动 vendor**，动 node_modules 那个链接本身会把链接搞坏
- 判断「装的到底是哪份」时，看**运行中进程的 Path**，不要看 node_modules

---

## 🆕 右键「重启悬浮球」（2026-11-01 新增）

右键菜单 → 「重启悬浮球」→ 球拉起新进程并退出自己。

- 新进程带 `--restart`，会等旧进程释放互斥量 `Global\DSHWhaleBallSingleton`（最多 8 秒）
- 详见 `修复日志\2026-11-01_右键重启悬浮球.md`
- ⚠️ 改了 `pet.py` 必须重新打包 exe 才生效

---

## 🔴 最紧要的一件事（2026-10-22，已解决，留档）

**BUG-004 已修完并实机验证通过**（2026-11-01 复核，`activeWindowMs` 正常生效）。

- 症状：没有对话在跑，球却常驻红色「出错了 / 任务好像遇到一点问题呢」
- 根因：会话记录**没有过期概念**。历史某次 `turn/end` 是 `error`（会话
  `session-1b804344-3ee8-4d25-bb10-160b9cb2b318`，2026-10-22 20:21:27 三次 429/超时），
  它一直躺在 `sessions` Map 里，`ERROR(30) > SUCCESS(20)` 于是永远被 `select()` 选中。
  **归约逻辑没错，球没撒谎**，错在「谁该被显示」的生命周期管理。
- 修法（方案 A，主人 20:45 拍板）：`index.js` 引入 **`activeWindowMs` 活跃窗口**（默认 5 分钟），
  `select()` 与 `tasks()` 都只挑「进行中」或「刚刚结束且没再收到新事件」的会话；
  全都不活跃 → 返回 IDLE 静息态。新增第 **20** 个配置键 `activeWindowMs`。
- ⚠️ **BUG-005 是它的补丁**：`turn/end(blocked)` 也会产生 WAITING，
  当时把它当「永远活跃」，导致归档会话永久卡「等你确认」。见下一条。

---

## 🔴 BUG-006：球在跑、有声音、但桌面上看不到（2026-11-01 已修）

- 症状：进程在跑、`/state` 正常、有提示音，屏幕上就是没有球
- 定位信号：**「有声音但看不见」⇒ 事件循环正常，问题只在窗口**
- 根因 1：`_restore_position()` 直接按 `pet-config.json` 的坐标 move，**没做屏幕边界检查**。
  实测存着 `x=2486`，而屏幕只有 1707 宽 → 永久待在屏幕外。
  `_snap_back_into_screen()` 早就有，但启动路径上漏了调用。
- 根因 2：`toggle_visibility()` 从屏幕外 `show()`，用户点托盘「显示」看着像没反应。
- 修法：启动恢复坐标后 clamp；`show()` 前先 clamp；新增 `_watch_screens()`
  监听 `primaryScreenChanged/screenAdded/screenRemoved`，运行中拔副屏也能拉回来。
- 验证：配置故意写 `x=9999 y=9999`，启动后窗口自动到 `1632,944`（屏内），`visible=True`
- 详见 `修复日志\2026-11-01_球在跑但看不见.md`

---

## 🔴 BUG-005：会话归档后永久卡「等你确认」（2026-11-01 已修）

- 症状：球一直显示「等你确认」，正在跑的会话顶不上来
- 根因：`#isActive()` 把 `WAITING` 一律当「永远活跃」，但
  `turn/end` 且 `reason.kind === "blocked"` 也产生 WAITING（`phase: turn-end`），那是终态。
  归档 ≠ 销毁，宿主不发 `session/disposed`，这条记录永久留在 Map 里，priority 60 压死 WORKING 50。
- 修法：判活跃改用 **`turnActive`**，不再看状态名。
  turn 内的 WAITING（审批、用户提问）永远显示；turn-end 的 WAITING 走 5 分钟余温。
- 验证：单测 **30 passed / 0 failed**（含「审批等待一小时后仍显示」的回归）
- 详见 `修复日志\2026-11-01_WAITING永久卡住.md`

---

## ⚠️ 最新进展（2026-10-19，优先看这段）

### 已完成并实机验证：设置页「珍珠贝悬浮球」标签

设置页左侧导航现在**确实有「珍珠贝悬浮球」**，点进去有 19 个开关（2026-10-22 起是 **20** 个，多了「活跃窗口」`activeWindowMs`），含主人在意的网页版球开关。
打开方式：**左下角账号菜单 → 设置**（或 `Ctrl+,`）→ 左侧点「珍珠贝悬浮球」。

验证到的导航列表（13 项，珍珠贝球排第 12）：
`插件 / 自动化任务 / 账号与余额 / 通用设置 / 模型 / 内置插件 / Agent预设 / Aqua玻璃主题 / 自进化记忆 / OurFreeModel / 插件市场 / 【珍珠贝悬浮球】 / bili设置`

验证到的开关（节选，第一个即主人点名要的）：
`{"label":"网页版悬浮球（在页面内显示）","checked":true}`、`启用悬浮球`、`启用提示音`、`显示进度环`、`显示气泡消息`、`启用桌面悬浮球` …

### 改法（关键）
把注册层级从**二级 tab** 改成**一级导航项**：
- 旧：`ctx.slots.inject("settings.plugins.tab", …)` → 挂在「内置插件」里，实机看不到
- 新：`ctx.slots.inject("settings.section", …)` → 独立左侧导航项，与 `dsh-self-improved`(order:27)、`dsh-theme-endfield` 同模式
- 代码：`client.js` 里 `SETTINGS_ENTRY_ID="pearl-shell"`、`name:"settings.section"`、`order:60`、`label:()=>t("nav")`
- `package.json` 的 `dsh.client` 补了 `"immediately": true`

### 重要教训（别再踩）
1. **注册其实一直是成功的**，之前"看不到"是**观测失败**，不是代码错。
2. 打点千万别写在 `return ctx.slots.register(...)` **后面** —— 永远执行不到，会误判"没注册"。
3. 截图前先确认窗口不是最小化（`IsIconic=True` 时截到的是桌面壁纸），要先 `ShowWindow(hwnd,9)`。
4. 本机**没有** bsk 浏览器工具（`bsk` CLI 不存在），排查前端靠"信标回传"：
   在 `client.js` 里加 `fetch(http://127.0.0.1:8791/b?...)`，本地起收集服务器收（脚本在 `desktop-pet/_probe_archive/_beacon_server.mjs`）。
   改完 client.js 后 **client-hmr 每 500ms 轮询 mtime，约 15 秒内浏览器自动重载该 bundle**，不用手动刷新。
   注入器同样在 `desktop-pet/_probe_archive/_inject_beacon10.mjs`（⚠️ 仅排查用，产物必须清理干净）。
   > 2026-10-19 已把 265 个探针临时文件统一归档到 `desktop-pet/_probe_archive/`，需要时去那里翻。

### 当前文件状态（干净、已装好、哈希一致）
| | 大小 | SHA256 |
|---|---|---|
| 源 `pearl-shell/client.js` | 69264 B | `720719A213F5…AC5A` |
| 已装 `E:\DSH\profiles\desktop\node_modules\dsh-shell-floatingball\client.js` | 69264 B | 同上 |

已确认无探针残留（无 `__beacon`、无 `8791`）。备份在 `_backup_20261019_143917/` 与 `_backup_beacon/`。

### 下次开工只剩文档收尾 → **已于 2026-10-19 18:15 全部完成** ✅
1. ✅ `待修复BUG/BUG清单.md`：BUG-003 已标「已修 + 实机已验证」，附 13 项导航 / 19 个开关证据
2. ✅ 新建 `修复日志/2026-10-19_设置页无悬浮球标签.md`（症状→根因→修法→验证→5 条教训）
3. ✅ 新建 `运行日志/2026-10-19_18-10_设置页标签修复后基线.md`
4. ✅ `desktop-pet/` 下 265 个探针临时文件已归档到 `desktop-pet/_probe_archive/`
5. 仍需**口头提醒主人**：设置入口在左下角账号菜单里，不在侧边栏

### 挂起未修
- **BUG-004**（无对话却常驻显示「出错了」）**代码已修、已部署、等重启验证**，见本文顶部。
- BUG-002（多会话聚合）18:20 修完：新增 `activePriority` 表，
  让「进行中」压过「已完成」（`WAITING 60 > WORKING 50 > THINKING 40 > ERROR 30 > SUCCESS 20`）。
  7 个场景单元测试全 PASS，已拷到已安装目录。
  ✅ **2026-10-19 18:27 DSH 已重启**（进程启动 18:27:10 > 代码拷贝 18:11:05），新代码已加载生效。
  复验（端口 **11272**）：`/state` → `state=WORKING`、`tasks=[4f274b8c:WORKING]`、`log=100`，正常。

### 环境提醒
Web GUI 端口**会变**：12496 → 1303 → 7396 → 1524 → 11272 → **3665**（2026-10-22 20:50 采样值，重启后再变）。
重启后要重新确认：`Get-NetTCPConnection -State Listen | Where-Object { $_.LocalPort -gt 1000 }`
node：`E:\DeepseekHarness\resources\runtime\primary-runtime\dependencies\node\bin\node.exe`
**查 bundle 必须用 node fetch**，PowerShell 的 `Invoke-WebRequest` 会把 URL 里的 `??` 当通配符，永远返回假 404。

---

## 一、插件是干什么的

从 `@yunxii/dsh-client-ui-skin-maid-whale-webui` 里把「珍珠贝悬浮球」单独拆出来的独立插件，
要的是它的**进程提示音**和**进度显示**，外加：

- 网页版悬浮球（右下角，可拖动）
- **桌面版悬浮球 exe**（悬浮在所有窗口之上，可拖到桌面任意位置）
- DSH 设置界面里的开关/调试页

拆成两半：

| 半边 | 文件 | 生效方式 |
| --- | --- | --- |
| 宿主侧 | `index.js` | **必须重启 DSH** |
| 网页侧 | `client.js` | **刷新页面**（有 HMR，约 1 秒） |
| 桌面球 | `desktop-pet/*.py` → 打包 exe | 改完要重新打包 + 换 exe |

---

## 二、当前状态（2026-10-17 深夜）

### 已修好并验证

| 项 | 状态 |
| --- | --- |
| 设置页没有「珍珠贝悬浮球」标签页 | ✅ 根因已修（见下） |
| 状态永远是常亮绿、识别不到对话 | ✅ 根因同上 |
| 右键球的「设置…」卡死 | ✅ 改成延后 + 非模态 |
| 右键球的「设置…」点了没反应（窗不显示） | ✅ 根因：宿主 `windowsHide:true` 让 Qt 新窗口继承 SW_HIDE |
| exe 随 DSH 自动启停 | ✅ 已验证 |
| 单实例（不会开两个球） | ✅ 命名互斥量 |
| 异常日志 | ✅ 写 `pet-error.log` |

### 主人说「还是稍微有点问题」，具体问题待他补充

—— 2026-10-18 已补充，状态更新到 2026-10-19：
- BUG-001 右键设置不显示 → **已修 + 实机验证**
- BUG-002 多对话状态下球显示「完成」→ **已修 + 单元测试 7 场景通过**（待重启 DSH 后实机复验）
- BUG-003 设置页没有插件标签页 → **已修 + 实机验证**（根因是注册层级选错 + 观测手段失败）

排查请先看 `待修复BUG/BUG清单.md` 和下面「五、快速自检」。

---

## 三、本次最大的根因（务必记住）

**`dshmarket` 的禁用清单把插件强制停用了。**

```
E:\DSH\profiles\desktop\.dsh-market\state.json
{"disabled":["dsh-auto-checkpoint","dsh-shell-floatingball"], ...}
```

市场每次启动都调 `setEntryDisabled(name, true)`，日志里写 `plugin kept off: dsh-shell-floatingball`。

**为什么之前查不出来：** 旧版 `index.js` 有个 `setInterval` 看门狗定时器。
插件被停用后 fiber 销毁了，但普通定时器**不会跟着死**，它拿着空 reducer 的旧闭包继续应答 `/state`
→ 表面看接口 200、数据永远是 IDLE。

**修法：**

1. `.dsh-market/state.json` 的 `disabled` 里删掉 `dsh-shell-floatingball`
2. `cordis.patch.yml` 加 `disabled: false`（让市场自己认账，不再反弹）
3. 拆掉那个僵尸看门狗，路由改回挂 `ctx.effect`

---

## 四、关键路径

| 用途 | 路径 |
| --- | --- |
| 插件源码 | `E:\DSH_Chat\DSH_Common\dsh-shell-floatingball\` |
| 已安装（真实生效） | `E:\DSH\profiles\desktop\node_modules\dsh-shell-floatingball\` |
| 桌面球源码 | `pearl-shell\desktop-pet\` |
| 桌面球 exe | `pearl-shell\desktop-pet\dist\DSH珍珠贝悬浮球\DSH珍珠贝悬浮球.exe` |
| profile 配置 | `E:\DSH\profiles\desktop\cordis.patch.yml` |
| 市场禁用清单 | `E:\DSH\profiles\desktop\.dsh-market\state.json` |
| 运行日志 | `pearl-shell\运行日志\` |
| 修复日志 | `pearl-shell\修复日志\` |
| **待修复 BUG 清单** | `pearl-shell\待修复BUG\BUG清单.md` ← 主人随时补充 |
| 本次复现脚本/证据 | `pearl-shell\desktop-pet\repro\` |
| 桌面端总排查记录 | 作者桌面上的《珍珠贝悬浮球插件-问题排查记录.md》（未入库） |

**改完源码要拷贝到已安装目录才生效**（`index.js` / `client.js` / `desktop-pet\dist\...`）。

---

## 五、快速自检

```powershell
# 1) 插件状态接口（端口从 DSH 窗口或 netstat 查，2026-10-22 采样时是 3665）
node -e "fetch('http://127.0.0.1:<端口>/plugins/dsh-shell-floatingball/state').then(r=>r.json()).then(j=>{const s=j.snapshot;console.log(s.state,'keys='+Object.keys(j.config).length,'win='+j.config.activeWindowMs,'tasks='+s.tasks.length);s.tasks.forEach(t=>console.log(' ',String(t.sessionId).slice(0,26),t.state))})"
# 期望：keys=20、win=300000、tasks 里只有真正在跑/刚结束的会话

# 2) 完整自检（配置键 + 状态跟随）
E:\University\Python\python3\python.exe "E:\DSH_Chat\DSH_Common\dsh-shell-floatingball\desktop-pet\verify_live.py" <端口>

# 3) 客户端 bundle 是否真的被服务（404 = 插件没加载）
#    rev 用 rev.cjs 算，或看下面
E:\University\Python\python3\python.exe "E:\DSH_Chat\DSH_Common\dsh-shell-floatingball\desktop-pet\check_dsh.py"

# 4) 市场有没有又把插件停了
Get-Content "E:\DSH\profiles\desktop\.dsh-market\state.json" -Raw

# 5) 桌面球的异常
Get-Content "E:\DSH\profiles\desktop\node_modules\dsh-shell-floatingball\desktop-pet\dist\DSH珍珠贝悬浮球\pet-error.log"
```

**判断诀窍：**

- `/state` 返回 200 但 `phase=no-session` 且 `log=0` → 宿主没收到事件，或插件被停用
- `/plugins/??dsh-shell-floatingball/client.js&rev=xxx` 返回 **404** → 插件没被加载（先查市场禁用清单）
- 接口返回 200 但数据不对 → 先问「**谁在应答它**」，别急着改数据逻辑
- 球显示的**状态/颜色不对**但 `/state` 数据自洽 → 是 `select()` 挑错了会话（生命周期问题），
  不是归约算错了。先看 `snapshot.tasks` 全量，**别急着改 `#turnEnd`**（BUG-004 就是这么绕进来的）

---

## 六、踩过的坑（别再踩）

| 坑 | 正确做法 |
| --- | --- |
| 服务没写进根 `inject` | `ctx.<服务>` 抛错、`ctx.get()` 返回 undefined |
| 在 `ctx.inject([...], cb)` 里注册路由 | 回调 ctx 是收窄的临时作用域，路由会被销毁 |
| 用 `ctx.effect` 挂路由析构 | DSH 重载会摘掉且不重建（但本次已改回 effect，配合 market 修复） |
| 加 `setInterval` 看门狗绕过现象 | **不要**——根因修好后它变成新故障源 |
| 用 `spawn(..., { windowsHide: true })` 拉起 GUI 子进程 | **禁止**——它给 `STARTUPINFO.wShowWindow` 塞 SW_HIDE，Qt 之后建的新顶层窗口会继承隐藏态（`isVisible()` 返回 True 但 HWND 不可见）。**2026-10-18 血的教训** |
| `print` 调试打包后的 exe | `console=False` 时完全看不见，必须写文件日志 |
| 删目录时递归进 junction | 会把真实目标删掉（这次差点删光 profile 插件） |
| 直接改 `node_modules` 不备份 | 插件更新后改动被静默覆盖 |
| 说「重启就好」 | 本次说了三次都是错的，先查配置再下结论 |
| 在非挂架目录上手写 import 测试 | 解析不到 `@deepseek-ai/*` 依赖。做法：把源码 `readFileSync` 到 `.asar-tmp\dsh\_wb_test_index.js`（=app.asar 的完整解包副本）再 import，测完删掉 |
| 用 `.asar-tmp` 之外的地方验证宿主行为 | `E:\DeepseekHarness\resources\app.asar\dsh` 作为目录**不存在**，只能按 asar 索引读 `app.asar` 本体，或读 `.asar-tmp\dsh\` 契约副本 |
| 判「会话有没有新事件」用只在状态变化时推进的计数器 | 用每个事件都推进的 `updatedAt`。`assistant/chunk` 不走 `#update`，用它会让旧终态永远保鲜 |
| 改 `select()` 忘了改 `tasks()` | 两个都要 filter，否则气泡/任务列表还读旧数据，症状只改一半 |

---

## 七、环境备忘

- Python：`E:\University\Python\python3\python.exe`（3.13.2，含 PySide6 6.12 + PyInstaller 6.22.3）
- Node：`E:\DeepseekHarness\resources\runtime\primary-runtime\dependencies\node\bin\node.exe`（v24）
- DSH CLI：`E:\DeepseekHarness\resources\runtime\cli\bin\dsh.cmd`
- 打包：`python -m PyInstaller pet.spec --noconfirm`（**onedir 模式**，onefile 在本机会报 `Could not create temporary directory`）
- 桌面球默认：50px 球（+24% 投影 ⇒ 74×74 窗口）、30fps、右下角、托盘图标
- 状态灯规则：空闲/完成=常亮绿，进行中=**闪烁蓝**，等待确认=快闪橙，出错=常亮红
- 活跃窗口：`activeWindowMs` 默认 **300000 ms（5 分钟）**。终态（完成/出错）在这个窗口内仍会显示，
  且一旦该会话又来了新事件就立刻作废；超出窗口回 IDLE 静息（球常亮绿）。
  设 `0` = 结束即回静息；上限 3600000。
