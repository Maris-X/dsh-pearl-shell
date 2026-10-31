# 鲸鱼悬浮球 —— 待修复 BUG 清单

> 主人随时可能补充新现象，**新报的 bug 一律先记到这里，再决定先修哪个**。
> 状态标记：`待修` / `排查中` / `已修` / `已推迟`
> 维护规则：修完不删条目，把状态改成「已修」并写上修复日志文件名，方便回溯。

最后更新：2026-10-19 18:45（**三条 BUG 全部已修并生效，当前无待修项**）

---

## BUG-001 桌面球右键「设置…」点了没反应，设置窗口不出现

| 项 | 内容 |
| --- | --- |
| 状态 | **已修 + 实机已验证**（exe 与宿主 `index.js` 双半均已生效，2026-10-19 已重启确认） |
| 报障时间 | 2026-10-18 00:12 |
| 涉及半边 | 宿主 `index.js` + 桌面球 `pet.py` |

**现象**：右键悬浮球 → 菜单里点「设置…」，什么都不会发生。没有设置窗、没有报错弹窗、`pet-error.log` 里也没内容。

**根因（有实验证据）**：宿主 `index.js` 拉起 exe 时传了 `spawn(..., { windowsHide: true })`。
Windows 收到这个参数会用 `STARTUPINFO.wShowWindow = SW_HIDE` 启动子进程，Qt 之后创建的**新顶层窗口会继承这个隐藏状态**：
窗口对象建出来了、`QWidget.isVisible()` 也是 `True`，但 Win32 的 `WS_VISIBLE` 没置位 → 屏幕上什么都不显示。

矩阵实验（同一台机、同一个 exe，只改 spawn 参数）：

| detached | windowsHide | 结果 |
| --- | --- | --- |
| true | **true**（当时的写法） | 设置窗创建但永远不可见 |
| true | false | 设置窗 20ms 内正常显示 |
| false | true / false | 进程直接退出（所以 detached 必须保留） |

**为什么之前没查出来**：不抛异常、`isVisible()` 返回 True，所以既没有日志也没有「窗口没创建」的迹象；而且球窗口本身是 Tool 窗口，Tool 窗口不受这个隐藏状态影响，看起来一切正常。

**修法**：
1. `index.js`：删掉 `windowsHide: true`（**真根因**，已加注释锁死，防止以后被加回来）
2. `pet.py`：新增 `_force_show()`，开设置窗后补一次 Win32 `ShowWindow(SW_SHOW)`（防御层，换别的启动方式也不会再中招）

**验证**：
- 源码态：被 `windowsHide=true` 拉起时，修复前 `settings_dlg_visible=False`，修复后 `True`
- 新 exe 重打包后实机验证：DSH 自动拉起的进程，点「设置…」→ **20~30ms 内设置窗可见**，
  内容正常（显示「DSH 端口 12496 / 已连接 / 完成」），`pet-error.log` 无内容
- 证据截图：`desktop-pet/repro/evidence_settings_dialog.png`
- 复现脚本留在 `desktop-pet/repro/`（`repro_spawn_matrix.mjs` / `repro_click_settings.py` / `repro_qt_showstate.py`）

详见 `修复日志/2026-10-18_右键设置不显示.md`

---

## BUG-002 有对话在跑，悬浮球却显示「完成」

| 项 | 内容 |
| --- | --- |
| 状态 | **已修 + 单元测试回归通过 + 已实机生效**（2026-10-19 18:27 DSH 已重启，新代码已加载） |
| 报障时间 | 2026-10-18 00:12 |
| 修复时间 | 2026-10-19 18:15 |
| 涉及半边 | 宿主 `index.js`（状态聚合）+ 网页球/桌面球（共用 `/state`） |

**现象**：附件截图里 DSH 正在跑一轮对话（「准备运行命令」），悬浮球上却是绿色的「完成」气泡 +「这一轮顺利完成啦」。

**已确认的事实**：`/state` 的 `snapshot.state` 是 `SUCCESS`，但同时 `snapshot.tasks` 数组里**确实有另一个 session 是 `WORKING`**：

```
snapshot.state         = SUCCESS
snapshot.tasks[0]      = SUCCESS  (session-12d6f2e2…)
snapshot.tasks[1]      = WORKING  (session-a0fdad98…)   ← 主人截图里正在跑的那个
```

**根因（已确认，有单元测试复现）**：`index.js` 里 `select()` 用 `statePriority` 排序取第一条，
而那张表的数值是「状态严重程度」：`WAITING 60 > ERROR 50 > SUCCESS 40 > WORKING 30 > THINKING 20`。

**SUCCESS(40) 比 WORKING(30) 高**，所以只要有任何会话刚跑完，它就会被挑中并压住还在跑的会话。
这正是「有对话在跑、球却显示完成」。`tasks()` 也用同一张表，所以数组顺序也把 SUCCESS 排前面。

复现（单元测试，直接 new 出 reducer 喂事件）：

```
A 走完 turn/start→turn/end = SUCCESS，B 在 tool/call = WORKING
修复前 select() → session-A SUCCESS   ← 错，就是主人看到的现象
```

**修法**：新增 `activePriority` 表专门给会话择优用，语义改成
「进行中的状态 > 已结束的状态」：

```
WAITING(60) > WORKING(50) > THINKING(40) > ERROR(30) > SUCCESS(20) > IDLE(0)
```

