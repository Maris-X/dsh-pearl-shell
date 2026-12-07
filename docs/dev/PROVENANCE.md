# PROVENANCE — dsh-shell-floatingball 来源与许可

本文件记录 `dsh-shell-floatingball` 的各部分代码来源、许可与改写范围，供分发与合规审查使用。

- 插件版本：`0.1.0`
- 本仓库路径：`pearl-shell/`
- 许可：**BSD-3-Clause**（见下文「完整许可文本」）

## 一、上游来源

### 1. `@yunxii/dsh-client-ui-skin-maid-whale-webui` v0.1.1

- 许可：**BSD-3-Clause**
- 版权：`Copyright (c) 2026, yunxi`
- 仓库：<https://github.com/yunxiiQwQ/dsh-maid-whale-UI>（子目录 `maid-whale-webui`）
- 本地安装路径：`<DSH_HOME>\profiles\<profile>\node_modules\@yunxii\dsh-client-ui-skin-maid-whale-webui\lib\index.js`（2134 行）
- 该包同时附带 `LICENSE`（1513 字节，BSD-3-Clause 全文），本文件的「完整许可文本」一节即逐字转载自该文件。

**本项目从该上游改写的部分（宿主侧 Node 代码）：**

| 本插件位置 | 上游位置（`lib/index.js`） | 改写性质 |
| --- | --- | --- |
| `CompanionState` | 795–803 | 逐条沿用状态枚举 |
| `COPY` 中文文案表 | 841–914 | 按主人使用习惯重写为更短的分组文案 |
| `seedNumber` / `statusCopy` / `activityCopy` / `activityStage` / `taskCopy` | 915–948 | 沿用函数结构，文案取自本插件 `COPY` |
| `statePriority` | 949–956 | 沿用优先级数值 |
| `toolActivity` / `toolCallIdOf` / `isUserQuestionTool` | 957–1034 | 沿用判定逻辑 |
| `sessionIdOf` / `isSubagent` / `projectNameOf` / `progressOf` / `detailFor` | 1035–1081 | 沿用取值逻辑 |
| `class CompanionReducer` | 1082–1426 | 精简改写：仅保留本插件所需的事件归约，去掉上游的消息封装 |
| `localSettingsScope` | 1926–1931 | 原来只有 `get`；本插件补上 `watch`/`update` 的自有订阅与通知 |
| `jsonResponse` / `isLoopback` / `readPatch` / `createConfigHandler` | 1932–1996 | 沿用三重校验（loopback / host / origin）与 8192 字节上限、未知键 400 |
| 路由注册方式（`ctx.effect` + `webServer.register({kind:"exact"})`） | `mount` 1997–2124 | 沿用注册与释放约定 |

### 2. 未采用的来源

- **原生 PyQt 桌宠（约 46 MB 的 exe）**：已明确否决，本项目不含任何原生二进制。
- `dsh-dafeiyu`（QCYTSN，MIT）：**未能核实**。`<DSH_HOME>\profiles\<profile>\node_modules` 下不存在该包（既无 `dsh-dafeiyu` 也无 `@qcytsn/dsh-dafeiyu`），故**不主张**任何来自它的代码。若日后确认存在借鉴，需补记于此。

## 二、本插件自身新增（上游没有的宿主侧工作）

以下逻辑**不是**从上游改写的，而是为满足 FROZEN INTERFACE 新写的：

- `SOUND_STATES` 状态 → 提示音种类映射，以及「同一 session 重复进入同一状态不重复计数」的跃迁判定（`CompanionReducer#handle` 的 `transition` 返回值）。
- `StateBoard`：`soundSeq` 单调序号、`events` 环形缓冲（最新在前，上限 50）、`log` 调试行（`HH:MM:SS <event.type> -> <STATE>`，上限 100）。
- `GET /plugins/dsh-shell-floatingball/state` 调试快照端点，以及 `debugLog` 为假时清空 `log`、总开关关闭时仍返回 `{ok:true}` 且 `state` 为 `IDLE` 的行为。
- `Config` 的 15 个键与默认值（`soundVolume 0.6`、`debugLog true`、`activeWindowMs 300000`、`petSize 96` 等）。
  2026-11-15：删除了页面内悬浮球（网页版悬浮球）相关的 5 个键 ——
  `progressEnabled` / `bubbleEnabled` / `bubbleTtlMs` / `position` / `webBallEnabled`。
  `petShowProgress` / `petShowBubble` 是**桌面球**的独立开关，与此无关，保留。
- `unwrapConfig` / `publicConfig`：处理宿主 0.2.1-rc.1 的 `volatile` 包装。

宿主 `settings.register` 在 0.2.1-rc.1 已不存在（服务名为 `settings`，类为 `SettingsForms`），因此本插件用 `ctx.settings?.register?.(…) ?? localSettingsScope(base)` 做兜底，并在 `settings.watch` 不存在时依靠本地 `emit()` 通知自身订阅者。

## 三、完整许可文本（BSD-3-Clause，逐字转载自上游 LICENSE）

```
BSD 3-Clause License

Copyright (c) 2026, yunxi
All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:

1. Redistributions of source code must retain the above copyright notice, this
   list of conditions and the following disclaimer.

2. Redistributions in binary form must reproduce the above copyright notice,
   this list of conditions and the following disclaimer in the documentation
   and/or other materials provided with the distribution.

3. Neither the name of the copyright holder nor the names of its
   contributors may be used to endorse or promote products derived from
   this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE
FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL
DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR
SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER
CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY,
OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
```

## 四、依赖声明说明

`index.js` 的 import 与 `package.json` 的依赖声明**并非**一一对应，这是有意为之：

- `import { isVolatile } from "@deepseek-ai/cosmokit"` —— 已 import。
- `import z from "@deepseek-ai/schemastery"` —— 已 import，并列入 `peerDependencies`。
- `@deepseek-ai/cordis` —— 未直接 import，但按 cordis 插件约定列入 `peerDependencies`。

`@deepseek-ai/cosmokit` **未**写入 `dependencies`/`peerDependencies`。依据与先例：同宿主的 `dsh-self-improved` v0.1.1（`lib/index.js` 第 8 行）同样 `import` 了 `@deepseek-ai/cosmokit`，而其 `package.json` 的 `dependencies`/`peerDependencies` 中**均无**该项——该包由宿主自身提供，属传递依赖。此外 `@deepseek-ai/cordis` 也不在 profile 顶层 `node_modules`（由宿主内部提供），故 peer 声明不会被实际校验。

注意：`package.json` 中**禁止**出现 `engines.dsh` 与任何 `@deepseek-ai/dsh*` peerDependency——宿主的版本门禁只识别 `@deepseek-ai/dsh` / `@deepseek-ai/dsh-*` 前缀，写错会触发门禁失败。本插件的 peer 仅 `cordis` + `schemastery` 两项。
