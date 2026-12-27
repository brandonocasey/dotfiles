---
name: agt
description: "Map of what the `agt` CLI does: reviews, QA, issues, tasks, worktrees, PRs/MRs, CI, cached checks, sessions, waiting, secrets, cleanup. Load it to pick the right `agt` command instead of ad-hoc git, gh, glab, sleep, or notes."
---

`agt` keeps agent work on disk, outside the chat. Use it instead of hand-rolled equivalents.
This file only maps commands, as of agt 0.50.1 or newer. The skills named in **Rules** own the procedures.
Run `agt <cmd> --help` for flags and its `Examples:`; do not guess flags. `agt doctor` checks setup (`--fix --yes` repairs it).
Global flags: `-C <dir>` (like `git -C`), `--offline`, `--pick <path>` (print one field of the JSON result). Piped output is JSON. Output is short by default: `"trimmed": true` means text was cut or left out, and `--full` (0.51.0 or newer) prints it whole.

| Need | Command |
|---|---|
| Isolated checkout for a branch | `agt worktree create <branch>`; also `prepare`, `port`, `list`, `delete` (backs up first), `restore`, `backups` (`list`, `show`, `delete`), `trust` |
| Record findings, threads, replies, resolutions | `agt review` (`run start/end`, `pass start/end/abort`, `finding kill`, `comment`, `reply`, `resolve`, `list`, `show`, `status`, `edit`, `delete`, `approve`, `publish`, `sync`) |
| What is reviewed at this head, after fixes or rebases | `agt review status` |
| One file with a change's diff, whole changed functions, and rule files | `agt review packet [<range>] --output <file>` (0.51.0 or newer) |
| Everything a review of a PR/MR, branch, commit, range, or the work tree needs to start | `agt review setup [<target>]` (0.52.0 or newer) |
| A new release of agt itself, from the version bump to the pin | `agt-release <version>` in an agt checkout, in the background; only with the user's approval |
| Record what was tested, where, outcome, bugs found | `agt qa` (`run`, `check`, `finding`, `comment`, `reply`, `list`, `show`, `status`, `resolve`, `approve`, `publish`, `sync`) |
| Review and QA state of a PR/MR, worktree, or every open one | `agt status` (`--all`) |
| Durable task records | `agt task` (`create`, `list`, `show`, `edit`, `delete`) |
| Local issues, optional GitHub/GitLab/Forgejo/Gitea sync | `agt issue` (`create`, `list`, `show`, `edit`, `comment`, `link`, `close`, `reopen`, `delete`, `push`, `sync`, `status`) |
| Show, list, create, edit, close, reopen, comment on, mark ready, merge a PR/MR | `agt pr` (`show`, `list`, `create`, `edit`, `close`, `reopen`, `comment`, `ready`, `merge --sha`, `auto-merge off\|on`, `upload` images); `--local` for no forge |
| Wait on CI, list failed jobs, read a job log, retry | `agt ci` (`wait`, `failures`, `log`, `retry`) |
| Run tests or lint, skipped if they passed on this exact git tree | `agt check run --name <name> -- <cmd>`; also `list`, `status`, `clear` |
| Branch pushed and free of merge conflicts | `agt branch check` |
| Wait for a path, file text, process, or check | `agt wait --timeout <s> [--exists <path> \| --match <re> --file <f> \| -- <check>]`; exit 3 on timeout |
| Cost, context, tool, cache, error reports | `agt sessions report` (`--days`, `--sections`, `--by`) |
| What the user typed in past sessions | `agt sessions search --query "<text>"` |
| Claude Code and Codex sessions running now | `agt ps` (`--watch`: JSON lines, `initial`, `change` per session, then `final` with `reason` `matched` or `timeout`) |
| Scan for leaked credentials, values hidden | `agt secrets [paths]` |
| Delete stale reviews, issues, tasks, locks, backups | `agt cleanup` (preview only until `--yes`; `--kind` limits it) |
| What the JSON of a command contains | `agt schema <cmd>` |
| Settings agt reads, and whether the config files are valid | `agt config show`, `agt config check` |

## Rules

- Waiting: use `agt wait` or `agt ci wait`, never a `sleep` loop; run long waits in the background.
- Tests and lint: wrap in `agt check run` so a repeat on an unchanged tree is skipped.
- Reviews and QA: local records need a git repo, not a forge. `publish` and `sync` post to the forge only where the repo's `push` setting is `manual` or `auto`.
- Merging: `agt pr merge` needs the `--sha` you checked and never deletes the branch. Git consent and merge steps: `shared/git-policy.md`, `shipit`, `land`.
- Destructive commands print a plan and change nothing until `--yes`: `cleanup`, `review delete`, `qa delete`, `review pass abort`, `review finding kill`, `issue delete`, `task delete`, `check clear`, `worktree delete`, `worktree trust remove`, `worktree backups delete`. Show the plan first.
- Exit codes: 0 ok, 1 negative result (CI needs action, secrets found, a failed `doctor` check), 2 usage, 3 timeout, 4 branch not pushed, 5 merge conflict, 6 runtime error.
- Procedures: reviews `review`; worktrees `worktree`; tickets and found issues `ticket`; pausing and resuming `session-resume`.
- More detail: the `agt` repo's `docs/reference.md` and `docs/getting-started.md`.
