/**
 * dsh-shell-floatingball —— 珍珠贝悬浮球（宿主侧）。
 *
 * 职责：把 DSH 的 `session/event` 事件流翻译成
 *   IDLE / THINKING / WORKING / WAITING / SUCCESS / ERROR / DISCONNECTED
 * 七个状态 + 中文提示文案，并对外暴露两个本地只读调试接口：
 *   GET   /plugins/dsh-shell-floatingball/state   —— 调试快照（供设置页与桌面球轮询）
 *   GET   /plugins/dsh-shell-floatingball/config  —— 当前配置
 *   PATCH /plugins/dsh-shell-floatingball/config  —— 改配置（只允许白名单键）
 *
 * 状态机与文案改写自 @yunxii/dsh-client-ui-skin-maid-whale-webui v0.1.1（BSD-3-Clause）
 * 的 host 侧逻辑，详见同目录 PROVENANCE.md。本文件是纯手写源码，不含构建产物。
 */
import { isVolatile } from "@deepseek-ai/cosmokit";
import z from "@deepseek-ai/schemastery";
import { spawn } from "node:child_process";
import { readFileSync, statSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

export const name = "dsh-shell-floatingball";

/**
 * 插件版本号：只认 package.json 这一处，不在这里再写一个常量（会漂）。
 * 网页设置页和桌宠设置窗口都显示这个值（桌宠自己也会读 package.json，
 * 见 core.app_version）。
 */
const PKG_VERSION = (() => {
	try {
		const here = dirname(fileURLToPath(import.meta.url));
		const pkg = JSON.parse(readFileSync(join(here, "package.json"), "utf8"));
		return String(pkg.version || "");
	} catch {
		return "";
	}
})();

/**
 * 硬依赖：sessions（事件流）+ webServer（注册 /state、/config 两个路由）。
 *
 * 为什么必须在这里声明 webServer：Cordis 对未在 inject 声明的服务会限制访问，
 * `ctx.get("webServer")` 会直接返回 undefined（实测），于是路由永远注册不上、
 * /state 一直 404。dsh-with-pencil 的 canvas-host.js:17 能用 ctx.get 拿到，
 * 是因为它的宿主插件同样把 webServer 写进了 inject。
 *
 * settings 故意**不写**在这里：它由 @deepseek-ai/dsh-settings 提供，profile 里未必装；
 * 写成硬依赖会让插件卡在"等待服务"，apply 永不执行。改为 mount() 内 ctx.get("settings")
 * 软探测，拿不到就用内存配置。
 */
export const inject = ["sessions", "webServer"];

//#region 文案表（中文，贴合主人习惯的短句）
const COPY = Object.freeze({
	idle: ["我在这儿等新任务哦", "现在暂时没任务呢", "鲸鲸正在待命中~"],
	preparing: ["新任务正在梳理中哦~", "让我先看看项目呢", "正在理清接下来要做什么呀"],
	thinking: ["正在认真想下一步呢", "正在梳理思路哦~", "让我整理一下刚才的结果呢"],
	searching: ["正在帮你找相关内容呢", "正在项目里仔细找找哦~", "正在查看相关文件呢"],
	editing: ["这部分正在修改中哦", "正在把改动写进去呢", "正在认真调整实现呢"],
	testing: ["正在认真检查结果呢", "正在跑测试确认一下哦", "正在验证改动有没有问题呢"],
	commanding: ["正在执行项目命令呢", "正在让项目跑起来哦", "正在看看命令执行得怎么样呢"],
	working: ["正在继续处理任务呢", "这一步正在进行中哦", "珍珠贝女仆还在认真干活呢"],
	result: ["正在整理刚才的结果呢", "这一步处理好了，继续看看哦", "正在确认下一步怎么做呢"],
	waiting: ["需要你确认一下后续呢", "这里要等你看一下哦", "轮到你来决定下一步啦"],
	approval: ["需要你审批一下哦", "这里在等你的批准呢", "有个权限操作要你确认一下啦"],
	success: ["这次的任务搞定啦~", "这一轮顺利完成啦", "任务完成咯~"],
	toolError: ["这一步好像没跑通呢", "刚才的操作遇到一点问题哦", "这里卡了一下，我再等等你呢"],
	error: ["任务好像遇到一点问题呢", "这里需要回来看看啦", "这次没有顺利跑完呢"],
	stopped: ["任务已经停下来啦", "这次任务先停在这里哦"],
	limit: ["内容有点多，到上限啦", "这次输出已经到上限咯"]
});

function seedNumber(seed) {
	const number = Number(seed);
	if (Number.isFinite(number)) return Math.abs(Math.trunc(number));
	return [...String(seed ?? "")].reduce((total, character) => total + character.codePointAt(0), 0);
}

function statusCopy(group, seed = 0) {
	const variants = COPY[group] ?? COPY.working;
	return variants[seedNumber(seed) % variants.length];
}

function activityCopy(activity, seed = 0) {
	const group = { searching: "searching", editing: "editing", testing: "testing", commanding: "commanding" }[activity] ?? "working";
	return statusCopy(group, seed);
}

function activityStage(activity) {
	return { searching: "查找阶段", editing: "实现阶段", testing: "验证阶段", commanding: "执行阶段" }[activity] ?? "处理阶段";
}

function taskCopy(task) {
	const value = String(task ?? "").trim().replace(/[。！？.!?]+$/u, "");
	if (!value) return statusCopy("working");
	if (/^(正在|继续)/u.test(value)) return `${value}呢`;
	if (/^(准备|检查|验证|修改|修复|测试|构建|整理|分析|梳理|查找|搜索|读取|实现)/u.test(value)) return `正在${value}呢`;
	return `正在处理「${value}」呢`;
}
//#endregion

//#region 状态机
const CompanionState = Object.freeze({
	IDLE: "IDLE",
	THINKING: "THINKING",
	WORKING: "WORKING",
	WAITING: "WAITING",
	SUCCESS: "SUCCESS",
	ERROR: "ERROR",
	DISCONNECTED: "DISCONNECTED",
	/** 刚结束但还在「本轮余温」里的终态（SUCCESS/ERROR 共用），见 activeWindowMs。 */
	QUIET: "QUIET"
});

/** 需要提示音的状态，映射到 events[].sound / events[].kind。 */
const SOUND_STATES = Object.freeze({
	[CompanionState.SUCCESS]: "success",
	[CompanionState.ERROR]: "error",
	[CompanionState.WAITING]: "waiting"
});

/**
 * 会话择优权重：**进行中的状态必须压过已结束的状态**。
 *
 * 2026-10-19 之前的版本这里是「状态严重程度」权重
 * （WAITING 60 > ERROR 50 > SUCCESS 40 > WORKING 30 > THINKING 20），
 * 于是「会话 A 刚干完(SUCCESS)、会话 B 还在跑(WORKING)」时会挑中 A，
 * 悬浮球显示绿色「完成」—— 这就是 BUG-002（已用单元测试复现并修复）。
 *
 * 现在的顺序把「需要人介入」排最前，其次「正在干活」，最后才是终态：
 * WAITING(等人确认) > WORKING(跑工具) > THINKING(想) > ERROR > SUCCESS > IDLE
 *
 * 注意：ERROR 排得比 SUCCESS 高，但都低于进行中的状态 ——
 * 一个会话报错不应该盖住另一个会话正在干活的事实。
 *
 * 2026-10-22 新增 QUIET（BUG-004）：终态（完成/出错）只在 activeWindowMs 内算「活跃」，
 * 过了窗口就按 QUIET 参与排序，优先级压到 IDLE 之下 ——
 * 于是「没有任何会话在跑」时 select() 走 no-session 静息分支，
 * tasks() 里也不再挂一条历史 ERROR，而不是一直顶着它。
 * ⚠️ 注意这不是「迟到提示音」：提示音在状态跃迁那一刻就响过了（见 handle() 的 transition），
 * select() 只管「现在该显示/该播什么」，不看历史。
 */
const activePriority = Object.freeze({
	[CompanionState.WAITING]: 60,
	[CompanionState.WORKING]: 50,
	[CompanionState.THINKING]: 40,
	[CompanionState.ERROR]: 30,
	[CompanionState.SUCCESS]: 20,
	[CompanionState.QUIET]: 10,
	[CompanionState.IDLE]: 0,
	[CompanionState.DISCONNECTED]: -1
});

/** 终态余温窗口：SUCCESS/ERROR 在这段时间内仍算「值得显示」。 */
const DEFAULT_ACTIVE_WINDOW_MS = 5 * 60 * 1000;

function toolActivity(toolName) {
	const value = String(toolName || "").toLowerCase();
	if (/search|grep|find|glob|web|read|fetch|open/.test(value)) return "searching";
	if (/write|edit|patch|replace|create|move|delete/.test(value)) return "editing";
	if (/test|check|lint|build|verify/.test(value)) return "testing";
	if (/shell|bash|exec|command|terminal|powershell/.test(value)) return "commanding";
	return "using-tool";
}

function toolCallIdOf(event, fallback = "") {
	const content = event?.data?.message?.content;
	const contentCallId = Array.isArray(content) ? content.find((item) => item?.toolCallId)?.toolCallId : undefined;
	return String(
		event?.data?.message?.source?.callId ??
			contentCallId ??
			event?.data?.message?.toolCallId ??
			event?.data?.message?.callId ??
			event?.data?.callId ??
			fallback
	);
}

/** 判断这个工具是不是「在问主人问题」（等主人回答）。 */
function isUserQuestionTool(toolName) {
	const tokens = String(toolName || "").toLowerCase().split(/[^a-z0-9]+/u).filter(Boolean);
	const asks = new Set(["ask", "asking", "request", "requests", "requesting", "require", "requires", "prompt", "needs", "need", "seek", "seeks", "get", "gets"]);
	const filler = new Set(["for", "from", "the", "a", "an"]);
	const userWords = new Set(["user", "human", "me"]);
	const nouns = new Set([
		"question", "questions", "input", "answer", "answers", "decision", "decisions",
		"confirmation", "approval", "permission", "authorization", "authorisation",
		"consent", "clarify", "clarification", "help"
	]);
	const hasUserNoun = tokens.some((token, index) => userWords.has(token) && nouns.has(tokens[index + 1] ?? ""));
	const hasNounFromUser = tokens.some((token, index) => nouns.has(token) && tokens[index + 1] === "from" && userWords.has(tokens[index + 2] ?? ""));
	const hasAsk = tokens.some((token, index) => {
		if (!asks.has(token)) return false;
		let cursor = index + 1;
		while (cursor < tokens.length && (filler.has(tokens[cursor]) || userWords.has(tokens[cursor]))) {
			if (userWords.has(tokens[cursor])) {
				const next = tokens[cursor + 1];
				return !next || nouns.has(next);
			}
			cursor += 1;
		}
		return cursor < tokens.length && nouns.has(tokens[cursor]);
	});
	const strong = tokens.some((token) => token === "authorize" || token === "authorise" || token === "consent");
	return hasUserNoun || hasNounFromUser || hasAsk || strong;
}

function sessionIdOf(session) {
	return String(session?.header?.id ?? session?.id ?? "unknown-session");
}

function isSubagent(session) {
	return session?.header?.origin === "subagent" || Number(session?.header?.delegationDepth ?? 0) > 0;
}

function cleanProjectName(value) {
	const text = String(value ?? "").trim();
	if (!text) return undefined;
	const pathParts = text.split(/[\\/]/u).filter(Boolean);
	return (pathParts.length > 1 ? pathParts.at(-1) : text).replace(/\s+/gu, " ").slice(0, 40) || undefined;
}

function projectNameOf(session, event) {
	return [
		event?.data?.projectName,
		session?.cwd,
		session?.context?.cwd,
		session?.header?.cwd,
		event?.data?.cwd,
		session?.title,
		session?.name,
		session?.header?.title,
		session?.header?.name
	].map(cleanProjectName).find(Boolean);
}

/** 会话（对话）标题：优先用宿主给的标题，没有就退回项目名。 */
function sessionTitleOf(session, event) {
	return [
		session?.header?.title,
		session?.title,
		session?.header?.name,
		session?.name,
		event?.data?.sessionTitle,
		event?.data?.title
	].map(cleanProjectName).find(Boolean);
}

function progressOf(todos) {
	if (!Array.isArray(todos) || todos.length === 0) return undefined;
	const completed = todos.filter((todo) => ["completed", "complete", "done"].includes(todo?.status)).length;
	const currentIndex = todos.findIndex((todo) => todo?.status === "in_progress");
	return { completed, total: todos.length, current: currentIndex >= 0 ? currentIndex + 1 : undefined };
}

function detailFor(record, stage = record.payload.stage) {
	const parts = [];
	if (record.project) parts.push(record.project);
	if (record.progress?.total) parts.push(`已完成 ${record.progress.completed}/${record.progress.total} 步`);
	if (record.task) parts.push(record.task);
	else if (stage) parts.push(stage);
	return parts.join(" · ") || stage || "DSH 任务";
}

/** 单条会话记录 → /state 的 snapshot 片段。 */
function snapshotOf(record) {
	return {
		sessionId: record.id,
		state: record.state,
		title: record.payload.message ?? "",
		detail: detailFor(record),
		project: record.project,
		sessionTitle: record.sessionTitle ?? record.project ?? null,
		progress: record.progress ?? null,
		phase: record.payload.phase ?? ""
	};
}

/**
 * 会话事件归约器：吃 `(session, event)`，吐出「这一拍之后该显示什么」。
 *
 * handle() 返回 { transition: boolean, record }：
 *   transition 为真表示该会话**刚进入** SUCCESS/ERROR/WAITING（提示音该响一次）。
 */
class CompanionReducer {
	constructor({ includeSubagents = false, maxSessions = 256, activeWindowMs = DEFAULT_ACTIVE_WINDOW_MS } = {}) {
		this.includeSubagents = includeSubagents;
		this.maxSessions = maxSessions;
		// 终态余温窗口（毫秒）；设成 Infinity 就是「终态永不过期」= 修复前的旧行为。
		this.activeWindowMs = Number.isFinite(activeWindowMs) && activeWindowMs >= 0 ? activeWindowMs : DEFAULT_ACTIVE_WINDOW_MS;		this.sessions = new Map();
		this.clock = 0;
	}

	handle(session, event) {
		if (!event || typeof event.type !== "string") return { transition: false, record: undefined };
		const subagent = isSubagent(session);
		if (!this.includeSubagents && subagent) return { transition: false, record: undefined };
		const sessionId = sessionIdOf(session);
		const record = this.#record(sessionId);
		record.subagent = subagent;
		record.lastSeq = Number(event.seq ?? record.lastSeq);
		// 每个事件都推一拍时钟：这样「终态之后又来了事件」一定能把 setClock 推过 endClock。
		// （原本只在 #update 里推，但像 assistant/chunk 这类「不变状态」的事件不会走 #update，
		//   导致旧 ERROR 永远保鲜 —— 这正是本文件要防的坑。）
		record.updatedAt = ++this.clock;
		record.project = projectNameOf(session, event) ?? record.project;
		record.sessionTitle = sessionTitleOf(session, event) ?? record.sessionTitle;
		const before = record.state;

		switch (event.type) {
			case "turn/start":
				record.turnActive = true;
				record.openTools.clear();
				record.waitingCallId = undefined;
				record.waitingApprovalId = undefined;
				record.task = undefined;
				record.progress = undefined;
				this.#update(record, CompanionState.THINKING, {
					phase: "turn-start",
					stage: "准备阶段",
					message: statusCopy("preparing", event.seq)
				});
				break;
			case "step/start":
			case "assistant/chunk":
			case "assistant/message":
				if (!record.turnActive || record.openTools.size > 0) break;
				if (record.state === CompanionState.THINKING && record.payload.phase === "thinking") break;
				this.#update(record, CompanionState.THINKING, {
					phase: "thinking",
					stage: "分析阶段",
					message: statusCopy("thinking", event.seq)
				});
				break;
			case "tool/call": {
				const callId = toolCallIdOf(event, `seq-${String(event.seq ?? "unknown")}`);
				const toolName = String(event.data?.name ?? event.data?.message?.name ?? "tool");
				record.openTools.set(callId, toolName);
				if (isUserQuestionTool(toolName)) {
					record.waitingCallId = callId;
					this.#update(record, CompanionState.WAITING, {
						phase: "user-question",
						stage: "等待确认",
						toolName,
						message: statusCopy("waiting", event.seq)
					});
					break;
				}
				const activity = toolActivity(toolName);
				this.#update(record, CompanionState.WORKING, {
					phase: "tool-call",
					activity,
					stage: activityStage(activity),
					toolName,
					message: activityCopy(activity, event.seq)
				});
				break;
			}
			case "tool/result":
				this.#toolResult(record, event);
				break;
			case "user/message":
				if (!record.waitingCallId) break;
				record.openTools.delete(record.waitingCallId);
				record.waitingCallId = undefined;
				this.#resumeAfterTool(record, event);
				break;
			case "todo/write":
				this.#todo(record, event);
				break;
			case "turn/end":
				this.#turnEnd(record, event);
				break;
			case "approval/asked":
				record.waitingApprovalId = String(event.data?.id ?? "");
				this.#update(record, CompanionState.WAITING, {
					phase: "approval",
					stage: "等待审批",
					toolName: String(event.data?.toolName ?? "approval"),
					message: statusCopy("approval", event.seq)
				});
				break;
			case "approval/decided": {
				const id = String(event.data?.id ?? "");
				if (!record.waitingApprovalId || id !== record.waitingApprovalId) break;
				record.waitingApprovalId = undefined;
				this.#resumeAfterTool(record, event);
				break;
			}
			case "session/disposed":
				this.disposeSession(session);
				return { transition: false, record: undefined };
			default:
				return { transition: false, record };
		}

		const next = record.state;
		const transition = before !== next && Object.prototype.hasOwnProperty.call(SOUND_STATES, next);
		return { transition, record };
	}

	disposeSession(session) {
		return this.sessions.delete(sessionIdOf(session));
	}

	setIncludeSubagents(value) {
		const includeSubagents = value === true;
		if (includeSubagents === this.includeSubagents) return;
		this.includeSubagents = includeSubagents;
		if (!includeSubagents) {
			for (const [sessionId, record] of [...this.sessions]) if (record.subagent) this.sessions.delete(sessionId);
		}
	}

	/** 当前最该被显示的那条记录（没有任何活跃会话时给一个 IDLE 占位）。 */
	select() {
		const records = [...this.sessions.values()].filter((record) => this.#isActive(record));
		if (records.length === 0) {
			return {
				id: "dsh-host",
				state: CompanionState.IDLE,
				payload: { phase: "no-session", message: statusCopy("idle") },
				progress: undefined,
				updatedAt: ++this.clock
			};
		}
		records.sort((left, right) => {
			return (
				(activePriority[right.state] ?? 0) - (activePriority[left.state] ?? 0) ||
				right.updatedAt - left.updatedAt ||
				left.id.localeCompare(right.id)
			);
		});
		return records[0];
	}

	/** 非 IDLE / 非 DISCONNECTED 且仍在活跃窗口内的会话，按优先级排序，最多 8 条。 */
	tasks(limit = 8) {
		return [...this.sessions.values()]
			.filter((record) => record.state !== CompanionState.IDLE && record.state !== CompanionState.DISCONNECTED)
			.filter((record) => this.#isActive(record))
			.sort((left, right) => {
				return (
					(activePriority[right.state] ?? 0) - (activePriority[left.state] ?? 0) ||
					right.updatedAt - left.updatedAt ||
					left.id.localeCompare(right.id)
				);
			})
			.slice(0, limit)
			.map(snapshotOf);
	}

	/**
	 * 这条记录现在还值不值得被显示。
	 *
	 * ① **还在 turn 里**（turnActive）的记录永远算活跃。
	 * ② 终态（SUCCESS / ERROR / turn-end 的 WAITING）只在「最近一次 turn/end 之后没再收到
	 *    任何事件」**且**不超过 activeWindowMs 时算活跃 —— 一旦这个会话又来了新事件
	 *    （新的一轮、新内容），说明它已经翻篇，不再代表「当前」。
	 *
	 * ⚠️ 判断依据是 `turnActive`，**不是状态名**。2026-11-01 踩过：
	 *    `turn/end` 里 `reason.kind === "blocked"` 也会落到 `WAITING`（`phase: "turn-end"`），
	 *    那是「这一轮被挡住了」的终态，不是「正在等人回答」。当时把 WAITING 一律当成
	 *    「永远活跃」，结果一个被归档的会话永久停在 `等你确认`（priority 60），
	 *    把真正在跑的会话（WORKING 50）压死，球再也不更新。
	 *    真正的活跃等待（approval/asked、用户提问工具）都在 turn 内，turnActive 为真。
	 *
	 * 判「有没有新事件」看 updatedAt（每个事件都推进），不看 setClock（只在状态变化时推进）：
	 * assistant/chunk 这类事件不改变状态、不走 #update，用 setClock 判断会让旧终态永远保鲜。
	 */
	#isActive(record) {
		if (record.turnActive === true) return true;
		// bornClock 存在 = 记录刚建好、还没走完第一拍的归约，不是「历史终态」。
		if (record.bornClock !== undefined) return true;
		// updatedAt 每个事件都会推进（不是 setClock）：这样「终态之后又来了事件」一定能被发现。
		if (record.endClock !== undefined && record.updatedAt > record.endClock) return false;
		if (!Number.isFinite(record.endedAt)) return true;
		return this.now() - record.endedAt <= this.activeWindowMs;
	}

	/** 时钟可注入（单测里把 now 换成假时钟，就不用等真实时间流逝）。 */
	now() {
		return Date.now();
	}

	#toolResult(record, event) {
		const callId = toolCallIdOf(event);
		if (callId) record.openTools.delete(callId);
		if (callId && callId === record.waitingCallId) record.waitingCallId = undefined;
		this.#resumeAfterTool(record, event);
	}

	#resumeAfterTool(record, event) {
		if (record.waitingApprovalId || (record.waitingCallId && record.openTools.has(record.waitingCallId))) return;
		const next = record.openTools.size > 0 ? CompanionState.WORKING : CompanionState.THINKING;
		const activity = next === CompanionState.WORKING ? toolActivity(record.openTools.values().next().value) : undefined;
		this.#update(record, next, {
			phase: "tool-result",
			activity,
			stage: activity ? activityStage(activity) : "整理阶段",
			message: activity ? activityCopy(activity, event.seq) : statusCopy("result", event.seq)
		});
	}

	#todo(record, event) {
		const todos = Array.isArray(event.data?.todos) ? event.data.todos : [];
		const current = todos.find((todo) => todo?.status === "in_progress") ?? todos.find((todo) => todo?.status === "pending");
		const progress = progressOf(todos);
		if (!current?.content && !progress) return;
		const nextTask = current?.content ? String(current.content) : record.task;
		if (nextTask === record.task && progress?.completed === record.progress?.completed && progress?.total === record.progress?.total) return;
		record.task = nextTask;
		record.progress = progress;
		record.updatedAt = ++this.clock;
		if (record.state === CompanionState.WAITING || record.state === CompanionState.ERROR) return;
		if (record.state === CompanionState.IDLE) return;
		this.#update(record, record.state, {
			...record.payload,
			stage: "执行阶段",
			message: taskCopy(record.task)
		});
	}

	#turnEnd(record, event) {
		record.turnActive = false;
		record.openTools.clear();
		record.waitingCallId = undefined;
		record.waitingApprovalId = undefined;
		// 记下「这一轮是什么时候结束的」：之后 #isActive 用它判断终态是否过气。
		// 新事件（同会话的后续事件）会把 setClock 推过 endClock，那时旧终态自动作废。
		record.endedAt = this.now();
		record.endClock = this.clock + 1;
		const kind = String(event.data?.reason?.kind ?? "completed");
		if (kind === "blocked") {
			this.#update(record, CompanionState.WAITING, {
				phase: "turn-end",
				stage: "等待确认",
				message: statusCopy("waiting", event.seq)
			});
			return;
		}
		if (kind === "aborted") {
			this.#update(record, CompanionState.IDLE, {
				phase: "turn-end",
				stage: "已停止",
				message: statusCopy("stopped", event.seq)
			});
			return;
		}
		if (kind !== "completed") {
			this.#update(record, CompanionState.ERROR, {
				phase: "turn-end",
				stage: "需要处理",
				reasonKind: kind,
				message: kind === "max-tokens" ? statusCopy("limit", event.seq) : statusCopy("error", event.seq)
			});
			return;
		}
		this.#update(record, CompanionState.SUCCESS, {
			phase: "turn-end",
			stage: "已完成",
			message: statusCopy("success", event.seq)
		});
	}

	#record(sessionId) {
		let record = this.sessions.get(sessionId);
		if (record) return record;
		const born = ++this.clock;
		record = {
			id: sessionId,
			state: CompanionState.IDLE,
			payload: { phase: "session-created", message: statusCopy("idle") },
			// 第一拍（还没挂到任何会话）按 IDLE 处理：记录落后于真实状态。见 #isActive。
			turnActive: false,
			// 是否真的收到过本会话的事件（#isActive 用）。
			seen: false,
			openTools: new Map(),
			waitingCallId: undefined,
			waitingApprovalId: undefined,
			task: undefined,
			progress: undefined,
			project: undefined,
			sessionTitle: undefined,
			subagent: false,
			lastSeq: -1,
			updatedAt: born,
			// 终态时间戳 / 时钟戳（见 #isActive）；未结束时为 undefined。
			endedAt: undefined,
			endClock: undefined,
			setClock: undefined,
			bornClock: born
		};
		this.sessions.set(sessionId, record);
		if (this.maxSessions > 0 && this.sessions.size > this.maxSessions) this.#evict(record);
		return record;
	}

	#evict(keep) {
		const records = [...this.sessions.values()].filter((record) => record !== keep);
		const victim =
			records.filter((record) => record.state === CompanionState.IDLE).sort((a, b) => a.updatedAt - b.updatedAt)[0] ??
			records.sort((a, b) => a.updatedAt - b.updatedAt)[0];
		if (victim) this.sessions.delete(victim.id);
	}

	#update(record, state, payload) {
		record.state = state;
		record.payload = payload;
		record.updatedAt = ++this.clock;
		record.setClock = record.updatedAt;
		// 记录走完第一拍之后就不再是「新生记录」了。
		record.bornClock = undefined;
	}
}
//#endregion

