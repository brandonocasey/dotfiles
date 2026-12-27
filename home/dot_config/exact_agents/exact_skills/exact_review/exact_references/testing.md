## Testing

A documentation, Markdown, or comment-only change (no test files) spawns no
`tester`: the main session runs the repository's checks inline and records them.

Every other review tests the target while the reviewers read it. A fresh `tester`
sub-agent, started in the same turn as the reviewers, runs the repository's checks
and the manual and UX cases in one pass.
For those, the main session tests only in the inline fallback below; it records the
results with `agt qa`, as it records reviewer findings with `agt review`.

The tester always runs the automated checks. `--no-test` skips its manual and UX
cases, as does a change with no runnable behavior: text-only edits, or internal
refactors. State the skip reason in the report. `--test` forces the cases even
then.

Never run manual or UX cases twice on the same commits, just as reviews never
repeat. Before testing, run `agt qa list`. A commit counts as tested when a
passing case ran at it or at a later commit of the branch (the check's head, or
its `--env head=`). `agt qa status` marks a case stale once later commits change
the tree; that alone never untests earlier commits. Test only untested commits
and uncommitted work. Review and CI fix commits are new work: retest the cases
they affect (**Retest**).

A rebase rewrites commits. It is clean when
`git range-diff --creation-factor=100 <old-base>..<old-head> <new-base>..<new-head>`
shows no changed commit; then earlier results stay valid. Otherwise retest only
the cases the changed commits affect.

Retest already tested commits only when:

- a `high` severity bug survives verification: retest the cases it affects;
- the second cycle ([loop.md](loop.md)) retests as it says;
- the user asks to test again.

Automated checks are not limited by these rules.

Keep the review worktree until testing and authorized repairs are complete.
When resuming from a `session-resume` record, apply `session-resume`'s reuse rules.

## Stage order

1. **Start.** After setup, in one turn start one fresh `tester` with the prompt below
   on the whole target, or on only its untested part when earlier commits are already
   tested (see above), and the code reviewers per the spawn bullets of
   [SKILL.md](../SKILL.md) steps 0–2. In the first cycle, start the `writing-reviewer`
   in that turn too, unless [loop.md](loop.md)'s **Writing skip test** holds. When no tester runs, start the reviewers first and run the
   inline checks while they work. Never pass test results to reviewers.
2. **Verify.** Re-verify each failure as [delegation.md](delegation.md) re-verifies
   findings: read the cited log lines or evidence and the code they point to. Correct the
   tester's results file where a result is wrong. A failure the change did not cause gets
   the outcome `pre-existing`. Re-verify a review finding
   that hinges on a test only after the tester's results are recorded;
   [delegation.md](delegation.md) then says when a fresh tester runs that check.
3. **Record.** Record the results (**Record**).
4. **Fix.** Make no fix until the tester, the code reviewers, and the
   `writing-reviewer` of the pass have returned and the pass's findings are recorded
   (`pass end`, [store.md](store.md)): they read the same worktree, and findings
   anchor to the pinned head. Then, with fix authorization ([fix.md](fix.md)), fix
   verified failures the change caused together with the review findings, and leave
   them uncommitted. Report `pre-existing` ones; fix.md's **Scope** rule for them
   applies. Without authorization, report all of them beside the review findings.
5. **Retest.** Start a fresh `tester` on the uncommitted fixes only (**Retest**).
   Verify, record, and fix again. Stop after 3 retests, or sooner per
   [escalation.md](../../sub-agents/references/escalation.md), and report failures that
   remain. Then commit the fixes as fix.md's **4. Optional: --fix** section commits
   review fixes (its commit item, not its retest item).
6. **Fix check.** A fix for a test failure is code no reviewer has read. It starts a
   fix check as a fixed major finding does ([loop.md](loop.md) step 2).

If a tester stalls or returns nothing, start one fresh tester. If that fails too,
or no sub-agent is available, run [tester-steps.md](tester-steps.md) inline and report the tests as
not independent. If a tester's report comes without a valid results file, write the file from
the report.

After review fixes, retest before each fix check; the second cycle's retest starts
with its full review ([loop.md](loop.md)). Feed test failures into the same verification
pass; they never start another review cycle.

## Tester prompt

`agent-review-prompt` writes it from the setup result ([setup.md](setup.md) section 6):

```sh
agent-review-prompt test <scratch>/setup.json --risk <tier> --check '<command>' --expected - <<'EOF'
<the expected results from the request, acceptance criteria, design.md, or plan; never from the diff>
EOF
```

- `test` covers the whole change (step 1). `retest`, with `--since <last-tested-sha>`, covers only what changed since:
  uncommitted fixes, and commits such as a CI fix, a conflict merge, or a moved head. Use it also when earlier commits
  of the target are already tested.
