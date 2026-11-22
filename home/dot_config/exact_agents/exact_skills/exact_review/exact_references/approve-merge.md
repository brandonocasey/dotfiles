## 7. Optional: --approve, --auto-merge, --merge

Each flag is the user's request to approve or merge the reviewed MR/PR
([git-policy.md](../../shared/git-policy.md)). Local targets: report `Merge: not run (local target)`.

- `--approve`: record an approval of the reviewed head, shown in the summary
  headline; a formal host approval only when the user asks for one (step 4).
- `--auto-merge`: enable auto-merge, read the state back, and stop.
- `--merge`: enable auto-merge, then watch until merged or blocked.

`--auto-merge` and `--merge` never imply approval. Combine them with `--approve` for that.

**Full auto** means `--fix`, `--approve`, and `--merge` together, by flag or in the
user's words; `review-auto` adds all three. It requests a formal approval (step 4),
confirms every risk tier (step 2), and authorizes **Rebase with full auto** in
[ci-and-conflicts.md](ci-and-conflicts.md).

A fix pushed to the MR/PR, `--approve`, `--auto-merge`, or `--merge` is also the
user's request to mark a draft MR/PR ready. This overrides the `ship` rule that
leaves drafts alone. A fix run with no flag runs only steps 1–3 here.

Run this step last: after step 5's fix loop when `--fix` applies, otherwise after step 3.

1. **Gate**: run only when no `bug`, `requirement`, or `question` finding remains
   unfixed: count those open findings with `agt review status` or `list --open`
   on the review's store target ([store.md](store.md)), after `sync`. Otherwise skip every flag, leave draft state
   alone, and name the blocking findings.
2. **Head**: refresh the source SHA. If it moved since the review or fix push,
   review the changed commits through steps 0–2 and recheck affected findings.
   Retest the changed commits per **Retest** in [testing.md](testing.md), then repeat
   the gate above.
   Use only that verified SHA as `HEAD_SHA`.
   **Risk**: when the risk tier is `high`, show the tier and its reason and ask the
   user to confirm approval and merge at `HEAD_SHA`, even when a flag requested them.
   A new head needs a new confirmation. With full auto, skip this question: the
   request is the confirmation.
3. **Ready**: if the MR/PR is a draft, mark it ready and read the state back.
   - GitHub: `gh pr ready <number>`; check `gh pr view <number> --json isDraft`.
   - GitLab: `glab mr update <iid> --ready`; check `draft` in `glab mr view <iid> -F json`.
   - Forgejo or Gitea: `agt pr update <number> --draft=false`; check `draft` in `agt pr view <number>`.
   - Outside the checkout, add `-R` as in [merge.md](../../ship/references/merge.md). If it stays a draft, skip
     steps 5–6 and report it as a blocker.
4. **Approve** (`--approve`): run `agt review publish --approve` on the review's store
   target, which records the approval at `HEAD_SHA` and posts no comment; the summary
   headline shows `🔍 approved`. Only when
   the user asks for a formal approval, or with full auto, use `publish --approve --formal`; it also submits the
   host's approval. GitHub does not let you approve your own PR, so there it posts a
   `COMMENT` review with the approval text and `skipped` lists `<id>/formal`; report
   `approved (comment review; GitHub blocks self-approval)`. When GitLab will not let you
   approve, `posted` shows the approve `error` with `"fallback": "comment"`, and a comment
   carries the approval text; report `approved (comment; GitLab refused: <error>)`. On
   another author's MR/PR, publish with `--approve --not-own`, after a `--dry-run` with the
   same flags. Approve whether or not the user or this session wrote the code. When `skipped` lists the approval itself (head moved, open findings) or
   `posted` shows an approve `error` without that fallback, report that instead of approved.
   When the output has `kept_local`, posting is off: the approval is recorded only in the
   local store. Report `approved locally (posting off)`; never post it with `gh` or `glab`.
   To retry a failed formal approval once, run `publish --approve --formal` again.
   An approval without `--formal` does not satisfy required approvals; when the MR/PR needs one for
   `--auto-merge` or `--merge`, report that blocker.
   **Blocked approval.** Does not block merge: when the approval cannot be recorded
   (a permission or classifier denial such as self-approval, a host refusal, or any error),
   report it as `approval blocked: <reason>`, never retry or work around it, and continue to
   step 5 when `--auto-merge` or `--merge` was requested. The step 1 gate and the step 2 risk
   confirmation still apply. Skip steps 5–6 only when merging is itself impossible: the host
   requires an approval (merge state `BLOCKED` on a review requirement), or any other merge.md
   blocker holds. List each PR that merged without approval in the `Merge:` line.
5. **Auto-merge** (`--auto-merge` or `--merge`): follow merge.md **Inspect** and
   **Enable auto-merge** with `HEAD_SHA`.
6. **Watch** (`--merge` only): follow merge.md **Watch**. Move the ticket only when
   it belongs to this task or the user asked.
7. **Local cleanup** (`--merge` only, after a confirmed merge): remove every local
   remnant of the MR/PR per the `worktree` skill's **Remove** and
   `host-preflight/references/task-resources.md`, from `<main-checkout>`.
   - Remove the review worktree and any other clean worktree on the source branch,
     including one that existed before this review. Run `agt worktree remove <path>` (the
     plan, no `--yes`) first. Keep a locked worktree, one whose plan's `snapshot_files` is
     above 0 (dirty work), and one agt refuses, and report it.
   - Delete the local source branch per **Remove after push**. If the remote branch
     is gone and `branch -d` refuses the squash-merged tip, run
     `git branch -D <branch>` only when the local tip equals the merged MR/PR's
     recorded head SHA. Otherwise keep it and report both IDs.
   - Run `git -C <main-checkout> fetch --prune origin`, then `git -C <main-checkout> worktree prune`.

End the report with one line:
`Merge: marked ready; approved <sha> (summary|formal); auto-merge enabled; merged <sha>; cleaned <paths and branch>`
(only the parts that ran), or `Merge: not run (<reason>)`. Name any retained remnant
and its reason.