//#region 配置
const v = (schema) => schema.volatile();

export const Config = z
	.object({
		enabled: v(z.boolean().default(true)).description("总开关：关掉后悬浮球停摆（/state 仍可访问）"),
		soundEnabled: v(z.boolean().default(true)).description("提示音总开关"),
		soundVolume: v(z.number().min(0).max(1).step(0.05).default(0.6)).description("提示音音量 0~1"),
		soundOnSuccess: v(z.boolean().default(true)).description("任务完成时响一下"),
		soundOnError: v(z.boolean().default(true)).description("出错时响一下"),
		soundOnWaiting: v(z.boolean().default(true)).description("等待主人确认时响一下"),
		activeWindowMs: v(z.number().min(0).max(3600000).step(1000).default(DEFAULT_ACTIVE_WINDOW_MS)).description("完成后仍显示几分钟（0=结束即回静息）"),
		includeSubagents: v(z.boolean().default(false)).description("把子代理会话也算进来"),
		debugLog: v(z.boolean().default(true)).description("保留最近 100 条事件调试日志"),
		// ── 桌面悬浮球（独立 exe，浮在所有窗口之上）──
		petEnabled: v(z.boolean().default(true)).description("显示桌面悬浮球（独立小程序）"),
		petSize: v(z.number().min(28).max(256).default(70)).description("桌面悬浮球大小（像素，1px 步长）"),
		petShowLamp: v(z.boolean().default(true)).description("桌面球：显示状态光晕"),
		petShowProgress: v(z.boolean().default(true)).description("桌面球：显示进度环"),
		petShowBubble: v(z.boolean().default(true)).description("桌面球：显示气泡提示"),
		petSoundEnabled: v(z.boolean().default(true)).description("桌面球：播放状态提示音"),
		// ── 桌面球提示音细分（2026-11-16）──
		// 每个事件独立的开关 / 音频文件 / 音量。文件由桌宠设置页选择（转换后落到
		// 桌宠的 sounds/custom/ 下），网页端只展示文件名与音量，不提供文件选择。
		petSoundOnSuccess: v(z.boolean().default(true)).description("桌面球：任务完成时响一下"),
		petSoundOnError: v(z.boolean().default(true)).description("桌面球：出错时响一下"),
		petSoundOnWaiting: v(z.boolean().default(true)).description("桌面球：等待确认时响一下"),
		petSoundSuccessVolume: v(z.number().min(0).max(1).step(0.05).default(1)).description("桌面球：完成音效音量（在总音量基础上再乘）"),
		petSoundErrorVolume: v(z.number().min(0).max(1).step(0.05).default(1)).description("桌面球：出错音效音量"),
		petSoundWaitingVolume: v(z.number().min(0).max(1).step(0.05).default(1)).description("桌面球：等待音效音量"),
		petSoundSuccessFile: v(z.string().default("")).description("桌面球：完成音效文件（空=内置）"),
		petSoundErrorFile: v(z.string().default("")).description("桌面球：出错音效文件（空=内置）"),
		petSoundWaitingFile: v(z.string().default("")).description("桌面球：等待音效文件（空=内置）")
	})
	.description("由 DeepSeek Harness 状态驱动的珍珠贝悬浮球");

