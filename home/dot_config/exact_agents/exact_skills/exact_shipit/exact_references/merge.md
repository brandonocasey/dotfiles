# Ship through merge

This needs `agt` 0.50.1 or newer ([agt.md](../../shared/agt.md)).

`shipit --merge` authorizes shipping, enabling auto-merge, and watching this
task's MRs/PRs until merged or blocked. `shipit --approve` authorizes approval at
the reviewed head. Neither authorizes marking drafts ready, policy changes, or
deployment. It supports GitHub and
GitLab, and `--merge` also Forgejo and Gitea through `agt pr`. For another platform, report that `--merge` is unsupported there
before any mutation. Ordinary `shipit` still supports that platform.

## Inspect

After shipping, use the last `HEAD_SHA` from `shipit` step 2, after any review fix push.
Inspect the MR/PR at that head: draft state, fork state, and auto-merge
configuration. `agt pr show <number>` gives `draft`, `head_sha`, `auto_merge` with
its method, `queue`, and `mergeable`. Keep an existing merge method. Otherwise use the
user's method or the repository convention, checked against its enabled methods.
If several methods remain possible, ask for the method before enabling auto-merge.
Report a draft, fork, or unavailable auto-merge permission as a blocker.

## Enable auto-merge

When `shipit` runs a review, enable auto-merge only after the review ends, any fix
push lands, and no blocking finding remains. CI could otherwise merge unreviewed
code. A method recorded by [auto-merge-pause.md](../../shared/auto-merge-pause.md)
counts as the existing method; `agt pr auto-merge on <number> --sha <HEAD_SHA>`
re-enables it. For a chain of dependent PRs on GitHub, do not
enable auto-merge. For a GitLab chain, enable it only on an MR that targets the
default branch: the bottom MR first, then each child after its parent merges
and it is retargeted. Merge per **Chains of dependent MRs/PRs** in
[dependent-branches.md](../../shared/dependent-branches.md).

`agt pr merge <number> --auto --sha <HEAD_SHA>`, plus `--method merge|squash|rebase`
when selected. It refuses a head other than `<HEAD_SHA>`, and its output is the
MR/PR read back: report `auto_merge`, `auto_merge_method`, and `state`.

- GitHub: `--method` is required unless auto-merge was already on. It merges at
  once when all required checks already pass, unless the base requires a merge
  queue (then it queues the PR); report that.
- GitLab: it merges at once when no pipeline is running. agt cannot rebase on
  merge, and refuses `--method merge` when the MR has squash on. For a selected
  rebase, run `glab mr merge <iid> --auto-merge --rebase --sha <HEAD_SHA> --yes`,
  then read the state back with `agt pr show <iid>`.
- Forgejo or Gitea: it schedules the merge for when checks succeed, and the PR never reports
  auto-merge state: read the PR back with `agt pr show <number>`, where `auto_merge` stays `unknown`,
  and report the schedule as unverified.

Outside the repository's checkout, pass the MR/PR URL as `<number>`. The GitLab
rebase command takes `-R <group/project>` there, and `GITLAB_HOST=<host>` for a
self-hosted GitLab.
Never use `--admin`, `--delete-branch`, or `--remove-source-branch`.
A changed head requires a fresh inspection. Report a blocked command and its
reason in one line.

## Approve

Approve only when the user's words ask to approve that MR/PR. Never infer
approval from `--merge`.

- GitLab: `glab mr approve <iid> --sha <HEAD_SHA>`. Authors can approve their
  own MRs where the project allows it.
- GitHub: never approve your own PR. For another author's PR, run
  `gh pr review <number> --approve`.

## Watch

Reuse any running CI watch for the same head.
On Forgejo or Gitea, skip pr-fix: wait on that watch, or start `agt ci wait '#<number>@<HEAD_SHA>'` in the background if none is running, then
read `agt pr show <number>` for `merged`; a failed check or a merge conflict is a blocker to report, not repair.
Otherwise load [pr-fix](../../pr-fix/SKILL.md).
Limit its inventory to
the MRs/PRs shipped for this task. Follow its repair limits, watcher, and merge
gates on both platforms. Keep the worktree while a repair can still be needed.
For owned submodules, follow the existing submodule merge order first.

After the merge, move `TICKET` to the merged status per
[ticket](../../ticket/SKILL.md) step 6. Then fetch the target branch per
[default-branch.md](../../shared/default-branch.md) **Fetch and pin**, and
fast-forward the local target per
[ff-local-target.md](../../shared/ff-local-target.md). For CI on the merged commit,
follow the global exception in AGENTS.md and [monitoring.md](../../sub-agents/references/monitoring.md).
Handle deploys separately per [deploy-watch.md](../../shared/deploy-watch.md).

Return to `shipit` cleanup after merge or a concrete blocker. Preserve unfinished
repairs and report their path. Report the merged head or blocker, rather than
treating enabled auto-merge as completed work.
