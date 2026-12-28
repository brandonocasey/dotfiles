/**
 * The Claude Code statusline in pi: runs ~/.claude/statusline-command.sh on pi's session data,
 * passed in Claude Code's input and transcript formats. A last line adds pi's tokens, cost, and
 * extension statuses.
 */
import { execFile } from "node:child_process";
import { existsSync, mkdirSync, rmSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";
import type { AssistantMessage } from "@earendil-works/pi-ai";
import {
	type ExtensionAPI,
	type ExtensionContext,
	getAgentDir,
	type SessionEntry,
	SettingsManager,
} from "@earendil-works/pi-coding-agent";
import { truncateToWidth } from "@earendil-works/pi-tui";

const SCRIPT = join(homedir(), ".claude/statusline-command.sh");
// The script reads settings from here, not ~/.claude.
// Keying its usage cache by this path keeps pi out of a Claude account's cache.
const CONFIG_DIR = join(process.env.XDG_CACHE_HOME || join(homedir(), ".cache"), "pi-statusline");
// The script takes 33000 off autoCompactWindow to get its compaction point.
// Token counts are scaled to that point.
// So its context % is the share of pi's own compaction threshold.
const WINDOW = 1_000_000;
const COMPACT_AT = WINDOW - 33_000;

const c = (code: string, s: string) => `\x1b[${code}m${s}\x1b[0m`;
const fmt = (n: number) => (n < 1000 ? `${n}` : n < 1e6 ? `${(n / 1000).toFixed(1)}k` : `${(n / 1e6).toFixed(1)}M`);

/** The lines the script reads for idle time, output speed, compaction count, and worktree. */
function claudeTranscript(entries: SessionEntry[]): string {
	const lines: object[] = [];
	for (const entry of entries) {
		const { timestamp } = entry;
		if (entry.type === "compaction") lines.push({ type: "system", subtype: "compact_boundary", timestamp });
		if (entry.type !== "message") continue;
		const message = entry.message;
		if (message.role === "user") {
			lines.push({ type: "user", origin: { kind: "human" }, timestamp });
		} else if (message.role === "toolResult") {
			lines.push({ type: "user", timestamp, message: { content: [{ type: "tool_result" }] } });
		} else if (message.role === "assistant") {
			const content = message.content.flatMap((part) =>
				part.type === "toolCall" ? [{ type: "tool_use", input: part.arguments }] : [],
			);
			// The script treats an interrupted reply as one with no stop_reason.
			const stop_reason = message.stopReason === "aborted" ? null : message.stopReason;
			const usage = { output_tokens: message.usage.output };
			const reply = { model: message.model, stop_reason, usage, content };
			lines.push({ type: "assistant", requestId: entry.id, timestamp, message: reply });
			if (message.stopReason !== "toolUse") lines.push({ type: "system", subtype: "turn_duration", timestamp });
		}
	}
	return lines.map((line) => `${JSON.stringify(line)}\n`).join("");
}

/** When the model's prompt cache was last written, read, or warmed, in ms. */
function lastCacheTouch(entries: SessionEntry[], model: NonNullable<ExtensionContext["model"]>): number | undefined {
	// Warm-ups are recorded under the provider's reply id, which can differ from model.id.
	const ids = new Set([model.id]);
	let touched: number | undefined;
	for (const entry of entries) {
		if (entry.type === "message" && entry.message.role === "assistant") {
			const reply = entry.message;
			if (reply.provider !== model.provider || reply.model !== model.id) continue;
			ids.add(reply.responseModel ?? reply.model);
			if (reply.usage.cacheRead + reply.usage.cacheWrite > 0) touched = reply.timestamp;
		} else if (entry.type === "usage" && entry.kind === "cache_warm" && entry.provider === model.provider && ids.has(entry.model)) {
			touched = Date.parse(entry.timestamp);
		}
	}
	return touched;
}

function promptCache(entries: SessionEntry[], model: ExtensionContext["model"]) {
	const ttl = model?.promptCache?.[process.env.PI_CACHE_RETENTION === "long" ? "long" : "short"];
	if (!model || !ttl) return undefined;
	const touched = lastCacheTouch(entries, model);
	if (touched === undefined) return undefined;
	const expires_at = Math.floor(touched / 1000) + ttl;
	const warm = expires_at > Date.now() / 1000;
	return { caching_observed: true, warm, expires_at, ttl: ttl >= 3600 ? "1h" : "5m" };
}

function contextWindow(ctx: ExtensionContext) {
	const usage = ctx.getContextUsage();
	if (!ctx.model || usage?.tokens == null) return undefined;
	const options = { projectTrusted: ctx.isProjectTrusted() };
	const settings = SettingsManager.create(ctx.cwd, getAgentDir(), options).getCompactionSettings(ctx.model);
	const threshold = usage.contextWindow - (settings.enabled ? settings.reserveTokens : 0);
	const limit = threshold > 0 ? threshold : usage.contextWindow;
	return { current_usage: { input_tokens: Math.round((usage.tokens / limit) * COMPACT_AT) } };
}

async function runScript(pi: ExtensionAPI, ctx: ExtensionContext, transcript: string): Promise<string[]> {
	const entries = ctx.sessionManager.getBranch();
	const model = ctx.model;
	const level = model?.reasoning ? pi.getThinkingLevel() : "off";
	const input = {
		cwd: ctx.cwd,
		session_id: ctx.sessionManager.getSessionId(),
		transcript_path: transcript,
		model: { id: model?.id, display_name: model?.name ?? "no model" },
		// The script shows one letter per level, and "m" already means medium.
		effort: level === "off" ? undefined : { level: level === "minimal" ? "n" : level },
		context_window: contextWindow(ctx),
		prompt_cache: promptCache(entries, model),
	};
	const env = {
		...process.env,
		CLAUDE_CONFIG_DIR: CONFIG_DIR,
		COLUMNS: String(process.stdout.columns ?? ""),
		// Empty, so the script keeps repo#branch in tmux.
		// pi's tmux sessions are not named after the repo or branch.
		TMUX_PANE: "",
	};
	return new Promise((resolve, reject) => {
		const child = execFile("bash", [SCRIPT], { env, timeout: 10_000 }, (err, out) =>
			err ? reject(err) : resolve(out.split("\n")),
		);
		// A script that exits early closes the pipe; its exit status reports the failure.
		child.stdin?.on("error", () => {});
		child.stdin?.end(JSON.stringify(input));
	});
}

export default function (pi: ExtensionAPI) {
	let current: ExtensionContext | undefined;
	let timer: NodeJS.Timeout | undefined;
	let requestRender: (() => void) | undefined;
	let lines: string[] = [];
	let transcript = "";
	let written: string | undefined;
	let running = false;
	let stale = false;

	const draw = async (ctx: ExtensionContext) => {
		transcript = join(CONFIG_DIR, `${ctx.sessionManager.getSessionId()}.jsonl`);
		// All entries, not only the current branch. The script MUST see a file that only grows.
		const text = claudeTranscript(ctx.sessionManager.getEntries());
		// An unchanged file keeps its modification time, so the script reuses what it parsed.
		if (text !== written) {
			mkdirSync(CONFIG_DIR, { recursive: true });
			writeFileSync(join(CONFIG_DIR, "settings.json"), JSON.stringify({ autoCompactWindow: WINDOW }));
			writeFileSync(transcript, text, { mode: 0o600 });
			written = text;
		}
		const out = await runScript(pi, ctx, transcript);
		if (ctx === current) lines = out;
	};

	// One run at a time; events during a run cause one more.
	const refresh = async () => {
		if (running) {
			stale = true;
			return;
		}
		running = true;
		do {
			stale = false;
			const ctx = current;
			if (!ctx) break;
			try {
				await draw(ctx);
			} catch (err) {
				if (ctx === current) {
					const message = String(err instanceof Error ? err.message : err);
					lines = [c("31", `statusline: ${message.replace(/\s+/g, " ").trim()}`)];
				}
			}
			requestRender?.();
		} while (stale);
		running = false;
	};

	pi.on("session_start", async (_e, ctx: ExtensionContext) => {
		// Without the script, pi's own footer stays.
		if (ctx.mode !== "tui" || !existsSync(SCRIPT)) return;
		current = ctx;
		lines = [];
		written = undefined;
		ctx.ui.setFooter((tui, _theme, footerData) => {
			requestRender = () => tui.requestRender();
			const unsubscribe = footerData.onBranchChange(() => void refresh());
			return {
				dispose: () => {
					unsubscribe();
					requestRender = undefined;
				},
				invalidate() {},
				render(width: number): string[] {
					let input = 0, output = 0, cost = 0;
					for (const e of ctx.sessionManager.getBranch()) {
						if (e.type === "message" && e.message.role === "assistant") {
							const m = e.message as AssistantMessage;
							input += m.usage.input;
							output += m.usage.output;
							cost += m.usage.cost.total;
						}
					}
					const stats = c("38;5;247", `↑${fmt(input)} ↓${fmt(output)} $${cost.toFixed(2)}`);
					const statuses = [...footerData.getExtensionStatuses().values()].filter(Boolean).join(" ");
					const extra = statuses ? `${stats} ${statuses}` : stats;
					return [...lines, extra].map((line) => truncateToWidth(line, width));
				},
			};
		});
		// Same interval as Claude Code's statusLine.refreshInterval, for the idle and cache times.
		timer = setInterval(() => void refresh(), 15_000);
		timer.unref();
		void refresh();
	});

	pi.on("message_start", () => void refresh());
	pi.on("turn_end", () => void refresh());
	pi.on("agent_end", () => void refresh());
	pi.on("model_select", () => void refresh());
	pi.on("thinking_level_select", () => void refresh());
	pi.on("session_compact", () => void refresh());
	pi.on("session_tree", () => void refresh());

	pi.on("session_shutdown", () => {
		current = undefined;
		clearInterval(timer);
		if (transcript) rmSync(transcript, { force: true });
	});
}
