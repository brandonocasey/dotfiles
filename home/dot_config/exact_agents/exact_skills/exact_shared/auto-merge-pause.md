# Pause auto-merge while working on an MR/PR

Applies when a task will push to the branch of an MR/PR that has auto-merge on,
in any workflow: `shipit`, `pr-fix`, review `--fix`, or CI repairs. Otherwise CI can
merge a head that is still being changed, reviewed, or repaired.

These steps need `agt` 0.40.1 or newer ([agt.md](agt.md)).

## Pause

Pause when work on the MR/PR starts, before editing. Read its state again right
before each push, and pause again if auto-merge was turned back on.
Cover every MR/PR the push updates, including submodule MRs/PRs.

## Queued MR/PR

First, check whether the MR/PR is in a merge queue or merge train:
`agt pr view <number>`. A non-null `queue` means queued (the GitHub merge
queue entry state or the GitLab merge train state).

If it is queued, skip the steps below, leave it untouched, and never push to its
branch. Start a new branch from its source head per
[dependent-branches.md](dependent-branches.md), keeping the ticket key in the
name. Cherry-pick any task commits already made on the queued branch; leave the
originals and report them. Ship the new branch as a new MR/PR. This covers
`shipit`, review `--fix`, and CI repairs; `pr-fix` waits on a queued PR.

## Pause steps

1. Record the merge method from the same `agt pr view <number>` output:
   `auto_merge` and `auto_merge_method` (`merge`, `squash`, or `rebase`).
   `auto_merge` `off` means there is nothing to pause; `unknown` (Forgejo, Gitea)
   means run step 2 anyway.
2. Disable it: `agt pr auto-merge off <number>`. It refuses a queued MR/PR, keeps
   the method it disables, and fails when auto-merge is still on afterwards.
   Pass the MR/PR URL instead of the number when its repository is not this
   checkout's `origin`, such as a submodule's. agt takes the forge and host from
   the remote or the URL.
3. Read the state back: `pr.auto_merge` in its output is `off`. On Forgejo or
   Gitea `auto_merge` reads `unknown`; report the pause as unverified.

If it cannot be disabled, report why and push only after the user agrees.

## Restore

Re-enable it once the work's pushes are complete: in `shipit`, per its
[finish-scope.md](../shipit/references/finish-scope.md); otherwise right after the push. Use the
head last pushed (`git ls-remote origin refs/heads/<BRANCH>`; `shipit` records it as
`HEAD_SHA`): `agt pr auto-merge on <number> --sha <HEAD_SHA>`. It refuses a changed head
and re-enables the method it recorded at the pause. When it merges at once because
the checks already passed, its output says `merged`; report that. When it finds no
recorded pause, enable it with the method recorded in step 1 and the commands in
shipit's [merge.md](../shipit/references/merge.md) **Enable auto-merge**. Read the state
back (`pr.auto_merge` in the output) and report it. Restoring needs no new merge
consent; it returns the user's setting.

Leave it off when the work stops unfinished: a blocking finding, a failed
repair, a rejected push, or the user's stop. Then report that auto-merge is
paused, with its method and the restore command
(`agt pr auto-merge on <number>`). In a
`session-resume` record, put the pause and method in `next_step` as plain text.
