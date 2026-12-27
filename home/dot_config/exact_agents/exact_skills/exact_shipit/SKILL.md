---
name: shipit
description: "Commit, push, and open/update PRs/MRs with Git authorization; auto-merge per AGENTS.md, merge by hand only when requested. Local merge: land. CI fixes on existing PRs/MRs: pr-fix."
---

Ship the current branch: push it, open or update the MR/PR, and report. When
the argument names a local branch, run every step from that branch's worktree.
Create one with the `worktree` skill if none exists. Other argument text is a
task to finish first.
Parse `--approve`, `--merge`, and `--auto` as options, not branch or task names.
With `--auto` from the user, run `review-auto --ship` with the other arguments
instead of these steps: read and follow [review-auto](../review-auto/SKILL.md),
since that skill is user-invocable only. `/shipit --auto` is the user's explicit
review-auto request. When review-auto runs shipit, it passes no `--auto`.
With several branch names or `all`, ship each branch in turn, a parent before
its dependent children. For `all`, list the branches that have a `.worktrees/`
worktree with a clean tree and commits ahead of `TARGET`, excluding worktrees
another task uses. Show each with its ahead count and ask once before the first
push. For branches that depend on each other, follow **Chains of dependent
MRs/PRs** in [dependent-branches.md](../shared/dependent-branches.md).
Ordinary shipping ends after the push, MR/PR update, any triggered review with its fix push, and [finish-scope.md](references/finish-scope.md)'s auto-merge and merge wait steps.
When a rebase of more than about 5 commits conflicts on a lockfile, read
[lockfile-rebase.md](references/lockfile-rebase.md).
With `--approve` or `--merge`, read [merge.md](references/merge.md) before
mutations to check platform support and scope. Approval and merge run after the
review's fix loop (step 4).

When a `session-resume` record exists for the task, read it before the context
check and apply `session-resume`'s reuse rules.

Start only with push authorization under [git-policy.md](../shared/git-policy.md). Without it,
ask one question and stop. With it, run every step yourself. Never tell the
user to type `/shipit`.

## 0. Detect context (always run first)

Read [context.md](references/context.md) and [git-flow.md](../shared/git-flow.md)
in one parallel batch (plus [default-branch.md](../shared/default-branch.md) and
[git-policy.md](../shared/git-policy.md) if not already loaded).
When `EXISTING` has auto-merge on and this run will push, pause it now per
[auto-merge-pause.md](../shared/auto-merge-pause.md).

## 1. Commit gate

Run **Commit gate**, **Required checks**, and **Manual check** from `shared/git-flow.md`.
They own task scope, the clean-tree check, checks, and the commit report against `COMMIT_BASE`. With a changed
submodule, run the **Commit gate** in `shared/submodules.md` first; it gates the
submodule and the gitlink bump before the superproject.

## 2. Push

Immediately before any push, refresh `BRANCH` and resolve the live
`REMOTE_DEFAULT` again. Stop if `BRANCH` equals it or `TARGET`.
Recheck that auto-merge is paused on `EXISTING` and any submodule MR/PR per
[auto-merge-pause.md](../shared/auto-merge-pause.md). If `EXISTING` is queued,
follow its **Queued MR/PR** rule, then rerun step 0 on the new branch.
If auto-merge cannot be disabled and the user agrees to push, review before the push; that is the hand-off review, so skip the after-push review.

- First push, or new commits on an already-pushed branch: `git push -u origin <BRANCH>`.
- Branch exists on the remote but histories diverged (rebase/amend since last push):
  `git push --force-with-lease --force-if-includes origin <BRANCH>`.
  If rejected, reconcile remote changes and rerun affected checks; never drop either safeguard.
  Never plain `--force`; never any force on
  `TARGET` or `REMOTE_DEFAULT`; never push either from this skill.
- With a changed owned submodule, follow **Ship** in
  [submodules.md](../shared/submodules.md) first; it owns the submodule push and
  the superproject's `--recurse-submodules=check` push.
- Check that the push landed (`git status -sb` shows no ahead-count) and say so.
- Record `HEAD_SHA` from `git ls-remote origin refs/heads/<BRANCH>`. Record it
  again after each later push. Step 6 and `merge.md` use it.

## 3. Open or update the MR/PR

- Refresh `EXISTING` before creation. Update it instead of creating a duplicate
  (GitHub: `gh pr create|edit`; GitLab: `glab mr create|update`; Forgejo/Gitea: `agt pr create|edit` with `agt` 0.50.1+ and `tea` login).
  If its base changed during this run, reread it before deciding the target.
- **Title**: the repo's commit/MR convention — read the repo's AGENTS.md / CLAUDE.md /
  CONTRIBUTING for it. For conventional titles, choose the type with the `commit` skill's
  **Choosing the type** procedure; a squash merge makes the title the commit. Include `TICKET` when set. If the repo requires a ticket and there is
  none, never invent a key:
  - The user asked for a ticket: run [ticket](../ticket/SKILL.md) and use its key.
  - The user said no ticket: ship without one.
  - Otherwise run `ticket` to find or create one; it picks the project.
    Skip the ticket for dx, docs, or test-only changes unless the repo's conventions require one for them. Ask once only when two candidate tickets match.
- **Description**: follow the repository template when present. Otherwise:
  - Use a few sentences on why and the resulting behavior, then as few bullets as
    cover behavior changes, risks, and how it was verified.
  - Attach UI evidence for UI changes unless text or the diff suffices.
  - Include the forge's closing keyword (`Closes #…` / `Fixes #…`) for any issue the MR/PR resolves so it closes automatically on merge; handle superseded MRs/PRs per [git-policy.md](../shared/git-policy.md).
  - No checklists.
- Write the title and description per [public-writing.md](../shared/public-writing.md).
- Use the recorded `TARGET`. Leave draft state alone unless asked.
- When `TICKET` is set, move it to the open-MR/PR status per [ticket](../ticket/SKILL.md) step 6.

## 4. Finish the requested scope

Before finishing the requested shipping scope: [finish-scope.md](references/finish-scope.md).

## 5. Clean up

When the task started servers, browsers, devices, or files outside scratch, follow
[task-resources.md](../host-preflight/references/task-resources.md),
except keep a running CI watch or merge wait from step 4. Once the MR/PR has merged or
closed, always remove the worktree and its local branch per the `worktree`
skill's **Remove** section, without asking. If `IN_WORKTREE` is false, leave the
main checkout and its branch in place. Report retained paths and reasons.

## 6. Report

Before reporting shipping results: [report.md](references/report.md).

## Hard rules

- Never merge, approve, close, or mark ready unless the user asks (except closing a superseded MR/PR per [git-policy.md](../shared/git-policy.md)).
- Create or transition tickets only through `ticket`, per step 3. Reuse keys you find.
  Transitions move `TICKET` forward only.
- Everything in **Shared rules** of `shared/git-flow.md`.
