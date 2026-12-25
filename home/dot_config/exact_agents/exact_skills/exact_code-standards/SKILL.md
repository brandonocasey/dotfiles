---
name: code-standards
description: "Apply before writing or reviewing code, tests, configuration, dependencies, or plans."
---

## Code, tests, and comments

Before writing, changing, or reviewing code, tests, scripts, configuration, or dependencies, read [code-quality.md](references/code-quality.md), [tests-and-lint.md](references/tests-and-lint.md), and [comments.md](references/comments.md) in one batch. In Claude Code, skip those three reads: `~/.claude/rules/code-standards.md` carries the same text and auto-loads on the first Read, Write, or Edit of a code file; if you need the rules before reading a code file (such as reviewing a diff or writing a new file first), read `~/.claude/rules/code-standards.md` directly so `rule-gate` records it. When only plain config files change, Claude Code uses the shorter `~/.claude/rules/config-standards.md` instead.

## Planning

Before writing a plan, read [planning.md](references/planning.md).

## Sources

[sources.md](references/sources.md) lists the research behind these rules, with links. Read it only when asked why a rule exists.
