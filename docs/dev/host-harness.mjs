// 用真 cordis + 假 webServer/settings 直接加载 index.js，验证 session/event 订阅是否真的挂上。
// 用法：node host-harness.cjs
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);

const mod = await import(new URL("./index.js", import.meta.url));
console.log("module name =", mod.name);
console.log("module inject =", JSON.stringify(mod.inject));

// ── 假服务 ──
const routes = new Map();
const webServer = {
  register({ kind, path, handler }) {
    if (routes.has(kind + ":" + path)) throw new Error("duplicate exact route: " + path);
    routes.set(kind + ":" + path, handler);
    return () => routes.delete(kind + ":" + path);
  },
  match(path) {
    for (const key of routes.keys()) {
      const [kind, p] = key.split(":");
      if (kind === "exact" && p === path) return routes.get(key);
    }
    return undefined;
  }
};

const listeners = new Map();
const effects = [];

const ctx = {
  logger: {
    info: (...a) => console.log("[info]", ...a.map(String)),
    warn: (...a) => console.log("[warn]", ...a.map(String)),
    error: (...a) => console.log("[error]", ...a.map(String))
  },
  on(name, cb, opts) {
    if (!listeners.has(name)) listeners.set(name, []);
    listeners.get(name).push(cb);
    console.log("[ctx.on]", name, JSON.stringify(opts ?? {}));
    return () => {
      const arr = listeners.get(name) ?? [];
      const i = arr.indexOf(cb);
      if (i >= 0) arr.splice(i, 1);
    };
  },
  once(name, cb) { return ctx.on(name, cb); },
  effect(fn, label) {
    console.log("[ctx.effect]", label ?? "");
    const d = fn();
    effects.push(d);
    return () => {};
  },
  get(name) {
    if (name === "webServer") return webServer;
    if (name === "settings") return undefined;
    return undefined;
  },
  inject(names, cb) {
    console.log("[ctx.inject]", JSON.stringify(names));
    if (typeof cb === "function") cb(ctx);
  },
  provide() {},
  emit(name, ...args) {
    for (const cb of listeners.get(name) ?? []) cb(...args);
  }
};

ctx.webServer = webServer;

try {
  mod.apply(ctx, {});
  console.log("\n[apply OK]");
} catch (e) {
  console.log("\n[apply THREW]", e && e.stack ? e.stack.split("\n").slice(0, 6).join("\n") : String(e));
}

console.log("\nroutes registered:", [...routes.keys()].join(", ") || "(none)");
console.log("events subscribed:", [...listeners.keys()].join(", ") || "(none)");

// ── 模拟 session/event，看 reducer 有没有反应 ──
const session = { id: "sess-1", header: { cwd: "E:\\DSH_Chat\\DSH_Common" } };
const events = [
  { type: "turn/start", seq: 1, data: {} },
  { type: "assistant/chunk", seq: 2, data: {} },
  { type: "tool/call", seq: 3, data: { name: "read" } },
  { type: "tool/result", seq: 4, data: {} },
  { type: "turn/end", seq: 5, data: { reason: { kind: "completed" } } }
];
for (const ev of events) {
  console.log("\n-- emit", ev.type);
  ctx.emit("session/event", session, ev);
  const handler = routes.get("exact:/plugins/dsh-shell-floatingball/state");
  if (handler) {
    let body = null;
    handler(
      { method: "GET", headers: { host: "127.0.0.1:10164" }, socket: { remoteAddress: "127.0.0.1" }, url: "/plugins/dsh-shell-floatingball/state" },
      {
        writeHead() {},
        end(chunk) { body = chunk; }
      }
    );
    if (body) {
      try {
        const j = JSON.parse(body);
        console.log("   state=", j.snapshot.state, "phase=", j.snapshot.phase, "log=", j.log.length);
      } catch (e) {
        console.log("   body parse failed:", String(e).slice(0, 80));
      }
    } else {
      console.log("   handler produced no body");
    }
  } else {
    console.log("   NO /state route!");
  }
}

process.exit(0);
