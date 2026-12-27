---
name: orchestrate
description: "Run implementations of 15+ files through one orchestrator sub-agent, or independent parts in parallel worktrees."
---

Finish any required `design` step (including approval) before starting implementation or handoff. Do implementation work inline by default. Pick the first mode that applies:

1. **Parallel parts**, when the user asks for them.
2. **Handoff** (Claude Code only), for an implementation that will change 15 or
   more files: one `orchestrator` agent in this session runs it per
   [handoff.md](references/handoff.md).
3. **Parallel parts**, when the task divides into independent parts that each
   need substantial reading or editing on their own (broad multi-file
   migrations, repetitive edits across many files). Untested against inline:
   each part re-pays the shared context and gets its own tester and reviewer.
4. **Inline** otherwise, including small or sequential tasks and parts that
   share most of their context.

## Ship (`--ship --auto`)

Parse `--ship` and `--auto` as options only when they are the first words of the
arguments, before the task text; the same words inside the task text are part of the
task. Only with both, typed by the user in this session, ship the finished task branch once: after **Integrate**
step 5 for parallel parts, after handoff.md's verify step for a handoff, or after the
inline work is committed. Run `review-auto --ship` on that branch: read and follow
[review-auto](../review-auto/SKILL.md), since that skill is user-invocable only.
`/orchestrate --ship --auto` is the user's explicit review-auto request, as
`/shipit --auto` is. It pushes and opens the MR/PR, then approves and merges it when no
blocking finding remains. Never add the flags yourself, and never pass them to an
`orchestrator` or any other agent. Ship nothing, and say why, when a part is blocked or
the stages left an open question for the user: the task is not finished. With one flag
alone, ask which was meant and ship nothing.

The stages already reviewed and tested the work. review-auto's review skips each part
the `agt` store shows as done, per **Timing** in
[when-to-run.md](../review/references/when-to-run.md), and still runs its approve and
merge step. When it skips the review, no reviewer reads the MR/PR title and
description: reread them against [public-writing.md](../shared/public-writing.md) and
fix them before the merge step. Then give the report of **Integrate** step 6, or of the handoff, with
review-auto's.

## Parallel parts

The main session runs every stage; no agent orchestrates another. Spawn per
`sub-agents`. Each part moves through its stages on its own timeline: start a
part's next stage as soon as its current one returns, without waiting for the
other parts.

### Setup

1. Write the plan to a file, per the long-output rule in
   [writing-details.md](../shared/writing-details.md): parts, non-overlapping
   owned files, acceptance criteria, and scoped checks for each part.
   Use at most 4 parts; merge the smallest parts when the plan has more.
2. Pick one base commit. Create one worktree per part yourself, per
   `worktree/SKILL.md`: `agt worktree create <task>-<n> --from <base> --prepare --background` (agt 0.50.1 or newer).
   Collect each with `agt worktree prepare --wait <worktree>`, in the background, before spawning into it.
   If prepare fails or times out (exit 6 or 3), do not spawn into that part; report the worktree and its prepare log as blocked.

### Stages (per part, in its own worktree)

1. **Implement.** A background `worker` given its worktree path, owned files,
   and scoped checks. It writes `<scratch>/<task>/part-<n>/decisions.md` per
   `sub-agents`.
2. **Verify.** Check the diff covers the assignment and touches only owned
   files, the scoped checks pass, and `decisions.md` exists. Commit in the
   part's worktree.
3. **QA.** A fresh `tester` on the part's worktree, given the part's acceptance
   criteria as `--expected` (`review` [testing.md](../review/references/testing.md) **Tester prompt**); record cases with `agt qa`.
4. **QA fixes.** A `worker` per **Prompt caching** in `sub-agents`, with
   `decisions.md`. Stop after 2 rounds, or sooner per
   [escalation.md](../sub-agents/references/escalation.md), and report the part blocked. Leave a blocked part out of
   Integrate and keep its worktree for the user.
5. **Review.** Run `review-fix` on the part's branch against `<base>`; delegate
   its fixes as in stage 4.

### Integrate (once all parts finish)

1. Merge the part branches into the task branch, per the Git policy's conflict
   rules.
2. Run the repository's required pre-commit checks and a fresh `tester` on the
   merged result, focused on behavior that spans parts. Fix as in stage 4.
3. Run `review-fix` on the merge resolutions and integration fixes only; each
   part's own commits were already reviewed.
4. **Docs.** Only when user-facing behavior, CLI, config, setup, or a public API
   changed: a fresh `worker` following `write-docs`, given the diff and every
   `decisions.md`. Run `write-docs`'s reader pass yourself on any pages it lists
   and send findings back to the docs worker. Then `review-fix` on the docs commits.
5. Remove the merged parts' worktrees per `worktree/SKILL.md`. Keep each blocked
   part's.
6. **Report.** Per part and for the integration: commits, checks, the
   `review-fix` result with its reviewed head, every open question, and each
   blocked part with its worktree path.
