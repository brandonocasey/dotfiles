/**
 * The Claude Code statusline in pi: runs ~/.claude/statusline-command.sh on pi's session data,
 * passed in Claude Code's input and transcript formats. A last line adds pi's tokens, cost, and
 * extension statuses.
 */
import { execFile } from "node:child_process";
import { existsSync } from "node:fs";
import { mkdir, rm, writeFile } from "node:fs/promises";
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
// The script reads its settings from here instead of ~/.claude, and keys its usage cache by this
// path, so pi never writes into a Claude account's cache.
const CONFIG_DIR = join(process.env.XDG_CACHE_HOME || join(homedir(), ".cache"), "pi-statusline");
// The script takes 33000 off autoCompactWindow to get its compaction point. Token counts are scaled
// to that point, so its context % is the share of pi's own compaction threshold.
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
			const stop_reason = message.stopReason === "aborted" ? null : message.stopReason;
			const usage = { output_tokens: message.usage.output };
			const reply = { model: message.model, stop_reason, usage, content };
			lines.push({ type: "assistant", requestId: entry.id, timestamp, message: reply });
			if (message.stopReason !== "toolUse") lines.push({ type: "system", subtype: "turn_duration", timestamp });
		}
	}
	return lines.map((line) => `${JSON.stringify(line)}\n`).join("");
}

function promptCache(entries: SessionEntry[], model: ExtensionContext["model"]) {
	const ttl = model?.promptCache?.[process.env.PI_CACHE_RETENTION === "long" ? "long" : "short"];
	if (!model || !ttl) return undefined;
	let touched: number | undefined;
	for (const entry of entries) {
		if (entry.type === "usage" && entry.kind === "cache_warm") {
			if (entry.provider === model.provider && entry.model === model.id) touched = Date.parse(entry.timestamp);
		} else if (entry.type === "message" && entry.message.role === "assistant") {
			const { provider, model: id, usage, timestamp } = entry.message;
			if (provider === model.provider && id === model.id && usage.cacheRead + usage.cacheWrite > 0) {
				touched = timestamp;
			}
		}
	}
	if (touched === undefined) return undefined;
	const expires_at = Math.floor(touched / 1000) + ttl;
	const warm = expires_at > Date.now() / 1000;
	return { caching_observed: true, warm, expires_at, ttl: ttl >= 3600 ? "1h" : "5m" };
}

function contextWindow(ctx: ExtensionContext) {
	const usage = ctx.getContextUsage();
	if (!ctx.model || usage?.tokens == null) return undefined;
	const settings = SettingsManager.create(ctx.cwd, getAgentDir()).getCompactionSettings(ctx.model);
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
		// The script shows the first letter, and "m" already means medium.
		effort: level === "off" ? undefined : { level: level === "minimal" ? "n" : level },
		context_window: contextWindow(ctx),
		prompt_cache: promptCache(entries, model),
	};
	const env = { ...process.env, CLAUDE_CONFIG_DIR: CONFIG_DIR, COLUMNS: String(process.stdout.columns ?? "") };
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
		await mkdir(CONFIG_DIR, { recursive: true });
		if (ctx !== current) return;
		transcript = join(CONFIG_DIR, `${ctx.sessionManager.getSessionId()}.jsonl`);
		const text = claudeTranscript(ctx.sessionManager.getBranch());
		// An unchanged file keeps its mtime, so the script reuses what it parsed.
		if (text !== written) {
			await writeFile(join(CONFIG_DIR, "settings.json"), JSON.stringify({ autoCompactWindow: WINDOW }));
			await writeFile(transcript, text, { mode: 0o600 });
			written = text;
		}
		if (ctx !== current) return;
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
				if (ctx === current) lines = [c("31", `statusline: ${err instanceof Error ? err.message : err}`)];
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

	pi.on("session_shutdown", async () => {
		current = undefined;
		clearInterval(timer);
		if (transcript) await rm(transcript, { force: true });
	});
}
