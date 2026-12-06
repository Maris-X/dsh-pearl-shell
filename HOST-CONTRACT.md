# dsh-pearl-shell 宿主契约（DSH Desktop 0.2.1-rc.1）

> 目的：让 `dsh-pearl-shell` 的客户端半侧**在任何情况下都不会导致 Web 起不来**。
> 每条结论都附「文件 : 行号 + 原文摘录」。行号以本机实际安装的 0.2.1-rc.1 为准。
> 证据根：
> - 宿主（只读）：`E:\DSH_Chat\DSH_Common\.asar-tmp\dsh\node_modules\@deepseek-ai\`（= `E:\DeepseekHarness\resources\app.asar\dsh\`）
> - 现网 profile（只读）：`E:\DSH\profiles\desktop\node_modules\`

---

## 0. 结论速览：照抄即可的最小安全形态

`package.json`（**只写这两段，不要写 `inject`、不要写 `external`**）：

```json
{
  "type": "module",
  "main": "lib/index.js",
  "exports": {
    ".": "./lib/index.js",
    "./client": "./client.js"
  },
  "dsh": {
    "bundle": { "patch": "./cordis.patch.yml" },
    "client": { "platform": "web" }
  }
}
```

`client.js`（浏览器半侧）必须是 **factory 注册形态**，服务依赖写在 bundle 自己的 `exports.inject` 里：

```js
window.__ModuleLoader__.load({
  id: "dsh-pearl-shell",
  factory: (require) => {
    const React = require("react")            // 平台种子词，永远可用
    const { jsx } = require("react/jsx-runtime")
    // ... 组件 ...
    const inject = ["slots", "configForms"]   // cordis 服务名，不是包名
    const apply = (ctx) => {
      ctx.slots.inject("settings.plugins.tab", () => ctx.slots.register(
        { name: "settings.plugins.tab", id: "pearl-shell", order: 60, label: () => "珍珠贝悬浮球" },
        () => React.createElement("div", null, "hello"),
      ))
    }
    return { apply, inject }
  },
})
```

三条铁律（下面第 6、7 节展开）：

1. **`dsh.client.inject` / `dsh.client.external` 里写的是「包名」，不是服务名。** 服务名（`slots`、`configForms`）属于 bundle 的 `exports.inject`。
2. **不要声明任何种子词**（`react`、`@deepseek-ai/dsh-client-ui-primitives` 等 11 个）。它们已在冻结的模块表里，声明反而制造漂移面。
3. **能用「宿主半侧注入」就绝不动 `dsh.client`**。同类插件 `dsh-whale-widget` 完全不声明 `dsh.client`，靠注入行把 UI 送到页面 —— 这是本项目要抄的正解（见第 7 节）。

---

## 1. Q1 — `package.json` 的 `dsh` 块：两个 `inject` 千万别混

### 1.1 校验器只认这四个字段

`.asar-tmp\dsh\node_modules\@deepseek-ai\dsh-client-modules\lib\index.js:62-76`

```js
function parseDshClient(pkgName, value) {
	if (value === void 0) return void 0;
	if (typeof value !== "object" || value === null) throw new Error(`client-modules: ${pkgName} has a non-object dsh.client declaration`);
	const decl = value;
	if (typeof decl.platform !== "string") throw new Error(`client-modules: ${pkgName} dsh.client.platform must be a string`);
	const inject = optionalStringArray(pkgName, "dsh.client.inject", decl.inject);
	const external = optionalStringArray(pkgName, "dsh.client.external", decl.external);
	if (decl.immediately !== void 0 && typeof decl.immediately !== "boolean") throw new Error(`client-modules: ${pkgName} dsh.client.immediately must be a boolean`);
	return { platform: decl.platform, ...inject !== void 0 ? { inject } : {}, ...external !== void 0 ? { external } : {}, ...decl.immediately !== void 0 ? { immediately: decl.immediately } : {} };
}
```

要点：
- `platform` **必填且必须是字符串**（L66）。
- `inject`、`external` 可选，但**只接受字符串数组**；成员非字符串即抛错（L47-51 `optionalStringArray`）。数组里写对象/数字会当场炸掉整个组合。
- 额外字段会被忽略（L70-75 只挑这四个），但**别依赖**：真正的门是下面 1.4。

### 1.2 `dsh.client.inject` = **包名列表**，管的是「运行时到达顺序」

`.asar-tmp\dsh\node_modules\@deepseek-ai\dsh-client-modules\lib\client.js:789-792`

```js
for (const packageName of row.inject) {
	const dependency = this.graphRows.get(packageName);
	if (dependency !== void 0) await this.arriveDependency(row.id, dependency, [], visited);
}
```

- 键是 `graphRows`，也就是**启动图里的 package row**；查不到就**静默跳过**（`dependency !== void 0` 才等）。
- 所以 `inject` 里写不存在的包**不会立刻报错**，但它**不会等任何东西** —— 如果 bundle 随后 `require(...)` 那个东西，就撞下面 1.5 的致命错误。
- 真实用法见宿主官方包，列表里全是包名：

`.asar-tmp\dsh\node_modules\@deepseek-ai\dsh-client-ui-settings-plugins\package.json`

```json
"dsh": {
    "client": {
      "inject": [
        "@deepseek-ai/dsh-client-locale",
        "@deepseek-ai/dsh-client-ui-settings"
      ],
      "platform": "web"
    }
  }
