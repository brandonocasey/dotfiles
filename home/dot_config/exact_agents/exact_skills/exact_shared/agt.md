# agt availability

`agt` is the single CLI for the review store, QA records, tasks, session search, CI waiting and triage,
worktrees, cleanup, waiting, status, live agents, and issues (`agt review`, `agt qa`, `agt task`, `agt sessions`, `agt ci`,
`agt worktree`, `agt cleanup`, `agt wait`, `agt status`, `agt check` (`run|list|status|clear`), `agt ps`, `agt issue` (`close|reopen|delete`), `agt config` (`show|check`), `agt schema <cmd>`). Piped output is JSON. The skill that points here names
the minimum version.

From 0.13.0 it also covers PRs/MRs on GitHub and GitLab (`agt pr show|list|create|edit|close|reopen|comment|ready|merge|auto-merge`),
branch push and landing checks (`agt branch check [--checks pushed,landable]`), a secret scan that never prints
values (`agt secrets [PATH...] [--staged]`), a setup check (`agt doctor`; `--fix --yes` repairs it), and blocked-session
events (`agt ps --watch`: JSON lines `initial`, `change`, then `final` with `reason` `matched` or `timeout`). Each command's `--help` documents its JSON fields and exit codes: 0 ok, 1 negative result, 2 usage, 3 timeout, 4 branch not pushed, 5 merge conflict, 6 runtime error.
Destructive commands (`review delete`, `qa delete`, `review pass abort`, `review finding kill`, `issue delete`, `task delete`, `check clear`, `worktree delete`, `worktree trust remove`, `worktree backups delete`, `cleanup`) print a plan until `--yes`.

Run `agt --version` once per run. When it fails or prints an older version than the
stated minimum, run `mise install github:brandonocasey/agt` (it reads the
GitHub token of `gh`), then check `"$(mise which agt)" --version`:

- It prints the minimum or newer, but `agt --version` does not: the session's `PATH`
  predates the install. Call agt by the `mise which agt` path for the rest of the
  session; new sessions find it on `PATH`.
- It still prints an older version: this machine's mise config pins that version,
  because its dotfiles predate the new pin. Stop and report:
  `agt <minimum> missing: run chezmoi update, then mise install github:brandonocasey/agt, then start a new session`.
  When the pin in the chezmoi source (`dot_config/mise/config.toml`) is older than
  the minimum too, report instead that the pin needs a bump.
- Otherwise (the install fails, or no version prints): stop and report
  `agt <minimum> missing: run gh auth login, then mise install; Windows is not supported`.

A skill that works without `agt` says so and skips the install above. It uses its
own fallback instead.

From 0.37.0 it also covers Forgejo and Gitea (target keys `fg-<n>`): reviews, issues, `agt pr`,
`agt ci wait` (name the PR `#<n>[@SHA]`), and `agt branch check`, through a logged-in `tea`
(`tea login add`; `agt doctor` checks it). A Forgejo host cannot resolve threads, so a resolve stays
local until the host resolves it; `auto_merge` reads `unknown`; `agt ci failures` also lists failed checks on GitHub and Forgejo PRs (no verdicts there); verdicts and `--limit` stay GitLab only.

From 0.10.0, `agt issue` and `agt review` reads first sync from GitHub, GitLab, Forgejo, or Gitea (0.37.0+) when
the local copy is over 5 minutes old. When that sync fails, agt prints
`agt: sync skipped (<reason>); showing local data` on stderr. Treat that data as
possibly stale. After a failed sync, agt makes no forge call and prints nothing for the next
5 minutes, so a missing line does not prove the data is fresh. `--offline` skips the sync. Run an
explicit `sync` when a step needs fresh data or its errors.
