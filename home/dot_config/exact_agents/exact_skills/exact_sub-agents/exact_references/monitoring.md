## Monitoring

For a command this session started, use the harness's completion notice or monitor tool when available.
For external targets, prefer a deterministic watcher such as `agt ci wait`.
Start it once, with the same notice or tool.
Use a `cheap` agent when the harness cannot monitor the process or interpretation is needed; it runs the watcher once and reports the outcome and relevant details.
While the watcher runs, the main session never polls the same target.

For a long run (workflow, build, or watcher), identify the running work at the start.
Answer "status?" from the run's own log or journal, in three lines or fewer, state first.
For a Workflow, use `agent-wf-status` per [workflows.md](workflows.md).
Follow the main writing rule for a missed estimate. Give recurring progress counts only on request.
When background jobs start, give one line: `Waiting on: <thing>, about <expected duration>`.

A sub-agent's prompt cache expires after an idle period set by its harness and model; its next request rewrites its whole context.
A sub-agent waiting on its own background job wakes before that expiry: every 4.5 minutes in Claude Code (5-minute cache; the `subagent-wait` hook enforces it), every 25 minutes only on a verified API-billed OpenAI GPT-5.6 or later cache (30-minute minimum), and every 4 minutes on any other harness or model, or when unsure.
Run the wait in the background and give each monitor or wait call a timeout no longer than that wake interval.
On each wake, read the existing watcher's or process's output or status once; if it has not finished, wait again.
Never start a second watcher or query the watched target directly.
This applies only to waits; never add calls during active work to keep the cache warm.

## CI

Apply the global CI rule in AGENTS.md to the task's existing and new runs.
Watch pending checks in the background while other work continues.
Pin the current revision. After a merge, apply the global rule to the merged commit on the target branch.
`agt ci wait` accepts GitHub `OWNER/REPO#PR@SHA`, GitLab `GROUP[/SUBGROUP...]/PROJECT!IID@SHA`, MR/PR URLs, GitHub Actions run URLs, `#PR`/`!IID`, and GitLab pipelines (`pipeline:ID` or URL).
It needs [agt](../../shared/agt.md) 0.50.1 or newer. Forgejo and Gitea take `#PR[@SHA]`.
For a push without an MR/PR, watch the commit or its pipeline.
Use `agt ci wait @SHA` in the repository when its help lists commit targets.
If the platform or tool cannot watch the run, report the blocker.

Use one watcher. For `shipit`, follow [ci-repair.md](../../shipit/references/ci-repair.md).
For `pr-fix`, follow [watch.md](../../pr-fix/references/watch.md).
Otherwise, the main session diagnoses and fixes failures per [ci-and-conflicts.md](../../review/references/ci-and-conflicts.md).
Without an MR/PR, compare the failing commit with the branch before the change.
The watcher only reports status. Respect read-only requests, push permissions and the workflow's repair limits.
Keep watching and fixing after progress reports.

## Actions after a merge

For “when it merges, do X”, start one watcher with a long `--timeout`.
Run the queued action only when the watcher reports reason `merged`.
On any other result, such as `required_checks_passed`, a deadline, or a new head SHA, report it to the user.
The queued action keeps its consent rules.

## Wait-line and progress updates

- While your own jobs or agents run, give the required wait line. At the first wake after a missed estimate, check the existing job log. Report progress or the blocker once. Skip extra polls. Also speak when a result changes the plan, needs me, or all jobs finish. A review is the exception: print its one line at each stage change (`review` **Progress**).
