## 4. Finish the requested scope

- When [when-to-run.md](../../review/references/when-to-run.md) triggers a review
  after the push, start it at once as `review --fix` (what `review-fix` runs),
  pinned to `<COMMIT_BASE>..<HEAD_SHA>`. With `--approve` or `--merge`, always run it.
- Start the CI watch at the same time, per [ci-repair.md](ci-repair.md) **Watch
  CI after shipping**. Keep the worktree until monitoring and repairs finish.
- During review, hold commits and CI repairs. Without `--merge`, send the ship
  report after review even if CI is pending, and continue watching and repairing
  per [ci-repair.md](ci-repair.md) after that report. With `--merge`, run
  [merge.md](merge.md) before cleanup and report.
- After it ends, if the CI watch reported a failure, run its repair before applying
  any review fix; keep the tree clean until the repair commit passes its checks.
  Then commit verified review fixes.
  Push once per `shipit` step 2; shipit's push authorization covers it.
  Restart the CI watch at the new head. Count that push toward ci-repair.md's
  fix-push cap only when it carries a CI repair.
- The review's fix loop ([loop.md](../../review/references/loop.md)) decides when
  to re-check, while the new CI runs. Push each later fix pass the same way.
- After every review and fix push ends, and the loop's step 5 list is empty or
  the user's answer resolves or accepts every item, restore any paused auto-merge
  per [auto-merge-pause.md](../../shared/auto-merge-pause.md). In a `review-auto` run,
  leave it paused: review step 7 enables it.
- With `--approve`, `--merge`, or the standing auto-merge consent in
  [git-policy.md](../../shared/git-policy.md) (its exceptions apply; `review-auto` runs of
  this skill do not use it, because review step 7 owns their merge), under that same
  condition and with no blocking finding left, follow [merge.md](merge.md) at the last
  `HEAD_SHA` before cleanup: **Approve** only with `--approve`; **Inspect** and
  **Enable auto-merge** with `--merge` or that consent; **Watch** only with `--merge`.
- **Merge wait.** Without `--merge`, and except in a `review-auto` run, wait for the merge
  too when this run enabled, scheduled, or restored auto-merge, or when `agt pr show` prints
  `auto_merge` on or a non-null `queue`. Do not decide by `auto_merge` alone: a queued GitHub
  PR prints `off`, and Forgejo and Gitea print `unknown`. When it already merged, go straight
  to the after-merge steps below. Otherwise send the ship report first, and let the CI watch
  and its repairs finish. Once the required checks pass and no review or policy blocks the
  merge, run the `--merged` wait from pr-fix's [watch.md](../../pr-fix/references/watch.md) in
  the background, with every such MR/PR as a target: at most 4 waits of 15 minutes per run.
  Read state with `agt pr show <number>`; repairs follow [ci-repair.md](ci-repair.md) and its
  caps. After a merge, run the after-merge steps in [merge.md](merge.md) **Watch**, then
  `shipit` step 5, and report the merge and cleanup in one line. When it is blocked or still
  open after the last wait, report that and keep the worktree. Skip the wait when the user
  asks to stop watching.
