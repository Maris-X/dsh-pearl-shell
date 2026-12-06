/**
 * 临时单测：验证 BUG-004（历史 ERROR 永不过期）的修复。
 *
 * 做法：把 index.js 源码复制到 .asar-tmp/dsh 旁边（那里能解析
 * @deepseek-ai/cosmokit / schemastery），再用假时钟驱动 CompanionReducer。
 * 不改任何交付文件；测完删掉临时副本。
 */
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const SRC = "E:/DSH_Chat/DSH_Common/pearl-shell/index.js";
const MOD_ROOT = "E:/DSH_Chat/DSH_Common/.asar-tmp/dsh";
const TMP = join(MOD_ROOT, "_wb_test_index.js");

writeFileSync(TMP, readFileSync(SRC, "utf8"), "utf8");

const mod = await import(`file:///${TMP.replace(/\\/g, "/")}?t=${Date.now()}`);
const { CompanionReducer, CompanionState } = mod;
if (!CompanionReducer) {
	console.error("导出里没有 CompanionReducer，导出键 =", Object.keys(mod));
	process.exit(1);
}

let pass = 0;
let fail = 0;
function check(name, actual, expected) {
	const ok = actual === expected;
	if (ok) pass += 1;
	else fail += 1;
	console.log(`${ok ? "PASS" : "FAIL"} ${name}  (got=${actual} want=${expected})`);
}

const session = (id) => ({ header: { id, cwd: "E:/DSH_Chat/DSH_Common" } });
const ev = (type, seq, data = {}) => ({ type, seq, data });

/** 造一个可以手动拨动的假时钟。 */
function fakeClock(reducer, startMs = 1_700_000_000_000) {
	let t = startMs;
	reducer.now = () => t;
	return { get: () => t, advance: (ms) => { t += ms; } };
}

/** 新建一个干净的归约器 + 假时钟。 */
function fresh(activeWindowMs) {
	const reducer = new CompanionReducer(activeWindowMs === undefined ? {} : { activeWindowMs });
	const clock = fakeClock(reducer);
	return { reducer, clock };
}

// ── 场景 1：会话 A 报错后，静置 10 分钟（远超 5 分钟窗口）─────────────
{
	const { reducer, clock } = fresh();
	const A = session("session-A-error");
	reducer.handle(A, ev("turn/start", 1));
	reducer.handle(A, ev("turn/end", 2, { reason: { kind: "error", error: { message: "RATE_LIMIT 429" } } }));
	check("A 刚报错时 select() = ERROR", reducer.select().state, CompanionState.ERROR);
	check("A 刚报错时 tasks 有 1 条", reducer.tasks().length, 1);

	clock.advance(4 * 60 * 1000); // 4 分钟：还在余温里
	check("A 报错 4 分钟后 select() 仍是 ERROR", reducer.select().state, CompanionState.ERROR);

	clock.advance(2 * 60 * 1000); // 累计 6 分钟：过气
	check("A 报错 6 分钟后 select() 退回 IDLE", reducer.select().state, CompanionState.IDLE);
	check("A 报错 6 分钟后 phase = no-session", reducer.select().payload.phase, "no-session");
	check("A 报错 6 分钟后 tasks 不再列它", reducer.tasks().length, 0);
}

// ── 场景 2：有会话正在干活时，过气 ERROR 不能压过它 ─────────────────
{
	const { reducer, clock } = fresh();
	const A = session("session-A-error");
	reducer.handle(A, ev("turn/start", 1));
	reducer.handle(A, ev("turn/end", 2, { reason: { kind: "error" } }));
	clock.advance(6 * 60 * 1000);

	const B = session("session-B-working");
	reducer.handle(B, ev("turn/start", 1));
	check("B 干活时 select() = THINKING", reducer.select().state, CompanionState.THINKING);
	check("B 干活时 tasks 只剩 B", reducer.tasks().map((x) => x.sessionId).join(","), "session-B-working");

	// 干活状态永远算活跃：再拨 1 小时，B 依旧在
	clock.advance(60 * 60 * 1000);
	check("1 小时后仍在跑的 B 依然活跃", reducer.select().state, CompanionState.THINKING);
}

// ── 场景 3：ERROR 之后同一会话又来新事件 → 旧终态立即作废 ───────────
{
	const { reducer } = fresh(60_000);
	const C = session("session-C-revived");
	reducer.handle(C, ev("turn/start", 1));
	reducer.handle(C, ev("turn/end", 2, { reason: { kind: "error" } }));
	check("C 报错刚结束 select() = ERROR", reducer.select().state, CompanionState.ERROR);
	// 用户没关会话，宿主又推了个事件（不在 turn 内）
	reducer.handle(C, ev("assistant/chunk", 3));
	check("C 有新事件后旧 ERROR 立刻作废", reducer.select().state, CompanionState.IDLE);
}

// ── 场景 4：SUCCESS 同样会过气（避免一直绿灯「已完成」）──────────────
{
	const { reducer, clock } = fresh();
	const D = session("session-D-done");
	reducer.handle(D, ev("turn/start", 1));
	reducer.handle(D, ev("turn/end", 2, { reason: { kind: "completed" } }));
	check("D 刚完成 select() = SUCCESS", reducer.select().state, CompanionState.SUCCESS);
	clock.advance(6 * 60 * 1000);
	check("D 完成 6 分钟后回 IDLE", reducer.select().state, CompanionState.IDLE);
}

