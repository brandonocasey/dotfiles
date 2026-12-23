---
name: ticket
description: "Find, create, link, and update tracker tickets for MR/PR work; log pre-existing or found issues. For Jira fix versions, use jira-versions."
---

Arguments: `[<MR/PR url|number|branch>...] [to <version>] [none]`.
No MR/PR means the current branch's MR/PR.

The user's request is the approval for the ticket, MR/PR label, and title
writes. Do not ask per step. For several MRs/PRs, show the plan once and wait.
Push, merge, and approval keep their rules in
[git-policy.md](../shared/git-policy.md). Leave draft state alone unless asked.

## Read the conventions

Read them from the repository at run time: AGENTS.md, AGENTS_PROJECT.md,
CONTRIBUTING, README, and repo skill config files such as
`.claude/skills/*/config.md`. When those files name a shared config in another
checkout, read that file. Find these items:

- Tracker: Jira, or GitHub, GitLab, or Forgejo issues.
- Ticket-key regex and the project for new tickets.
- Status lifecycle: the status for an open and for a merged MR/PR.
- Version and release-label format.
- Rules that pick another project or no ticket, such as test-only changes.

Use only conventions that you found. When a needed item is missing, ask one
question. Never invent a key, project, status, or version.

## Tools

- Remote: `gh` for GitHub, `glab` for GitLab (`GITLAB_HOST` for self-hosted),
  `fj` or `tea` (or the Forgejo/Gitea REST API) for Forgejo and Gitea. Other platforms: unsupported; stop
  before any write.
- Run read-only tracker searches and lookups that take three or more turns through a `cheap` agent. Writes stay in the main session.
- GitHub, GitLab, Forgejo, and Gitea issues: `agt issue` (`0.18.0` or newer; `0.37.0` for Forgejo/Gitea with a `tea` login) when `agt --version`
  works and a tracker for the repo is in `$XDG_CONFIG_HOME/agt/config.toml`
  (`~/.config` when unset). See [agt.md](../shared/agt.md).
  - Do not install `agt` here. Without it, or without a matching tracker, use
    `gh`, `glab`, or `fj`/`tea`.
  - Reads use the local copy, synced first when it is stale (see
    [agt.md](../shared/agt.md)). Writes are queued and go out only on
    `agt issue push`, only for trackers whose `push` is `manual` or `auto`
    (the default is `off`).
  - Do not change `push` in the agt config.
  - Before any `agt issue sync --tracker <owner/repo>` (here and in step 2),
    run `agt issue list --tracker <owner/repo> --pending`: `sync` also pushes
    queued changes when the tracker's `push` is `manual` or `auto`. Stop and ask
    when anything besides this run's keys is pending. Run the sync before reads.
    On a sync error, stop, or read with `gh`, `glab`, or `fj`/`tea`. An empty `list` after a
    failed sync does not mean "no ticket".
  - The sync scope `involved` can miss issues. Read a key that is not in the
    local copy with `gh`, `glab`, or `fj`/`tea`.
- Jira: `jira-api` per the Setup in [jira-versions](../jira-versions/SKILL.md),
  which says where `JIRA_EMAIL` comes from. The Atlassian connectors are denied.
- Jira fix versions: use [jira-versions](../jira-versions/SKILL.md) for any
  fix-version work.

## Steps (per MR/PR)

1. Read the MR/PR: title, description, branch, author, state, labels, and changed files.
2. Find keys with the regex in the branch, title, and description. For GitHub,
   GitLab, Forgejo, and Gitea tickets, also run `agt issue sync --tracker <owner/repo>`, then
   `agt issue list --pr <url>` for the linked issues. Use the MR/PR URL, or add
   `--tracker <owner/repo>` to a number: a bare number matches that PR in every
   synced tracker. Skip this when `agt` or a tracker is missing. Jira keys do
   not use `agt`.
3. Pick the action:
   - The user said `none`: skip steps 4-8. Change nothing in the tracker or
     the MR/PR. Report it.
   - A key for the target project exists: reuse it. Create nothing.
   - A repo rule selects another project or no ticket: follow it.
   - Otherwise: create a ticket.
