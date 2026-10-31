/**
 * dsh-whale-ball — browser half (网页悬浮球).
 *
 * A small, self-contained floating whale ball for the DSH Web UI:
 *   - draggable, position persisted in localStorage + config key `position`;
 *   - a progress ring with a numeric `done/total` badge ("进度显示");
 *   - process notification sounds synthesized with the Web Audio API
 *     ("进程提示音") — no audio files, no image files, no npm deps;
 *   - a settings section ("小鲸鱼悬浮球") holding every switch plus a
 *     debug panel and a 试听 (preview) button group.
 *
 * Talks to the host half through the frozen HTTP interface only:
 *   GET   /plugins/dsh-whale-ball/state    (polled 800ms, 2500ms when hidden)
 *   GET   /plugins/dsh-whale-ball/config
 *   PATCH /plugins/dsh-whale-ball/config   (body: only the changed keys)
 *
 * Robustness: the whole plugin is defensive. A failure anywhere degrades to a
 * quiet small dot — it must never throw into the React/slot layer, because a
 * throw there is caught by SlotErrorBoundary and blanks the settings page.
 *
 * Hand-written ModuleLoader bundle — no build step required.
 * Pattern reference: dsh-self-improved client.js, maid-whale client.js.
 */
window.__ModuleLoader__.load({
  id: "dsh-whale-ball",
  factory: (require) => {
    "use strict";
    var module = { exports: {} };
    var exports = module.exports;
    Object.defineProperty(exports, Symbol.toStringTag, { value: "Module" });
    var react = require("react");
    var h = react.createElement;

    // ── constants ─────────────────────────────────────────────────────────
    var PLUGIN_ID = "dsh-whale-ball";
    var NS = "dshWhaleBall";
    // Entry id of the "小鲸鱼悬浮球" navigation item inside Settings
    // (`settings.section`). A fresh id adds an entry beside the shipped ones;
    // reusing a shipped id (e.g. "plugins") would REPLACE that page, so this
    // must never collide with one of the host ids.
    var SETTINGS_ENTRY_ID = "whale-ball";
    var CSS_TAG_ID = PLUGIN_ID + "/client.css";
    var STATE_URL = "/plugins/dsh-whale-ball/state";
    var CONFIG_URL = "/plugins/dsh-whale-ball/config";
    var POLL_MS = 800;
    var POLL_HIDDEN_MS = 2500;
    var POSITION_KEY = PLUGIN_ID + ":position";
    var LOG = "[" + PLUGIN_ID + "]";

    // Frozen config contract. Keys not listed here are never written.
    // These defaults MUST mirror the host half (index.js) so the UI does not
    // flash a wrong value before the first GET /config comes back.
    var CONFIG_DEFAULTS = {
      enabled: true,
      soundEnabled: true,
      soundVolume: 0.6,
      soundOnSuccess: true,
      soundOnError: true,
      soundOnWaiting: true,
      progressEnabled: true,
      bubbleEnabled: true,
      bubbleTtlMs: 6000,
      includeSubagents: false,
      debugLog: true,
      position: "right-bottom",
      // ── 网页内悬浮球（页面里这个）──
      webBallEnabled: true,
      // ── 桌面悬浮球（独立 exe，浮在所有窗口之上）──
      petEnabled: true,
      petSize: 50,
      petShowLamp: true,
      petShowProgress: true,
      petShowBubble: true,
      petSoundEnabled: true
    };
    var CONFIG_KEYS = Object.keys(CONFIG_DEFAULTS);
    // `position` is an ENUM on the host (z.union of these four constants).
    // Anything else PATCHed back would fail host validation with a 400, so the
    // ball may only ever write one of these four values. Free pixel coordinates
    // from dragging live in localStorage alone and never reach the host.
    var POSITION_ENUM = ["right-bottom", "left-bottom", "right-top", "left-top"];
    var STATE_SOUNDS = { SUCCESS: "success", ERROR: "error", WAITING: "waiting" };

    // ── strings (self-contained; mirrored into ctx.locale when available) ──
    var STRINGS = {
      zh: {
        nav: "小鲸鱼悬浮球",
        title: "小鲸鱼悬浮球",
        intro: "桌面常驻的小鲸鱼：进程提示音 + 进度显示。位置可拖动，配置保存在插件配置里。",
        loading: "正在读取配置…",
        unavailable: "配置服务暂不可用。",
        saved: "已保存",
        conflict: "保存失败：配置可能已被别处改动，请重试。",
        save: "保存",
        reset: "复位到默认值",
        resetPos: "重置悬浮球位置",
        groupBasic: "基础",
        groupSound: "进程提示音",
        groupDisplay: "显示",
        groupPet: "桌面悬浮球",
        groupWebBall: "网页内悬浮球",
        groupAdvanced: "高级",
        groupDebug: "调试",
        enabled: "启用悬浮球",
        webBallEnabled: "网页版悬浮球（在页面内显示）",
        petEnabled: "启用桌面悬浮球",
        petIntro: "桌面悬浮球是独立小程序（DSH鲸鱼悬浮球.exe），浮在所有窗口之上、可在整个桌面拖动。此处修改会实时同步给它。",
        petSize: "悬浮球大小",
        petShowLamp: "显示状态指示灯",
        petShowProgress: "显示进度环",
        petShowBubble: "显示气泡提示",
        petSoundEnabled: "播放状态提示音",
        petMissing: "未检测到桌面程序在运行（配置会在它启动后生效）",
        soundEnabled: "启用提示音",
        soundVolume: "音量",
        soundOnSuccess: "任务成功时提示",
        soundOnError: "任务失败时提示",
        soundOnWaiting: "等待输入时提示",
        progressEnabled: "显示进度环",
        bubbleEnabled: "显示气泡消息",
        bubbleTtlMs: "气泡停留时长（毫秒）",
        includeSubagents: "进度计入子代理",
        debugLog: "记录调试日志",
        preview: "试听",
        previewSuccess: "成功",
        previewError: "失败",
        previewWaiting: "等待",
        dbgState: "当前状态",
        dbgSeq: "声音序号 soundSeq",
        dbgProgress: "进度",
        dbgSnapshot: "快照",
        dbgEvents: "最近事件",
        dbgLog: "宿主日志",
        none: "（无）",
        soundFlag: "响铃",
        noEvents: "暂无事件",
        idle: "空闲",
        thinking: "思考中",
        working: "执行中",
        waiting: "等待中",
        success: "成功",
        error: "失败",
        disconnected: "未连接",
        steps: "已完成",
        stepsUnit: "步"
      },
      en: {
        nav: "Whale ball",
        title: "Whale ball",
        intro: "A resident whale ball for the desktop: process sounds and progress display. Drag to move; settings live in the plugin config.",
        loading: "Loading configuration…",
        unavailable: "Configuration service unavailable.",
        saved: "Saved",
        conflict: "Save failed: the config changed elsewhere. Please retry.",
        save: "Save",
        reset: "Reset to defaults",
        resetPos: "Reset ball position",
        groupBasic: "Basics",
        groupSound: "Process sounds",
        groupDisplay: "Display",
        groupPet: "Desktop pet",
        groupWebBall: "In-page ball",
        groupAdvanced: "Advanced",
        groupDebug: "Debug",
        enabled: "Enable the whale ball",
        webBallEnabled: "Web ball (show inside the page)",
        petEnabled: "Enable the desktop pet",
        petIntro: "The desktop pet is a separate program (DSH鲸鱼悬浮球.exe) that floats above every window and can be dragged anywhere on the desktop. Changes here sync to it live.",
        petSize: "Ball size",
        petShowLamp: "Show the status lamp",
        petShowProgress: "Show the progress ring",
        petShowBubble: "Show bubble messages",
        petSoundEnabled: "Play status sounds",
        petMissing: "Desktop pet is not running (settings apply when it starts)",
        soundEnabled: "Enable sounds",
        soundVolume: "Volume",
        soundOnSuccess: "Chime on success",
        soundOnError: "Chime on failure",
        soundOnWaiting: "Chime on waiting",
        progressEnabled: "Show the progress ring",
        bubbleEnabled: "Show bubble messages",
        bubbleTtlMs: "Bubble duration (ms)",
        includeSubagents: "Count subagents in progress",
        debugLog: "Write debug logs",
        preview: "Preview",
        previewSuccess: "Success",
        previewError: "Failure",
        previewWaiting: "Waiting",
        dbgState: "State",
        dbgSeq: "soundSeq",
        dbgProgress: "Progress",
        dbgSnapshot: "Snapshot",
        dbgEvents: "Recent events",
        dbgLog: "Host log",
        none: "(none)",
        soundFlag: "sound",
        noEvents: "No events yet",
        idle: "Idle",
        thinking: "Thinking",
        working: "Working",
        waiting: "Waiting",
        success: "Success",
        error: "Error",
        disconnected: "Disconnected",
        steps: "Completed",
        stepsUnit: "steps"
      }
    };
    var lang = "zh";
    function tr(key) {
      var primary = STRINGS[lang] || STRINGS.zh;
      var value = primary[key];
      if (value === void 0) value = STRINGS.zh[key];
      return value === void 0 ? key : value;
    }
    function stateLabel(state) {
      var map = { IDLE: "idle", THINKING: "thinking", WORKING: "working", WAITING: "waiting", SUCCESS: "success", ERROR: "error", DISCONNECTED: "disconnected" };
      var k = map[state];
      return k ? tr(k) : String(state || tr("disconnected"));
    }
    function detectLang() {
      try {
        var raw = (navigator.language || navigator.userLanguage || "zh").toLowerCase();
        if (raw.indexOf("zh") === 0) return "zh";
        if (raw.indexOf("en") === 0) return "en";
        return STRINGS[raw] ? raw : "zh";
      } catch (e) {
        return "zh";
      }
    }
    lang = detectLang();

    // ── small helpers ─────────────────────────────────────────────────────
    function clamp(value, min, max) {
      var n = Number(value);
      if (!isFinite(n)) return min;
      return n < min ? min : n > max ? max : n;
    }
    function num(value, fallback) {
      var n = Number(value);
      return isFinite(n) ? n : fallback;
    }
    function fmtClock(at) {
      try {
        var d = new Date(num(at, Date.now()));
        return ("0" + d.getHours()).slice(-2) + ":" + ("0" + d.getMinutes()).slice(-2) + ":" + ("0" + d.getSeconds()).slice(-2);
      } catch (e) {
        return "--:--:--";
      }
    }
    function errText(e) {
      if (!e) return "unknown error";
      return e && e.message ? e.message : String(e);
    }
    /** Read a property from a possibly-null object without throwing. */
    function pick(obj, key) {
      return obj && typeof obj === "object" ? obj[key] : void 0;
    }

    // ── CSS ───────────────────────────────────────────────────────────────
    var CSS = `
.dsh-whale-ball-root{position:fixed;z-index:2147482000;display:flex;flex-direction:column;align-items:flex-end;gap:8px;font-family:inherit;font-size:12px;-webkit-user-select:none;user-select:none;touch-action:none}
.dsh-whale-ball-root[data-hidden="1"]{display:none}
.dsh-whale-ball-btn{position:relative;width:48px;height:48px;padding:0;border:0;background:transparent;cursor:grab;border-radius:50%;display:grid;place-items:center;outline:none}
.dsh-whale-ball-btn:active{cursor:grabbing}
.dsh-whale-ball-btn:focus-visible{box-shadow:0 0 0 2px var(--dsw-alias-brand-primary,#4f9dea)}
.dsh-whale-ball-disc{position:absolute;inset:3px;border-radius:50%;display:grid;place-items:center;background:var(--dwb-face,#fff);box-shadow:0 4px 14px rgba(20,30,50,.22);transition:transform .18s ease,background-color .3s ease}
.dsh-whale-ball-root:hover .dsh-whale-ball-disc{transform:scale(1.06)}
.dsh-whale-ball-icon{position:relative;width:26px;height:26px;display:block;color:var(--dwb-ink,#2b3a52)}
.dsh-whale-ball-icon svg{display:block;width:100%;height:100%}
.dsh-whale-ball-ring{position:absolute;inset:-2px;width:52px;height:52px;transform:rotate(-90deg);pointer-events:none;overflow:visible}
.dsh-whale-ball-ring .track{fill:none;stroke:var(--dwb-track,rgba(20,30,50,.14));stroke-width:3}
.dsh-whale-ball-ring .bar{fill:none;stroke:var(--dwb-accent,#4f9dea);stroke-width:3;stroke-linecap:round;transition:stroke-dashoffset .3s ease,stroke .3s ease}
.dsh-whale-ball-ring[data-off="1"]{display:none}
.dsh-whale-ball-badge{position:absolute;bottom:-3px;right:-5px;min-width:22px;height:16px;padding:0 4px;border-radius:8px;background:var(--dwb-accent,#4f9dea);color:#fff;font-size:10px;line-height:16px;text-align:center;font-variant-numeric:tabular-nums;box-shadow:0 1px 4px rgba(20,30,50,.28);transition:background-color .3s ease}
.dsh-whale-ball-badge[data-off="1"]{display:none}
.dsh-whale-ball-panel{width:252px;max-width:calc(100vw - 32px);padding:10px 12px;border-radius:12px;display:flex;flex-direction:column;gap:6px;background:var(--dsw-alias-bg-layer-2,#fff);color:var(--dsw-alias-label-primary,#1f2937);border:1px solid var(--dsw-alias-border-l2,rgba(20,30,50,.12));box-shadow:0 10px 30px rgba(20,30,50,.18);line-height:18px}
.dsh-whale-ball-panel[data-off="1"]{display:none}
.dsh-whale-ball-row{display:flex;align-items:center;gap:6px}
.dsh-whale-ball-dot{flex:none;width:8px;height:8px;border-radius:50%;background:var(--dwb-accent,#4f9dea)}
.dsh-whale-ball-state{font-weight:600}
.dsh-whale-ball-spacer{flex:1}
.dsh-whale-ball-muted{color:var(--dsw-alias-label-tertiary,#7a8798)}
.dsh-whale-ball-title{font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.dsh-whale-ball-detail{color:var(--dsw-alias-label-secondary,#4a5568);word-break:break-word;max-height:54px;overflow:hidden}
.dsh-whale-ball-progress{height:4px;border-radius:2px;background:var(--dwb-track,rgba(20,30,50,.14));overflow:hidden}
.dsh-whale-ball-progress i{display:block;height:100%;width:0;border-radius:2px;background:var(--dwb-accent,#4f9dea);transition:width .3s ease}
.dsh-whale-ball-bubble{position:relative;width:220px;max-width:calc(100vw - 32px);padding:8px 10px;border-radius:10px;background:var(--dsw-alias-bg-overlay,var(--dsw-alias-bg-layer-2,#fff));color:var(--dsw-alias-label-primary,#1f2937);border:1px solid var(--dsw-alias-border-l2,rgba(20,30,50,.12));box-shadow:0 8px 24px rgba(20,30,50,.18);line-height:17px;opacity:0;transform:translateY(4px);pointer-events:none;transition:opacity .18s ease,transform .18s ease}
.dsh-whale-ball-bubble[data-on="1"]{opacity:1;transform:translateY(0)}
.dsh-whale-ball-bubble[data-off="1"]{display:none}
.dsh-whale-ball-root[data-state="IDLE"]{--dwb-accent:#8a99ad}
.dsh-whale-ball-root[data-state="THINKING"]{--dwb-accent:#4f9dea}
.dsh-whale-ball-root[data-state="WORKING"]{--dwb-accent:#2f8fe0}
.dsh-whale-ball-root[data-state="WAITING"]{--dwb-accent:#e0a63c}
.dsh-whale-ball-root[data-state="SUCCESS"]{--dwb-accent:#37a76f}
.dsh-whale-ball-root[data-state="ERROR"]{--dwb-accent:#d9534f}
.dsh-whale-ball-root[data-state="DISCONNECTED"]{--dwb-accent:#9aa4b2}
.dsh-whale-ball-root[data-state="THINKING"] .dsh-whale-ball-disc,.dsh-whale-ball-root[data-state="WORKING"] .dsh-whale-ball-disc{animation:dwb-breathe 1.9s ease-in-out infinite}
.dsh-whale-ball-root[data-state="WAITING"] .dsh-whale-ball-disc{animation:dwb-breathe 1.1s ease-in-out infinite}
.dsh-whale-ball-root[data-state="ERROR"] .dsh-whale-ball-disc{animation:dwb-shake .45s ease-in-out 2}
@keyframes dwb-breathe{0%,100%{transform:scale(1)}50%{transform:scale(1.045)}}
@keyframes dwb-shake{0%,100%{transform:translateX(0)}25%{transform:translateX(-3px)}75%{transform:translateX(3px)}}
@media (prefers-reduced-motion:reduce){.dsh-whale-ball-disc{animation:none!important}}
/* settings section */
.__dwb_root{max-width:720px;display:flex;flex-direction:column;gap:10px}
.__dwb_h{display:flex;align-items:center;gap:8px;margin:0}
.__dwb_hTitle{font-size:15px;font-weight:600;margin:0}
.__dwb_intro{font-size:13px;line-height:20px;color:var(--dsw-alias-label-secondary,#4a5568);margin:0}
.__dwb_group{border:1px solid var(--dsw-alias-border-l2,rgba(20,30,50,.12));border-radius:12px;padding:10px 12px;display:flex;flex-direction:column;gap:8px;background:var(--dsw-alias-bg-layer-3,transparent)}
.__dwb_gTitle{font-size:12px;font-weight:600;letter-spacing:.04em;text-transform:uppercase;color:var(--dsw-alias-label-tertiary,#7a8798);margin:0}
.__dwb_row{display:flex;align-items:center;gap:10px;min-height:24px}
.__dwb_rowLabel{font-size:13px;flex:1;color:var(--dsw-alias-label-primary,#1f2937)}
.__dwb_check{flex:none;width:16px;height:16px;accent-color:var(--dsw-alias-brand-primary,#4f9dea)}
.__dwb_range{flex:none;width:160px;accent-color:var(--dsw-alias-brand-primary,#4f9dea)}
.__dwb_num{flex:none;width:104px;height:28px;padding:0 8px;font-size:13px;border-radius:8px;border:1px solid var(--dsw-alias-border-l2,rgba(20,30,50,.18));background:var(--dsw-alias-bg-layer-1,transparent);color:inherit}
.__dwb_value{flex:none;width:44px;text-align:right;font-size:12px;font-variant-numeric:tabular-nums;color:var(--dsw-alias-label-secondary,#4a5568)}
.__dwb_btn{height:30px;padding:0 12px;font-size:13px;border-radius:8px;cursor:pointer;border:1px solid var(--dsw-alias-border-l2,rgba(20,30,50,.18));background:var(--dsw-alias-button-elevated-fill,var(--dsw-alias-bg-layer-3,transparent));color:inherit}
.__dwb_btn:hover{border-color:var(--dsw-alias-border-l3,rgba(20,30,50,.3))}
.__dwb_btn:disabled{opacity:.55;cursor:default}
.__dwb_btnPrimary{background:var(--dsw-alias-button-primary-fill,#4f9dea);border-color:transparent;color:var(--dsw-alias-brand-primary-invert,#fff)}
.__dwb_actions{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.__dwb_note{font-size:12px;color:var(--dsw-alias-label-secondary,#4a5568)}
.__dwb_err{font-size:12px;color:#d9534f}
.__dwb_pre{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:12px;line-height:18px;white-space:pre-wrap;word-break:break-all;max-height:180px;overflow:auto;margin:0;padding:8px;border-radius:8px;background:var(--dsw-alias-markdown-code-block,rgba(127,127,127,.1))}
.__dwb_ev{display:flex;gap:8px;align-items:baseline;font-size:12px;line-height:18px}
.__dwb_evTime{flex:none;font-variant-numeric:tabular-nums;color:var(--dsw-alias-label-tertiary,#7a8798)}
.__dwb_evKind{flex:none;min-width:52px;font-weight:600}
.__dwb_evBody{flex:1;min-width:0;word-break:break-word}
.__dwb_evSound{flex:none;font-size:10px;padding:0 5px;border-radius:6px;background:var(--dsw-alias-brand-primary,#4f9dea);color:#fff}
.__dwb_kv{display:flex;gap:8px;font-size:12px;line-height:18px}
.__dwb_kvKey{flex:none;min-width:104px;color:var(--dsw-alias-label-tertiary,#7a8798)}
.__dwb_kvVal{flex:1;min-width:0;word-break:break-word;font-variant-numeric:tabular-nums}
`;

    // ── whale art (inline SVG, no assets) ─────────────────────────────────
    var WHALE_SVG =
      '<svg viewBox="0 0 24 24" aria-hidden="true">' +
      '<path d="M14.6 10.4c-.5-3.1-3-5.4-6-5.4-3.4 0-6.1 2.9-6.1 6.4 0 1.2.3 2.3.9 3.2.3.5 1 .6 1.4.3.4-.3.6-.9.3-1.4-.4-.6-.6-1.3-.6-2.1 0-2.4 1.9-4.4 4.1-4.4 2 0 3.7 1.5 4.1 3.6.05.3.3.5.6.5h1.3z" fill="currentColor"/>' +
      '<path d="M14.9 10.7h3.4l3.2-2.6-1 3.6 1 3.6-3.2-2.6h-3.4z" fill="currentColor"/>' +
      '<circle cx="6.3" cy="9.4" r="1.15" fill="#fff"/>' +
      '<circle cx="6.55" cy="9.55" r=".5" fill="currentColor"/>' +
      '<path d="M11.2 4.8c0-1.5.9-2.6 1.9-3.2-.4 1.1-.2 2.2.3 3" fill="none" stroke="currentColor" stroke-width="1" stroke-linecap="round"/>' +
      '</svg>';

    // ── Web Audio: synthesized process notification sounds ────────────────
    // Three distinguishable cues, all built from short sine/triangle notes so
    // they stay soft and never need an asset file:
    //   success — two rising notes (880 -> 1320 Hz), bright and brief;
    //   error   — two falling low notes (440 -> 300 Hz), dull and final;
    //   waiting — the same pitch twice (1000 Hz), a polite "ping ping".
    var SOUND_RECIPES = {
      success: { type: "sine", peak: 0.30, notes: [{ f: 880, at: 0, dur: 0.09 }, { f: 1320, at: 0.10, dur: 0.17 }] },
      error: { type: "triangle", peak: 0.26, notes: [{ f: 440, at: 0, dur: 0.13 }, { f: 300, at: 0.14, dur: 0.24 }] },
      waiting: { type: "sine", peak: 0.24, notes: [{ f: 1000, at: 0, dur: 0.07 }, { f: 1000, at: 0.12, dur: 0.07 }] }
    };
    var audioCtx = null;
    function acquireAudioContext() {
      if (audioCtx) return audioCtx;
      try {
        var AC = window.AudioContext || window.webkitAudioContext;
        if (!AC) return null;
        audioCtx = new AC();
      } catch (e) {
        console.error(LOG + " AudioContext unavailable:", errText(e));
        audioCtx = null;
      }
      return audioCtx;
    }
    function playSound(kind, volume) {
      var recipe = SOUND_RECIPES[kind];
      if (!recipe) return false;
      var ctx = acquireAudioContext();
      if (!ctx) return false;
      try {
        if (ctx.state === "suspended" && typeof ctx.resume === "function") {
          var resumed = ctx.resume();
          if (resumed && typeof resumed.catch === "function") resumed.catch(function () {});
        }
        var vol = clamp(volume === void 0 ? 0.5 : volume, 0, 1);
        if (vol <= 0) return false;
        var t0 = ctx.currentTime + 0.01;
        var master = ctx.createGain();
        master.gain.setValueAtTime(vol, t0);
        master.connect(ctx.destination);
        for (var i = 0; i < recipe.notes.length; i += 1) {
          var note = recipe.notes[i];
          var start = t0 + note.at;
          var end = start + note.dur;
          var osc = ctx.createOscillator();
          var gain = ctx.createGain();
          osc.type = recipe.type;
          osc.frequency.setValueAtTime(note.f, start);
          // Soft attack/release so the cue never clicks.
          gain.gain.setValueAtTime(0, start);
          gain.gain.linearRampToValueAtTime(recipe.peak, start + 0.012);
          gain.gain.setValueAtTime(recipe.peak, end - 0.025);
          gain.gain.linearRampToValueAtTime(0, end);
          osc.connect(gain);
          gain.connect(master);
          osc.start(start);
          osc.stop(end + 0.02);
        }
        return true;
      } catch (e) {
        console.error(LOG + " playSound failed:", errText(e));
        return false;
      }
    }
    function disposeAudio() {
      var ctx = audioCtx;
      audioCtx = null;
      if (ctx && typeof ctx.close === "function") {
        try {
          var closed = ctx.close();
          if (closed && typeof closed.catch === "function") closed.catch(function () {});
        } catch (e) {
          /* ignore */
        }
      }
    }

    // ── config store (GET/PATCH, serialized writes) ───────────────────────
    var configState = { value: Object.assign({}, CONFIG_DEFAULTS), ready: false };
    var configListeners = [];
    function readConfig() {
      return configState.value;
    }
    function mergeConfig(raw) {
      var next = Object.assign({}, configState.value);
      if (raw && typeof raw === "object") {
        for (var i = 0; i < CONFIG_KEYS.length; i += 1) {
          var key = CONFIG_KEYS[i];
          if (raw[key] !== void 0) next[key] = raw[key];
        }
      }
      next.soundVolume = clamp(next.soundVolume, 0, 1);
      next.bubbleTtlMs = clamp(num(next.bubbleTtlMs, CONFIG_DEFAULTS.bubbleTtlMs), 500, 60000);
      next.enabled = Boolean(next.enabled);
      next.soundEnabled = Boolean(next.soundEnabled);
      configState.value = next;
      configState.ready = true;
      return next;
    }
    function onConfig(listener) {
      configListeners.push(listener);
      return function () {
        var at = configListeners.indexOf(listener);
        if (at >= 0) configListeners.splice(at, 1);
      };
    }
    function emitConfig() {
      var list = configListeners.slice();
      for (var i = 0; i < list.length; i += 1) {
        try {
          list[i](configState.value);
        } catch (e) {
          console.error(LOG + " config listener failed:", errText(e));
        }
      }
    }
    /**
     * Serializes PATCH writes so a later one can never interleave with (and
     * overwrite) an earlier one — borrowed from maid-whale's write queue.
     */
    function createConfigWriteQueue(url) {
      var tail = Promise.resolve(null);
      return function (patch) {
        var run = function () {
          return fetch(url, {
            method: "PATCH",
            headers: { "content-type": "application/json" },
            body: JSON.stringify(patch)
          }).then(function (response) {
            // A successful PATCH may legitimately answer 204 / empty body, so
            // a null body must NOT be treated as failure. Normalize to
            // { ok, body } and decide on `ok` alone.
            if (!response) return { ok: false, status: 0, body: null };
            var status = num(response.status, 0);
            if (!response.ok) return { ok: false, status: status, body: null };
            return response
              .json()
              .catch(function () {
                return null;
              })
              .then(function (body) {
                return { ok: true, status: status, body: body };
              });
          });
        };
        var next = tail.then(run, run);
        tail = next.catch(function () {
          return null;
        });
        return next;
      };
    }
    var patchConfig = createConfigWriteQueue(CONFIG_URL);
    /** Apply a local patch optimistically and push it to the host. */
    function applyConfigPatch(patch) {
      mergeConfig(patch);
      emitConfig();
      return patchConfig(patch).then(function (result) {
        // The optimistic merge above already applied the change locally, so a
        // 204/empty reply just confirms it.
        if (!result || !result.ok) return null;
        var body = result.body;
        var fresh = pick(body, "config") || (body && typeof body === "object" && body.ok !== false ? body : null);
        if (fresh) {
          mergeConfig(fresh);
          emitConfig();
        }
        return result;
      });
    }
    function loadConfig() {
      if (typeof fetch !== "function") return Promise.resolve(null);
      return fetch(CONFIG_URL, { cache: "no-store" })
        .then(function (response) {
          return response && response.ok ? response.json() : null;
        })
        .then(function (body) {
          var raw = pick(body, "config") || body;
          if (raw && typeof raw === "object") {
            mergeConfig(raw);
            emitConfig();
          }
          return readConfig();
        })
        .catch(function (e) {
          console.error(LOG + " config load failed:", errText(e));
          return null;
        });
    }

    // ── state poller (single shared interval) ─────────────────────────────
    var lastState = null;
    var lastSoundSeq = null;
    var lastEventSeq = null;
    var stateListeners = [];
    function onState(listener) {
      stateListeners.push(listener);
      return function () {
        var at = stateListeners.indexOf(listener);
        if (at >= 0) stateListeners.splice(at, 1);
      };
    }
    function emitState() {
      var list = stateListeners.slice();
      for (var i = 0; i < list.length; i += 1) {
        try {
          list[i](lastState);
        } catch (e) {
          console.error(LOG + " state listener failed:", errText(e));
        }
      }
    }
    function eventKind(event) {
      var kind = String(pick(event, "kind") || "").toLowerCase();
      if (kind === "success" || kind === "error" || kind === "waiting") return kind;
      var fromState = STATE_SOUNDS[String(pick(pick(lastState, "snapshot"), "state") || "").toUpperCase()];
      return fromState || "waiting";
    }
    function newestSound(eventList, floorSeq) {
      if (!eventList || !eventList.length) return null;
      var best = null;
      for (var i = 0; i < eventList.length; i += 1) {
        var event = eventList[i];
        if (!event || event.sound === false) continue;
        var seq = num(event.seq, 0);
        if (seq <= floorSeq) continue;
        if (best === null || seq > num(best.seq, 0)) best = event;
      }
      return best;
    }
    function maxEventSeq(eventList) {
      var max = -1;
      if (eventList && eventList.length) {
        for (var i = 0; i < eventList.length; i += 1) {
          var seq = num(pick(eventList[i], "seq"), -1);
          if (seq > max) max = seq;
        }
      }
      return max;
    }
    function shouldChime(config, kind) {
      if (!config.enabled || !config.soundEnabled) return false;
      if (kind === "success") return Boolean(config.soundOnSuccess);
      if (kind === "error") return Boolean(config.soundOnError);
      if (kind === "waiting") return Boolean(config.soundOnWaiting);
      return false;
    }
    /** Turn one /state payload into ball mutations + sound cues. */
    function handleState(state) {
      lastState = state;
      var config = mergeConfig(pick(state, "config"));
      var snapshot = pick(state, "snapshot") || {};
      var events = pick(state, "events");

      // Sound: fire only when soundSeq advances, and never on the first poll
      // (otherwise every page load would replay a stale cue).
      var seq = num(pick(state, "soundSeq"), 0);
      if (lastSoundSeq === null) {
        lastSoundSeq = seq;
      } else if (seq > lastSoundSeq) {
        var fresh = newestSound(events, lastSoundSeq);
        var kind = fresh ? eventKind(fresh) : STATE_SOUNDS[String(snapshot.state || "").toUpperCase()];
        lastSoundSeq = seq;
        if (kind && shouldChime(config, kind)) playSound(kind, config.soundVolume);
      } else if (seq < lastSoundSeq) {
        lastSoundSeq = seq;
      }

      // Bubbles: any event we have not shown yet, newest wins.
      var eventSeq = maxEventSeq(events);
      if (eventSeq >= 0) {
        if (lastEventSeq === null || eventSeq > lastEventSeq) {
          var latest = newestSound(events, lastEventSeq === null ? -1 : lastEventSeq) || events[events.length - 1];
          lastEventSeq = eventSeq;
          if (latest && config.enabled && config.bubbleEnabled) bubble.notify(latest);
        }
      }

      emitState();
    }
    function pollOnce() {
      if (typeof fetch !== "function") return;
      fetch(STATE_URL, { cache: "no-store" })
        .then(function (response) {
          return response && response.ok ? response.json() : null;
        })
        .then(function (state) {
          if (state && typeof state === "object") {
            handleState(state);
          } else {
            handleState({ snapshot: { state: "DISCONNECTED" } });
          }
        })
        .catch(function () {
          // Host half not mounted yet — degrade quietly, no console spam.
          handleState({ snapshot: { state: "DISCONNECTED" } });
        });
    }
    function currentPollMs() {
      try {
        return document.hidden ? POLL_HIDDEN_MS : POLL_MS;
      } catch (e) {
        return POLL_MS;
      }
    }
    var pollHandle = null;
    var pollMsg = POLL_MS;
    function startPoller() {
      if (pollHandle !== null) return;
      pollMsg = currentPollMs();
      pollOnce();
      // A self-rescheduling timeout instead of a fixed interval: the cadence
      // is re-read every tick, so a hidden tab naturally drops to 2500ms
      // without `arguments.callee` (illegal in strict mode) or interval churn.
      var tick = function () {
        pollBody();
        var want = currentPollMs();
        pollMsg = want;
        if (pollHandle !== null) pollHandle = setTimeout(tick, want);
      };
      pollHandle = setTimeout(tick, pollMsg);
    }
    function pollBody() {
      pollOnce();
    }
    function stopPoller() {
      if (pollHandle !== null) {
        clearTimeout(pollHandle);
        pollHandle = null;
      }
    }

    // ── floating ball (imperative DOM: no React in the hot path) ──────────
    var bubble = { notify: function () {} };
    var ballApi = null;
    function readStoredPosition() {
      try {
        var raw = window.localStorage.getItem(POSITION_KEY);
        if (!raw) return null;
        var parsed = JSON.parse(raw);
        if (parsed && isFinite(Number(parsed.x)) && isFinite(Number(parsed.y))) {
          return { x: Number(parsed.x), y: Number(parsed.y) };
        }
      } catch (e) {
        /* ignore */
      }
      return null;
    }
    function writeStoredPosition(pos) {
      try {
        window.localStorage.setItem(POSITION_KEY, JSON.stringify(pos));
      } catch (e) {
        /* ignore */
      }
    }
    // Ball geometry helper shared by the enum <-> pixel mapping. Kept apart
    // from `place()` so normalizePosition() can map a host enum to a corner
    // before the ball has been mounted.
    var BALL_SIZE = 48;
    function viewportSize() {
      return {
        w: (window.innerWidth || 1200),
        h: (window.innerHeight || 800)
      };
    }
    function pointFromPositionEnum(name) {
      var vp = viewportSize();
      var margin = 18;
      var x = name === "left-bottom" || name === "left-top" ? margin : Math.max(8, vp.w - BALL_SIZE - margin);
      var y = name === "right-top" || name === "left-top" ? Math.max(8, vp.h * 0.18) : Math.max(8, vp.h - BALL_SIZE - 96);
      return { x: x, y: y };
    }
    function positionEnumFromPoint(point) {
      var vp = viewportSize();
      var right = Number(point.x) > vp.w / 2;
      var top = Number(point.y) < vp.h / 2;
      return (right ? "right" : "left") + "-" + (top ? "top" : "bottom");
    }
    function isPositionEnum(raw) {
      return typeof raw === "string" && POSITION_ENUM.indexOf(raw) !== -1;
    }
    function normalizePosition(raw) {
      if (!raw) return null;
      // Host contract: one of four docked enum values.
      if (isPositionEnum(raw)) return pointFromPositionEnum(raw);
      if (typeof raw === "string") {
        try {
          raw = JSON.parse(raw);
        } catch (e) {
          return null;
        }
        if (isPositionEnum(raw)) return pointFromPositionEnum(raw);
      }
      if (typeof raw !== "object") return null;
      var x = Number(raw.x);
      var y = Number(raw.y);
      if (!isFinite(x) || !isFinite(y)) return null;
      return { x: x, y: y };
    }

    function mountBall() {
      var root = document.createElement("div");
      root.className = "dsh-whale-ball-root";
      root.setAttribute("data-state", "DISCONNECTED");

      var bubbleEl = document.createElement("div");
      bubbleEl.className = "dsh-whale-ball-bubble";
      bubbleEl.setAttribute("data-off", "1");

      var panel = document.createElement("div");
      panel.className = "dsh-whale-ball-panel";
      panel.setAttribute("data-off", "1");
      var panelRow = document.createElement("div");
      panelRow.className = "dsh-whale-ball-row";
      var panelDot = document.createElement("span");
      panelDot.className = "dsh-whale-ball-dot";
      var panelState = document.createElement("span");
      panelState.className = "dsh-whale-ball-state";
      var panelSpacer = document.createElement("span");
      panelSpacer.className = "dsh-whale-ball-spacer";
      var panelCount = document.createElement("span");
      panelCount.className = "dsh-whale-ball-muted";
      panelRow.appendChild(panelDot);
      panelRow.appendChild(panelState);
      panelRow.appendChild(panelSpacer);
      panelRow.appendChild(panelCount);
      var panelTitle = document.createElement("div");
      panelTitle.className = "dsh-whale-ball-title";
      var panelDetail = document.createElement("div");
      panelDetail.className = "dsh-whale-ball-detail";
      var panelBar = document.createElement("div");
      panelBar.className = "dsh-whale-ball-progress";
      var panelBarFill = document.createElement("i");
      panelBar.appendChild(panelBarFill);
      panel.appendChild(panelRow);
      panel.appendChild(panelTitle);
      panel.appendChild(panelDetail);
      panel.appendChild(panelBar);

      var btn = document.createElement("button");
      btn.className = "dsh-whale-ball-btn";
      btn.type = "button";
      btn.title = tr("title");
      btn.setAttribute("aria-label", tr("title"));
      var ringNs = "http://www.w3.org/2000/svg";
      var ring = document.createElementNS(ringNs, "svg");
      ring.setAttribute("class", "dsh-whale-ball-ring");
      ring.setAttribute("viewBox", "0 0 52 52");
      var RADIUS = 23;
      var CIRCUM = 2 * Math.PI * RADIUS;
      var ringTrack = document.createElementNS(ringNs, "circle");
      ringTrack.setAttribute("class", "track");
      ringTrack.setAttribute("cx", "26");
      ringTrack.setAttribute("cy", "26");
      ringTrack.setAttribute("r", String(RADIUS));
      var ringBar = document.createElementNS(ringNs, "circle");
      ringBar.setAttribute("class", "bar");
      ringBar.setAttribute("cx", "26");
      ringBar.setAttribute("cy", "26");
      ringBar.setAttribute("r", String(RADIUS));
      ringBar.setAttribute("stroke-dasharray", String(CIRCUM));
      ringBar.setAttribute("stroke-dashoffset", String(CIRCUM));
      ring.appendChild(ringTrack);
      ring.appendChild(ringBar);

      var disc = document.createElement("span");
      disc.className = "dsh-whale-ball-disc";
      var icon = document.createElement("span");
      icon.className = "dsh-whale-ball-icon";
      icon.innerHTML = WHALE_SVG;
      disc.appendChild(icon);

      var badge = document.createElement("span");
      badge.className = "dsh-whale-ball-badge";
      badge.setAttribute("data-off", "1");

      btn.appendChild(disc);
      btn.appendChild(ring);
      btn.appendChild(badge);

      root.appendChild(bubbleEl);
      root.appendChild(panel);
      root.appendChild(btn);

      // ── placement + dragging ──
      var pos = null;
      function defaultPosition() {
        var w = window.innerWidth || 1200;
        var hgt = window.innerHeight || 800;
        return { x: Math.max(8, w - 48 - 18), y: Math.max(8, hgt - 48 - 96) };
      }
      function place(next) {
        pos = next;
        var maxX = Math.max(0, (window.innerWidth || 1200) - 48);
        var maxY = Math.max(0, (window.innerHeight || 800) - 48);
        var x = clamp(next.x, 0, maxX);
        var y = clamp(next.y, 0, maxY);
        pos = { x: x, y: y };
        root.style.left = x + "px";
        root.style.top = y + "px";
        root.style.right = "auto";
        root.style.bottom = "auto";
        // The panel/bubble open to the left when the ball hugs the right edge.
        var nearRight = x > (window.innerWidth || 1200) / 2;
        root.style.alignItems = nearRight ? "flex-end" : "flex-start";
      }
      function persistPosition() {
        if (!pos) return;
        // Free pixels go to localStorage only...
        writeStoredPosition(pos);
        // ...while the host only accepts one of the four docked enum values.
        applyConfigPatch({ position: positionEnumFromPoint(pos) });
      }
      place(normalizePosition(readConfig().position) || readStoredPosition() || defaultPosition());

      var dragging = false;
      var moved = false;
      var start = null;
      function onPointerDown(ev) {
        if (ev.button !== void 0 && ev.button !== 0) return;
        dragging = true;
        moved = false;
        start = { px: ev.clientX, py: ev.clientY, x: pos.x, y: pos.y };
        if (btn.setPointerCapture && ev.pointerId !== void 0) {
          try {
            btn.setPointerCapture(ev.pointerId);
          } catch (e) {
            /* ignore */
          }
        }
      }
      function onPointerMove(ev) {
        if (!dragging || !start) return;
        var dx = ev.clientX - start.px;
        var dy = ev.clientY - start.py;
        if (!moved && Math.abs(dx) + Math.abs(dy) < 4) return;
        moved = true;
        ev.preventDefault();
        place({ x: start.x + dx, y: start.y + dy });
      }
      function onPointerUp() {
        if (!dragging) return;
        dragging = false;
        var wasMoved = moved;
        start = null;
        moved = false;
        if (wasMoved) {
          persistPosition();
        } else {
          togglePanel();
        }
      }
      btn.addEventListener("pointerdown", onPointerDown);
      btn.addEventListener("pointermove", onPointerMove);
      btn.addEventListener("pointerup", onPointerUp);
      btn.addEventListener("pointercancel", onPointerUp);
      // Keyboard parity: Enter/Space must not be swallowed by the drag handler.
      btn.addEventListener("keydown", function (ev) {
        if (ev.key === "Enter" || ev.key === " " || ev.key === "Spacebar") {
          ev.preventDefault();
          togglePanel();
        }
      });

      function togglePanel() {
        var open = panel.getAttribute("data-off") === "1";
        panel.setAttribute("data-off", open ? "0" : "1");
      }
      var onResize = function () {
        if (pos) place(pos);
      };
      window.addEventListener("resize", onResize);

      // ── bubble ──
      var bubbleTimer = null;
      function hideBubble() {
        if (bubbleTimer !== null) {
          clearTimeout(bubbleTimer);
          bubbleTimer = null;
        }
        bubbleEl.setAttribute("data-on", "0");
        bubbleTimer = setTimeout(function () {
          bubbleEl.setAttribute("data-off", "1");
          bubbleTimer = null;
        }, 220);
      }
      bubble.notify = function (event) {
        try {
          var config = readConfig();
          if (!config.enabled || !config.bubbleEnabled) return;
          var title = String(pick(event, "title") || eventKind(event));
          var detail = String(pick(event, "detail") || "");
          bubbleEl.textContent = "";
          var strong = document.createElement("div");
          strong.className = "dsh-whale-ball-title";
          strong.textContent = title;
          bubbleEl.appendChild(strong);
          if (detail) {
            var small = document.createElement("div");
            small.className = "dsh-whale-ball-detail";
            small.textContent = detail;
            bubbleEl.appendChild(small);
          }
          bubbleEl.setAttribute("data-off", "0");
          // Force a style flush so the transition runs from the off state.
          void bubbleEl.offsetWidth;
          bubbleEl.setAttribute("data-on", "1");
          if (bubbleTimer !== null) clearTimeout(bubbleTimer);
          bubbleTimer = setTimeout(hideBubble, clamp(num(config.bubbleTtlMs, 4000), 500, 60000));
        } catch (e) {
          console.error(LOG + " bubble failed:", errText(e));
        }
      };

      // ── render from state ──
      var lastPanelState = "";
      function render(state, config) {
        var snapshot = pick(state, "snapshot") || {};
        var stateName = String(snapshot.state || "DISCONNECTED").toUpperCase();
        if (!STATE_SOUNDS[stateName] && stateName !== "IDLE" && stateName !== "THINKING" && stateName !== "WORKING" && stateName !== "DISCONNECTED") {
          stateName = "DISCONNECTED";
        }
        var progress = pick(snapshot, "progress");
        var completed = progress ? num(pick(progress, "completed"), 0) : 0;
        var total = progress ? num(pick(progress, "total"), 0) : 0;
        var current = progress ? pick(progress, "current") : void 0;
        var hasProgress = Boolean(progress) && total > 0;

        if (root.getAttribute("data-state") !== stateName) root.setAttribute("data-state", stateName);
        // 网页球显隐：总开关 enabled 与网页球单独开关 webBallEnabled 都为真才显示。
        var ballVisible = config.enabled !== false && config.webBallEnabled !== false;
        root.setAttribute("data-hidden", ballVisible ? "0" : "1");
        root.style.display = ballVisible ? "" : "none";

        // Progress ring + badge
        var showProgress = Boolean(config.progressEnabled) && hasProgress;
        ring.setAttribute("data-off", showProgress ? "0" : "1");
        if (showProgress) {
          var ratio = clamp(completed / total, 0, 1);
          ringBar.setAttribute("stroke-dashoffset", String(CIRCUM * (1 - ratio)));
        }
        badge.setAttribute("data-off", showProgress ? "0" : "1");
        if (showProgress) badge.textContent = Math.round(completed) + "/" + Math.round(total);

        // Panel contents
        var title = String(pick(snapshot, "title") || "");
        var detail = String(pick(snapshot, "detail") || "");
        var phase = String(pick(snapshot, "phase") || "");
        var signature = stateName + "|" + title + "|" + detail + "|" + phase + "|" + completed + "/" + total + "|" + (showProgress ? "1" : "0");
        if (signature !== lastPanelState) {
          lastPanelState = signature;
          panelState.textContent = stateLabel(stateName);
          panelCount.textContent = showProgress
            ? tr("steps") + " " + Math.round(completed) + "/" + Math.round(total) + " " + tr("stepsUnit")
            : "";
          panelTitle.textContent = title || (current !== void 0 && current !== null ? String(current) : "");
          panelDetail.textContent = detail || phase || "";
          panelBar.style.display = showProgress ? "" : "none";
          if (showProgress) panelBarFill.style.width = (clamp(completed / total, 0, 1) * 100).toFixed(1) + "%";
        }
        if (showProgress) panelBarFill.style.width = (clamp(completed / total, 0, 1) * 100).toFixed(1) + "%";
      }

      document.body.appendChild(root);

      function destroy() {
        window.removeEventListener("resize", onResize);
        if (bubbleTimer !== null) clearTimeout(bubbleTimer);
        bubble.notify = function () {};
        if (root.parentNode) root.parentNode.removeChild(root);
      }

      return { root: root, render: render, destroy: destroy, place: place, panel: panel, resetPosition: function () {
        var fresh = defaultPosition();
        place(fresh);
        persistPosition();
      } };
    }

    // ── settings section component ───────────────────────────────────────
    function createSettingsSection() {
      function SettingsSection(props) {
        var [status, setStatus] = react.useState("loading");
        var [saved, setSaved] = react.useState(null);
        var [draft, setDraft] = react.useState(null);
        var [state, setState] = react.useState(lastState);
        var [busy, setBusy] = react.useState(false);
        var [notice, setNotice] = react.useState(null);
        var [error, setError] = react.useState(null);
        var t = props && typeof props.t === "function" ? props.t : tr;

        react.useEffect(function () {
          var alive = true;
          loadConfig().then(function (value) {
            if (!alive) return;
            if (!value) {
              setStatus("error");
              return;
            }
            setSaved(Object.assign({}, value));
            setDraft(Object.assign({}, value));
            setStatus("ready");
          });
          var offState = onState(function (next) {
            if (alive) setState(next);
          });
          var offConfig = onConfig(function (next) {
            if (!alive) return;
            setSaved(Object.assign({}, next));
            // Never clobber a draft the user is still editing.
            setDraft(function (prev) {
              return prev === null ? Object.assign({}, next) : prev;
            });
          });
          return function () {
            alive = false;
            offState();
            offConfig();
          };
        }, []);

        function set(key, value) {
          setDraft(function (prev) {
            var next = Object.assign({}, prev || {});
            next[key] = value;
            return next;
          });
          setNotice(null);
          setError(null);
        }

        function changedKeys(base, next) {
          var out = {};
          for (var i = 0; i < CONFIG_KEYS.length; i += 1) {
            var key = CONFIG_KEYS[i];
            if (key === "position") continue;
            var a = next ? next[key] : void 0;
            var b = base ? base[key] : void 0;
            if (typeof a === "boolean" || typeof b === "boolean") {
              if (Boolean(a) !== Boolean(b)) out[key] = Boolean(a);
              continue;
            }
            if (typeof a === "number" || typeof b === "number") {
              var na = Number(a);
              var nb = Number(b);
              if (!(isFinite(na) && isFinite(nb) && na === nb)) out[key] = isFinite(na) ? na : CONFIG_DEFAULTS[key];
              continue;
            }
            if (a !== b) out[key] = a;
          }
          return out;
        }

        function onSave() {
          if (busy) return;
          var patch = changedKeys(saved, draft);
          if (Object.keys(patch).length === 0) {
            setNotice(t("saved"));
            setError(null);
            return;
          }
          setBusy(true);
          setNotice(null);
          setError(null);
          applyConfigPatch(patch)
            .then(function (result) {
              if (!result) throw new Error("request failed");
              setBusy(false);
              setNotice(t("saved"));
              setError(null);
              setSaved(Object.assign({}, readConfig()));
            })
            .catch(function (e) {
              setBusy(false);
              setError(t("conflict"));
              console.error(LOG + " save failed:", errText(e));
            });
        }

        function onReset() {
          var patch = {};
          for (var i = 0; i < CONFIG_KEYS.length; i += 1) {
            var key = CONFIG_KEYS[i];
            if (key === "position") continue;
            if (draft && draft[key] !== CONFIG_DEFAULTS[key]) patch[key] = CONFIG_DEFAULTS[key];
          }
          setDraft(function (prev) {
            var next = Object.assign({}, prev || {});
            for (var k in patch) if (Object.prototype.hasOwnProperty.call(patch, k)) next[k] = patch[k];
            return next;
          });
          setNotice(null);
          setError(null);
        }

        if (status === "loading") return h("p", { className: "__dwb_note" }, t("loading"));
        if (status === "error" || !draft) return h("p", { className: "__dwb_note" }, t("unavailable"));

        function checkbox(key, label, disabled) {
          return h(
            "label",
            { className: "__dwb_row", key: key },
            h("span", { className: "__dwb_rowLabel" }, label),
            h("input", {
              className: "__dwb_check",
              type: "checkbox",
              checked: Boolean(draft[key]),
              disabled: Boolean(disabled),
              onChange: function (ev) {
                set(key, ev.target.checked);
              }
            })
          );
        }

        var snapshot = pick(state, "snapshot") || {};
        var progress = pick(snapshot, "progress");
        var events = (pick(state, "events") || []).slice(-10).reverse();
        var logLines = (pick(state, "log") || []).slice(-12);
        var volume = clamp(num(draft.soundVolume, CONFIG_DEFAULTS.soundVolume), 0, 1);

        return h(
          "div",
          { className: "__dwb_root" },
          h("h2", { className: "__dwb_hTitle" }, t("title")),
          h("p", { className: "__dwb_intro" }, t("intro")),

          h(
            "section",
            { className: "__dwb_group" },
            h("p", { className: "__dwb_gTitle" }, t("groupBasic")),
            checkbox("enabled", t("enabled"))
          ),

          h(
            "section",
            { className: "__dwb_group" },
            h("p", { className: "__dwb_gTitle" }, t("groupSound")),
            checkbox("soundEnabled", t("soundEnabled")),
            h(
              "label",
              { className: "__dwb_row" },
              h("span", { className: "__dwb_rowLabel" }, t("soundVolume")),
              h("input", {
                className: "__dwb_range",
                type: "range",
                min: 0,
                max: 100,
                step: 5,
                value: String(Math.round(volume * 100)),
                disabled: !draft.soundEnabled,
                onChange: function (ev) {
                  set("soundVolume", clamp(num(ev.target.value, 50), 0, 100) / 100);
                }
              }),
              h("span", { className: "__dwb_value" }, Math.round(volume * 100) + "%")
            ),
            checkbox("soundOnSuccess", t("soundOnSuccess")),
            checkbox("soundOnError", t("soundOnError")),
            checkbox("soundOnWaiting", t("soundOnWaiting")),
            h(
              "div",
              { className: "__dwb_actions" },
              h("span", { className: "__dwb_rowLabel" }, t("preview")),
              h(
                "button",
                {
                  className: "__dwb_btn",
                  type: "button",
                  onClick: function () {
                    playSound("success", volume);
                  }
                },
                t("previewSuccess")
              ),
              h(
                "button",
                {
                  className: "__dwb_btn",
                  type: "button",
                  onClick: function () {
                    playSound("error", volume);
                  }
                },
                t("previewError")
              ),
              h(
                "button",
                {
                  className: "__dwb_btn",
                  type: "button",
                  onClick: function () {
                    playSound("waiting", volume);
                  }
                },
                t("previewWaiting")
              )
            )
          ),

          h(
            "section",
            { className: "__dwb_group" },
            h("p", { className: "__dwb_gTitle" }, t("groupDisplay")),
            checkbox("webBallEnabled", t("webBallEnabled")),
            checkbox("progressEnabled", t("progressEnabled")),
            checkbox("bubbleEnabled", t("bubbleEnabled")),
            h(
              "label",
              { className: "__dwb_row" },
              h("span", { className: "__dwb_rowLabel" }, t("bubbleTtlMs")),
              h("input", {
                className: "__dwb_num",
                type: "number",
                min: 500,
                max: 60000,
                step: 500,
                value: String(num(draft.bubbleTtlMs, CONFIG_DEFAULTS.bubbleTtlMs)),
                disabled: !draft.bubbleEnabled,
                onChange: function (ev) {
                  set("bubbleTtlMs", clamp(num(ev.target.value, CONFIG_DEFAULTS.bubbleTtlMs), 500, 60000));
                }
              })
            )
          ),

          // ── 桌面悬浮球（独立 exe）──
          h(
            "section",
            { className: "__dwb_group" },
            h("p", { className: "__dwb_gTitle" }, t("groupPet")),
            h("p", { className: "__dwb_note" }, t("petIntro")),
            checkbox("petEnabled", t("petEnabled")),
            h(
              "label",
              { className: "__dwb_row" },
              h("span", { className: "__dwb_rowLabel" }, t("petSize")),
              h("input", {
                className: "__dwb_range",
                type: "range",
                min: 28,
                max: 256,
                step: 2,
                value: String(num(draft.petSize, CONFIG_DEFAULTS.petSize)),
                disabled: !draft.petEnabled,
                onChange: function (ev) {
                  var raw = clamp(num(ev.target.value, 50), 28, 256);
                  // 后端 schema 是 step 2，奇数会被拒
                  var even = Math.round(raw / 2) * 2;
                  set("petSize", even);
                }
              }),
              h("span", { className: "__dwb_value" }, num(draft.petSize, CONFIG_DEFAULTS.petSize) + "px")
            ),
            checkbox("petShowLamp", t("petShowLamp"), !draft.petEnabled),
            checkbox("petShowProgress", t("petShowProgress"), !draft.petEnabled),
            checkbox("petShowBubble", t("petShowBubble"), !draft.petEnabled),
            checkbox("petSoundEnabled", t("petSoundEnabled"), !draft.petEnabled)
          ),

          h(
            "section",
            { className: "__dwb_group" },
            h("p", { className: "__dwb_gTitle" }, t("groupAdvanced")),
            checkbox("includeSubagents", t("includeSubagents")),
            checkbox("debugLog", t("debugLog")),
            h(
              "div",
              { className: "__dwb_actions" },
              h(
                "button",
                {
                  className: "__dwb_btn",
                  type: "button",
                  onClick: function () {
                    if (ballApi) ballApi.resetPosition();
                  }
                },
                t("resetPos")
              )
            )
          ),

          h(
            "div",
            { className: "__dwb_actions" },
            h(
              "button",
              { className: "__dwb_btn __dwb_btnPrimary", type: "button", disabled: busy, onClick: onSave },
              t("save")
            ),
            h("button", { className: "__dwb_btn", type: "button", disabled: busy, onClick: onReset }, t("reset")),
            notice ? h("span", { className: "__dwb_note" }, notice) : null,
            error ? h("span", { className: "__dwb_err" }, error) : null
          ),

          h(
            "section",
            { className: "__dwb_group" },
            h("p", { className: "__dwb_gTitle" }, t("groupDebug")),
            h(
              "div",
              { className: "__dwb_kv" },
              h("span", { className: "__dwb_kvKey" }, t("dbgState")),
              h("span", { className: "__dwb_kvVal" }, stateLabel(String(snapshot.state || "DISCONNECTED").toUpperCase()))
            ),
            h(
              "div",
              { className: "__dwb_kv" },
              h("span", { className: "__dwb_kvKey" }, t("dbgSeq")),
              h("span", { className: "__dwb_kvVal" }, String(num(pick(state, "soundSeq"), 0)))
            ),
            h(
              "div",
              { className: "__dwb_kv" },
              h("span", { className: "__dwb_kvKey" }, t("dbgProgress")),
              h(
                "span",
                { className: "__dwb_kvVal" },
                progress
                  ? num(pick(progress, "completed"), 0) + "/" + num(pick(progress, "total"), 0) + (pick(progress, "current") ? " · " + String(pick(progress, "current")) : "")
                  : t("none")
              )
            ),
            h(
              "div",
              { className: "__dwb_kv" },
              h("span", { className: "__dwb_kvKey" }, t("dbgSnapshot")),
              h(
                "span",
                { className: "__dwb_kvVal" },
                [String(pick(snapshot, "title") || ""), String(pick(snapshot, "detail") || ""), String(pick(snapshot, "phase") || "")]
                  .filter(function (part) {
                    return part;
                  })
                  .join(" · ") || t("none")
              )
            ),
            h("p", { className: "__dwb_gTitle" }, t("dbgEvents")),
            events.length === 0
              ? h("p", { className: "__dwb_note" }, t("noEvents"))
              : h(
                  "div",
                  null,
                  events.map(function (event, index) {
                    var kind = String(pick(event, "kind") || "").toLowerCase();
                    return h(
                      "div",
                      { className: "__dwb_ev", key: String(pick(event, "seq")) + "-" + index },
                      h("span", { className: "__dwb_evTime" }, fmtClock(pick(event, "at"))),
                      h("span", { className: "__dwb_evKind" }, kind ? stateLabel(kind.toUpperCase()) : "-"),
                      h(
                        "span",
                        { className: "__dwb_evBody" },
                        [String(pick(event, "title") || ""), String(pick(event, "detail") || "")].filter(function (part) {
                          return part;
                        }).join(" — ") || "-"
                      ),
                      event.sound === false ? null : h("span", { className: "__dwb_evSound" }, t("soundFlag"))
                    );
                  })
                ),
            h("p", { className: "__dwb_gTitle" }, t("dbgLog")),
            h("pre", { className: "__dwb_pre" }, logLines.length ? logLines.join("\n") : t("none"))
          )
        );
      }
      return SettingsSection;
    }

    // ── apply / inject ────────────────────────────────────────────────────
    function injectCss() {
      try {
        if (typeof document === "undefined") return;
        if (document.querySelector("style[data-plugin-css=" + JSON.stringify(CSS_TAG_ID) + "]") !== null) return;
        var tag = document.createElement("style");
        tag.dataset.plugin = PLUGIN_ID;
        tag.dataset.pluginCss = CSS_TAG_ID;
        tag.textContent = CSS;
        document.head.appendChild(tag);
      } catch (e) {
        console.error(LOG + " style injection failed:", errText(e));
      }
    }

    function apply(ctx) {
      // Everything plugin-local lives inside one try/catch: a throw escaping
      // apply into the host's plugin loader is far worse than a missing ball.
      try {
        injectCss();
        try {
          lang = detectLang();
        } catch (e) {
          /* keep default */
        }
        var teardown = [];
        // Bound translator: prefers the host locale service (so the tab label
        // and panel text follow the ACTIVE locale), falls back to the local
        // table when `locale` is missing.
        var t = tr;
        try {
          teardown.push(
            ctx.locale.register(NS, { zh: STRINGS.zh, en: STRINGS.en })
          );
          if (ctx.locale && typeof ctx.locale.bind === "function") {
            var bound = ctx.locale.bind(NS);
            if (typeof bound === "function") t = bound;
          }
        } catch (e) {
          console.error(LOG + " locale registration skipped:", errText(e));
        }

        // 1) floating ball — attached to <body> so no React tree is involved.
        try {
          var mount = function () {
            try {
              if (ballApi) return;
              ballApi = mountBall();
              var offConfig = onConfig(function (config) {
                if (ballApi) ballApi.render(lastState, config);
              });
              var offState = onState(function (state) {
                if (ballApi) ballApi.render(state, readConfig());
              });
              teardown.push(offConfig, offState, function () {
                if (ballApi) {
                  ballApi.destroy();
                  ballApi = null;
                }
              });
              ballApi.render(lastState, readConfig());
            } catch (e) {
              console.error(LOG + " ball mount failed:", errText(e));
              ballApi = null;
            }
          };
          if (typeof document !== "undefined" && document.body) {
            mount();
          } else if (typeof document !== "undefined") {
            document.addEventListener("DOMContentLoaded", mount, { once: true });
            teardown.push(function () {
              document.removeEventListener("DOMContentLoaded", mount);
            });
          }
        } catch (e) {
          console.error(LOG + " ball setup failed:", errText(e));
        }

        // 2) polling + config bootstrap.
        try {
          startPoller();
          teardown.push(stopPoller);
          loadConfig();
          var onVisible = function () {
            // Re-evaluate the hidden/visible cadence immediately on transition.
            stopPoller();
            startPoller();
          };
          document.addEventListener("visibilitychange", onVisible);
          teardown.push(function () {
            document.removeEventListener("visibilitychange", onVisible);
          });
        } catch (e) {
          console.error(LOG + " poller setup failed:", errText(e));
        }

        // 3) settings page — a top-level "小鲸鱼悬浮球" entry in Settings.
        //
        // 2026-10-19: 这里原本注册 `settings.plugins.tab`（Settings → 内置插件
        // 里的二级 tab），实机上一直看不到：该 slot 由 ui-settings-plugins 的
        // "settings.section" 条目通过 children 表声明，声明时机晚于本插件的
        // 首次投影，懒注册没有真正落地（宿主侧 bundle 已确认被服务、Node 仿真
        // 里 apply() 也返回 registrations: 1，所以不是代码语法问题）。
        //
        // 改成注册 `settings.section`：这是同 profile 下 dsh-self-improved
        // （order:27）与 dsh-theme-endfield（order:35）都在用、且实机确认能显示
        // 成左侧一级导航项的稳定模式。`settings.section` 由 ui-settings-general
        // 声明，本插件同样用 ctx.slots.inject() 等它挂载后再注册。
        //
        // 注意：
        // - `label` 是 thunk，宿主每次投影都会重新读，所以文案跟随当前语言，
        //   不需要因为切换语言而重新注册。
        // - `id` 必须是本插件专属（"whale-ball"），复用宿主的 "plugins" 会顶掉
        //   宿主自带的「内置插件」页面。
        // - 回调 props 只保证给到 slot 声明的 hooks；`t` 通过 inject 显式注入，
        //   SettingsSection 内部也有 `props.t ?? tr` 兜底。
        try {
          var SettingsSection = createSettingsSection();
          ctx.slots.inject("settings.section", function () {
            return ctx.slots.register(
              {
                name: "settings.section",
                id: SETTINGS_ENTRY_ID,
                order: 60,
                label: function () {
                  return t("nav");
                },
                locale: NS,
                inject: function () {
                  return { t: t };
                }
              },
              function (props) {
                return h(SettingsSection, props);
              }
            );
          });
        } catch (e) {
          console.error(LOG + " settings section registration failed:", errText(e));
        }

        ctx.effect(function () {
          return function () {
            for (var i = teardown.length - 1; i >= 0; i -= 1) {
              try {
                if (typeof teardown[i] === "function") teardown[i]();
              } catch (e) {
                console.error(LOG + " teardown step failed:", errText(e));
              }
            }
            teardown.length = 0;
            lastState = null;
            lastSoundSeq = null;
            lastEventSeq = null;
            disposeAudio();
          };
        }, PLUGIN_ID + ": teardown");
      } catch (e) {
        // Absolute last resort: keep a quiet small dot rather than a blank page.
        console.error(LOG + " plugin disabled after error:", errText(e));
        try {
          injectCss();
          if (typeof document !== "undefined" && document.body && !document.querySelector(".dsh-whale-ball-root")) {
            var dot = document.createElement("div");
            dot.className = "dsh-whale-ball-root dsh-whale-ball-fallback";
            dot.setAttribute("data-state", "DISCONNECTED");
            dot.style.cssText = "position:fixed;left:auto;right:18px;bottom:96px;width:14px;height:14px;border-radius:50%;background:#9aa4b2;opacity:.6;z-index:2147482000";
            dot.title = PLUGIN_ID + " degraded";
            document.body.appendChild(dot);
          }
        } catch (inner) {
          /* nothing left to do */
        }
      }
    }

    // NOTE on `position`: the host validates it as an ENUM
    // ("right-bottom" | "left-bottom" | "right-top" | "left-top"), so the ball
    // writes back only one of those four values (positionEnumFromPoint). Free
    // pixel coordinates produced by dragging are persisted in localStorage only
    // (POSITION_KEY) and never PATCHed, otherwise the host rejects the write.
    // Reading is tolerant of both shapes: an enum maps to the matching corner,
    // and a legacy {x,y} object is still honoured.
    var inject = ["slots", "locale"];

    exports.apply = apply;
    exports.inject = inject;
    return module.exports;
  }
});
