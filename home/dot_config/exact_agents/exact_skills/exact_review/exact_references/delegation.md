## Delegation

- Use one `reviewer` per target and pass. In Claude Code, follow the
  [review model rule](../../sub-agents/references/roles.md#claude-code-review-model).
  In Codex, follow the [reviewer role pin and overrides](../../sub-agents/references/roles.md#roles).
  Keep the selected model and effort for the pass.
- The `writing-reviewer` runs once per target in the first cycle's full review,
  started with the tester, and once more in loop.md's writing pass; neither runs when
  loop.md's **Writing skip test** holds. It is cheap
  (Haiku `xhigh`) and never sets the risk tier.

An external tool's findings go through the same re-verification.

Merge the code and writing findings and remove duplicates by file, line, and
failure scenario. Then re-verify each finding in the worktree before
showing or fixing anything: read the cited code, verify the failure scenario is reachable,
and kill anything that isn't concrete. Keep a finding the change did not introduce or
make reachable as `pre-existing` when it is in code the review read; kill other old-code
findings. Kill findings that restore behavior the user or repository rules
deliberately removed, and security findings on the false-alarm list in
[reviewer-steps.md](reviewer-steps.md) step 2. Keep `unverified` host-behavior questions. Re-verify a writing finding by rereading its
rule and quoted text and, for a false claim, the code; kill it when the text is not
the change's or the rewrite drops a fact. For `high` and
`medium` bugs, never kill a finding only because its trigger is rare; kill a `low` bug
or nit unless you are certain. A passing test that covers the exact scenario refutes a
finding. When a finding hinges on a test, `ux-verify` case, or benchmark, check
`agt qa list` first. When results are missing, start one fresh `tester` for
all of the pass's missing checks, as `--expected`, and record them per [testing.md](testing.md) **Record**. Run it yourself only
under testing.md's inline fallback.
The main session then runs steps 3–5 itself; output.md and loop.md own worktree removal. If a code reviewer
stalls or returns nothing, start one fresh reviewer, on another model when available, before
any fallback. If a reviewer could not access the target (missing auth, no checkout) or the
retry also fails, fall back to running the review inline and note that the reviewer is not
independent. If the `writing-reviewer` stalls or returns nothing, start one fresh one; if
that also fails, report `⚠ writing not reviewed` and review no writing inline.