const defaults = Object.freeze({
	enabled: true,
	soundEnabled: true,
	soundVolume: 0.6,
	soundOnSuccess: true,
	soundOnError: true,
	soundOnWaiting: true,
	activeWindowMs: DEFAULT_ACTIVE_WINDOW_MS,
	includeSubagents: false,
	debugLog: true,
	petEnabled: true,
	petSize: 70,
	petShowLamp: true,
	petShowProgress: true,
	petShowBubble: true,
	petSoundEnabled: true,
	petSoundOnSuccess: true,
	petSoundOnError: true,
	petSoundOnWaiting: true,
	petSoundSuccessVolume: 1,
	petSoundErrorVolume: 1,
	petSoundWaitingVolume: 1,
	petSoundSuccessFile: "",
	petSoundErrorFile: "",
	petSoundWaitingFile: ""
});

const CONFIG_KEYS = Object.freeze(Object.keys(defaults));

const unwrapConfig = (value) => {
	if (isVolatile(value)) return unwrapConfig(value.get());
	if (Array.isArray(value)) return value.map((child) => unwrapConfig(child));
	if (value !== null && typeof value === "object") return Object.fromEntries(Object.entries(value).map(([key, child]) => [key, unwrapConfig(child)]));
	return value;
};

/** 只吐白名单键，并补齐默认值（客户端拿到的永远是完整 12 键）。 */
function publicConfig(config = {}) {
	const source = unwrapConfig(config) ?? {};
	const result = {};
	for (const key of CONFIG_KEYS) result[key] = source[key] === undefined ? defaults[key] : source[key];
	return result;
}

