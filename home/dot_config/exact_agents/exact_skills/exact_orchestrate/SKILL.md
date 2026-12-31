---
name: orchestrate
description: "Run implementations of 15+ files through one orchestrator sub-agent, or independent parts in parallel worktrees. Options build as needed, then: --build skips review, --review reviews, --ship ships and reviews, --land merges locally, --auto ships, reviews, and merges."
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

## Options (`--build`, `--review`, `--ship`, `--land`, `--auto`)

Parse these as options only when they are the first words of the arguments, before the
task text; the same words inside the task text are part of the task. They count only
when the user typed them in this session. Never add them yourself, and never pass them
to an `orchestrator` or any other agent: the main session runs the steps below.

**Build as needed.** With task text, first build whatever part of the task the branch
does not have yet, in the mode picked above. With no task text, or when the branch
already has all of it, skip the build and use the current branch's existing work.
When there is no work to review or ship either, say so and stop.

**No review.** `--build` alone or with only `--ship` means the user wants no review:
skip every `review-fix` step in the stages, in **Integrate**, and after inline work or
the push. Tests, checks, and QA still run. For a handoff, write "The user asked for no
review" in `request.md`. The report says `⚠ Not reviewed, as asked`. With `--review`,
`--land`, or `--auto`, `--build` changes nothing.

Then run the one row that applies, once, on the finished task branch: after
**Integrate** step 5 for parallel parts, after handoff.md's verify step for a handoff,
or after the inline work is committed.

| Options | Run |
| --- | --- |
| `--build` | Nothing more: commit the work and report. Push nothing. |
| `--build --ship` | [shipit](../shipit/SKILL.md) without its review. The flag is the push authorization it needs. Leave auto-merge off, since it needs a review first: never enable it, and do not restore one that was paused for the push; report that it is off. When a live auto-merge cannot be paused, do not push; ask. Never approve or merge. |
| `--review` | `review-fix`. Push nothing. |
| `--ship`, with or without `--review` | [shipit](../shipit/SKILL.md), which also reviews. The flag is the push authorization it needs. Never approve or merge by hand. |
| `--land`, with or without `--review` | `review-auto --land`: review and fix, then merge into the local default branch when no blocking finding remains. No MR/PR, no push. Read and follow [review-auto](../review-auto/SKILL.md); `/orchestrate --land` is the user's explicit request for it. |
| `--auto`, with or without `--review` or `--ship` | `review-auto --ship`: ship, review and fix, then approve and merge when no blocking finding remains. Read and follow [review-auto](../review-auto/SKILL.md), since that skill is user-invocable only; `/orchestrate --auto` is the user's explicit review-auto request, as `/shipit --auto` is. |

`--land` with `--ship` or `--auto` conflicts: ask which was meant before building.

With `--ship`, `--land`, or `--auto`, ship and land nothing, and say why, when a part is blocked or the
stages left an open question for the user: the task is not finished.

Each review skips the parts the `agt` store shows as done, per **Timing** in
[when-to-run.md](../review/references/when-to-run.md); `--auto` still runs its approve
and merge step, and `--land` its land step. When a run that opens or updates an MR/PR skips the review, no reviewer reads the MR/PR title and
description: reread them against [public-writing.md](../shared/public-writing.md) and
fix them, before the merge step with `--auto`. Then give the report of **Integrate**
step 6, or of the handoff, when one ran, with that of the skill in the row.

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