// ── 场景 5：进行中的状态不受窗口影响（回归 BUG-002）────────────────
{
	const { reducer, clock } = fresh();
	const E = session("session-E-running");
	reducer.handle(E, ev("turn/start", 1));
	clock.advance(60 * 60 * 1000);
	check("跑了一小时仍在 turn 内的 E 依然 THINKING", reducer.select().state, CompanionState.THINKING);
}

// ── 场景 6：activeWindowMs = 0（结束即回静息）───────────────────────
{
	const { reducer, clock } = fresh(0);
	const F = session("session-F");
	reducer.handle(F, ev("turn/start", 1));
	reducer.handle(F, ev("turn/end", 2, { reason: { kind: "error" } }));
	// endedAt 是毫秒时间戳，窗口 0 意味着「过了这一毫秒就过气」
	clock.advance(1);
	check("窗口=0 时报错结束即回 IDLE", reducer.select().state, CompanionState.IDLE);
}

// ── 场景 7：不传参数时默认 5 分钟 ──────────────────────────────────
{
	const { reducer, clock } = fresh();
	const G = session("session-G");
	reducer.handle(G, ev("turn/start", 1));
	reducer.handle(G, ev("turn/end", 2, { reason: { kind: "error" } }));
	clock.advance(5 * 60 * 1000 + 1000);
	check("默认窗口 5 分钟后 ERROR 过气", reducer.select().state, CompanionState.IDLE);
}

// ── 场景 8：真实线上那一条 —— 20:21 报错，20:42 打开球必须看不到 ERROR ──
{
	const { reducer, clock } = fresh();
	const H = session("session-1b804344-history-error");
	reducer.handle(H, ev("turn/start", 1));
	reducer.handle(H, ev("turn/end", 2, { reason: { kind: "error" } }));
	clock.advance(21 * 60 * 1000);
	const sel = reducer.select();
	check("历史 ERROR 21 分钟后 select() = IDLE", sel.state, CompanionState.IDLE);
	check("历史 ERROR 21 分钟后 tasks = []", reducer.tasks().length, 0);
}

// ── 场景 9（BUG-005，2026-11-01）：turn-end 的 blocked WAITING 不能永久卡住 ──
// 现场：会话 session-60b4c1ed 归档后仍停在 WAITING(phase=turn-end)，
// priority 60 压死正在跑的 WORKING(50)，球永远显示「等你确认」不再更新。
{
	const { reducer, clock } = fresh();
	const K = session("session-K-blocked");
	reducer.handle(K, ev("turn/start", 1));
	reducer.handle(K, ev("turn/end", 2, { reason: { kind: "blocked" } }));
	check("blocked 刚结束 select() = WAITING", reducer.select().state, CompanionState.WAITING);
	check("blocked 刚结束 phase = turn-end", reducer.select().payload.phase, "turn-end");

	clock.advance(6 * 60 * 1000); // 超过余温窗口
	check("blocked 6 分钟后不再算活跃", reducer.select().state, CompanionState.IDLE);
	check("blocked 6 分钟后 tasks 清空", reducer.tasks().length, 0);

	// 关键：它不能压过真正在跑的会话
	const L = session("session-L-working");
	reducer.handle(L, ev("turn/start", 1));
	check("blocked 过气后 WORKING 会话能顶上来", reducer.select().state, CompanionState.THINKING);
	check("tasks 只剩正在跑的 L", reducer.tasks().map((x) => x.sessionId).join(","), "session-L-working");
}

// ── 场景 10：turn 内的 WAITING 必须**永远**显示（这是真在等人，不能被余温清掉）──
{
	const { reducer, clock } = fresh();
	const M = session("session-M-approval");
	reducer.handle(M, ev("turn/start", 1));
	reducer.handle(M, ev("approval/asked", 2, { id: "ap-1", toolName: "shell" }));
	check("审批等待时 select() = WAITING", reducer.select().state, CompanionState.WAITING);
	check("审批等待时 phase = approval", reducer.select().payload.phase, "approval");

	clock.advance(60 * 60 * 1000); // 一小时都没人理
	check("turn 内的 WAITING 一小时后仍显示", reducer.select().state, CompanionState.WAITING);
	check("turn 内的 WAITING 一小时后仍在 tasks", reducer.tasks().length, 1);
}

// ── 场景 11：用户提问工具（tool/call 命中 isUserQuestionTool）同样永远显示 ──
{
	const { reducer, clock } = fresh();
	const N = session("session-N-question");
	reducer.handle(N, ev("turn/start", 1));
	reducer.handle(N, ev("tool/call", 2, { name: "ask_user_question", callId: "c9" }));
	check("用户提问时 select() = WAITING", reducer.select().state, CompanionState.WAITING);
	clock.advance(60 * 60 * 1000);
	check("用户提问一小时后仍显示", reducer.select().state, CompanionState.WAITING);
}

console.log(`\n结果：${pass} passed, ${fail} failed`);
process.exit(fail === 0 ? 0 : 1);
