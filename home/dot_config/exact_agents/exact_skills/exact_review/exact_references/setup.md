# Review setup

The main session prepares one review pass itself with `agt`, `git`, and `gh`/`glab`
commands; no sub-agent. Read file paths, metadata, and CI status only, never the
changed code or diff content; when these cannot show a change's class, such as
comment-only, use the higher risk tier. Edit no tracked files. The repository's AGENTS.md or
CLAUDE.md override this file, such as a ban on worktrees (then use the current
checkout). When a step needs judgement this file does not settle, decide it and list
each choice in the report.

Input: the target as the user gave it, the task scratch directory, any
review worktree from an earlier pass, and the skip check, on or off. With several targets, set up one at a time:
parallel fetches share `FETCH_HEAD`.

## 1. Pin the target

One command pins the target and reads its store target, earlier reviews, CI, and MR/PR facts. It
posts nothing and leaves branches and files alone. It needs [agt](../../shared/agt.md) 0.52.0 or newer.
Run it bare, never filtered, in the review worktree of an earlier pass, else in any checkout of the
target's repository:

```sh
agt review setup <target> --packet-dir <scratch> --skip-reviewed
```

- `<target>` is the MR/PR URL, branch, commit, or range. Leave it out when the user named none: it
  is then the work tree when that is dirty, else the current branch.
- Drop `--skip-reviewed` when the skip check is off.
- For a self-hosted GitLab, prefix it with `GITLAB_HOST=<host>`.

Read its JSON result:

- `outcome`: on `empty`, report `empty` and stop. On `skip`, report `skip` with
  `reviews.reviews_at_head` and `reviews.runs`, and stop. This is the only skip test: never skip
  from memory of an earlier review.
- `range` is the pin, `<base>..<head>`. A null `head` is the work tree; also save its diff
  (`git diff HEAD` plus untracked files) to the scratch directory.
- `store.flags` go on every later `agt review` and `agt qa` command ([store.md](store.md)). Run those
  commands in a checkout of the head: elsewhere they use the local branch, which can be old. Without
  flags, it must be a checkout of the branch itself. Uncommitted work on a detached `HEAD` cannot be
  recorded; make a branch first.
- `target.kind` is `pull` when you named a branch whose head is the head of your own open MR/PR.
  Report that MR/PR as the target, so fixes push and comments land on it.
- `writing_prs`: report each as `writing MR/PR`. Only the `writing-reviewer` prompt names it, so its
  title and description get checked. Later setups of the same run keep the first setup's value.
- `unknown` lists each fact it could not read, with the reason. Read that fact by hand with `git`,
  `gh`, or `glab`, or report it as unknown. Never take its empty field as "none". Leave `issues` when
  no tracker was synced.

It does not take these targets. Pin them by hand:

- **Branch X against Y** (a base the user gave): `git merge-base <Y> <X>` to the head of X. Use
  `--default-branch <Y>` as the store flag, and run `agt review status --default-branch <Y>`. The
  target then remembers Y, so later passes can run `agt review setup <X>`.
- **A range plus the working tree, or a range-diff**: pin it as given and save a combined diff.
- **An MR/PR on another forge**: per [remote-target.md](remote-target.md), with the store flag
  `--range <pin>`.

Name every saved diff `diff-<short-hash>.diff`, so passes never overwrite each other.

## 2. Checkout

- Working diff, commit, range, or other explicit target: the earlier worktree when the
  prompt gives one, else the current checkout.
- MR/PR or branch: `worktree` in the result names a linked checkout at the head. Prefer it, so the
  local branch keeps the fixes. When it is null, use **Source checkout** in
  [remote-target.md](remote-target.md) for an MR/PR. For a branch that is checked out nowhere, run
  `agt worktree create <branch> --prepare`; otherwise create a detached review worktree at the
  pinned head without disturbing the branch's checkout.
- Before creating a review worktree, inspect `git worktree list --porcelain` and
  the intended path. Prefer a compatible existing checkout, including a named review
  worktree from another session; discovery never depends on an earlier-pass path.
  Preserve local changes and active work. Reuse is a preference, not a requirement;
  create another worktree when needed. Avoid extra names when safe reuse is possible.
- In a worktree you created, with `.gitmodules`, run
  `git -C <worktree> submodule update --init --recursive`.

## 3. Checks

- Take the test, lint, and typecheck commands from the repository's CI config or its
  documented scripts (package scripts, Makefile, justfile, CONTRIBUTING). If none are
  documented, fill the tester prompt's `Checks` with `none documented; choose relevant ones`
  and continue. Copy commands as written. When documented commands conflict, choose
  and list the choice.