/** profile 条目 id，和 cordis.patch.yml 里的 `id: pearl-shell` 必须一致。 */
const ENTRY_ID = "pearl-shell";

/**
 * 官方持久化通道（DSH 0.2.x）。设置页按 **profile 条目 id** 读写插件配置，
 * 宿主只暴露 `describe()` / `update(ns, patch, revision)` 这一对：
 *   - `describe()` 返回按条目 id 索引的表，条目 id 就是 `entry.options.id`（即 `pearl-shell`）；
 *   - `form.value` 是该条目全部 volatile 字段的**已解包**当前值；
 *   - 写必须带 `describe()` 给出的 `revision`，否则宿主抛冲突。
 * 宿主侧 SettingsForms 并没有 settings.register，所以这是唯一的官方通道。
 * 只有服务缺失才返回 undefined（调用方退回内存兜底）。注意 describe() 只列出
 * fiber 已 ACTIVE 的条目，而本插件回调执行期间本 fiber 还是 LOADING，因此条目
 * 要在挂载后才异步「认领」，认领前沿用 base 配置、写操作暂不落盘。
 * 注意：describe() 返回的表是宿主共享的只读视图，只读它，不要 dispose。
 */
function hostSettingsScope(ctx, base, entryId = ENTRY_ID) {
	// settings 是**软依赖**（profile 里可能没装 @deepseek-ai/dsh-settings），
	// 所以不能用 ctx.settings 直接取（未声明会抛 cannot get property）。
	// 用 ctx.get() 探测：拿不到返回 undefined，退回内存作用域。
	let service;
	try {
		service = typeof ctx.get === "function" ? ctx.get("settings") : ctx.settings;
	} catch {
		service = undefined;
	}
	if (!service || typeof service.describe !== "function" || typeof service.update !== "function") return undefined;
	const formOf = () => {
		const forms = service.describe();
		if (!Array.isArray(forms)) return undefined;
		return forms.find((form) => form && form.ns === entryId);
	};

	const listeners = new Set();
	// 尚未「认领」到条目时先沿用 profile patch 里的配置，绝不回退成整套默认值。
	let current = publicConfig(base);
	let adopted = false;
	let closed = false;
	let refreshing = false;
	// 挂载窗口内（fiber 未 ACTIVE）的 PATCH 先落内存并记账，认领后补写到磁盘。
	let pending = null;
	let flushing = false;
	let lastLazy = 0;

	const emit = () => {
		for (const listener of [...listeners]) {
			try {
				listener({ ...current });
			} catch {
				// 单个订阅者出错不能影响其它订阅者
			}
		}
	};

	/**
	 * 重读 describe()。volatile-only 的改动宿主**不会**重启插件
	 * （cordis-plugin-loader `_commitVolatile()` 只原地改引用），所以必须靠订阅驱动刷新。
	 * describe() 自身可能再发一次 document-updated，用 refreshing 哨兵挡掉重入。
	 */
	const refresh = () => {
		if (closed || refreshing) return;
		refreshing = true;
		try {
			const form = formOf();
			// 条目还没进配置表（安装后未重启、或插件自身仍是 LOADING）⇒ 保留现状。
			if (!form) return;
			const next = publicConfig(form.value);
			if (!adopted) {
				adopted = true;
				// 挂载窗口内被 PATCH 改过 ⇒ 以刚写下的内存态为准，并补写磁盘。
				if (pending) {
					current = { ...current, ...pending };
					flushPending();
					return;
				}
			}
			if (JSON.stringify(next) === JSON.stringify(current)) return;
			current = next;
			emit();
		} catch {
			// describe() 期间配置可能是过渡态，跳过本轮，等下一次通知
		} finally {
			refreshing = false;
		}
	};

	/** 认领成功后把挂载窗口里积压的 PATCH 补写磁盘；失败则等下一次通知重试。 */
	function flushPending() {
		if (closed || flushing || !pending || !adopted) return;
		const patch = pending;
		flushing = true;
		Promise.resolve()
			.then(async () => {
				const form = formOf();
				if (!form) return false;
				await service.update(entryId, patch, form.revision);
				return true;
			})
			.then((done) => {
				if (done && pending === patch) pending = null;
			})
			.catch(() => {
				// 写失败（如 revision 冲突）保留 pending，下一次 document-updated 再试。
			})
			.finally(() => {
				flushing = false;
			});
	}

	/** 读路径上的惰性认领：定时器还没跑或已被上限截断时兜底，带节流。 */
	const lazyAdopt = () => {
		if (closed || adopted) return;
		const now = Date.now();
		if (now - lastLazy < ADOPT_DELAY) return;
		lastLazy = now;
		refresh();
	};

	const offDocument = ctx.on?.("settings/document-updated", (ns) => {
		if (ns === entryId) refresh();
	}, { global: true });
	// volatile 改动走 fiber 内广播，同样需要重读。
	const offVolatile = ctx.on?.("loader/volatile-update", () => refresh(), { global: true });

	// describe() 只返回 state === ACTIVE 的条目，而插件回调执行期间本 fiber 仍是
	// LOADING，所以挂载当场必然查不到自己。等 fiber 转 ACTIVE 后再认领，期间用
	// profile patch 的配置顶着；轮询有上限，dispose 时清掉。
	const ADOPT_DELAY = 250;
	const ADOPT_ATTEMPTS = 40;
	let adoptTimer = null;
	let adoptTries = 0;

	const scheduleAdopt = () => {
		if (closed || adopted || adoptTimer || adoptTries >= ADOPT_ATTEMPTS) return;
		adoptTries += 1;
		adoptTimer = setTimeout(() => {
			adoptTimer = null;
			refresh();
			scheduleAdopt();
		}, ADOPT_DELAY);
		adoptTimer.unref?.();
	};

	refresh();
	scheduleAdopt();

	return {
		persistent: true,
		adopted: () => adopted,
		get() {
			lazyAdopt();
			return { ...current };
		},
		watch(listener) {
			if (typeof listener !== "function") return () => {};
			listeners.add(listener);
			return () => listeners.delete(listener);
		},
		async update(patch) {
			if (!patch || typeof patch !== "object") return;
			const write = async () => {
				const form = formOf();
				if (!form) throw new Error(`configurable entry "${entryId}" is not ready`);
				await service.update(entryId, patch, form.revision);
			};
			// 挂载窗口内本 fiber 仍是 LOADING，describe() 看不到自己：
			// 先落内存并记账，认领成功后由 refresh() 补写磁盘，不让 PATCH 报 500。
			if (!adopted) {
				current = { ...current, ...patch };
				pending = { ...(pending ?? {}), ...patch };
				emit();
				lazyAdopt();
				return;
			}
			try {
				await write();
			} catch (error) {
				// 设置页同时改过 ⇒ revision 过期，重读一次再写。
				const text = `${error?.name ?? ""} ${error?.message ?? ""}`;
				if (!/revision|conflict/i.test(text)) throw error;
				await write();
			}
			refresh();
		},
		dispose() {
			closed = true;
			listeners.clear();
			if (adoptTimer) {
				clearTimeout(adoptTimer);
				adoptTimer = null;
			}
			offDocument?.();
			offVolatile?.();
		}
	};
}