```

`.asar-tmp\dsh\node_modules\@deepseek-ai\dsh-client-modules\package.json`（极端例子，**空数组**合法）

```json
"dsh": {
    "client": {
      "platform": "web",
      "inject": [],
      "immediately": true
    }
  }
```

### 1.3 `dsh.client.external` = **种子表之外的模块请求**（构建期纯度门的镜像）

`.asar-tmp\dsh\node_modules\@deepseek-ai\dsh-client-modules\README.zh.md:51`

> 外壳初始化一张冻结的模块表（[`PLATFORM_MODULES`](../web/README.zh.md#the-shared-module-table)）；每个动态 bundle 都精确针对该基座解析其 external。`dsh.client.external` 只添加基座之外的精确请求；系统会将每个请求解析到其指定的动态包 row 或完全匹配的静态表键。纯类型 import 会被擦除，不产生请求。组合阶段会拒绝畸形请求、缺失提供方、自请求与同步请求环。

真实用例只有一种：跨插件 require 别人的客户端 bundle，此时写 `<包名>/client`。

`.asar-tmp\dsh\node_modules\@deepseek-ai\dsh-api-session-controller\package.json`（另有 5 个同形态）

```json
"external": [
        "@deepseek-ai/dsh-api-gateway/client"
      ]
```

组合期会校验自请求与环（`.asar-tmp\...\dsh-client-modules\lib\index.js:431`、`:435`）：

```js
if (cycleStart !== -1) throw new Error(`client-modules: module graph cycle ${[...open.slice(cycleStart), entry.id].join(" -> ")} — a requested package row must precede its consumers, and factory-form CJS cannot deliver partial exports`);
...
if (dependency === entry) throw new Error(`client-modules: "${entry.id}" requests module "${name}" that it answers itself — a row must not declare its own package in dsh.client.external`);
```

### 1.4 缺 `exports["./client"]` 会直接炸

`.asar-tmp\...\dsh-client-modules\lib\index.js:738`

```js
if (clientRel === void 0) throw new Error(`client-modules: ${packageName} declares dsh.client but exports no "./client" bundle`);
```

### 1.5 历史事故的准确机制（`require(...) missed the module table`）

`.asar-tmp\...\dsh-client-modules\lib\client.js:833-841`

```js
const require = (spec) => {
	edges.add(spec);
	if (this.seed.has(spec)) return this.seed.get(spec);
	const id = stripClientSuffix(spec);
	const record = this.loadCache.get(id);
	if (record !== void 0) return record.exports;
	if (this.factories.has(id)) return this.materialize(id).exports;
	throw new Error(`client-modules: require("${spec}") missed the module table — not a platform seed word, not a materialized module, and no registered package factory (a build-time externals drift, or a dynamic dependency that did not arrive)`);
};
```

解析顺序是**种子表 → 已记忆模块 → 已注册 factory**，三者都没有就抛。同义的异步路径在 `:886`：

```js
throw new Error(`client-modules: cannot resolve "${specifier}" — not a seed word, not a materialized module, and not a row in the boot graph (the runtime mirror of the bundle purity gate)`);
```

**结论**：`dsh.client.inject`/`external` 本身写错包名不会直接抛；真正让整个 Web 起不来的是**bundle 里 `require()` 了一个没有供给方的 specifier**（即 L840）。声明字段的作用是「把供给方排到消费方之前」；声明与实际 require 不一致 → 供给方没到 → L840。所以：**`inject`/`external` 必须与 bundle 里真实出现的 `require()` 严格一一对应**，而 pearl-shell 只要只用 11 个种子词，就一个都不用声明。

### 1.6 `@deepseek-ai/cordis` 实际版本

`E:\DSH_Chat\DSH_Common\.asar-tmp\dsh\node_modules\@deepseek-ai\cordis\package.json`

```json
"name": "@deepseek-ai/cordis",
"version": "4.0.5",
```

profile 里**没有**独立的 `cordis` 目录（已核对 `E:\DSH\profiles\desktop\node_modules` 无 `cordis*`）；cordis 由宿主提供。因此 `peerDependencies` 写 `"@deepseek-ai/cordis": "^4.0.1"`（`dsh-self-improved` 与 `@deepseek-ai/dsh-client-ui-aqua` 都这么写）可被 **4.0.5 满足**；宿主源码树里也是 `4.0.1`/`4.0.2` 级别。注意 `@deepseek-ai/dsh-client-ui-aqua` 声明了 `^4.0.1` 且在实际安装环境中正常工作，可作范例。

### 1.7 为什么「`inject: []` 也能拿到 `ctx.slots`」

因为 **`ctx.slots` 是 cordis 服务，由 `dsh-client-ui-renderer` 提供**，与 `dsh.client.inject` 无关：

`.asar-tmp\dsh\node_modules\@deepseek-ai\dsh-client-ui-renderer\lib\client.js:1348`

```js
super(ctx, "slots");
```

而 bundle 自己的 `exports.inject` 才是服务依赖声明。现网工作实例 `@yunxii/dsh-client-ui-skin-maid-whale-webui`：

`E:\DSH\profiles\desktop\node_modules\@yunxii\dsh-client-ui-skin-maid-whale-webui\package.json`

```json
"dsh": {
    "bundle": { "patch": "./cordis.patch.yml" },
    "client": { "inject": [], "platform": "web" }
  }
