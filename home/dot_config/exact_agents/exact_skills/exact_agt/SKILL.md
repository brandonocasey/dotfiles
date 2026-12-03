---
name: agt
description: "Map of what the `agt` CLI does: reviews, QA, issues, tasks, worktrees, PRs/MRs, CI, cached checks, sessions, waiting, secrets, cleanup. Load it to pick the right `agt` command instead of ad-hoc git, gh, glab, sleep, or notes."
---

`agt` keeps agent work on disk, outside the chat. Use it instead of hand-rolled equivalents.
This file only maps commands. The skills named in **Rules** own the procedures.
Run `agt <cmd> --help` for flags and its `Examples:`; do not guess flags. `agt doctor` checks setup.
Global flags: `-C <dir>` (like `git -C`), `--offline`, `--pick <path>` (print one field of the JSON result).

| Need | Command |
|---|---|
| Isolated checkout for a branch | `agt worktree create <branch>`; also `prepare`, `port`, `list`, `remove` (backs up first), `restore`, `backups`, `trust` |
| Record findings, threads, replies, resolutions | `agt review` (`pass start/end`, `run end`, `finding kill`, `comment`, `reply`, `resolve`, `list`, `show`, `status`, `edit`, `delete`, `publish`, `sync`) |
| What is reviewed at this head, after fixes or rebases | `agt review status` |
| Record what was tested, where, outcome, bugs found | `agt qa` (`run`, `check`, `finding`, `comment`, `reply`, `list`, `show`, `status`, `approve`, `publish`) |
| Review and QA state of a PR/MR, worktree, or every open one | `agt status` (`--all`) |
| Durable task records | `agt task` (`create`, `list`, `show`, `update`) |
| Local issues, optional GitHub/GitLab/Forgejo/Gitea sync | `agt issue` (`create`, `list`, `show`, `edit`, `comment`, `link`, `discard`, `push`, `sync`, `status`) |
| View, list, create, update, merge a PR/MR | `agt pr` (`view`, `list`, `create`, `update`, `merge --sha`, `auto-merge off\|on`, `upload` images); `--local` for no forge |
| Wait on CI, list failed jobs, read a job log, retry | `agt ci` (`wait`, `failures`, `log`, `retry`) |
| Run tests or lint, skipped if they passed on this exact git tree | `agt check run --name <name> -- <cmd>` |
| Branch pushed and free of merge conflicts | `agt branch check` |
| Wait for a path, file text, process, or check | `agt wait --timeout <s> [--exists <path> \| --match <re> --file <f> \| -- <check>]`; exit 3 on timeout |
| Cost, context, tool, cache, error reports | `agt sessions report` (`--days`, `--sections`, `--by`) |
| What the user typed in past sessions | `agt sessions search --query "<text>"` |
| Claude Code and Codex sessions running now | `agt ps` (`--json`, `--watch`) |
| Scan for leaked credentials, values hidden | `agt secrets [paths]` |
| Delete stale reviews, issues, tasks, locks, backups | `agt cleanup` (preview only until `--yes`) |

## Rules

- Waiting: use `agt wait` or `agt ci wait`, never a `sleep` loop; run long waits in the background.
- Tests and lint: wrap in `agt check run` so a repeat on an unchanged tree is skipped.
- Reviews and QA: local records need a git repo, not a forge. `publish` and `sync` post to the forge only where the repo's `push` setting is `manual` or `auto`.
- Merging: `agt pr merge` needs the `--sha` you checked and never deletes the branch. Git consent and merge steps: `shared/git-policy.md`, `shipit`, `land`.
- Destructive commands (`cleanup`, review `delete`) need `--yes`; show the preview first.
- Procedures: reviews `review`; worktrees `worktree`; tickets and found issues `ticket`; pausing and resuming `session-resume`.
- More detail: the `agt` repo's `docs/reference.md` and `docs/getting-started.md`.