- `--risk`: setup's `risk` tier.
- `--check`: one for each test, lint, and typecheck command from setup.
- `--rerun '<name>'`, with `retest`: one for each check and case that failed last time.
- `--skip-cases '<reason>'`: the tester runs no manual and UX cases.
- For a working-diff target, `--diff <new diff>`, and for its retest `--since <old diff>`.

The prompt names the file for the results. The `tester` role and tester-steps.md own the read-only limits, server and
browser cleanup, the `agt qa`/`agt review` ban, and the return format, so never restate them in `--expected`.

## Record

A tester returns the path of its results file and a report of it. [tester-steps.md](tester-steps.md)
**Return format** owns the format. Write results of your own in that format too. On an own MR/PR,
the names and the environment of the checks get posted: read them first.

1. Record the file as one QA run, with the review's store flag (`--target <key>`,
   `--range <range>`, or `--default-branch <ref>`; [store.md](store.md)). Without a review,
   leave the flag out: the target is then the current branch.

   ```sh
   agent-test-results record <results.json> --target <key> --round <n> \
     --model <model> --effort <effort> --harness <harness> --implementer <model> \
     --tokens <n> --duration-ms <n> --tool-uses <n>
   ```

   - `--round`: 1 for the first test, plus one per retest.
   - `--model`, `--effort`, `--harness`: of the agent that ran the tests.
   - `--implementer`: the review's value in every round, omitted when the review omits it
     ([store.md](store.md)).
   - `--tokens`, `--duration-ms`, `--tool-uses`: what the harness reports for the tester,
     omitted when it reports none.
   - `-C <dir>`: the checkout, when you are not in it. `-` in place of the file reads stdin.

   It records a `question` as `skipped`, and a `flaky` or `pre-existing` check as `fail`, with
   the word in the note. It prints the ID of each check that did not pass, and ends the run.
   A check replaces an earlier one with the same name. When it stops halfway, fix the cause
   and run it again.
2. One `agt qa comment --check <check-id> --type bug --severity <high|medium|low>
   --body <text>` per verified failure the change caused, posted as a review comment: add
   `--path <file> --line <n>` (and `--commit <tested-sha>`) when the failure points to
   a line, and put the possible fix in the body, as a suggestion block when it is a
   line change ([remote-comments.md](remote-comments.md)). Use the severity scale of
   [output.md](output.md); `--type question` for a behavior change the user must
   confirm. File each line of a failed `code-shape` check as its own
   `--type requirement` comment with no severity, whose body quotes the rule it breaks from
   [code-quality.md](../../code-standards/references/code-quality.md): **No duplication** for
   identical or similar code, the compound-condition rule for a complex boolean expression,
   and the function limits in **Readability** for the rest.
   File a `pre-existing` failure as `--type comment` with a body that starts
   `Pre-existing bug (<severity>):`, so it never blocks approval. The tester's
   identity comes from the check's run.
3. A retest that still fails, or a tester note on an open QA thread (another possible
   fix, a narrower cause), goes on that thread: `agt qa reply <thread-id> --body <text>`
   with the tester's `--model`, `--effort`, and `--harness`. Without them the reply
   posts as the user.
4. After stage 5 commits the fixes, resolve each QA thread whose check passed a
   retest: `agt review resolve <thread-id> --fixed <fix-sha>` with the main
   session's `--model`, `--effort`, and `--harness`. A failed retest of a committed
   fix: `agt review resolve <thread-id> --not-fixed "<reason>"` with the tester's
   flags. A working-diff target has no fix commit: leave its threads open and report
   them as fixed in the working tree.
5. **Approve.** After the last retest of the run's final head, run `agt qa status`;
   when `approvable` is true, run `agt qa approve` with the same target flag. It
   records the approval for the summary headline (`🧪 QA approved`) and sends no host
   approval. It refuses a dirty tree, a failing, blocked, or stale check, and an open
   bug, requirement, or question from a check: report its reason instead. A
   working-diff target is never QA approved.

On an own MR/PR, the review's `agt review publish` ([loop.md](loop.md)) posts the QA
comments, replies, and resolves with the review's, signed `🧪 agt QA · <check> · <model>`.

On a `--range` target, agt stamps every check at the end of the range, even after fix
commits. Keep the same target: the script adds the tested commit to each check as the
environment fact `head`, with `+uncommitted` for uncommitted fixes.

Report the outcomes from `agt qa list`, not from memory.

## Retest

A retest covers only what the fixes changed:

- the checks whose tests or lint targets cover the changed files, when the
  repository's runner can scope them; otherwise the full check;
- the manual and UX cases whose behavior the changed code affects;
- every check and case that failed last time.

Each retest starts a fresh tester. Never continue an earlier tester.

## Report

With `--fix`, the last retest gives step 4's `Checked:` line.
Repeat affected cases through a retest when a later CI fix or conflict resolution
changes their behavior.

Add test coverage to the report: checks and their results, journeys or commands,
revision, evidence, and untested paths. Keep the tester's results apart from
pending CI.
