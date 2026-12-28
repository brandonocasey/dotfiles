/**
 * Minimal tool display with a live activity line.
 *
 * Thinking and tool rows collapse into one line per "stretch" (everything between two
 * assistant text messages, or since the last user message), for example:
 *
 *   ▸ 6 thoughts · 9 commands · 2 edits
 *     Checking the auth flow before I touch the handler.
 *
 * The first tool row of a stretch draws the lines and updates them in place; later rows of
 * the stretch draw nothing. The second line is the first sentence of the latest thought,
 * wrapped to at most two lines.
 * Failed tool calls still show in full. Ctrl+O shows every row in full.
 *
 * Thinking blocks themselves stay hidden (hideThinkingBlock) with an empty label, so only
 * the line above shows them.
 */

import type { ExtensionAPI, Theme, ThemeBg } from "@earendil-works/pi-coding-agent";
import {
	createBashToolDefinition,
	createEditToolDefinition,
	createFindToolDefinition,
	createGrepToolDefinition,
	createLsToolDefinition,
	createReadToolDefinition,
	createWriteToolDefinition,
	formatReadLineRange,
} from "@earendil-works/pi-coding-agent";
import {
	Box,
	type Component,
	Container,
	Text,
	truncateToWidth,
	visibleWidth,
	wrapTextWithAnsi,
} from "@earendil-works/pi-tui";
import { homedir } from "os";

/**
 * Shorten a path by replacing home directory with ~
 */
function shortenPath(path: string): string {
	const home = homedir();
	if (path.startsWith(home)) {
		return `~${path.slice(home.length)}`;
	}
	return path;
}

