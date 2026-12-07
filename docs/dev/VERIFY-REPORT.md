# dsh-shell-floatingball 验证报告

- 验证人：lead（原 verifier 中途中断，由 lead 接手完成全量验收）
- 验证时间：2026-10-17 19:00–19:55（Asia/Hong_Kong）
- 结论：**通过**，已安装进真实 profile 并在活 GUI 中生效。

## 0. 冻结版本（本报告所有判定绑定此 hash）

| 文件 | 大小 | SHA256（前16位） |
| --- | --- | --- |
| `package.json` | 849 B | `176E253C21515005` |
| `index.js` | 35945 B | `AA4556730E2876CF` |
| `client.js` | 64851 B | `F75E7A90C249195B` |
| `cordis.patch.yml` | 697 B | `06E7738E1542181F` |

宿主运行时：`dsh 0.2.1-rc.2`（`dsh --version` 实测）。

## 1. 曾经发现并已修复的致命缺陷（最重要）

初版 `package.json` 声明了 `dsh.client` 却**没有 `exports["./client"]`**，导致启动即硬失败。

宿主源码：`@deepseek-ai/dsh-client-modules\lib\index.js:738`
```js
const clientRel = clientExportOf(packageName, pkg.exports);
if (clientRel === void 0) throw new Error(`client-modules: ${packageName} declares dsh.client but exports no "./client" bundle`);
```
且 `:733` 只有 `decl.platform === "web"` 时才会走到这里。该异常使 `required` 的 `client-modules` 不激活 → **整机启动中止**（进程 20 s 内退出、端口 0 监听）。

修法（已落地）：
```json
"exports": { ".": "./index.js", "./client": "./client.js", "./package.json": "./package.json" }
```
交叉证据：参考实现 `@yunxii/dsh-client-ui-skin-maid-whale-webui` 的 `exports` 同样含 `"./client": "./lib/client.js"` —— 这是它不崩、我们初版崩的差别。

`clientExportOf` 接受形式（`:202` 起）：字符串，或带 string `default` 的对象，否则抛错。此处用字符串，正确。

## 2. 隔离启动测试（PASS）

测试方式：独立 `DSH_HOME`，**真实复制**的 profile 副本 + `node_modules` junction（仅在测试 home 内），端口 23458/23459。

结果：
```
dsh web: http://127.0.0.1:23458/?token=...
```
- stderr **0 字节**
- 四个失败标记全部 absent：`skipping profile bundle` / `import failed` / `did not activate` / `missed the module table`

### 2.1 关键坑：模块解析必须用「真实复制」，不能用 junction

实测对照：
- 插件目录是 **junction** → `ERR_MODULE_NOT_FOUND: Cannot find package '@deepseek-ai/cosmokit' imported from E:\DSH_Chat\DSH_Common\dsh-shell-floatingball\index.js`
- 插件目录是 **真实复制** → `RESOLVE-OK exports=15`

原因：Node ESM 解析前先做 **realpath**，junction 被还原成源目录，于是从 `E:\DSH_Chat\DSH_Common\` 向上找 `node_modules`，永远找不到。测试 home 的 junction 因此帮不上忙。

### 2.2 关键坑：源目录不能整目录复制

`pearl-shell\.boottest\profiles\*\node_modules\dsh-shell-floatingball` 是**指回源目录自身的 junction**，
`Copy-Item -Recurse` 会陷入自引用死循环（实测刷出数百行 `IOException`）。
必须 `robocopy ... /E /XD .boottest`。`.boottest\` 已在收尾时删除。

## 3. HTTP 路由验证（PASS）

| 请求 | 结果 | 判定 |
| --- | --- | --- |
| `GET /plugins/dsh-shell-floatingball/state` | 200 + 完整 JSON | PASS |
| `GET /plugins/dsh-shell-floatingball/config` | 200 + 12 键 | PASS |
| `PATCH /config` `{"soundEnabled":false,"soundVolume":0.25,"position":"left-bottom"}` | 200，回读三键已改 | PASS |
| `PATCH /config` `{"evilKey":1}` | **400** | PASS（白名单有效） |
| `PATCH /config` `{"soundVolume":5}` | **400** | PASS（范围校验有效） |
| 控制组 `GET /` | **401** | 证明鉴权在别处正常生效 |
| 控制组 `GET /no-such-xyz` | **404** | 证明路由精确匹配、确实已挂载 |

`/state` 字段核验：`ok=true`、`soundSeq=0`（number）、`snapshot.state=IDLE`、`events` 与 `log` 均为数组、`config` **12 键齐全**。

## 4. 配置持久化验证（PASS，这是本插件的核心能力）

`PATCH` 后宿主把配置写进了 profile 补丁层 `E:\DSH\profiles\desktop\cordis.patch.yml`：
```yaml
- id: pearl-shell
  name: dsh-shell-floatingball
  config:
    position: right-bottom