```

同包 `lib\client.js:1004` 与 `:1185-1186`

```js
const inject = ["slots"];
...
exports.apply = apply;
exports.inject = inject;
```

→ **`dsh.client.inject: []` 完全不妨碍 `ctx.slots`**。服务可见性只取决于 bundle 的 `exports.inject`。

---

## 2. Q2 — 平台种子模块表：11 个词，冻结，绝不声明

### 2.1 权威来源（外壳里写死）

`.asar-tmp\dsh\node_modules\@deepseek-ai\dsh-web-frontend\dist\assets\index-CN7NIWNw.js:190`

```js
function SZ(){return{react:sC,"react/jsx-runtime":uC,"react-dom":mC,"react-dom/client":yC,"@deepseek-ai/cordis":Fb,zod:Zj,"@tanstack/react-virtual":Yj,"@deepseek-ai/dsh-client-store":wI,"@deepseek-ai/dsh-client-ui-slots":SI,"@deepseek-ai/dsh-client-ui-primitives":zU,"@deepseek-ai/dsh-client-ui-dockkit":xZ}}
```

**这 11 个 specifier 无需任何声明即可同步 `require`：**

| # | specifier | | # | specifier |
|---|---|---|---|---|
| 1 | `react` | | 7 | `@tanstack/react-virtual` |
| 2 | `react/jsx-runtime` | | 8 | `@deepseek-ai/dsh-client-store` |
| 3 | `react-dom` | | 9 | `@deepseek-ai/dsh-client-ui-slots` |
| 4 | `react-dom/client` | | 10 | `@deepseek-ai/dsh-client-ui-primitives` |
| 5 | `@deepseek-ai/cordis` | | 11 | `@deepseek-ai/dsh-client-ui-dockkit` |
| 6 | `zod` | | | |

### 2.2 种子表如何进入解析器

`.asar-tmp\...\dsh-client-modules\lib\client.js:681`

```js
this.seed = new Map(Object.entries(options.staticModules));
```

JSDoc（同文件 `:982`、`:988`）

```js
* Raw boot graph, platform seed, and optional bundle transport.
...
staticModules: options.staticModules,
```

### 2.3 解析顺序（种子优先）

`.asar-tmp\...\dsh-client-modules\lib\client.js:835`（同步 require）、`:879`（异步 import）

```js
if (this.seed.has(spec)) return this.seed.get(spec);
...
if (this.seed.has(specifier)) return this.seed.get(specifier);
```

### 2.4 宿主官方 bundle 实际 require 的就是这几样

`.asar-tmp\dsh\node_modules\@deepseek-ai\dsh-client-ui-plugin-manager\lib\client.js`（前 40 行）

```js
let react_jsx_runtime = require("react/jsx-runtime");
let react = require("react");
let react_dom = require("react-dom");
let _deepseek_ai_dsh_client_ui_primitives = require("@deepseek-ai/dsh-client-ui-primitives");
let _deepseek_ai_dsh_client_ui_slots = require("@deepseek-ai/dsh-client-ui-slots");
let _deepseek_ai_dsh_client_store = require("@deepseek-ai/dsh-client-store");
```

（`dsh-client-ui-plugin-market`、`dsh-experimental-client-ui-cot-translation` 同形态；cot-translation 还 require `zod`。）

> 注意：这 4 个 `@deepseek-ai/dsh-client-*` 包在 `.asar-tmp` 与 profile 里**都没有独立目录**（已核对：`node_modules\@deepseek-ai` 下无 `dsh-client-ui-primitives`/`-slots`/`-store`/`-dockkit`）。它们**只以种子词形式存在于前端 bundle 中**（已核对 4 个名字都 PRESENT 于 `index-CN7NIWNw.js`）。因此**永远不要把种子词写进 `dsh.client.external`**，也**不要**写进 `peerDependencies` 当真去装 —— 会解析失败。

### 2.5 启动图必须存在

`.asar-tmp\...\dsh-client-modules\lib\client.js:109`（`parseBootManifest`）

```
client-modules: window.__DSH_BOOT__ is missing or not an object
```

---

## 3. Q3 — 槽位名（设置页白屏 ＝ 槽位名写错）

### 3.1 权威槽位账本（全 91 个 key 已枚举）

`.asar-tmp\dsh\node_modules\@deepseek-ai\dsh-cordis-client-runner\lib\client.js` 内含完整契约（`grep 'key: "'` 列出全部，本次已跑）。设置相关的是：

| 行号 | key | kind | scope |
|---|---|---|---|
| 6401 | `sidebar.settings` | — | 设置入口占位 |
| 5244 | **`settings.plugins.tab`** | list | root |
| 5292 | `settings.section` | list | root |
| 4966 | `settings.general.item` | — | General 区里的一行 |
| 5196 | `settings.onboarding` | — | 首次引导 |
| 4658 | `plugins.item` | list | root |
| 4745 | `plugins.tab` | list | root |
| 4711 | `plugins.row.config` | keyed | root |
| 5433 | `shell.overlay` | — | 全屏浮层 |

### 3.2 `settings.plugins.tab` —— 「插件」页里的一个标签页

`.asar-tmp\...\dsh-cordis-client-runner\lib\client.js:5244-5267`

```js
key: "settings.plugins.tab",
kind: "list",
scope: "root",
summary: "One page inside the Plugins settings section.",
registerOptions: [
  { name: "id",    requirement: "required", type: "string",
    doc: "Your cell key. Use an id of your own: a fresh id is added beside the shipped entries, while reusing a shipped id puts you in THAT cell and replaces it. Owners that filter by id address you by it." },
  { name: "order", requirement: "optional", type: "number",
    doc: "Position among the entries, ascending (default 0)." },
  { name: "label", requirement: "optional", type: "string | (() => string)", ... }
]
```

- **`id` 必填**（`requirement: "required"`，L5252）；**用新 id 会新增一个标签页，复用宿主已有 id 会替换掉那一页**（L5254 原文）。
- `label` 可传函数 → 每次都重读，切换语言无需重注册（L5266）。

声明方（`declare`）与渲染方：

`.asar-tmp\dsh\node_modules\@deepseek-ai\dsh-client-ui-settings-plugins\lib\client.js:208-210`

```js
children: { "settings.plugins.tab": {
					kind: "list",
					scope: "root"
```

同文件 `:68`（真正渲染贡献）

```js
children: renderSlot("settings.plugins.tab", {}, { only: single.id })
```

同文件 `:178`/`:183`/`:193`（标签页清单与订阅）

```js
const version = ctx.slots.getVersion("settings.plugins.tab");
tabs = ctx.slots.entries("settings.plugins.tab").map((entry) => ({
const offLedger = ctx.slots.subscribe("settings.plugins.tab", listener);
```

官方贡献者（**照抄这个写法**）：

`.asar-tmp\dsh\node_modules\@deepseek-ai\dsh-client-ui-settings-plugin-inventory\lib\client.js:757-758`

```js
ctx.slots.inject("settings.plugins.tab", () => ctx.slots.register({ name: "settings.plugins.tab", ...
```

官方示例（runner 契约自带，**最可靠的可执行样板**）：

`.asar-tmp\...\dsh-cordis-client-runner\lib\client.js:5240`

```js
example: "return {\n  inject: ['slots'],\n  apply(ctx) {\n    ctx.slots.inject('settings.onboarding', () => ctx.slots.register(\n      { name: 'settings.onboarding', id: 'my-entry', order: 100, label: 'My entry' },\n      () => React.createElement('div', null, 'hello'),\n    ))\n  },\n}"
```

### 3.3 `settings.plugin.item` 是**死槽位** —— 白屏的真凶

- `.asar-tmp` 全树 grep `settings\.plugin\.item`（另试 `settings\.plugin\.card`、`plugin\.item`）→ **零命中**。该名字在 0.2.1-rc.1 **不存在任何声明**。
- 现网三个插件仍在用它：

| 文件 | 行号 |
|---|---|
| `E:\DSH\profiles\desktop\node_modules\@yunxii\dsh-client-ui-skin-maid-whale-webui\lib\client.js` | `:75  const SLOT_NAME = "settings.plugin.item";` |
| `E:\DSH\profiles\desktop\node_modules\dshmarket\client\client.js` | `:15492-15493` |
| `E:\DSH\profiles\desktop\node_modules\dsh-workbuddy-connect\lib\client.js` | `:3181-3182` |

- `@deepseek-ai/dsh-client-ui-aqua` 已经**从死槽位迁移走**，注释是决定性证据：

`E:\DSH\profiles\desktop\node_modules\@deepseek-ai\dsh-client-ui-aqua\lib\client.js:3885-3907`

```js
// 原来注册的是 { name: "settings.plugin.item", key: NS, ... } ← keyed 槽位；
// 但 0.2.0 的「插件」页已改为把设置页注册进 settings.plugins.tab
// （声明为 { kind: "list", scope: "root" }，用 id + order + label，官方
// dsh-client-ui-settings-plugin-inventory 就是这么注册的）。
// settings.plugin.item 在整个宿主里已找不到声明，继续用它卡片不会出现。
ctx.slots.inject("settings.plugins.tab", () => ctx.slots.register({
  name: "settings.plugins.tab", id: "aqua", order: 20, label: () => "Aqua 玻璃主题", ...
```

**React #130（undefined element type）＝ 槽位名不存在 → `renderSlot` 拿不到组件 → 渲染 `undefined`。** 所以设置页白屏**不是**组件写错，而是**槽位名写错**。pearl-shell 一律只用第 3.1 节表里的名字。

### 3.4 注册 API 形态（不要写成 `register(name, Component)`）

`.asar-tmp\dsh\node_modules\@deepseek-ai\dsh-client-ui-renderer\lib\client.js:1813-1816`

```js
SlotRegistry.prototype.register = function register(rawOptions, component) {
	const options = rawOptions;
	return this.ctx.effect(() => this["_register"](options, component), "slots.register()");
};
```

→ **第一参是描述对象**（含 `name`/`id`/`order`/`label`），**第二参是组件**。

延迟安全注册（宿主未声明时先挂起，声明后自动补注册）：

同文件 `:1368`（`inject(key, callback)`）与 `:1394`

```js
const disposeEffect = ctx.effect(callback, `slots.inject(${JSON.stringify(key)}): declaration`);
```

只读账本 API：`:1542 entries(key)`、`:1591 subscribe(key, fn)`、`:1599 getVersion(key)`。

### 3.5 其他常用活槽位（均已确认宿主有声明）

`plugins.item`（`:4658`）、`plugins.tab`（`:4745`）、`settings.general.item`（`:4966`）、`conversation.composer`、`conversation.input.right`、`conversation.session.header.actions`、`sidebar.right.pane.tab`、`shell.overlay`、`shell.bottom`、`sidebar.brand.mark`、`sidebar.brand.name`。

---

## 4. Q4 — `configForms`：提供方、形态、懒获取

### 4.1 提供方（lead 的问题答案）

**`configForms` 由 `@deepseek-ai/dsh-client-ui-settings`（客户端包）提供**，不是 `dsh-settings`、也不是 runner。

`.asar-tmp\dsh\node_modules\@deepseek-ai\dsh-client-ui-settings\lib\client.js:1252` 与 `:1270`

```js
var ConfigForms = class extends _deepseek_ai_cordis.Service {
...
super(ctx, "configForms");
```

JSDoc（同文件 `:1245-1251`）

```js
* The settings domain's base service. Features that own a preference reach the
* settings transport through this service rather than a shared function: the
* client bundle purity gate forbids cross-plugin value imports and directs
* cross-plugin collaboration through cordis services
```

### 4.2 三个 API

同文件：

- `:1287-1289` `describe()` → 返回共享镜像（schema 内省 / 已服务命名空间清单）
  ```js
  describe() { return this.mirror; }
  ```
- `:1294-1301` `get(entryId)` → 某个宿主插件条目的**全局共享**表单
  ```js
  get(entryId) {
  	const existing = this.forms.get(entryId);
  	if (existing !== void 0) return existing;
  	const form = new ConfigFormController(this.owner, { namespace: entryId }, this.mirror, this.schema);
  	this.forms.set(entryId, form);
  	this.mirror.ensure();
  	return form;
  }
  ```
  → **共享且有缓存**：**不要自己 `dispose()`**（`this.forms` 由提供方在 `:1275-1278` 统一清理）。
- `:1315` `whileServed(namespaces, register)` → 等宿主真的服务了某个命名空间再注册（部署里没组合该 owner 时**页面不留痕**）。

### 4.3 消费方必须 `inject: ["configForms"]`

宿主官方消费方（`.asar-tmp\...\dsh-client-ui-theme\lib\client.js:2013`、`:2028`）

```js
"configForms"
...
const theme = new ThemeRuntime(ctx, ctx.configForms.get(THEME_SETTINGS_NAMESPACE));
```

其他官方消费方（均在同一处 `inject` 里列出 `"configForms"`）：`dsh-client-locale:1494`、`dsh-client-ui-chat:13054`、`dsh-client-ui-conversation:19445`、`dsh-client-ui-settings-general:1069`、`dsh-client-ui-agent-preset:2259`、`dsh-client-ui-permission-presets:728`、`dsh-experimental-client-ui-cot-translation:895`。

### 4.4 实测可用的第三方样板（含踩坑注释）

`E:\DSH\profiles\desktop\node_modules\dsh-self-improved\client.js:103`

```js
var inject = ["slots", "locale", "configForms"];
```

同文件 `:972-982`

```js
ctx.slots.inject("settings.section", function () {
  return ctx.slots.register({
    name: "settings.section",
    id: SETTINGS_ENTRY_ID,
    order: 27,
    label: function () { return t("nav"); },
    locale: NS
  }, function (props) { ... });
});
```

同文件 `:958-969`（两个必须记住的坑）

```js
* 注意：`ctx.configForms.get(id)` 返回的 entry 表单**没有 load() 方法**
* （load 属于 describe 镜像）。之前误调 form.load() 会在 useEffect 里抛
* TypeError，被插槽错误边界吞掉后渲染成空 div —— 设置页白屏的真正原因。
...
var mirror = ctx.configForms.describe();
```

→ **白屏的第二个成因**：在渲染期调用 `ctx.configForms.get(id).load()` 抛 `TypeError`，被插槽错误边界吞掉 → 空 `div`。要刷新就读 `describe()`（它有 `ensure()`/`load()`）。

### 4.5 懒获取（服务可能晚于本插件就绪）

`dsh-self-improved\client.js:946-969` 的写法是「不要在模块顶层抓 `ctx.configForms`，在需要时经 `ctx` 取，并 try/catch」。pearl-shell 照做。

### 4.6 `settingsScope` 已不存在

`E:\DSH\profiles\desktop\node_modules\@deepseek-ai\dsh-client-ui-aqua\lib\client.js:3752-3757`

```js
// ctx.settingsScope.bind({ namespace: NS }) 移除：settingsScope 已不存在
// （全宿主 0 处提供，改名为 configForms），保留会直接让插件加载失败
```

→ **写 `settingsScope` 会让插件加载失败**（服务不存在）。

---

## 5. Q5 — 客户端能用的 UI 包

**能同步 `require` 的 UI 包只有第 2.1 节种子表里的这几个**：

- `@deepseek-ai/dsh-client-ui-primitives` —— 基础组件（按钮/卡片等）
- `@deepseek-ai/dsh-client-ui-slots` —— 槽位类型
- `@deepseek-ai/dsh-client-ui-dockkit` —— 停靠
- `@deepseek-ai/dsh-client-store` —— 状态
- `react` / `react/jsx-runtime` / `react-dom` / `react-dom/client`
- `@deepseek-ai/cordis`、`zod`、`@tanstack/react-virtual`

**这些包没有可安装的实体**（宿主 `@deepseek-ai` 目录下无对应目录），只在前端 bundle 内以种子词存在。所以：**不要在 `dependencies`/`peerDependencies` 里写它们去装**，也不要写进 `dsh.client.external`。

如果 pearl-shell 需要种子表**之外**的第三方库（如 `clsx`、`date-fns`）：**自己 bundle 进去**（构建期打进 `client.js`），**不要**指望运行时解析 —— 运行时会走 L840/L886 抛错。

---

## 6. 汇总：字段 → 谁写在哪 → 影响什么

| 位置 | 写什么 | 管什么 | 写错的后果 |
|---|---|---|---|
| `package.json` → `dsh.client.platform` | `"web"` | 是否产出浏览器 bundle | 缺 → 校验抛错（`index.js:66`） |
| `package.json` → `dsh.client.inject` | **包名**数组 | 运行时到达顺序 | 写不存在的包：不报错但不等人 → 后续 `require` 撞 L840 |
| `package.json` → `dsh.client.external` | **种子表之外的包**（`<包名>/client`） | 构建期纯度门 | 自请求/环 → 组合抛错（`index.js:431/435`） |
| `package.json` → `exports["./client"]` | bundle 路径 | 宿主能否找到 bundle | 缺 → 组合抛错（`index.js:738`） |
| bundle → `exports.inject` | **cordis 服务名**（`slots`/`configForms`/`locale`） | 服务可见性 | 少写 → 服务拿不到 |
| bundle → `require(...)` | 种子词 或已声明 external | 模块解析 | 供给方缺失 → **L840 致命，整个 Web 起不来** |
| `ctx.slots.register(...)` | 描述对象 + 组件 | 槽位贡献 | 槽位名错 → **React #130 白屏** |

---

## 7. 两条路线，选一条（给出的建议是选 B）

### 路线 A：声明 `dsh.client`（本仓库要走的形态）

- **只用种子词**，`inject`/`external` 全部省略。
- bundle 用 `window.__ModuleLoader__.load({ id, factory })` 形态，`exports.inject` 写服务名。
- 必须在宿主能拿到 `lib/client.js`（构建产物）之前不启动；缺失会明确报错并列出包/路径（`dsh-client-modules\lib\index.js:131-143`）。
- 上线前**必须**跑构建：`README.zh.md:55` —— 「启动前 `pnpm run build` 必须已产出每个 `lib/client.js`」。

### 路线 B：完全不声明 `dsh.client`，走宿主半侧注入（**推荐，最安全**）

同类插件 `dsh-whale-widget`（同名「珍珠贝」挂件）就是这么做的，而且它有 0.2.x 桌面端实战结论：

`E:\DSH\profiles\desktop\node_modules\dsh-whale-widget\package.json:31-35`（**无 `dsh.client`**，只有 bundle patch）

```json
"dsh": {
    "bundle": { "patch": "./cordis.patch.yml" }
  },
```

`E:\DSH\profiles\desktop\node_modules\dsh-whale-widget\lib\index.js:706-721`（关键注释）

```js
// 桌面壳的 index.html 从安装包静态 dist 直出，`tapIndex`（函数变换）永远过不去；
// 唯一通道是 `webserver/index-inject` 推的结构化行，经 IPC 交给页面侧解释器逐行应用。
// 但解释器对两种 script 行的处理**不对称**（desktop 前端 `web-boot`）：
//   case "script":     createElement + textContent + append   —— 没有 await，**不可能"加载失败"**
//   case "script-src": await loadScript(src)                   —— 失败即 reject，而那个 reject 会
//                                                                reject 掉 __DSH_BOOT_READY__ ⇒ **应用起不来**
// 再加一层：外壳把这张表在**宿主启动时收集一次**后缓存，**没有任何刷新路径** ⇒
//   插件在运行期被关掉时表里仍留着这一行，而 /dsh-whale/* 路由已注销 ⇒ 404 ⇒
//   就是 issue #154 那个 "desktop web: failed to load /dsh-whale/widget.js" 致命错误。
// 所以改成内联行：由**我们自己**建 <script src=…> 并**吞掉** onerror
```

`:735-746`（注入行注册，放在 `apply()` 第一件事）

```js
rowDisposers.push(root.on('webserver/index-inject', (table) => {
  ...
  table.push({ kind: 'script', placement: 'body', text: DESKTOP_WIDGET_ROW_TEXT })
}))
```

`:749`（其余逻辑才等三个服务）

```js
root.inject(['webServer', 'credentials', 'connection'], (ctx) => {
```

`:718-721`（内联行文本，自己 `onerror` 静默）

```js
const DESKTOP_WIDGET_ROW_TEXT =
  '(function(){try{var d=document.body||document.head||document.documentElement;if(!d)return;' +
  'var s=document.createElement("script");s.src="/dsh-whale/widget.js";' +
  's.onerror=function(){};d.appendChild(s)}catch(e){}})()'
```

`:4891-4901`（路由本体）

```js
disposers.push(registerRoute({
      kind: 'exact',
      path: '/dsh-whale/widget.js',
      handler: (req, res) => {
        res.writeHead(200, { 'Content-Type': 'application/javascript; charset=utf-8', 'Cache-Control': 'no-store' })
        res.end(loadWidgetJs())
      },
    }))
```

页面侧对 `script` / `script-src` 的不对称处理已在前端 bundle 中核实：

`.asar-tmp\dsh\node_modules\@deepseek-ai\dsh-web-frontend\dist\assets\index-CN7NIWNw.js`

```js
case"script":{const i=document.createElement("script");i.textContent=r.text,(r.placement==="head"?document.head:document.body).append(i);break}case"script-src":await t(r.src);break;case"script-preload":break;case"style":{...break}case"html":{...
```

（`case "script"` 同步 append，无 await、不可能 reject；`case "script-src"` 是 `await t(r.src)`，失败会 reject 掉 `__DSH_BOOT_READY__` → `desktop web: boot readiness is missing`。）

注入表收集路径（宿主启动时一次性）：

- `.asar-tmp\dsh\node_modules\@deepseek-ai\dsh-host-webserver\index.js:522-524`
  ```js
  collectIndexInjections() {
  	...
  	this.ctx.emit("webserver/index-inject", table);
  ```
- `.asar-tmp\dsh\node_modules\@deepseek-ai\dsh-desktop-host\index.js:346`
  ```js
  injections: ctx.webServer.collectIndexInjections()
  ```

**路线 B 的优点**：完全不进 `dsh-client-modules` 的组合与解析路径 ⇒ **不可能产生 L840/L886，也不可能让整个 Web 起不来**；UI 到不了页面时也只是挂件不出现，绝不阻断 boot。

**代价**：拿不到 `ctx.slots`（那是客户端 cordis 侧的服务），UI 需自己 `document.createElement` 挂载（`dsh-whale-widget` 即如此，其 `assets/whale-widget.js` 是纯 DOM 实现）。

> 若 pearl-shell **必须**进设置页槽位（`settings.plugins.tab`），就走路线 A；否则走路线 B。**不要混**：路线 B 的包不要声明 `dsh.client`。

---

## 8. 错误信息 → 出处速查

| 现象/报错 | 出处 |
|---|---|
| `require("X/client") missed the module table …` | `dsh-client-modules\lib\client.js:840` |
| `cannot resolve "X" — not a seed word …` | `dsh-client-modules\lib\client.js:886` |
| `"<row>" requests module "<name>" that it answers itself` | `dsh-client-modules\lib\index.js:435` |
| `module graph cycle …` | `dsh-client-modules\lib\index.js:431` |
| `module arrival cycle …` | `dsh-client-modules\lib\client.js:779` |
| `require cycle through "<id>"` | `dsh-client-modules\lib\client.js:810` |
| `"<consumer>" not loaded because dependency "<dep>" failed: …` | `dsh-client-modules\lib\client.js:800` |
| `<pkg> declares dsh.client but exports no "./client" bundle` | `dsh-client-modules\lib\index.js:738` |
| `dsh.client.platform must be a string` | `dsh-client-modules\lib\index.js:66` |
| `dsh.client.inject must be a string array` | `dsh-client-modules\lib\client.js:47-51` |
| `client bundle not found; run \`pnpm run build\` before launch` | `dsh-client-modules\lib\index.js:129-143` |
| `window.__DSH_BOOT__ is missing or not an object` | `dsh-client-modules\lib\client.js:109` |
| `Failed to load plugins` + 失败插件列表 | 前端 `index-CN7NIWNw.js:190`（`CZ` boot 卡片） |
| `desktop web: boot readiness is missing` | 前端 `index-CN7NIWNw.js`（`script-src` reject 路径） |
| React #130（undefined element type）→ 设置页白屏 | 槽位名死（第 3.3 节）；或 `configForms` 表单误调 `load()`（第 4.4 节） |

---

## 9. 交付前自查清单

- [ ] `package.json` 的 `dsh.client` 只有 `platform: "web"`（没有 `inject`/`external`），或者干脆没有 `dsh.client`（路线 B）。
- [ ] `exports` 里有 `"./client"`，且构建产物真实存在。
- [ ] bundle 里出现的每个 `require(...)` 都是 11 个种子词之一（或已正确声明在 `external`）。
- [ ] 没有任何 `require` 指向 `@deepseek-ai/dsh-client-runtime`、`@deepseek-ai/dsh-invariants` 之类**宿主不存在**的包。
- [ ] 槽位名只取自第 3.1/3.5 节表；**不要出现 `settings.plugin.item`**。
- [ ] `ctx.slots.register(描述对象, 组件)` 两参形态，且用 `ctx.slots.inject(...)` 包裹。
- [ ] bundle 的 `exports.inject` 里写了 `["slots", "configForms"]`（用到哪个写哪个）。
- [ ] 没有引用 `settingsScope`（已改名 `configForms`）。
- [ ] 没有在渲染期调 `ctx.configForms.get(id).load()`。
- [ ] 若走路线 B：注入行用 `kind: "script"`（内联，自带 `onerror` 吞错），**绝不用 `kind: "script-src"`**；行注册放在 `apply()` 第一件事，不放在对象级 `inject` 之后。
