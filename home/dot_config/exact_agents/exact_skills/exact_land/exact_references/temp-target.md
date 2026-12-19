# Temporary target worktree

Read when `TARGET` is not checked out anywhere (`MAIN_WT` unset) at `SKILL.md`
step 4, and again at step 5 cleanup.

Create a temporary worktree for the existing target under `<main-checkout>`,
never nested in another worktree, and set `MAIN_WT` to its absolute path. Do not
switch the main checkout:

```sh
git -C <main-checkout> worktree add .worktrees/<unused-name> <TARGET>
git -C <MAIN_WT> merge --ff-only <BRANCH>
```

Record that this run created it. On failure, remove it as in **Removal** below
(run the plan first; keep it when dirty or refused) and report its path only
when kept.

## Removal (step 5)

After the merge and source cleanup, move to `<main-checkout>` and remove the
temporary worktree with `agt worktree delete <path> --yes` (agt 0.50.1 or newer) from a surviving checkout outside
that directory (the `worktree` skill's **Blocked removal** applies if it refuses). Do this even when
the source branch must stay checked out in `<main-checkout>`. Run the
plan first (`agt worktree delete <path>`, no `--yes`). If the plan's `snapshot_files` is above 0
(dirty work) or agt refuses, retain the tree and report its path. Never
remove a target worktree that existed before this run.
