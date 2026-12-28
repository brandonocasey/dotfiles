# Watch and repair CI after shipping

## Watch CI after shipping

After each `shipit` push, without waiting for its review, start one `agt ci wait` with a `OWNER/REPO#PR@HEAD_SHA`, `GROUP/PROJECT!IID@HEAD_SHA`, or (Forgejo, Gitea) `#PR@HEAD_SHA` target for each MR/PR this run shipped, at its last recorded `HEAD_SHA`, and `--timeout 3300`. It needs `agt` 0.54.0 or newer ([agt.md](../../shared/agt.md)).
Stop this session's earlier watch when a push replaces the watched head.
Reuse any watch covering the same head, including [merge.md](merge.md)'s watch for `shipit --merge`.
Skip watching if the user opts out or the platform is unsupported. Report why.
In Claude Code, run it as a background command in the main session; its exit is the only wake.
Add no periodic wakes, monitor timeouts, or status checks, and never poll the same targets.
On another harness, or when the harness cannot notify on exit, run it through one `cheap` agent under the wake rule in [monitoring.md](../../sub-agents/references/monitoring.md).
While CI runs, give `Waiting on: CI watch, about <expected duration>`.

On exit, read the exit code (0 passed or merged, 1 needs action, 2 usage error, 3 timeout, 6 query or runtime error, 130/143 stopped), then the final event's top-level `reason`, then each target's `results[].reason`, and report once per watch exit:

- `checks_complete`: one line per MR/PR with its target reason, such as `required_checks_passed` or `merged`. Then continue with **Merge wait** in [finish-scope.md](finish-scope.md), which decides whether to wait.
- `action_required`: for a target with `check_failed` or `check_cancelled`, list each failed or cancelled check with its job URL. For `merge_conflict`, name the MR/PR and its base branch, and list the checks under `failed` too. For any other blocked target reason, give the reason and detail. Keep watching the remaining pending targets. Repair failures and merge conflicts as below.
- `deadline_exceeded`: CI is still running; say so per MR/PR, without pipeline links.
- `cancelled`: say the watch was stopped.

Report timeouts and cancellations as unfinished. Respect requests to stop watching.

## Repair

Before repairing a target, check that its checkout is on the shipped branch, `HEAD` equals the watched head, and the tree is clean. Otherwise, report without repairing. A worktree an earlier run removed is not a mismatch: recreate it per step 2 below first, then run this check.

On Forgejo or Gitea, report failed checks and merge conflicts without retrying or repairing (matching [merge.md](merge.md)). Otherwise:

For `merge_conflict`, read `agt pr show <number>` first. When `conflicts` is false, the host's answer
was old: start the watch again, once per head. When it is true, or the new watch reports the conflict again, pause auto-merge per
[auto-merge-pause.md](../../shared/auto-merge-pause.md), then rebase, resolve, and push per
[branch-repair.md](../../pr-fix/references/branch-repair.md). Before the push, run the **Manual check** of
`shared/git-flow.md` and review the resolutions per
[when-to-run.md](../../review/references/when-to-run.md) **Scope**. Then restore auto-merge and watch the
new head. This push counts toward the fix-push cap below. Its new run shows which checks still fail.

For a failed check:

1. Search the failing job's log per [ci-log.md](../../shared/ci-log.md).
   Find the real error under the boilerplate.
2. If an earlier run removed the worktree, recreate it with the commands in
   `worktree`'s **Restore a removed worktree**.
3. Fix the error. Commit through the `commit` skill. Run the **Manual check** of
   `shared/git-flow.md` for the fix and run the delta review (`<watched head>..HEAD`)
   per [when-to-run.md](../../review/references/when-to-run.md) **Scope**. Push per
   `shipit` step 2, then restore any paused auto-merge per [auto-merge-pause.md](../../shared/auto-merge-pause.md).
4. Run `shipit` step 5 after the requested work ends.

Retries follow [ci-and-conflicts.md](../../review/references/ci-and-conflicts.md): a proven runner or service failure permits one retry of the failed jobs per run (`glab ci retry <job>` / `gh run rerun <run-id> --failed`). A second failure is real.

From a CI failure, delegate the diagnosis:

- For each failed target, give one `worker` agent, on its role pin, the failed job URLs, that target's checkout path and branch, and these limits: commit, never push, and change only files the failing jobs need.
- It returns each job's first error, up to 20 log lines, and its cause: runner or service failure, this ship's change, or other. A cancelled job without an error is other.
- For this ship's change, it runs step 1, fixes the error, makes one commit through the `commit` skill, and stops.
- The main session checks that `<watched head>..HEAD` holds only that commit, runs step 3's Manual check and delta review (`<watched head>..HEAD`), and pushes. If either check fails, do not push; report it and leave the commit for the user.
- For a runner or service failure, the main session retries the job.
- Per MR/PR per ship, allow at most 1 retry and 2 fix pushes. Record the retry and fix-push counters and the watched SHA in the phase checkpoint per [workflows.md](../../sub-agents/references/workflows.md).
- Report without repairing when the cause is other, when the fix would weaken, skip, or remove a test or add a suppression, or when a cap is reached.
- After each fix push or retry, watch that target again at its current head. Include any pending targets without an active watch. List each fix commit in the report.