/**
 * 宿主没有可写 settings 作用域时的兜底：把配置留在内存里，PATCH 仍能生效
 * （不持久化，重启后回默认值；只有拿不到官方通道时才会走到这里）。
 */
function localSettingsScope(initial) {
	let current = { ...initial };
	const listeners = new Set();
	const emit = () => {
		for (const listener of [...listeners]) {
			try {
				listener({ ...current });
			} catch {}
		}
	};
	return {
		get: () => ({ ...current }),
		watch(listener) {
			if (typeof listener !== "function") return () => {};
			listeners.add(listener);
			return () => listeners.delete(listener);
		},
		update(patch) {
			if (!patch || typeof patch !== "object") return;
			current = { ...current, ...patch };
			emit();
		}
	};
}
//#endregion

//#region HTTP
const CONFIG_ENDPOINT = "/plugins/dsh-shell-floatingball/config";
const STATE_ENDPOINT = "/plugins/dsh-shell-floatingball/state";

function jsonResponse(res, status, body) {
	const payload = JSON.stringify(body);
	res.writeHead(status, {
		"content-type": "application/json; charset=utf-8",
		"cache-control": "no-store",
		"content-length": Buffer.byteLength(payload)
	});
	res.end(payload);
}

function isLoopback(address) {
	return address === "127.0.0.1" || address === "::1" || address === "::ffff:127.0.0.1";
}

