## 0. Detect context (always run first)

The `agt pr` commands here need `agt` 0.40.1 or newer ([agt.md](../../shared/agt.md)).

Establish the **Facts** of [git-flow.md](../../shared/git-flow.md) using these
remote target details:

- `HOST` — from `git remote get-url origin`: GitHub, GitLab (self-hosted too), Forgejo, or
  Gitea → `agt pr` (`list`, `view`, `create`, `update`; Forgejo and Gitea need a `tea` login,
  see [agt.md](../../shared/agt.md)); anything else → a matching CLI if
  installed, else the host's REST API with a token the user approves, else plain `git push`
  and use the create-MR/PR URL the remote prints on push.
- `TICKET` — issue/ticket key (e.g. `PUBS-1234`) from the branch name or unpushed commit
  subjects. Unset if none. Also read the repo's conventions for a rule that gives one kind
  of change its own ticket or project, such as a separate test-automation ticket for specs.
  If one applies to the diff and no commit subject or existing title carries that kind's key,
  find or create it with `ticket` before the commit gate (its step 4, without the MR/PR URL).
  Use that key alongside `TICKET` in new commits of that kind and in the title. Separately,
  when commits require a key and none is found, apply step 3's ticket rules (user said no
  ticket; dx, docs, or test-only skip unless the conventions require a ticket for them). If a
  ticket is due, create it before the commit gate: read `ticket`'s conventions, then follow
  its step 4 without the MR/PR URL. Step 3 then reuses that key.
- `REMOTE_DEFAULT` — resolve `origin` through **Remote default name** in
  [default-branch.md](../../shared/default-branch.md).
- `EXISTING` — find an open MR/PR for `BRANCH` before selecting its target
  (`agt pr list --branch <BRANCH>`, which lists open ones).
  Read its `base_branch`. A failed lookup does not establish that none exists.
- `TARGET` — the user's explicit target, otherwise `EXISTING`'s base, otherwise
  the verified parent branch for dependent work, otherwise `REMOTE_DEFAULT`.
  For dependent work, read [dependent-branches.md](../../shared/dependent-branches.md).
  Preserve an existing base unless the user requests a different one. Fetch and pin
  `<TARGET>` per [default-branch.md](../../shared/default-branch.md) **Fetch and
  pin**, and record the pinned commit as `COMMIT_BASE`.

If `BRANCH` equals `REMOTE_DEFAULT` or `TARGET`, read
[default-branch-recovery.md](default-branch-recovery.md) before proceeding.

When `.gitmodules` exists, also read [submodules.md](../../shared/submodules.md) and
establish its **Facts** (`SUB_CHANGED`, `SUB_OWNED`, `SUB_BRANCH`, `SUB_TARGET`).
