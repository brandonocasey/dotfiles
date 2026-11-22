# Remote review setup

Remote fetch — GitLab:

```sh
glab mr view <iid> --repo <project-path>    # title, description, state, branches
glab mr diff <iid> --repo <project-path>
glab api --paginate "projects/<url-encoded-project-path>/merge_requests/<iid>/notes?per_page=100"  # discussion: main session only, never reviewers
```

Remote fetch — GitHub:

```sh
gh pr view <n> --repo <owner>/<repo>              # title, description, state, branches
gh pr diff <n> --repo <owner>/<repo>
gh pr view <n> --repo <owner>/<repo> --comments   # discussion: main session only, never reviewers
gh api --paginate repos/<owner>/<repo>/pulls/<n>/comments
```

The API command includes inline review comments. Reviewers never run the discussion
commands, so earlier reviews cannot steer them. The main session matches findings
to threads per [output.md](output.md).

Remote fetch — Forgejo or Gitea:

```sh
agt pr view <n>                 # title, description, state, branches (needs agt 0.37.0 + tea login)
fj -H <host> pr view <id>       # read-only fallback when fj is installed
fj -H <host> pr view <id> diff
fj -H <host> pr view <id> comments  # discussion: main session only, never reviewers
```

`fj` only reads. Fixes, threads, publishing, and merging go through `agt` with a `tea` login
([store.md](store.md), [approve-merge.md](approve-merge.md)).

## Source checkout

- **Remote target**: check out the source branch in a worktree per the `worktree` skill —
  never the main checkout. The repo may not be the current working directory: locate the
  project's main checkout (the `worktree` skill's `<main-checkout>`) and fetch there,
  because `FETCH_HEAD` belongs to the checkout that fetched.

  ```sh
  git -C <main-checkout> fetch origin <source-branch>          # GitLab, or same-repo GitHub PR
  # GitHub fork: fetch origin pull/<n>/head
  # GitLab fork: fetch origin refs/merge-requests/<iid>/head
  ```

  Pin the fetched commit and verify it matches the review's head SHA.
  Inspect `git -C <main-checkout> worktree list --porcelain` and the intended
  `<main-checkout>/.worktrees/review-<number>` path before adding anything.
  Prefer a compatible earlier-pass checkout, existing source-branch worktree, or
  matching named review worktree, including one retained by another session.
  Reused checkouts must not be the main checkout itself and must match the pinned head.

  A stale detached review worktree may move with
  `git -C <wt> switch --detach <head-sha>` only when clean and not in use.
  Never reset local changes or move an existing source branch to match the pin.
  If a matching checkout or path is dirty, locked, occupied, or incompatible,
  leave it untouched. Prefer the stable name below when its path is available;
  otherwise choose an unused name.

  Run it from `<main-checkout>`. It runs the repository's worktree hooks and,
  with `--prepare`, installs dependencies. It reuses a clean detached checkout
  already at `<head-sha>` and refuses one on a branch or at another commit.

  ```sh
  agt worktree create review-<number> --detach <head-sha> --prepare
  ```

  Report whether the checkout was created or reused (`reused` in its JSON).

## Linked MRs/PRs

When the request or the MR/PR description names a companion or linked MR/PR, review it in
the same run. Do not ask first. Report each one separately.