/** 三重放行校验：回环地址 + 可信 Host + Origin 同源。不通过返回 false 并已回响应。 */
function guardLocal(req, res) {
	if (!isLoopback(req.socket?.remoteAddress)) {
		jsonResponse(res, 403, { error: "local access only" });
		return false;
	}
	if (!/^(?:localhost|127\.0\.0\.1|\[::1\])(?::\d{1,5})?$/i.test(req.headers?.host ?? "")) {
		jsonResponse(res, 403, { error: "untrusted host" });
		return false;
	}
	const origin = req.headers?.origin;
	if (origin) {
		let originHost;
		try {
			originHost = new URL(origin).host;
		} catch {}
		if (!originHost || originHost !== req.headers?.host) {
			jsonResponse(res, 403, { error: "origin mismatch" });
			return false;
		}
	}
	return true;
}

async function readPatch(req) {
	const chunks = [];
	let bytes = 0;
	for await (const chunk of req) {
		bytes += chunk.length;
		if (bytes > 8192) throw new Error("request body is too large");
		chunks.push(Buffer.from(chunk));
	}
	const value = JSON.parse(Buffer.concat(chunks).toString("utf8"));
	if (value === null || typeof value !== "object" || Array.isArray(value)) throw new Error("patch must be an object");
	const allowed = new Set(CONFIG_KEYS);
	if (Object.keys(value).some((key) => !allowed.has(key))) throw new Error("patch contains an unknown setting");
	return value;
}

function createConfigHandler(settings) {
	return async (req, res) => {
		if (!guardLocal(req, res)) return;
		if (req.method === "GET") {
			jsonResponse(res, 200, settings.get());
			return;
		}
		if (req.method !== "PATCH") {
			jsonResponse(res, 405, { error: "method not allowed" });
			return;
		}
		try {
			const patch = await readPatch(req);
			await settings.update?.(patch);
			jsonResponse(res, 200, settings.get());
		} catch (error) {
			jsonResponse(res, 400, { error: error instanceof Error ? error.message : String(error) });
		}
	};
}
//#endregion

//#region 调试快照
const MAX_EVENTS = 50;
const MAX_LOG = 100;

function clockText(now = new Date()) {
	const hh = String(now.getHours()).padStart(2, "0");
	const mm = String(now.getMinutes()).padStart(2, "0");
	const ss = String(now.getSeconds()).padStart(2, "0");
	return `${hh}:${mm}:${ss}`;
}

/** 环形缓冲 + 提示音序号 + 调试日志（宿主侧新增，参考实现里没有）。 */
class StateBoard {
	constructor() {
		this.events = [];
		this.log = [];
		this.soundSeq = 0;
		this.updatedAt = Date.now();
	}

	note(eventType, state) {
		this.log.push(`${clockText()} ${eventType} -> ${state}`);
		if (this.log.length > MAX_LOG) this.log.splice(0, this.log.length - MAX_LOG);
	}

	push(kind, { title, detail, progress, snapshot }) {
		this.soundSeq += 1;
		this.events.unshift({
			seq: this.soundSeq,
			at: new Date().toISOString(),
			kind,
			title: title ?? "",
			detail: detail ?? "",
			progress: progress ?? null,
			sound: kind
		});
		if (this.events.length > MAX_EVENTS) this.events.length = MAX_EVENTS;
		this.updatedAt = Date.now();
		return snapshot;
	}

	reset() {
		this.events.length = 0;
		this.log.length = 0;
	}
}
//#endregion

