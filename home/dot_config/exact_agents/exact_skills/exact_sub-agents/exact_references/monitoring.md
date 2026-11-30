## Monitoring

For a command this session started, use the harness's completion notice or monitor tool when available.
For external targets, prefer a deterministic watcher such as `agt ci wait`.
Start it once, with the same notice or tool.
Use a `cheap` agent when the harness cannot monitor the process or interpretation is needed; it runs the watcher once and reports the outcome and relevant details.
While the watcher runs, the main session never polls the same target.

For a long run (workflow, build, or watcher), identify the running work at the start.
Report a phase change in one line only when it changes the plan; a review reports each stage change (`review` **Progress**).
Answer "status?" from the run's own log or journal, in three lines or fewer, state first.
For a Workflow, use `agent-wf-status` per [workflows.md](workflows.md).
Print timed progress lines (done/total, failures) only when the user asks for them.
When background jobs start, give one line: `Waiting on: <thing>, about <expected duration>`.
When a job finishes while others still run and nothing needs the user or changes the plan, end the turn with no text. When the last job finishes, report the outcome.
If something needs the user while jobs still run, report it and end with `Next:`.

A sub-agent's prompt cache expires after an idle period set by its harness and model; its next request rewrites its whole context.
A waiting sub-agent wakes before that expiry: every 4.5 minutes in Claude Code (5-minute cache; the `subagent-wait` hook enforces it), every 25 minutes only on a verified API-billed OpenAI GPT-5.6 or later cache (30-minute minimum), and every 4 minutes on any other harness or model, or when unsure.
Run the wait in the background and give each monitor or wait call a timeout no longer than that wake interval.
On each wake, read the existing watcher's or process's output or status once; if it has not finished, wait again.
Never start a second watcher or query the watched target directly.
This applies only to waits; never add calls during active work to keep the cache warm.

After `shipit`, follow `shipit`'s [ci-repair.md](../../shipit/references/ci-repair.md).
Otherwise, never watch an MR/PR or pipeline for success unless the user asks; `pr-fix` counts as that request.
"When it merges, do X" also counts. Start one watcher with a long `--timeout`.
Run the queued action only when the watcher reports reason `merged`.
On any other result, such as `required_checks_passed`, a deadline, or a new head SHA, report it to the user.
`agt ci wait` (needs `agt` 0.10.0) takes GitHub `OWNER/REPO#PR@SHA`, GitLab `GROUP[/SUBGROUP...]/PROJECT!IID@SHA`, Forgejo or Gitea `#PR[@SHA]` (an Actions run URL is refused), PR/MR URL, `#PR`/`!IID`, and GitLab pipeline targets. For other platforms, say the watch is unsupported.
The queued action keeps its consent rules.
Otherwise, report the pipeline status and stop: no watcher or polling.
