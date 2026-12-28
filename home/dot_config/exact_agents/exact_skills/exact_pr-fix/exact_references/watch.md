## Watch while CI runs

This needs `agt` 0.54.0 or newer ([agt.md](../../shared/agt.md)).

When checks are pending, run one deterministic watcher for all selected pull
requests. Pin each observed head SHA:

```sh
agt ci wait OWNER/REPO#NUMBER@HEAD_SHA --timeout 3600
agt ci wait 'GROUP/PROJECT!IID@HEAD_SHA' --timeout 3600
```

Use the second form for GitLab; quote it because shells expand `!`. Pass more
targets for more pull requests. Monitor that one process per
[monitoring.md](../../sub-agents/references/monitoring.md) and capture its
complete output; do not poll the same pull requests separately.

When a pull request is queued (`agt pr show <number>` prints a non-null `queue`), or its
checks passed and auto-merge can merge it with no review or policy block, run
`agt ci wait --merged OWNER/REPO#NUMBER --timeout 900` instead, with no `@SHA`. A failed
check does not end this wait; a merge conflict does. On a timeout, refresh the inventory: repair a failed check,
report a block, or wait again, at most 4 waits in all. When a queued GitHub pull request is
still open but `queue` is now null, the queue removed it, and its own checks can still be
green. Do not wait again: find its failed run with `gh run list --repo OWNER/REPO
--event merge_group --limit 100 --json conclusion,headBranch,url` (`headBranch` contains
`/pr-<number>-`) and repair that failure. With no failed run, report the removal.

The watcher is read-only and rejects a changed head SHA. It never pushes,
retries, comments, changes pull request state, or merges.
`required_checks_passed` describes check state only; apply the preflight in
[merge.md](merge.md) before any merge. Exit 0 is passed or merged, 1 needs action,
2 a usage error, 3 the `--timeout`, 6 a query or runtime error.

Decide by the final `reason`, not the exit code: `action_required` exits 1, or 6 when a query
error is among the blocked targets.

When the watcher reports `action_required`, inspect the reported state in the
main session and apply the SKILL.md **Diagnose and repair** section under the
invocation's authorization. For the target reason `merge_conflict`, refresh the inventory. If the pull
request still conflicts, read [branch-repair.md](branch-repair.md); if not, start the wait again. Start a new `agt ci wait` with the refreshed head SHA after a mutation.