function mount(ctx, config = {}) {
	const logger = ctx.logger ?? console;
	const base = publicConfig(config);
	// 优先走官方持久化通道（settings.describe/update 按 profile 条目 id 读写）；
	// 服务缺失才退回内存作用域，保证 PATCH 与 /state 在旧宿主上仍然可用。
	const settings = hostSettingsScope(ctx, base) ?? localSettingsScope(base);
	let config$ = { ...settings.get() };
	let reducer = new CompanionReducer({
		includeSubagents: config$.includeSubagents === true,
		activeWindowMs: config$.activeWindowMs
	});
	const board = new StateBoard();

	const snapshot = () => {
		// 总开关关掉时也要能回答：直接给一个 IDLE 静息态，供设置页轮询。
		if (config$.enabled === false) {
			return {
				state: CompanionState.IDLE,
				title: statusCopy("idle"),
				detail: "悬浮球已关闭",
				project: null,
				progress: null,
				phase: "disabled",
				tasks: [],
				updatedAt: Date.now()
			};
		}
		const record = reducer.select();
		return {
			state: record.state,
			title: record.payload?.message ?? "",
			detail: detailFor(record),
			project: record.project ?? null,
			// 对话标题：气泡优先显示它，而不是工作区目录名。
			sessionTitle: record.sessionTitle ?? record.project ?? null,
			progress: record.progress ?? null,
			phase: record.payload?.phase ?? "",
			tasks: reducer.tasks(),
			updatedAt: Date.now()
		};
	};

	const stateHandler = (req, res) => {
		if (!guardLocal(req, res)) return;
		if (req.method !== "GET") {
			jsonResponse(res, 405, { error: "method not allowed" });
			return;
		}
		jsonResponse(res, 200, {
			ok: true,
			now: Date.now(),
			version: PKG_VERSION,
			config: { ...config$ },
			soundSeq: board.soundSeq,
			events: config$.enabled === false ? [] : board.events.slice(0, MAX_EVENTS),
			snapshot: snapshot(),
			log: config$.debugLog === false ? [] : board.log.slice(-MAX_LOG)
		});
	};

	const offEvent = ctx.on(
		"session/event",
		(session, event) => {
			if (config$.enabled === false) return;
			try {
				const { transition, record } = reducer.handle(session, event);
				if (!record) return;
				if (config$.debugLog !== false) board.note(String(event?.type ?? "unknown"), record.state);
				if (!transition) return;
				const kind = SOUND_STATES[record.state];
				if (!kind) return;
				if (kind === "success" && config$.soundOnSuccess === false) return;
				if (kind === "error" && config$.soundOnError === false) return;
				if (kind === "waiting" && config$.soundOnWaiting === false) return;
				const view = snapshotOf(record);
				board.push(kind, {
					title: view.title,
					detail: view.detail,
					progress: view.progress,
					snapshot: view
				});
			} catch (error) {
				logger.error?.("pearl-shell failed to handle session event", error);
			}
		},
		{ global: true }
	);

	const offDisposed = ctx.on("session/disposed", (session) => {
		try {
			reducer.disposeSession(session);
		} catch (error) {
			logger.error?.("pearl-shell failed to dispose session", error);
		}
	});

	const unwatch = settings.watch?.((next) => {
		const resolved = publicConfig(next);
		if (resolved.includeSubagents !== config$.includeSubagents) reducer.setIncludeSubagents(resolved.includeSubagents === true);
		// 「完成后仍显示几分钟」是即时生效的显示策略，设置页一改就要立刻跟上（不必重建归约器）。
		if (resolved.activeWindowMs !== config$.activeWindowMs) reducer.activeWindowMs = resolved.activeWindowMs;
		if (resolved.enabled === false) board.reset();
		const petEnabledChanged = resolved.petEnabled !== config$.petEnabled;
		config$ = resolved;
		// 设置页改了「启用桌面悬浮球」→ 立刻拉起/结束球进程
		if (petEnabledChanged) {
			try {
				PET_STATE.refresh(config$);
			} catch {
				// 进程管理失败不能影响配置本身
			}
		}
	});

	// ── 注册两个本地路由 ──
	//
	// 历史坑（2026-10-17 已纠正，留作教训）：
	//   早先观察到「启动约 1~3 秒后 /state 变 404」，误判成 profile 重载把路由摘掉了，
	//   于是改成「不挂析构 + 定时器看门狗硬补注册」。
	//   真正的原因是 **dshmarket 的禁用清单里躺着 dsh-shell-floatingball**：市场在 boot 阶段
	//   调用 setEntryDisabled(name, true) 把整个入口停掉（日志 "plugin kept off"）。
	//   入口被停 → fiber 被销毁 → 但那个 setInterval 是普通定时器、不随 fiber 销毁，
	//   于是它一直拿着旧 fiber 的闭包（空 reducer）继续应答 /state。
	//   结果：接口 200 正常、状态永远 IDLE、设置页没有标签页、右键菜单还卡死。
	//
	// 所以现在：老实挂在 ctx.effect 上，随 fiber 生命周期走。
	// 插件启用则路由在、插件停用则路由跟着消失（不再有僵尸响应）。
	// 注册前仍用 match() 自查，避免重复注册抛 duplicate exact route。
	const webServer = typeof ctx.get === "function" ? ctx.get("webServer") : ctx.webServer;
	const disposers = [];
	if (webServer === undefined || webServer === null) {
		logger.warn?.("dsh-shell-floatingball: webServer 不可用，本地路由未注册（/state、/config 将不可用）");
	} else {
		const registerRoute = (path, handler) => {
			try {
				if (typeof webServer.match === "function" && webServer.match(path) !== undefined) return undefined;
				return webServer.register({ kind: "exact", path, handler });
			} catch (error) {
				logger.warn?.(`dsh-shell-floatingball: route ${path} not registered: ${error?.message ?? error}`);
				return undefined;
			}
		};
		const offState = registerRoute(STATE_ENDPOINT, stateHandler);
		const offConfig = registerRoute(CONFIG_ENDPOINT, createConfigHandler({ get: () => ({ ...config$ }), update: (patch) => settings.update?.(patch) }));
		if (typeof offState === "function") disposers.push(offState);
		if (typeof offConfig === "function") disposers.push(offConfig);
		logger.info?.("dsh-shell-floatingball: local routes registered");
	}

	// ── 桌面悬浮球进程管理（自动启动 / 随 DSH 退出）──
	//
	// 为什么不用 ctx.effect 挂清理：DSH 重载 profile 条目时 effect disposer 会执行，
	// 那样一重载就把主人的球杀了。这里要的是「随 DSH 进程退出」——
	// 所以挂在 process 级事件上，并用 `unref` 保证不阻止进程退出。
	startPetSupervisor(ctx, config$, logger);

	ctx.effect?.(
		() => () => {
			offEvent?.();
			offDisposed?.();
			unwatch?.();
			settings.dispose?.();
			for (const off of disposers) {
				try {
					off?.();
				} catch {
					// 路由已随 fiber 一起消失时忽略
				}
			}
		},
		"dsh-shell-floatingball: companion lifecycle"
	);

	logger.info?.(`dsh-shell-floatingball host side mounted (config ${settings.persistent ? "persistent" : "memory-only"})`);
}

//#region 桌面球进程管理
/**
 * 管理桌面悬浮球 exe 的生命周期。
 *
 * - DSH 启动后自动拉起（配置 petEnabled=false 时不拉）
 * - DSH 退出时结束它，不留孤儿
 * - 球意外退出后按退避重启
 * - 配置里改 petEnabled 时实时跟随
 *
 * 刻意**不**用 ctx.effect 管理：DSH 重载 profile 时 effect 会被执行，
 * 那样一重载就把球杀了。这里挂 process 退出事件，才是"随 DSH 进程"而非"随条目"。
 */
// ── 桌面球二进制按需下载（2026-12-07）─────────────────────────────────
// npm / GitHub 装法只带插件本体（几十 KB），75 MB 的 PyInstaller 产物不在包里。
// 第一次启动发现 exe 缺失就从 Releases 拉一份、解压到 desktop-pet/dist/，
// 这样用户只需要「装插件」这一条命令。
const PET_BUNDLE_VERSION = "1.0.0";
const PET_BUNDLE_URL = "https://github.com/Maris-X/dsh-shell-floatingball/releases/download/"
	+ `v${PET_BUNDLE_VERSION}/dsh-shell-floatingball-v${PET_BUNDLE_VERSION}-win64.zip`;

/**
 * 确保 desktop-pet/dist 里有桌宠 exe；没有就下载 + 解压（每个进程只试一次）。
 * @returns {Promise<boolean>} 最终是否可用
 */
