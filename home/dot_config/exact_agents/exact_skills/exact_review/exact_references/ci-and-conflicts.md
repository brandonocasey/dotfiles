# CI failures and conflicts

Apply the repository's instructions and the review target's existing push rules.
Load `code-standards` before changes, `worktree` before branch work, and `commit`
before commits. Load `sub-agents` before CI monitoring or delegation.

## Inspect the target

Record the MR/PR URL, source repository, source branch, source SHA, target branch,
CI results, and mergeability. Use `gh` for GitHub, `glab` for GitLab, and `agt pr view`
/ `agt ci wait` for Forgejo or Gitea (on Forgejo/Gitea, report failed checks without
retrying or repairing). Keep self-hosted GitLab commands scoped to the parsed host.

Read the failed job's full log and the relevant workflow, code, and CI guidance.
Associate each result with the current source SHA or its tested merge commit.
Do not apply failures from an older source revision to the current one.
For GitHub, use `gh pr view`, `gh pr checks`, and `gh run view --log-failed`.
For GitLab, inspect the MR's head pipeline, jobs, and job traces through `glab`
or its API. Verify available commands with local help before using them.

Without `--fix` or own work under review's **Fix authorization**, inspect and
report only. Do not edit, update branches, push, or retry CI.

## Compare with the target branch

For each failed job, find the same job in the latest finished target-branch pipeline:

- GitHub: `gh run list --branch <target> --workflow <workflow> --limit 5`, then `gh run view <run-id>`.
- GitLab: `glab ci list --ref <target> --scope finished`, then
  `glab api "projects/<enc-path>/pipelines/<pipeline-id>/jobs"`.

Label each failure `also fails on <target>` or `new in this change`. Give both job URLs.
If the target branch has no run of that job, label the failure `new in this change`.
Retry or fix only `new in this change` failures. Report the others as target-branch failures.

## Repair CI

`--fix` includes the target's CI failures, even when no code-review finding survives.
Reproduce code failures locally when possible and fix their root cause.
Run affected checks and every repository-required check for the changed paths.

A proven runner or service failure permits one retry of the failed jobs per run.
Record the failure evidence and run URL before retrying.
Do not retry deterministic code failures or jobs that are already running.
If the retry fails again, diagnose it or report the concrete external blocker.
Missing credentials, secrets, permissions, or service access require the named
owner to act; do not bypass them.

For local targets, fix reproducible local check failures.
Inspect remote CI only when an associated MR/PR or pipeline is part of the target.
Do not create an MR/PR or push a local review without authorization.

## Resolve conflicts

Fetch the MR/PR's actual target branch from its base repository.
Use that branch, not an assumed default branch, as the conflict base.
Check the source SHA again before mutation. If it moved, fetch the new source
and reassess the diff, findings, and failed checks before continuing.

Resolve conflicts in the review worktree while preserving both sides' intended behavior.
Prefer merging the current target branch into the source branch.
This preserves published history and permits a normal source-branch push.
Do not use blanket `ours` or `theirs` resolutions.
Regenerate generated files with their owning tool after resolving source changes.
Retest the merged result per **Retest** in [testing.md](testing.md), including
affected manual and UX cases unless `--no-test` skipped them.

For an existing merge or rebase, resolve clear conflicts and continue that operation.
For local reviews, do not start a branch update without an explicit target or request.
If the intended result is ambiguous, name the conflicting paths and ask one question.
If repository rules require a rebase that rewrites published commits, get
authorization before rebasing or force-pushing. Report the blocker if unavailable.

### Rebase with full auto

With full auto (`--fix`, `--approve`, and `--merge` together, per
[approve-merge.md](approve-merge.md)), rebase instead of merging the target branch. Do it when the
source branch conflicts with the target, is behind it while the host or repository
requires an up-to-date or linear branch, or fails CI only because its base is old.
Ask nothing first. Full auto may rewrite any branch the review pushes to.

1. In the review worktree, commit pending fixes. Fetch the source branch and pin
   its SHA as `OBSERVED_SHA`.
2. Run `git merge-base --is-ancestor OBSERVED_SHA HEAD`. If it fails, someone
   pushed commits HEAD lacks: reconcile them and rerun affected checks first.
3. Follow **Rebase or update the branch** steps 2–6 in
   [branch-repair.md](../../pr-fix/references/branch-repair.md). Skip its step 2
   check that HEAD equals `OBSERVED_SHA`; step 2 here replaces it. Retest per
   **Retest** in [testing.md](testing.md) in place of its step 4. For a fork, push to
   the fork's URL instead of `origin`.

Before pushing, make sure the destination source branch still matches the
observed SHA. If it moved, reconcile its new commits and rerun affected checks.
Never force-push to overcome a non-fast-forward rejection; only the leased push
above may force.
Push to a fork per [fix.md](fix.md) MR/PR item 5; do not change remotes or Git settings.
This authorization does not include merging the MR/PR, approving reviews, bypassing
branch policy, publishing releases, or writing to production.

## Finish

After each repair push or CI retry, refresh the source SHA and status once.
Earlier check results do not establish success for a new source revision.
Continue fixing completed failures when the cause is actionable and authorized.
Report unresolved permissions, ambiguous conflicts, and other external blockers
with the exact evidence and next action.

Do not wait for pending CI unless the user asks. For requested monitoring, follow `sub-agents`; a watcher observes status only.
The main session owns fixes and checks new failures against the tracked SHA.
Report repairs, remaining blockers, pending checks, source SHA, and MR/PR or job links.
Finish worktree cleanup through the review skill.