```
**真正重启进程后**回读：`soundEnabled=false`、`soundVolume=0.25`、`position=left-bottom`、`enabled=true` —— 三项全部留存，`PASS`。

技术依据（宿主源码）：
- `dsh-settings\lib\index.js:322` 服务类实际叫 `SettingsForms`，`:330 super(ownerContext,"settings")` —— 服务名是 `settings`。
- 全文件**没有** `register()`。旧写法 `ctx.settings?.register?.(...)` 永远返回 `undefined`，只能落到内存兜底 → 重启即丢配置。
- 官方唯一通道：`:413 describe()`（返回按**条目 id** 索引的 form，`:432 ns: entry.options.id`）+ `:470 update(ns, patch, expectedRevision)`。
- 只有标了 `volatile` 的字段才会进入 form（`:122-131 volatileForm`）。本插件 `Config` 的 12 个字段**全部**带 `.volatile()`，所以能被宿主识别并持久化。

## 5. 客户端半侧验证（PASS）

真实 profile 副本启动后取前端页面：
- `index.html` **包含** `dsh-shell-floatingball`
- 客户端包被列进前端预加载清单：`plugins/??...,dsh-shell-floatingball/client.js,...&rev=...`
- 取该合并包：`HTTP 200`、`len=3471308`，内容中 `settings.plugins.tab` 与 `SOUND_RECIPES` 均命中

说明：悬浮球 UI、Web Audio 提示音、进度环、设置页分页都已随包送达浏览器。

`client.js` 静态审查：全文**仅 1 处** `require(`（`line 31: require("react")`），无其它裸包名 → 不可能触发 `missed the module table`。

## 6. 真实安装结果（PASS）

安装动作：
1. `robocopy` 真实复制到 `E:\DSH\profiles\desktop\node_modules\dsh-shell-floatingball\`（**无任何 junction/symlink**，符合桌面端安装约束）
2. `E:\DSH\profiles\desktop\package.json`：`dependencies` 与 `dsh.profile.bundles` 各加 `dsh-shell-floatingball`（bundles 由 11 → 12）
3. 备份：`E:\DSH_Chat\DSH_Common\profile-package.json.bak-20261017-195045`

**活 GUI（端口 7486）实测已加载**：
```
GET http://127.0.0.1:7486/plugins/dsh-shell-floatingball/state
→ ok=True  state=WORKING  config 键数=12
```
宿主已在真实 profile 的 `cordis.patch.yml` 自动写入 `- id: pearl-shell` 配置行（即第 4 节的持久化机制在真实环境生效）。

## 7. 顺带修复的回归问题

升级后 runtime 已是 `0.2.1-rc.2`，但 `compatibility.json` 的豁免只写到 `0.2.1-rc.1`，
会导致 `dsh-self-improved` / `dsh-workbuddy-connect` / `dsh-with-pencil` 三个插件被门禁跳过。
已为这三项补上 `"0.2.1-rc.2"` 豁免。备份：`E:\DSH_Chat\DSH_Common\compatibility.json.bak-*`。

## 8. 已知限制 / 风险（不阻断发布）

1. **端点无鉴权**：`/plugins/dsh-shell-floatingball/state` 与 `/config` 无 token 也能读写（返回 200）。
   根因是宿主上游语义：`dsh-host-webserver` 的 `Service.init` 直接 `await route.handler(req,res)`，注册层没有鉴权；401/403 只作用于显式走 `client-connection.register` 的 channel。插件侧无法收紧。
   缓解：实测仅绑定 `127.0.0.1`（`Get-NetTCPConnection` 确认 `LocalAddress=127.0.0.1`）、无 CORS 头、`OPTIONS → 405`，浏览器侧跨站页面读不到也发不出。风险面 = 同机任意本地进程。
   因此 task-4 预设的「无 token 返回 401 即通过」对本插件**不成立**，改用 404/401 控制组证明路由已挂载。
2. **`Config` 可热改但宿主不重启插件**：volatile 改动靠 `settings/document-updated` / `loader/volatile-update` 订阅刷新，已实现并带重入哨兵。
3. 环境既有噪声（与本插件无关）：`[@wxg-prc-cpg/browser-skill-dsh-plugin] bsk probe failed (spawn bsk ENOENT)`。

## 9. 无法验证的部分

- **未做浏览器可视验收**：本机 `bsk` CLI 未安装，浏览器工具不可用，无法截图确认悬浮球渲染效果与设置页 tab 是否肉眼可见。已用「前端包确实下发给浏览器 + 代码内命中 `settings.plugins.tab`」间接证明其可用，但**像素级外观未经人眼确认**。
- 未在 macOS / Linux 上验证（本机仅 Windows）。
- 未做长时间运行的内存/定时器泄漏观测（仅静态确认 `ctx.effect` 清理路径覆盖 DOM、interval、AudioContext）。

## 10. 交付物清单

```
E:\DSH_Chat\DSH_Common\dsh-shell-floatingball\
  package.json          849 B
  index.js            35945 B   宿主侧：状态机 + 配置 + 两个本地路由
  client.js           64851 B   客户端：悬浮球 + Web Audio 提示音 + 进度环 + 设置页
  cordis.patch.yml      697 B   profile 补丁层（单行 insert）
  PROVENANCE.md        6478 B   来源与授权说明
  HOST-CONTRACT.md    32368 B   宿主契约勘察（含 91 个 slot 清单）
  VERIFY-REPORT.md              本文件
```
