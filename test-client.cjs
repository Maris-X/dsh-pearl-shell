// 用假 react / 假宿主复现 client.js 的 apply()，看设置页标签注册到底有没有发生。
// 用法：node test-client.js <client.js 路径>
const fs = require("fs");
const path = require("path");

const target = process.argv[2] || path.join(__dirname, "client.js");
const code = fs.readFileSync(target, "utf8");

const errors = [];
const logs = [];
const registrations = [];
const injections = [];

// ── 假 DOM ──
const fakeStyleTags = [];
const fakeDocument = {
  head: { appendChild() {} },
  body: { appendChild() {}, removeChild() {} },
  documentElement: { style: {}, dataset: {} },
  querySelector() { return null; },
  querySelectorAll() { return []; },
  createElement() {
    return { style: {}, dataset: {}, classList: { add() {}, remove() {}, toggle() {} }, setAttribute() {}, appendChild() {}, addEventListener() {}, textContent: "" };
  },
  addEventListener() {},
  removeEventListener() {},
  visibilityState: "visible"
};

global.window = {
  __ModuleLoader__: {
    load(reg) {
      captured = reg;
    }
  },
  location: { href: "http://127.0.0.1:10164/", origin: "http://127.0.0.1:10164" },
  document: fakeDocument,
  localStorage: {
    _m: {},
    getItem(k) { return this._m[k] ?? null; },
    setItem(k, v) { this._m[k] = String(v); },
    removeItem(k) { delete this._m[k]; }
  },
  navigator: { language: "zh-CN", languages: ["zh-CN"] },
  devicePixelRatio: 1,
  matchMedia() { return { matches: false, addEventListener() {}, removeEventListener() {} }; },
  addEventListener() {},
  removeEventListener() {},
  setInterval: (...a) => setInterval(...a),
  clearInterval: (...a) => clearInterval(...a),
  setTimeout: (...a) => setTimeout(...a),
  clearTimeout: (...a) => clearTimeout(...a),
  AudioContext: function () {
    return { createOscillator: () => ({ connect() {}, start() {}, stop() {}, frequency: { setValueAtTime() {} }, type: "" }), createGain: () => ({ connect() {}, gain: { setValueAtTime() {}, exponentialRampToValueAtTime() {} } }), destination: {}, currentTime: 0, state: "running", resume() {} };
  }
};
global.document = fakeDocument;
global.localStorage = window.localStorage;
global.navigator = window.navigator;
global.self = global.window;

let captured;
const fakeReact = {
  createElement: (type, props, ...children) => ({ __el: true, type, props, children }),
  Fragment: Symbol("Fragment"),
  useState: (init) => [typeof init === "function" ? init() : init, () => {}],
  useEffect: (fn) => {
    try { fn(); } catch (e) { errors.push(["useEffect", e]); }
  },
  useLayoutEffect: (fn) => {
    try { fn(); } catch (e) { errors.push(["useLayoutEffect", e]); }
  },
  useMemo: (fn) => fn(),
  useCallback: (fn) => fn,
  useRef: (v) => ({ current: v }),
  useContext: () => ({}),
  createContext: () => ({ Provider: null, Consumer: null }),
  memo: (c) => c,
  forwardRef: (c) => c
};

const requireStub = (name) => {
  if (name === "react") return fakeReact;
  if (name === "react/jsx-runtime") return { jsx: fakeReact.createElement, jsxs: fakeReact.createElement, Fragment: fakeReact.Fragment };
  throw new Error("unexpected require: " + name);
};

// ── 加载 bundle ──
try {
  new Function("window", "document", "localStorage", "navigator", "self", "globalThis", code)(
    global.window, fakeDocument, global.localStorage, global.navigator, global.self, global
  );
} catch (e) {
  console.log("LOAD THREW:", e && e.message);
}
if (!captured) {
  console.log("NO ModuleLoader registration captured");
  process.exit(1);
}
console.log("module id =", captured.id);

const exportsObj = captured.factory(requireStub);
console.log("exports keys =", Object.keys(exportsObj).join(", "));
console.log("inject =", JSON.stringify(exportsObj.inject));

// ── 假宿主 ctx ──
const effectDisposers = [];
const ctx = {
  logger: { info() {}, warn() {}, error(...a) { logs.push(a.map(String).join(" ")); } },
  locale: {
    register(ns, dict) { logs.push("locale.register " + ns); return () => {}; },
    bind(ns) { return (k) => ns + "." + k; },
    getSnapshot() { return { revision: 1, locale: "zh-CN" }; },
    subscribe() { return () => {}; },
    resolveText(t) { return t; }
  },
  slots: {
    inject(name, cb) {
      injections.push(name);
      try { return cb(); } catch (e) { errors.push(["slots.inject:" + name, e]); }
    },
    register(options, component) {
      registrations.push({ name: options && options.name, id: options && options.id, order: options && options.order, label: typeof options.label === "function" ? options.label() : options.label });
      return () => {};
    },
    getVersion() { return 1; },
    entries() { return []; },
    subscribe() { return () => {}; }
  },
  effect(fn, label) {
    try {
      const d = fn();
      effectDisposers.push({ label, d });
    } catch (e) {
      errors.push(["effect:" + label, e]);
    }
    return () => {};
  },
  on() { return () => {}; },
  get() { return undefined; },
  provide() {},
  inject(names, cb) { if (typeof cb === "function") cb(ctx); }
};

process.on("uncaughtException", (e) => errors.push(["uncaught", e]));

try {
  exportsObj.apply(ctx);
} catch (e) {
  errors.push(["apply", e]);
}

// 让轮询定时器别把进程留住
setTimeout(() => {
  console.log("\n---- slots.inject calls ----");
  console.log(injections.length ? injections.join("\n") : "(none)");
  console.log("\n---- slots.register calls ----");
  if (!registrations.length) console.log("(none)");
  for (const r of registrations) console.log(JSON.stringify(r));
  console.log("\n---- ctx.effect disposers ----");
  console.log(effectDisposers.map((e) => e.label).join("\n") || "(none)");
  console.log("\n---- errors ----");
  if (!errors.length) console.log("(none)");
  for (const [where, e] of errors) console.log("[" + where + "]", e && e.stack ? e.stack.split("\n").slice(0, 4).join("\n    ") : String(e));
  console.log("\n---- logs ----");
  console.log(logs.join("\n") || "(none)");
  process.exit(0);
}, 300);