- `agt worktree create --prepare` (also with `--detach`) installs dependencies in a new
  worktree. After a plain `git worktree add`, run `agt worktree prepare <worktree>` once. Reviewers and the tester never install there. In an existing checkout, install only when dependencies are
  missing. Build only when the commands need it.
- Run none of the commands. The tester runs them ([testing.md](testing.md)).

## 4. MR/PR facts

From the result, unless a line says otherwise:

- Platform. On a host that is not GitHub, GitLab, Forgejo, or Gitea, report `mutations unsupported`.
  Forgejo and Gitea need a `tea` login for the host (`agt doctor`); report its absence as the blocker.
- `ci.failed` and `ci.pending` list every job, required or not, for `ci.head`. Label each failed job
  per **Compare with the target branch** in [ci-and-conflicts.md](ci-and-conflicts.md), without
  reading logs or diagnosing. Report both job URLs, pending jobs as pending, and `pr.mergeable`.
- `issues`: report each key, title, and URL. For context, `agt issue show <key>` may add the first few
  lines of the body. Never sync a tracker for this.
- Companion or linked MRs/PRs named in the request or description, as URLs.
- `pr.own`, as `own: yes` or `own: no`.
- `pr.squash`, as `squash: yes|no|unknown`. On `unknown`, a repository rule that names the merge
  method decides it.
- `reviews`: `reviews_at_head`, `open_threads`, and `runs`. Report `prior reviews: 0` when none.

## 5. Risk tier

Set the tier from the pinned diff; the highest matching rule wins. When a path's role
is unclear, choose the higher tier.

- `high`: auth, permissions, payments, database migrations, secret handling, or a
  change to what CI or deploy config can access, publish, or deploy (permissions,
  secrets, release or deploy steps, production infra); or a path under a REVIEW.md
  `High risk:` glob. A dependency version bump or lockfile-only change, or a CI step
  change that touches none of those, is `medium`.
- `low`: only documentation, Markdown, comments, test files, or REVIEW.md `Low risk:`
  globs changed, in under 400 changed lines.
- `medium`: everything else.

Also report the changed-line count (`changed.lines`).

A REVIEW.md at the root or in a changed directory may list `High risk:`, `Low risk:`,
and `Skip:` path globs, and what counts as broken in that code.

## 6. Reviewer prompts

The packet holds the pinned diff, the whole changed functions, and the rule files. Its path is
`packet.path` in the result; never read the file yourself. For a pin made by hand, and for the delta
of a fix check, make one in the review worktree:

```sh
agt review packet <pinned range> --output <scratch>/packet-<short-hash>.md
```

For another explicit target, or when the packet is missing, drop the `Packet` line from the prompts;
report a failure in one line. `rules` in the result fills `Repository rules`, as paths in the worktree.

Fill this template. Fill the fields and add nothing else: no summary of the change,
focus areas, or earlier findings. `<target>` is the user's target verbatim, followed by
`(pinned <range or diff path>)`; an MR/PR target is its URL. Drop the `Linked issue`
line when there is none.

```text
Review <target> for verified defects.
Worktree: <path>
Packet: <packet path>
Steps: follow <absolute path of reviewer-steps.md>, steps 0-2.
Linked issue: <key, title, URL, and a few body lines>
Repository rules: <paths of AGENTS.md / CLAUDE.md / CONTRIBUTING.md / REVIEW.md at the root and in every changed directory>
```

Fill the `writing-reviewer` prompt the same way, with the same `<target>`, worktree,
and `Repository rules` fields. Drop the `MR/PR` line when step 1 reported no
`writing MR/PR`. Set `Scope: claims` when the review fixes ([loop.md](loop.md));
otherwise `Scope: all`.

```text
Review the writing of <target>.
Worktree: <path>
Steps: follow <absolute path of writing-steps.md>, steps 0-3.
Scope: <claims|all>
Squash: <yes|no|unknown>
MR/PR: <each `writing MR/PR` URL>
Repository rules: <paths of AGENTS.md / CLAUDE.md / CONTRIBUTING.md / REVIEW.md at the root and in every changed directory, and the MR/PR template path when one exists>
```

The `reviewer` role sets the severity scale, return format, and read-only limits;
[output.md](output.md) uses the scale. The main session converts
the returned prose to `pass end --findings` JSON per [store.md](store.md).

## Record

Keep for later steps and report in at most 15 lines: the pin, worktree path, whether you created or reused it, starting
SHA, the packet path, whether you installed dependencies, each check command, the store
target (`--target <key>` for an MR/PR, `--range <range>`, `--default-branch <ref>`, or
none), the MR/PR facts (with the linked issue and `squash:`), any `writing MR/PR`, `risk: <tier> (<rule or paths>)`, and `lines: <N>`.
Or report `empty` or the blocker, with any worktree you created.
