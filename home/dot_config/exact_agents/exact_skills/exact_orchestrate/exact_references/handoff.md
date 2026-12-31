# Handoff to an `orchestrator` agent

## Handoff (main session)

Skip this section when you are the `orchestrator` role: run the stages below.

1. Finish any required `design` approval first. Create a fresh directory with `mktemp -d <scratch>/handoff-XXXXXX` and use its printed path as `<dir>` below. Write the full request, constraints, consents, and any `design.md` path to `<dir>/request.md`. Record the starting commit (`git rev-parse HEAD`) as `<start>`.
2. Start one `orchestrator` agent in the background with the sub-agent tool, on its role pins. Its prompt holds only the path `<dir>/request.md`, the worktree path, and `<start>`. It is the one role that may spawn agents; it starts the `worker`, `tester`, and reviewers itself, in this session, so their work shows in the agent list. Never start a headless session (`claude -p`) for a handoff. When this session is itself headless (`printenv CLAUDE_CODE_ENTRYPOINT` prints a value that starts with `sdk-`), hand off only when `CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS` is `0`; otherwise use `orchestrate`'s **Inline** mode, because print mode stops background agents 10 minutes after the main session's last turn.
3. Wait for its report.
4. Verify: if the agent failed, was stopped, or returned no report, inspect `git status` and `git log --oneline <start>..HEAD`, and report the failure and any partial work instead of proceeding. If its report ends with `HANDOFF: <file>` (a job of its own ran past 10 minutes), follow the `HANDOFF` rule in `sub-agents` **Prompt caching**: wait for the job, then start a fresh `orchestrator` from that file, and verify its report instead. Otherwise run the checks, read `git diff --stat` and its report, and confirm the orchestrator's `review-fix` covers the change: `agt review status --range <start>..HEAD` reports `reviewed: true` and an empty `unreviewed_commits`. The range catches commits that another session already pushed to the default branch. Run another review only when it does not or your checks fail. When `request.md` says the user asked for no review, skip the review check and run no review. Report its picks and open questions to the user; do not send them to `consult` again.
5. Only with an option from the user: follow **Options** in [SKILL.md](../SKILL.md). The main session runs it; `request.md` never carries the flags.

## Stages (orchestrator)

When the request says the user asked for no review, skip stage 4 and the `review-fix` in
stage 5, and report `⚠ Not reviewed, as asked` in place of the review results.

Test runs: skip the baseline run of the repository's full test suite. Between a
stage's steps (a worker's steps, each fix), run only the tests that cover the
changed files. Run the full suite once per stage, at its end; a run by that
stage's `tester` or `review-fix` is that run.

1. **Implement.** One `worker` on its sonnet pin, given any `design.md` path from
   the request. It writes `decisions.md` per `sub-agents`. Check and commit.
2. **QA.** A fresh `tester` on the committed work, given the acceptance criteria
   as `--expected` (`review` [testing.md](../../review/references/testing.md) **Tester prompt**); record cases with `agt qa`.
3. **QA fixes.** Per **Prompt caching** in `sub-agents`, with `decisions.md`.
   Stop after 2 rounds, or sooner per `sub-agents`
   [escalation.md](../../sub-agents/references/escalation.md), and report.
4. **Review.** Run `review-fix` and follow every step: its tester, its reviewer,
   and its `agt review` records through `agt review run end`. The main session
   reviews again when the store shows no review. Delegate its fixes as in stage 3.
5. **Docs.** Only when user-facing behavior, CLI, config, setup, or a public API
   changed: a fresh `worker` following `write-docs`, given the diff and
   `decisions.md`. Run `write-docs`'s reader pass yourself on any pages it lists
   and send findings back to the docs worker. Then `review-fix` on the docs commits, as
   in stage 4.
6. **Report.** Final report: commits, checks, the `review-fix` result with its
   reviewed head, the `reviewed` and `unreviewed_commits` fields of
   `agt review status`, each pick `consult` made, and every open question it left
   undecided or a skill held for the user.
