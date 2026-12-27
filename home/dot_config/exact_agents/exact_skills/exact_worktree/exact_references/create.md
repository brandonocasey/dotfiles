## Create

Use `agt` 0.50.1 or newer; [agt.md](../../shared/agt.md) installs it. When agt is still missing
or older after that install step, skip agt.md's stop-and-report and use **Without agt** below.
`<main-checkout>` is the first `worktree` entry of `git worktree list --porcelain`. If this task already changed
files there, read [recover-main-checkout.md](recover-main-checkout.md) before you move them.

For a separate task that depends on an unmerged MR/PR, first read
[dependent-branches.md](../../shared/dependent-branches.md). Use its parent base
(`--from <parent-commit>`) and record the child target and task boundary.
For a branch that exists only on origin, pass no `--from`; agt checks it out as a local
tracking branch. For an independent new branch, pass no `--from`: agt starts it at the newest
default base (remote defaults and the local default branch, compared by ancestry). When the JSON
reports `base.diverged` (candidates that disagree), report the candidates to the user.

agt then fast-forwards the local default branch and reports `local_default`. For `updated`,
report one line: the branch and how many commits it moved. Report each `warnings` entry in the
final report as `⚠ <warning>`, with `behind` and any `retry` command. When the JSON has no
`warnings` field, agt predates this step: after a new branch without `--from`, fast-forward per
[ff-local-target.md](../../shared/ff-local-target.md) instead.

```sh
agt worktree create <branch> [--from <commit-ish>] [--prepare] [--background]
```

It prints JSON with the worktree `path`. Work in that path for the whole task. Check the JSON:
a remote branch shows `tracking: origin/<branch>`. A `base` field means agt made a new branch;
when a remote branch was expected, remove what agt made (`agt worktree delete <path> --yes`,
then delete the branch) and report. `branch -d` fails when local main is behind the base. Check
that the branch tip still equals the commit agt reported as `base`, then run
`git -C <main-checkout> branch -D <branch>`; if the tip moved, keep the branch and report it. For `reused: true` on an expected
remote branch, check that `git -C <path> rev-parse --abbrev-ref @{u}` prints `origin/<branch>`.

- It creates `<main-checkout>/.worktrees/<branch>`, even when the session starts
  in a subdirectory or in another worktree. A worktree nested in another is
  deleted with it, because ignored files never block removal. Do not pass
  `--path` to change this, except when the main checkout is bare (`bare` in
  `git worktree list --porcelain`): then ask where to create the worktree.
- For an existing branch it reuses the worktree that has it checked out
  (`reused: true`). A branch that exists only on origin gets a local branch tracking `origin/<branch>`.
  Otherwise it adds a worktree without moving the branch.
- `.worktrees/` is ignored through the global excludes file
  (`~/.config/git/ignore`), so it needs no per-repo `.gitignore` entry.
- When `.gitmodules` exists it runs `git submodule update --init --recursive`.
  This leaves submodules on detached HEADs. Before a submodule commit, create
  a branch there: `git -C <sub-path> switch -c <branch>`. This gives the commit
  a pushable ref and prevents the next update from orphaning it.
- `--prepare` runs `agt worktree prepare`; for a dev-server port run `agt worktree port`.
  Add `--prepare` only when [prepare.md](prepare.md) says setup is needed; it also owns
  `--background` and the repository's `create` hooks.

Repository `worktree add` examples do not override this location or base.
Follow a repository location only when it is stated as a requirement.

### Without agt

Use the same path. Keep any parent base from a dependent branch; otherwise pick the base per
**Newest default base** in [default-branch.md](../../shared/default-branch.md). In order:

1. A worktree that already has the branch (`git -C <main-checkout> worktree list --porcelain`): reuse it.
2. A local branch: `git -C <main-checkout> worktree add <path> <branch>`.
3. When `origin` exists, `git -C <main-checkout> ls-remote --exit-code origin "refs/heads/${B}"`.
   Exit 0: run `git -C <main-checkout> fetch origin "+refs/heads/${B}:refs/remotes/origin/${B}"`,
   then `git -C <main-checkout> worktree add --track -b <branch> <path> "origin/${B}"`. Any exit
   other than 0 or 2 is a blocker; report it.
4. Otherwise a new branch: `git -C <main-checkout> worktree add <path> -b <branch> <base-commit>`.

Run `git submodule update --init --recursive` in it when `.gitmodules` exists. For setup, run the
repository's documented setup, else the install for each lockfile that [prepare.md](prepare.md)
lists, in the background with a log. agt's `[worktree.hooks]` do not run; report that to the user.
Never remove this worktree without agt: there is no backup, so report it as kept.
