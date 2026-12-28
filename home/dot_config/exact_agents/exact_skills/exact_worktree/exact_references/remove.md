## Remove

This needs `agt` 0.50.1 or newer. Follow [agt.md](../../shared/agt.md).

Keep worktrees and branches for open MRs/PRs unless the user requests cleanup.
Exception: remove a review worktree this review created when the review ends,
even for an open MR/PR, unless the review installed dependencies in it or an
active CI watch can still require authorized repairs.

**Always remove a task worktree and its local branch once its MR/PR merges or
closes**, in the same turn you see the merge, without asking, or on explicit
cleanup. Scratch or build output inside it is no reason to keep it. When a
sub-agent ran in it and could not remove it, the main session removes it after
that sub-agent exits. Never remove the main checkout, a locked worktree, or one
another task uses. Report retained paths and reasons or the removed path.

**Merged MR/PR: one call.** Once this task's MR/PR has merged, remove its worktree
and local branch together:

```sh
cd <main-checkout> && lost=$(agt cleanup --kind worktrees --worktree '<branch>' --recent --pick worktrees.repositories.0.remove.0.ignored_lost) && [ "$lost" = '[]' ] && agt cleanup --kind worktrees --worktree '<branch>' --recent --yes || echo "kept: $lost"
```

- It backs the worktree up first, and acts only when the merged MR/PR holds the local tip.
  It keeps a worktree that is locked or in use, or that has uncommitted or untracked files.
- `--recent` skips the check for changes in the last 3 days. Use it only on this task's own worktree.
- Done when `removed` and `deleted` both name the branch. Report the backup `id`, the restore
  command, and the branch's `tip`.
- `kept:` with a file list: ignored files no build recreates. Copy out what is needed, then use the
  steps below. `kept:` with a plan: read the `reason` under `skipped`, then use the steps below.

For a closed MR/PR, a detached worktree, or any other cleanup, use the steps below.

`agt worktree delete` backs the worktree up before it removes it, so modified
tracked work is kept. Untracked and ignored files are not backed up: it refuses
while untracked files exist, naming them; commit or delete them, or pass
`--force` to drop them, and only when the user agrees they are disposable. The
plan with `--force` lists them as `untracked_lost`. The plan and the result list
the ignored files no build recreates (`.env*`, credentials, notes) as
`ignored_lost`; read that list before `--yes` and copy out what is needed. For a remote MR/PR, fetch and refresh its
state before using merged/closed status.

Take `<worktree-path>` from `agt worktree list` (older worktrees can live
elsewhere). Move your shell out first: a shell in the deleted directory makes
later commands fail with "Unable to read current working directory". Then plan,
read the plan, and remove:

```sh
cd <main-checkout>
agt worktree delete <worktree-path>          # plan only: refusals, nothing changes
agt worktree delete <worktree-path> --yes
```

- When the plan refuses removal, follow **Blocked removal** in [removal-checks.md](removal-checks.md)
  (it covers main/locked checkouts, cwd, active processes/sessions, submodules,
  unreadable directories, and detached-HEAD refusals).
- When the plan's `hooks.remove` lists commands, `--yes` runs them first; a failing one stops the
  removal: report its command and log. Report `hooks.untrusted` as
  [prepare.md](prepare.md) says. Pass `--no-hooks` only when the user asks.
- `--yes` creates a backup, then removes the worktree and its ignored files.
  The backup is a `.tar.gz` archive of tracked files.
  Report the backup `id` and the restore command, `agt worktree restore <id>`.
- When both `head_on_local_branch` and `head_on_remote_branch` are false,
  report the HEAD commit ID and any warning from agt.
  Git can garbage-collect commits that no ref keeps.
  For older backups, report the ref if `agt worktree backups show <id>` shows one.
- It never deletes the branch. Delete a local branch only through the one call above, **Remove after
  push** below (it owns the `-D` exception for a merged or closed MR/PR), `land`'s
  merged branch checks, the wrong-base cleanup in [create.md](create.md), or a
  user-invoked `worktree-cleanup` run.
  A squash merge does not prove the original commits are on the branch. Outside
  those exceptions, never force-delete a branch to finish cleanup.

Follow [task-resources.md](../../host-preflight/references/task-resources.md) for
task processes, scratch, and preview retention, even when retaining an open-PR
worktree. Run that cleanup separately from approve, merge, ticket, or other outward
steps, so a blocked outward step cannot prevent it.

### Remove after push

Use only after **Remove** permits cleanup: the MR/PR is merged or closed, or
the user explicitly requested it. A push alone is not a cleanup trigger.
Exception: a helper branch this session created only for a review or fix (not the
task's own branch, and no open MR/PR on it) is cleaned up as soon as its commits are
pushed. Prove its tip is on the remote (`git merge-base --is-ancestor <branch>
origin/<target-branch>` after a fetch, or the tip check below when it was pushed under
its own name), remove its worktree per **Remove**, then `branch -d`. If the proof
fails, keep both and report why.
When the remote source branch still exists, prove it holds the local tip:

```sh
git -C <main-checkout> ls-remote origin refs/heads/<branch>   # remote tip
git -C <main-checkout> rev-parse <branch>                     # local tip; must be the same ID
```

Pass the full ref: a bare `<branch>` pattern also matches
`refs/heads/<prefix>/<branch>` and can print a second ID.
If the IDs differ or the command fails, keep the worktree and the branch and
report both IDs. When `ls-remote` prints nothing, remove the worktree per
**Remove**, then run `git -C <main-checkout> branch -D <branch>` only when the MR/PR
is merged or closed and the local tip equals its `head_sha` (`agt pr show <number>`);
otherwise keep the branch and report both IDs. When the IDs match, remove the worktree
per **Remove**, then:

```sh
git -C <main-checkout> branch -d <branch>
```

`branch -d` checks the branch against its upstream and refuses a tip the
upstream lacks; report the refusal, never answer it with `-D`. The upstream
must be set (`git push -u` sets it). Without one, `-d` checks against HEAD and
refuses a pushed branch: run `git branch -u origin/<branch> <branch>` and retry
`-d` once. Report the removed path, the backup id, and the branch's last commit
ID; the remote branch keeps the history.