function ensurePetBundle(logger) {
	if (resolvePetExe()) return Promise.resolve(true);
	if (process.platform !== "win32") return Promise.resolve(false);
	if (PET_STATE.bundleTried) return PET_STATE.bundlePromise ?? Promise.resolve(false);
	PET_STATE.bundleTried = true;

	const here = dirname(fileURLToPath(import.meta.url));
	const dist = join(here, "desktop-pet", "dist");
	logger.info?.("dsh-shell-floatingball: 桌面球未安装，正在从 Releases 下载（约 75 MB，只需一次）");

	// 路径和 URL 通过环境变量传，避免中文路径在 -Command 里被引号/编码搞坏。
	// 优先用系统自带的 curl.exe：同一个包它跑 5 秒，Invoke-WebRequest 要 145 秒。
	const script = [
		"$ErrorActionPreference='Stop'",
		"$ProgressPreference='SilentlyContinue'",
		"New-Item -ItemType Directory -Force -Path $env:DSH_PET_DIST | Out-Null",
		"$tmp = Join-Path $env:TEMP ('dsh-pet-' + [guid]::NewGuid().ToString('N') + '.zip')",
		"try {",
		"  $curl = Join-Path $env:SystemRoot 'System32\\curl.exe'",
		"  if (Test-Path -LiteralPath $curl) {",
		"    & $curl -sSL --fail --retry 2 -o $tmp $env:DSH_PET_URL",
		"    if ($LASTEXITCODE -ne 0) { throw ('curl exit ' + $LASTEXITCODE) }",
		"  } else {",
		"    Invoke-WebRequest -Uri $env:DSH_PET_URL -OutFile $tmp -UseBasicParsing",
		"  }",
		"  Expand-Archive -LiteralPath $tmp -DestinationPath $env:DSH_PET_DIST -Force",
		"} finally {",
		"  Remove-Item -LiteralPath $tmp -Force -ErrorAction SilentlyContinue",
		"}"
	].join("; ");

	PET_STATE.bundlePromise = new Promise((resolve) => {
		let child;
		try {
			child = spawn("powershell.exe",
				["-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script],
				{
					windowsHide: true,
					env: { ...process.env, DSH_PET_DIST: dist, DSH_PET_URL: PET_BUNDLE_URL }
				});
		} catch (error) {
			logger.warn?.(`dsh-shell-floatingball: 无法启动下载进程（${error?.message ?? error}）`);
			resolve(false);
			return;
		}
		let stderr = "";
		child.stderr?.on("data", (chunk) => { stderr += String(chunk); });
		child.on("error", (error) => {
			logger.warn?.(`dsh-shell-floatingball: 下载失败（${error?.message ?? error}）`);
			resolve(false);
		});
		child.on("close", (code) => {
			const ok = code === 0 && Boolean(resolvePetExe());
			if (ok) logger.info?.("dsh-shell-floatingball: 桌面球已就位");
			else logger.warn?.(
				`dsh-shell-floatingball: 桌面球下载失败（exit ${code}）`
				+ (stderr ? `: ${stderr.trim().slice(0, 300)}` : ""));
			resolve(ok);
		});
	});
	return PET_STATE.bundlePromise;
}

function startPetSupervisor(ctx, config, logger) {
	if (PET_STATE.started) {
		PET_STATE.refresh(config);
		return;
	}
	const exe = resolvePetExe();
	if (!exe) {
		// 第一次装：先下二进制，成功后再回来走正常启动流程
		ensurePetBundle(logger).then((ok) => {
			if (ok) startPetSupervisor(ctx, config, logger);
			else logger.warn?.("dsh-shell-floatingball: 桌面球不可用，可从 Releases 手动下载后解压到 desktop-pet/dist/");
		});
		return;
	}
	PET_STATE.started = true;
	PET_STATE.exe = exe;
	PET_STATE.enabled = config.petEnabled !== false;
	PET_STATE.logger = logger;

	const spawnPet = () => {
		if (!PET_STATE.enabled || PET_STATE.child) return;
		try {
			// detached + stdio ignore：球是独立 GUI 进程，不该跟着 DSH 的管道走。
			//
			// ⚠️ 绝对不要加 windowsHide: true。
			// 它会让 Windows 以 STARTUPINFO.wShowWindow = SW_HIDE 启动子进程，
			// Qt 的新顶层窗口会继承这个隐藏状态：设置窗对象建出来了、isVisible() 也是 True，
			// 但 HWND 的 WS_VISIBLE 没置位 → 用户看到的就是「点设置没反应」，
			// 而且不抛异常、pet-error.log 里什么都没有。
			// 2026-10-18 用矩阵实验确认：detached=true + windowsHide=true 必现不可见，
			// 只把 windowsHide 改成 false 就正常。用户手动双击 exe 也正常。
			const child = spawn(exe, [], {
				cwd: dirname(exe),
				detached: true,
				stdio: "ignore"
			});
			child.unref?.();
			PET_STATE.child = child;
			logger.info?.(`dsh-shell-floatingball: 桌面球已启动 pid=${child.pid ?? "?"}`);
			child.once("exit", (code) => {
				if (PET_STATE.child === child) PET_STATE.child = null;
				if (PET_STATE.enabled && !PET_STATE.stopping) PET_STATE.schedule();
			});
			child.once("error", (error) => {
				logger.warn?.(`dsh-shell-floatingball: 桌面球启动失败 ${error?.message ?? error}`);
				if (PET_STATE.child === child) PET_STATE.child = null;
				PET_STATE.schedule();
			});
		} catch (error) {
			logger.warn?.(`dsh-shell-floatingball: 桌面球启动异常 ${error?.message ?? error}`);
			PET_STATE.schedule();
		}
	};

	const killPet = () => {
		const child = PET_STATE.child;
		PET_STATE.child = null;
		if (!child) return;
		try {
			child.kill();
		} catch {
			// 已退出
		}
	};

	PET_STATE.spawn = spawnPet;
	PET_STATE.kill = killPet;
	PET_STATE.refresh = (next) => {
		const enable = next.petEnabled !== false;
		if (enable === PET_STATE.enabled) return;
		PET_STATE.enabled = enable;
		if (enable) {
			spawnPet();
		} else {
			PET_STATE.stopping = false;
			killPet();
		}
	};
	PET_STATE.schedule = () => {
		if (PET_STATE.timer || !PET_STATE.enabled || PET_STATE.stopping) return;
		PET_STATE.backoff = Math.min(30_000, Math.max(2_000, PET_STATE.backoff * 1.7));
		PET_STATE.timer = setTimeout(() => {
			PET_STATE.timer = null;
			spawnPet();
		}, PET_STATE.backoff);
		PET_STATE.timer.unref?.();
	};

	// DSH 退出时收摊。用 once + 多个信号，保证强退/正常退都覆盖到。
	const shutdown = () => {
		PET_STATE.stopping = true;
		if (PET_STATE.timer) {
			clearTimeout(PET_STATE.timer);
			PET_STATE.timer = null;
		}
		killPet();
	};
	process.once("exit", shutdown);
	process.once("SIGINT", shutdown);
	process.once("SIGTERM", shutdown);
	PET_STATE.shutdown = shutdown;

	if (PET_STATE.enabled) spawnPet();
}

/** 逐个候选路径找桌面球 exe。 */
function resolvePetExe() {
	const here = dirname(fileURLToPath(import.meta.url));
	const candidates = [
		join(here, "desktop-pet", "dist", "DSH珍珠贝悬浮球", "DSH珍珠贝悬浮球.exe"),
		join(here, "pet", "DSH珍珠贝悬浮球.exe"),
		join(here, "DSH珍珠贝悬浮球.exe")
	];
	for (const candidate of candidates) {
		try {
			if (statSync(candidate).isFile()) return candidate;
		} catch {
			// 继续找下一个
		}
	}
	return undefined;
}

const PET_STATE = {
	started: false,
	enabled: true,
	stopping: false,
	backoff: 2_000,
	exe: undefined,
	child: undefined,
	timer: undefined,
	logger: undefined,
	bundleTried: false,
	bundlePromise: undefined,
	spawn: () => {},
	kill: () => {},
	refresh: () => {},
	schedule: () => {},
	shutdown: () => {}
};
//#endregion

export function apply(ctx, config = {}) {
	// 直接用 apply 收到的 ctx 挂载，**不要**再套一层 ctx.inject(...)。
	//
	// 原因（踩过的坑）：ctx.inject([...], cb) 传进来的 mountCtx 是一个**收窄过的
	// 子上下文**，它只包含 cb 里列出的服务。之前写成
	//   ctx.inject(["sessions"], (mountCtx) => mount(mountCtx, config))
	// 于是在 mount 内部访问 ctx.settings 时被 Cordis 拒绝：
	//   Error: cannot get property "settings" without inject
	// 异常发生在注册路由之前，导致 /state 一直 404、设置页也不出现。
	//
	// 现在由模块级 `inject = ["sessions"]` 保证 sessions 就绪；settings 在
	// mount() 里安全探测（拿不到用内存兜底），所以直接挂载即可。
	try {
		mount(ctx, config);
	} catch (error) {
		(ctx.logger ?? console).error?.("dsh-shell-floatingball: mount failed", error);
	}
}

export { CompanionReducer, CompanionState, CONFIG_ENDPOINT, STATE_ENDPOINT, createConfigHandler, hostSettingsScope, localSettingsScope, publicConfig, statusCopy, taskCopy, toolActivity };
