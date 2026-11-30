# Shared git flow — facts, commit gate, rules

Shared by `land` and `shipit`; not a skill.

## Facts

Establish these first; refresh any fact after an action that changes it:

```sh
git rev-parse --abbrev-ref HEAD                         # current branch
git rev-parse --path-format=absolute --git-dir --git-common-dir  # the two differ → linked worktree
git worktree list --porcelain                           # paths + which branch is where
git status --short --ignore-submodules=none             # dirty? (flag defeats diff.ignoreSubmodules)
```

- `BRANCH` — current branch. `HEAD` here means a detached checkout (for example a review
  worktree): stop and ask which branch to use.
- `TARGET` — for `land`, resolve **Local target name** in
  [default-branch.md](default-branch.md); it never fetches. For `shipit`, use
  the remote target from its setup step; no matching local branch is required.
- `COMMIT_BASE` — `TARGET` for `land`; the fetched target commit ID for `shipit`.
  Use this revision for the commit report below.
- `IN_WORKTREE` — true if this checkout is a linked worktree (git-dir ≠ git-common-dir).
  Compare absolute paths: from a subdirectory of the main checkout, plain
  `--git-common-dir` prints a relative path that never equals `--git-dir`.
- `MAIN_WT` — filesystem path of the worktree that has `TARGET` checked out (from
  `git worktree list`). Unset if `TARGET` is not checked out anywhere.
- `TARGET_DIRTY` — true when the worktree holding `TARGET` has uncommitted changes (staged,
  unstaged, or untracked — check with
  `git -C <MAIN_WT> status --short --ignore-submodules=none`).

## Commit gate

Commit only authorized task work. Before invoking `commit`, identify unrelated
staged, unstaged, and untracked changes. Preserve them. If they block the gate,
ask how to handle them. Never commit, stash, or discard them to clear the gate.
Skip committing when the tree is clean.

- Load [commit](../commit/SKILL.md) through the harness's skill tool or read its
  file directly, and follow it for the diff, the split, staging, the message, amend or
  new, and hook failures. Defer to a project-level `commit` skill/command if one exists.
- Repeat for the authorized chunks, then check the gate below.

**Gate.** The tree must be fully committed before anything moves (rebase, merge, push, worktree removal). Re-run
`git status --short --ignore-submodules=none`. If it prints anything, stop and
ask what to do.

After all chunks: show `git log --oneline <COMMIT_BASE>..HEAD` so the user sees what is about to
move.

## Required checks

After the last commit, before pushing or landing, run the
checks the repository requires on the committed `HEAD` with a clean tree: those
its agent instructions, CONTRIBUTING, and hook configs name, plus the lint,
format, type, and unused-code jobs its CI runs that run locally in a few
minutes. A pass before a later commit, amend, or rebase, or on a tree with
uncommitted files, does not count; the reuse rule in **Manual check** covers
manual evidence only. Check each commit subject in `<COMMIT_BASE>..HEAD` and the
branch name against the repository's documented convention (type, scope, ticket
key, length), and run its commit or title lint script when it has one. Fix
failures per `commit` and rerun. Add the commands to the `Checked:` line below.

## Manual check

Before pushing or landing, verify the commits in
`<COMMIT_BASE>..HEAD`, including commits this run created. Follow AGENTS.md's
manual-check rule; refactors also need passing relevant tests. For behavior
changes, use the repository's documented harness. For test changes, run the
changed tests and inspect their results. Classify configuration by its effect.
Reuse evidence while its code, inputs, and environment remain unchanged; a clean
rebase, with no conflicts or edits, keeps it valid. Never manually test commits
a review's tester or an earlier check already tested; test only untested
commits, with the exceptions in `review/references/testing.md`. Record
`Checked: <checks> -> <result>`, and record each manual case in `agt qa` per
that file's **Record**, so a later review's tester skips those commits. Do not
push or land when required verification is missing.

## Shared rules

- Resolve rebase and merge conflicts per [git-policy.md](git-policy.md). Never
  `rebase --skip` past a conflict.
- Stop and ask on any unexpected worktree state or other ambiguity; never hide a problem to
  keep the workflow moving.