/** First sentence of a thought, without Markdown marks. */
function firstSentence(text: string): string {
	const flat = text.replace(/[*`#>]+/g, "").replace(/\s+/g, " ").trim();
	return flat.match(/^.*?[.!?](?=\s|$)/)?.[0] ?? flat;
}

type Group = "command" | "read" | "search" | "edit";

const GROUPS: Record<string, Group> = {
	bash: "command",
	read: "read",
	grep: "search",
	find: "search",
	ls: "search",
	edit: "edit",
	write: "edit",
};

const LABELS: Record<Group, [string, string]> = {
	command: ["command", "commands"],
	read: ["read", "reads"],
	search: ["search", "searches"],
	edit: ["edit", "edits"],
};

interface Stretch {
	thoughts: number;
	latest: string;
	tools: Map<Group, number>;
	/** Tool call id of the row that draws the activity line. */
	leader?: string;
}

const newStretch = (): Stretch => ({ thoughts: 0, latest: "", tools: new Map() });

interface RowContext {
	toolCallId: string;
	isPartial: boolean;
	isError: boolean;
	expanded: boolean;
	outputPad: number;
	invalidate(): void;
}

/** Longest the latest-thought line may wrap before it is cut with an ellipsis. */
const SUMMARY_MAX_LINES = 2;

function counterRow(stretch: Stretch, theme: Theme, pad: number): Component {
	const count = (n: number, [one, many]: [string, string]) => `${n} ${n === 1 ? one : many}`;
	const parts: string[] = [];
	if (stretch.thoughts) parts.push(count(stretch.thoughts, ["thought", "thoughts"]));
	for (const group of Object.keys(LABELS) as Group[]) {
		const n = stretch.tools.get(group);
		if (n) parts.push(count(n, LABELS[group]));
	}
	const counts = theme.fg("muted", `▸ ${parts.join(" · ")}`);
	const summary = stretch.latest ? theme.italic(theme.fg("thinkingText", stretch.latest)) : "";
	// Counts on the first line, the latest thought below at full width, wrapped up to SUMMARY_MAX_LINES.
	return {
		invalidate() {},
		render(width: number): string[] {
			const inner = Math.max(1, width - pad * 2);
			const lines = [truncateToWidth(counts, inner)];
			if (summary) {
				const indent = Math.min(2, inner - 1);
				const wrapped = wrapTextWithAnsi(summary, Math.max(1, inner - indent));
				const shown = wrapped.slice(0, SUMMARY_MAX_LINES);
				if (wrapped.length > SUMMARY_MAX_LINES) {
					const last = SUMMARY_MAX_LINES - 1;
					shown[last] = truncateToWidth(
						[shown[last], ...wrapped.slice(SUMMARY_MAX_LINES)].join(" "),
						Math.max(1, inner - indent),
						"…",
					);
				}
				for (const line of shown) lines.push(" ".repeat(indent) + line);
			}
			return lines.map((line) => {
				const body = " ".repeat(pad) + line;
				return body + " ".repeat(Math.max(0, width - visibleWidth(body)));
			});
		},
	};
}

function frame(component: Component, theme: Theme, ctx: RowContext): Component {
	const token: ThemeBg = ctx.isPartial ? "toolPendingBg" : ctx.isError ? "toolErrorBg" : "toolSuccessBg";
	const box = new Box(ctx.outputPad, 0, (text: string) => theme.bg(token, text));
	box.addChild(component);
	return box;
}

function createBuiltInTools(cwd: string) {
	return {
		read: createReadToolDefinition(cwd),
		bash: createBashToolDefinition(cwd),
		edit: createEditToolDefinition(cwd),
		write: createWriteToolDefinition(cwd),
		find: createFindToolDefinition(cwd),
		grep: createGrepToolDefinition(cwd),
		ls: createLsToolDefinition(cwd),
	};
}

export default function (pi: ExtensionAPI) {
	const tools = createBuiltInTools(process.cwd());

	let current = newStretch();
	let replaying = false;
	const rowStretch = new Map<string, Stretch>();
	const invalidators = new Map<string, () => void>();

	const refresh = (stretch: Stretch) => {
		if (!replaying && stretch.leader) invalidators.get(stretch.leader)?.();
	};

	// Count the thoughts of a finished assistant message; text in it ends the stretch.
	const onAssistant = (content: unknown) => {
		if (!Array.isArray(content)) return;
		let run: string[] = [];
		const flush = () => {
			if (run.length === 0) return;
			current.thoughts++;
			current.latest = firstSentence(run[0]);
			run = [];
		};
		for (const block of content) {
			if (block.type === "thinking") {
				const thought = String(block.thinking ?? "").trim();
				if (thought) run.push(thought);
				continue;
			}
			flush();
			if (block.type === "text" && String(block.text ?? "").trim()) {
				refresh(current);
				current = newStretch();
			}
		}
		flush();
		refresh(current);
	};

	const onToolStart = (toolCallId: string, toolName: string) => {
		const group = GROUPS[toolName];
		if (!group) return;
		rowStretch.set(toolCallId, current);
		current.tools.set(group, (current.tools.get(group) ?? 0) + 1);
		current.leader ??= toolCallId;
		refresh(current);
		if (!replaying) invalidators.get(toolCallId)?.();
	};

	// Rebuild the stretches from the session, for resumed sessions and /tree jumps.
	const replay = (entries: readonly any[]) => {
		replaying = true;
		current = newStretch();
		rowStretch.clear();
		for (const entry of entries) {
			if (entry.type !== "message") continue;
			const message = entry.message;
			if (message.role === "user") {
				current = newStretch();
			} else if (message.role === "assistant") {
				onAssistant(message.content);
				for (const block of Array.isArray(message.content) ? message.content : []) {
					if (block.type === "toolCall") onToolStart(block.id, block.name);
				}
			}
		}
		replaying = false;
		for (const invalidate of invalidators.values()) invalidate();
	};

	// Every tool draws through this wrapper: one activity line per stretch instead of a row per call.
	const register = (def: any) => {
		pi.registerTool({
			...def,
			renderShell: "self",

			renderCall(args: unknown, theme: Theme, ctx: RowContext) {
				invalidators.set(ctx.toolCallId, ctx.invalidate);
				const stretch = rowStretch.get(ctx.toolCallId);
				if (ctx.expanded || (!stretch && !ctx.isPartial)) {
					return frame(def.renderCall(args, theme, ctx), theme, ctx);
				}
				const row = new Container();
				if (stretch?.leader === ctx.toolCallId) {
					row.addChild(counterRow(stretch, theme, ctx.outputPad));
				}
				if (stretch && ctx.isError) {
					row.addChild(frame(def.renderCall(args, theme, ctx), theme, ctx));
				}
				return row;
			},

			renderResult(result: unknown, options: object, theme: Theme, ctx: RowContext) {
				const stretch = rowStretch.get(ctx.toolCallId);
				if (ctx.expanded || (!stretch && !ctx.isPartial)) {
					return frame(def.renderResult(result, options, theme, ctx), theme, ctx);
				}
				if (stretch && ctx.isError) {
					return frame(def.renderResult(result, { ...options, expanded: true }, theme, ctx), theme, ctx);
				}
				return new Text("", 0, 0);
			},
		});
	};

	pi.on("message_start", (event) => {
		if (event.message.role === "user") current = newStretch();
	});

	pi.on("message_end", (event) => {
		if (event.message.role === "assistant") onAssistant(event.message.content);
	});

	pi.on("tool_execution_start", (event) => {
		onToolStart(event.toolCallId, event.toolName);
	});

	pi.on("session_tree", (_event, ctx) => {
		replay(ctx.sessionManager.getBranch());
	});

	// Tool output starts collapsed every session; Ctrl+O still expands it.
	pi.on("session_start", (_event, ctx) => {
		ctx.ui.setToolsExpanded(false);
		// Thoughts are counted in the activity line, so hidden thinking blocks draw nothing.
		ctx.ui.setHiddenThinkingLabel("");
		replay(ctx.sessionManager.getBranch());
	});

	// =========================================================================
	// Read Tool
	// =========================================================================
	register({
		...tools.read,

		renderCall(args, theme, _context) {
			const path = shortenPath(args.path || "");
			let pathDisplay = path ? theme.fg("accent", path) : theme.fg("toolOutput", "...");

			const lineRange = formatReadLineRange(args.offset, args.limit);
			if (lineRange) {
				pathDisplay += theme.fg("warning", lineRange);
			}

			return new Text(`${theme.fg("toolTitle", theme.bold("read"))} ${pathDisplay}`, 0, 0);
		},

		renderResult(result, { expanded }, theme, _context) {
			// Minimal mode: show nothing in collapsed state
			if (!expanded) {
				return new Text("", 0, 0);
			}

			// Expanded mode: show full output
			const textContent = result.content.find((c) => c.type === "text");
			if (!textContent || textContent.type !== "text") {
				return new Text("", 0, 0);
			}

			const lines = textContent.text.split("\n");
			const output = lines.map((line) => theme.fg("toolOutput", line)).join("\n");
			return new Text(`\n${output}`, 0, 0);
		},
	});

	// =========================================================================
	// Bash Tool
	// =========================================================================
	register({
		...tools.bash,

		renderCall(args, theme, _context) {
			const command = args.command || "...";
			const timeout = args.timeout as number | undefined;
			const timeoutSuffix = timeout ? theme.fg("muted", ` (timeout ${timeout}s)`) : "";

			return new Text(theme.fg("toolTitle", theme.bold(`$ ${command}`)) + timeoutSuffix, 0, 0);
		},

		renderResult(result, _options, theme, _context) {
			const textContent = result.content.find((c) => c.type === "text");
			if (!textContent || textContent.type !== "text") {
				return new Text("", 0, 0);
			}

			const output = textContent.text
				.trim()
				.split("\n")
				.map((line) => theme.fg("toolOutput", line))
				.join("\n");

			if (!output) {
				return new Text("", 0, 0);
			}

			return new Text(`\n${output}`, 0, 0);
		},
	});

	// =========================================================================
	// Write Tool
	// =========================================================================
	register({
		...tools.write,

		renderCall(args, theme, _context) {
			const path = shortenPath(args.path || "");
			const pathDisplay = path ? theme.fg("accent", path) : theme.fg("toolOutput", "...");
			const lineCount = args.content ? args.content.split("\n").length : 0;
			const lineInfo = lineCount > 0 ? theme.fg("muted", ` (${lineCount} lines)`) : "";

			return new Text(`${theme.fg("toolTitle", theme.bold("write"))} ${pathDisplay}${lineInfo}`, 0, 0);
		},

		renderResult(result, { expanded }, theme, _context) {
			// Minimal mode: show nothing (file was written)
			if (!expanded) {
				return new Text("", 0, 0);
			}

			// Expanded mode: show error if any
			if (result.content.some((c) => c.type === "text" && c.text)) {
				const textContent = result.content.find((c) => c.type === "text");
				if (textContent?.type === "text" && textContent.text) {
					return new Text(`\n${theme.fg("error", textContent.text)}`, 0, 0);
				}
			}

			return new Text("", 0, 0);
		},
	});

	// =========================================================================
	// Edit Tool
	// =========================================================================
	register({
		...tools.edit,

		renderCall(args, theme, _context) {
			const path = shortenPath(args.path || "");
			const pathDisplay = path ? theme.fg("accent", path) : theme.fg("toolOutput", "...");

			return new Text(`${theme.fg("toolTitle", theme.bold("edit"))} ${pathDisplay}`, 0, 0);
		},

		renderResult(result, { expanded }, theme, _context) {
			// Minimal mode: show nothing in collapsed state
			if (!expanded) {
				return new Text("", 0, 0);
			}

			// Expanded mode: show diff or error
			const textContent = result.content.find((c) => c.type === "text");
			if (!textContent || textContent.type !== "text") {
				return new Text("", 0, 0);
			}

			// For errors, show the error message
			const text = textContent.text;
			if (text.includes("Error") || text.includes("error")) {
				return new Text(`\n${theme.fg("error", text)}`, 0, 0);
			}

			// Otherwise show the text (would be nice to show actual diff here)
			return new Text(`\n${theme.fg("toolOutput", text)}`, 0, 0);
		},
	});

	// =========================================================================
	// Find Tool
	// =========================================================================
	register({
		...tools.find,

		renderCall(args, theme, _context) {
			const pattern = args.pattern || "";
			const path = shortenPath(args.path || ".");
			const limit = args.limit;

			let text = `${theme.fg("toolTitle", theme.bold("find"))} ${theme.fg("accent", pattern)}`;
			text += theme.fg("toolOutput", ` in ${path}`);
			if (limit !== undefined) {
				text += theme.fg("toolOutput", ` (limit ${limit})`);
			}

			return new Text(text, 0, 0);
		},

		renderResult(result, { expanded }, theme, _context) {
			if (!expanded) {
				// Minimal: just show count
				const textContent = result.content.find((c) => c.type === "text");
				if (textContent?.type === "text") {
					const count = textContent.text.trim().split("\n").filter(Boolean).length;
					if (count > 0) {
						return new Text(theme.fg("muted", ` → ${count} files`), 0, 0);
					}
				}
				return new Text("", 0, 0);
			}

			// Expanded: show full results
			const textContent = result.content.find((c) => c.type === "text");
			if (!textContent || textContent.type !== "text") {
				return new Text("", 0, 0);
			}

			const output = textContent.text
				.trim()
				.split("\n")
				.map((line) => theme.fg("toolOutput", line))
				.join("\n");

			return new Text(`\n${output}`, 0, 0);
		},
	});

	// =========================================================================
	// Grep Tool
	// =========================================================================
	register({
		...tools.grep,

		renderCall(args, theme, _context) {
			const pattern = args.pattern || "";
			const path = shortenPath(args.path || ".");
			const glob = args.glob;
			const limit = args.limit;

			let text = `${theme.fg("toolTitle", theme.bold("grep"))} ${theme.fg("accent", `/${pattern}/`)}`;
			text += theme.fg("toolOutput", ` in ${path}`);
			if (glob) {
				text += theme.fg("toolOutput", ` (${glob})`);
			}
			if (limit !== undefined) {
				text += theme.fg("toolOutput", ` limit ${limit}`);
			}

			return new Text(text, 0, 0);
		},

		renderResult(result, { expanded }, theme, _context) {
			if (!expanded) {
				// Minimal: just show match count
				const textContent = result.content.find((c) => c.type === "text");
				if (textContent?.type === "text") {
					const count = textContent.text.trim().split("\n").filter(Boolean).length;
					if (count > 0) {
						return new Text(theme.fg("muted", ` → ${count} matches`), 0, 0);
					}
				}
				return new Text("", 0, 0);
			}

			// Expanded: show full results
			const textContent = result.content.find((c) => c.type === "text");
			if (!textContent || textContent.type !== "text") {
				return new Text("", 0, 0);
			}

			const output = textContent.text
				.trim()
				.split("\n")
				.map((line) => theme.fg("toolOutput", line))
				.join("\n");

			return new Text(`\n${output}`, 0, 0);
		},
	});

	// =========================================================================
	// Ls Tool
	// =========================================================================
	register({
		...tools.ls,

		renderCall(args, theme, _context) {
			const path = shortenPath(args.path || ".");
			const limit = args.limit;

			let text = `${theme.fg("toolTitle", theme.bold("ls"))} ${theme.fg("accent", path)}`;
			if (limit !== undefined) {
				text += theme.fg("toolOutput", ` (limit ${limit})`);
			}

			return new Text(text, 0, 0);
		},

		renderResult(result, { expanded }, theme, _context) {
			if (!expanded) {
				// Minimal: just show entry count
				const textContent = result.content.find((c) => c.type === "text");
				if (textContent?.type === "text") {
					const count = textContent.text.trim().split("\n").filter(Boolean).length;
					if (count > 0) {
						return new Text(theme.fg("muted", ` → ${count} entries`), 0, 0);
					}
				}
				return new Text("", 0, 0);
			}

			// Expanded: show full listing
			const textContent = result.content.find((c) => c.type === "text");
			if (!textContent || textContent.type !== "text") {
				return new Text("", 0, 0);
			}

			const output = textContent.text
				.trim()
				.split("\n")
				.map((line) => theme.fg("toolOutput", line))
				.join("\n");

			return new Text(`\n${output}`, 0, 0);
		},
	});
}
