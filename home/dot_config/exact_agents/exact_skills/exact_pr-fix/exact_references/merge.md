## Approve and merge

This needs `agt` 0.40.1 or newer ([agt.md](../../shared/agt.md)).

Let an enabled auto-merge complete. Merge manually only with `--merge`: when
auto-merge is off, or enabled but unable to complete. Before a manual merge, run a final read-only preflight at the recorded head SHA: open, not a
draft, mergeable, and passing every required check. Require approval only when
the repository requires it. Then use the configured merge method or the
repository default, passed as its method:
`agt pr merge N --sha HEAD_SHA --method <METHOD>`, where `METHOD` is
`merge`, `squash`, or `rebase`. It refuses a pull request that is not open or whose head
is not `HEAD_SHA`. Never use `--admin` or `--delete-branch`. Do not merge a pull request
that still has a review, required check, conflict, queue, policy, or
permission blocker.

On GitLab, run the same command; the project's merge method needs no flag, so pass
`--method squash` only when `squash_on_merge` is true in `glab mr view <iid> -F json`
(`agt pr view` does not print it; agt refuses `--method merge` then).
agt cannot rebase on a GitLab merge. For a selected rebase, run
`glab mr merge <iid> --auto-merge=false --rebase --sha <HEAD_SHA> --yes`
(`-R <group/project>` outside the checkout, `GITLAB_HOST=<host>` for a self-hosted GitLab),
then read the state back with `agt pr view <iid>`. Never omit `--rebase` there.

With `--approve`, approve a pull request only when approval is its last
blocker. Use the commands and limits in the merge reference's
[Approve](../../shipit/references/merge.md#approve) section. Then refresh it and
run the preflight. Report a policy error from the approve call as-is; do not
retry or bypass it.