4. Create the ticket:
   - Check the issue types first (Jira: `jira-api GET '/issue/createmeta/<PROJECT_KEY>/issuetypes'`).
   - Pick the type from the commit type: `fix` is a bug; `feat` is a feature;
     other types are tasks. Use the names the tracker shows.
   - Summary and description: follow the repo's ticket rules, otherwise use
     **Ticket writing** below. Add the MR/PR URL.
   - Assign the MR/PR author. For Jira, use the `atlassian` account type.
     Find the accountId with `jira-api GET '/user/search?query=<url-encoded email or display name>'`: the author's commit email
     first, then the display name. On zero or several matches, leave the
     ticket unassigned and report it.
   - Never hand creation back to the user. Report a failed write with its error.
   - GitHub, GitLab, Forgejo, or Gitea ticket with a matching `agt` tracker: queue it with
     `agt issue create --tracker <owner/repo> --title <title> --body - --add-assignee <login>`,
     reading the body from stdin. Add `--add-label <label>` only for an existing tracker
     label that matches the type picked above. It prints a `local-` key.
   - Then run `agt issue link <key> --pr <url> --comment`.
   - Run `agt issue list --tracker <owner/repo> --pending`. Stop and ask when
     anything besides this run's keys is pending.
   - Run `agt issue push --tracker <owner/repo> --dry-run --full` (agt 0.51.0 or newer) and show it. Stop and
     ask when it touches other issues. `--dry-run` previews even when `push` is `off`.
   - Run `agt issue push --tracker <owner/repo>`. It sends every pending change
     on that tracker, so the pending check above is required.
   - When it errors with `has push off` or its output has `kept_local`, push is
     off and nothing was sent. The key stays `local-`. Report the queued issue,
     keep the key out of the MR/PR title, and do not use `gh`, `glab`, or `fj`/`tea`
     to bypass the setting.
   - Push exits 0 even with entries under `failed`, `deferred`, or `conflicts`.
     Treat any of them as a failed write and report it.
   - On success, the `local-` key becomes a number. Take `number` from the
     `sent` entry with kind create. Use `<owner/repo>#<number>` from then on.
     Never put a `local-` key in an MR/PR title.
   - Jira: create with `jira-api POST /issue '{"fields":{"project":{"key":"<PROJECT_KEY>"},"issuetype":{"id":"<id>"},"summary":"<title>","description":<ADF doc>,"assignee":{"id":"<accountId>"}}}'` (omit `assignee` when none matched). In step 5, link with `jira-api POST /issueLink '{"type":{"name":"Relates"},"inwardIssue":{"key":"<KEY>"},"outwardIssue":{"key":"<OTHER>"}}'`. In step 6, list transitions with `jira-api GET /issue/<KEY>/transitions` and move with `jira-api POST /issue/<KEY>/transitions '{"transition":{"id":"<id>"}}'`.
   - With no tracker, create the ticket with `gh`, `glab`, or `fj`/`tea`.
5. Link related keys from step 2 with the tracker's "relates" link.
   - On a GitHub, GitLab, Forgejo, or Gitea tracker, `agt issue link` is local only. It does not
     reach the host.
   - `agt issue link --pr <url> --comment` also queues a comment. Use it only for an MR/PR link.
   - For issue-to-issue links, name the related key in the ticket body or a
     comment. Queue it with `agt issue comment`, then push as in step 4.
   - Do not bypass a push-off setting with `gh`, `glab`, or `fj`/`tea`.
6. Move the status per the lifecycle. Never move a ticket backward.
   - For a GitHub, GitLab, Forgejo, or Gitea ticket with an `agt` tracker, close only when the
     lifecycle status is closed (the MR/PR is merged).
   - Queue it with `agt issue edit <key> --state closed` (add `--reason completed` on GitHub).
   - Then run the pending check, dry-run, and push as in step 4.
7. Set the version when the user gave one or an MR/PR label names one, and
   change the release label to match, per `jira-versions` (**Move a ticket or MR to a version**).
   "Add to" keeps existing versions. Moving a merged MR/PR's ticket follows `jira-versions` Rules.
8. Append ` [<KEY>]` to the MR/PR title in the repo's format, only when it is absent.
   Keep other keys and the `<type>(<scope>):` prefix.
9. Read the ticket and MR/PR again to check each field.

## Report

One line per MR/PR: MR/PR URL, key (new or reused) with its ticket URL,
related links, status, version, label, title.

## Log found issues

When work turns up an issue outside its task, log it: a pre-existing
review finding, a check failure the change did not cause, or a new problem.

- Queue it locally with
  `agt issue create --tracker <owner/repo> --title <title> --body -`.
  Put its `local-` key in the `Separately:` line or the report.
- Push it only after the user agrees, per step 4: pending check, dry-run, push.
- When the user declines, drop it with `agt issue delete <key> --yes` (agt 0.50.1 or newer).
  On an older agt, leave it queued and report its key.
- Without `agt` or a matching tracker, suggest `gh issue create`,
  `glab issue create`, or `tea issue create` / `fj` instead (step 4 names the tools).
- For a Jira project, suggest a Jira ticket per step 4 instead.
- Write the title and body per **Ticket writing**, with the evidence and `path:line`.

## Ticket writing

Use a short summary naming the outcome. Describe the problem, expected
result, acceptance check, and links in as few bullets as cover them.
Write the summary, body, and ticket comments per
[public-writing.md](../shared/public-writing.md). Follow repository templates.