- `select()` 与 `tasks()` 都改用 `activePriority`
- 保留 `WAITING` 最高：要人确认的事最该被看见
- `ERROR` 压在 `SUCCESS` 之上，但都低于进行中状态 —— 一个会话报错不该盖住另一个在跑的事实
- 删掉旧 `statePriority`，避免以后又被误用

**验证**（7 个场景全 PASS）：

| 场景 | 期望 | 结果 |
| --- | --- | --- |
| A=SUCCESS, B=WORKING | 选 B | ✅ session-B WORKING |
| A=SUCCESS, B=THINKING | 选 B | ✅ session-B THINKING |
| A=ERROR, B=WORKING | 选 B | ✅ session-B WORKING |
| A=WORKING, B=WAITING | 选 B | ✅ session-B WAITING |
| A=SUCCESS, B=SUCCESS | 选更新的 B | ✅ session-B |
| 单会话 WORKING（回归） | 仍 WORKING | ✅ session-A WORKING |
| 空 reducer | IDLE | ✅ dsh-host IDLE |

`node --check` 通过；已拷到 `E:\DSH\profiles\desktop\node_modules\dsh-whale-ball\index.js`。

**已实机生效（2026-10-19 18:40 复验）**：DSH 进程启动时间 18:27:10 晚于 `index.js` 拷贝进已安装目录的时间 18:11:05，
说明新代码已被加载。此时 `/state`（端口 11272）返回：

```
state  = WORKING
tasks  = [4f274b8c:WORKING]      ← 只挑进行中的那条，不再是 SUCCESS
log    = 100                      ← 不是僵尸看门狗的空 reducer（那会是 0）
```

三条同时成立：接口 200、状态是进行中、log 非零 —— 证明是**新代码的活 fiber 在应答**，不是旧闭包。

详见 `修复日志/2026-10-19_多会话状态聚合.md`

---

## BUG-003 DSH 设置页里没有「小鲸鱼悬浮球」标签页

| 项 | 内容 |
| --- | --- |
| 状态 | **已修 + 实机已验证** |
| 报障时间 | 2026-10-18 00:12 |
| 修复时间 | 2026-10-19 14:40 ~ 16:50 |
| 涉及半边 | 网页侧 `client.js` + `package.json` |

**现象**：DSH 设置界面里找不到这个插件的设置标签页，改不了插件配置。

**根因（两个，均非「插件被停用」）**：

1. **注册层级选错**：设置页注册在 `settings.plugins.tab`（「内置插件」里的二级 tab），
   而该 slot 由 `client-ui-settings-plugins` 声明、且常有层级/挂载时序问题，实机里一直不出现。
   改成一级导航项 `settings.section`（与 `dsh-self-improved` order:27、`dsh-theme-endfield` order:35 同模式）后立即可见。
2. **观测手段一直失败，导致误判「代码没生效」**（这条才是拖了几轮的真凶）：
   - 截图时窗口是**最小化**状态（`IsIconic=True`），截到的是桌面壁纸 → 误判「没渲染」
   - 探针打点写在 `return ctx.slots.register(...)` **之后** → 永远执行不到 → 误判「register 没触发」
   - 本机**没有** `bsk` CLI（BrowserSkill 只有 npm 包没二进制），无法直接看前端

**修法**：
1. `client.js`：`ctx.slots.inject("settings.plugins.tab", …)` → `ctx.slots.inject("settings.section", …)`，
   `id: "whale-ball"`、`order: 60`、`label: () => t("nav")` 保持 thunk
2. `package.json`：`dsh.client` 补 `"immediately": true`
3. 改用「信标回传」观测（`fetch` 到本地 8791 收集服务器），并修正打点为「先赋值再打点」

**验证**（2026-10-19 16:40 实机端到端）：
- 设置页左侧导航共 13 项，第 12 项为「小鲸鱼悬浮球」：
  `插件 / 自动化任务 / 账号与余额 / 通用设置 / 模型 / 内置插件 / Agent预设 / Aqua玻璃主题 / 自进化记忆 / OurFreeModel / 插件市场 / 【小鲸鱼悬浮球】 / bili设置`
- 点进去渲染出 **19 个复选框**，第一个是主人点名要的：
  `{"label":"网页版悬浮球（在页面内显示）","checked":true,"disabled":false}`
- 其余含：启用悬浮球、启用提示音、显示进度环、显示气泡消息、启用桌面悬浮球、进度计入子代理、记录调试日志
- 交付态确认：`client.js` 源 = 已安装（SHA256 `720719A213F5…AC5A`，69264 B），
  已清理全部探针（无 `__beacon`、无 `8791`）
- 2026-10-19 18:00 复检：`GET /plugins/??dsh-whale-ball/client.js&rev=4774b0a1645f` → **200**，
  66983 字节，含 `settings.section` 与「网页版悬浮球」

**给主人的用法**：左下角**账号菜单 → 设置**（或 `Ctrl+,`）→ 左侧点「小鲸鱼悬浮球」。
入口不在侧边栏，也不在「内置插件」里 —— 这大概是之前觉得「没有标签页」的直接原因。

详见 `修复日志/2026-10-19_设置页无悬浮球标签.md`

---

## 记录模板

```
## BUG-00N <一句话标题>
| 状态 | 待修 |
| 报障时间 | YYYY-MM-DD HH:mm |
| 涉及半边 | 宿主 index.js / 网页 client.js / 桌面球 *.py |
**现象**：
**根因**：（没查清就写「待查」，不许编）
**修法**：
**验证**：
```
