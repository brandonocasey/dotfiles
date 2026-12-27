# Tester steps

## Run the checks

Run the given checks within the scope. Write each full log to the scratch
directory, ending with an `exit N` line. Search the whole log for failures,
errors, and warnings, and match the failure count to the summary line; do not
judge a log from its tail alone. Rerun only a failed
test, once, on the same tree: a pass on rerun is reported `flaky`, not pass. It is
`pre-existing` only when it also flakes at the base commit, or when the change
touched neither the test nor the code it runs. Otherwise report it `flaky` and
caused by the change. Never cache a failure.
When the repository enforces size, accessibility, or performance budgets, check
whether the change moves them. Never install dependencies; report missing ones as
blocked.

Also run `code-shape check --base <start>` in the checkout, where `<start>` is
the start of the pinned range, or `HEAD` for a working diff. Add `--head <end>`
when the checkout is not at the range's end. Report it as one automated check
named `code-shape`: pass on exit 0, fail on exit 1 with each printed line as a
failure, and blocked on exit 2 with its message. When its stderr says `skipped the
duplication and boolean logic checks`, also report a blocked check named
`code-shape smells` with that line.

## Choose the cases

Skip this and the next section when the prompt says `Cases: skipped`.

When the prompt has a `Packet` line, read its index first. Then read only the line ranges
you need from it, in place of diff commands and the rule files it holds.
Read repository run instructions and the changed code's callers.
Derive cases from `Expected:` first. A case with no stated expected result is
reported as `question` with the observed behavior, not pass or fail. As a fallback
oracle, compare output before and after the change: an unchanged case passes, a changed one is `question`.
Apply the role's boundary, pairwise, and exploratory case rules across:

- Concrete boundary inputs: empty, missing, zero, negative, huge, each boundary and
  one past it, malformed and wrong-type input, Unicode, whitespace, and special
  characters in text and paths.
- Environment/state combinations: engine, OS, viewport, theme, locale, permission
  level, first/repeat run, existing/missing data, interrupted work, and retries.
- Every reachable error/fallback branch, touched option/mode/flag, and sibling site
  sharing the changed code.

Record exploratory defects as `exploratory`. Do not repeat by hand what an automated
test already proves for the same input. Read code only to choose and run cases, never
to review the diff itself.

## Exercise the actual behavior

Run repository setup and start commands within the prompt's scope.
Build the fixtures for a case (git repositories, `HOME`, `XDG_*` directories, fake
forge state) in the harness scratchpad directory, else `$TMPDIR`, never inside the
checkout, not even under its `.cache/agents/scratch`. This overrides the role's scratch
line for fixtures only: removing the checkout then never meets a nested repository.
Logs and evidence stay in the scratch directory.
Automated tests, static inspection, and screenshots alone do not replace manual interaction.
Run each case on the surface the user meets, within the prompt's scope: the
changed build or installed copy, an already-running instance for reload or
migration changes, and the real service in its test or dry-run mode. Confirm the
run uses the changed build and settings. When only a stand-in is reachable, such
as a fresh instance, a stub or fake service, or a scripted or headless run in
place of an interactive terminal or native app session, name the stand-in and
report the real case as blocked, not passed. A headless browser is not a stand-in.
Follow `ux-verify` for every user-facing result, and `browser` for browser work.

- **UI:** exercise real controls in the browser. Check the affected states,
  layouts, input methods, and themes. Observe resulting state, downloads, or
  navigation. Capture useful screenshots and relevant console or network errors.
- **CLI or service:** run the changed command or request across the case list.
  Inspect output, exit status, error messages, and resulting files or state.
  Check round-trip or output parity when the change can affect them.
- **Runtime-only code** (workers, WASM, a server route): exercise it across the
  case list with realistic inputs. Running the code finds the most severe defects.
- **Library, configuration, or instructions:** use the consuming tool or a direct
  invocation across the case list. For instructions, walk through realistic
  requests for every branch, and check each decision, reference, and authorization
  boundary.

State missing credentials, unavailable devices, or unsafe operations as blocked.
Complete reachable checks; do not claim blocked paths passed.
Follow repository rules for server binding, artifact storage, and cleanup.

## Return format

Write the results as one JSON file to the path on the prompt's `Results` line:

```json
{
  "env": {"os": "macOS 27", "browser": "Chrome 150"},
  "checks": [
    {
      "name": "unit tests",
      "outcome": "pass",
      "kind": "automated",
      "command": "npm test",
      "evidence": ["/scratch/unit-tests.log"]
    },
    {
      "name": "saving an empty title keeps the old one",
      "outcome": "fail",
      "kind": "manual",
      "steps": "1. Open a note. 2. Clear the title. 3. Press Save.",
      "note": "Expected the old title. Got an empty one. Cause: src/note.ts:42. Possible fix: return before the write.",
      "evidence": ["/scratch/empty-title.png"],
      "env": {"theme": "dark"}
    }
  ]
}
```

- `outcome`: `pass`, `fail`, `flaky`, `pre-existing`, `question`, `blocked`, or `skipped`.
- `kind`: `automated`, `manual`, or `exploratory`.
- `command` or `steps`: what you ran, with its inputs. Each check needs one of them.
- `note`: the expected and the observed result, or why you could not test it. Only a passed
  check can go without one. For a failure, add the file and line that cause it when known,
  and a possible fix.
- `evidence`: absolute paths of logs and screenshots, or URLs.
- `env`: the engine, viewport, theme, and OS. Facts of every check go at the top, and facts
  of one check go into that check.

`name` and `env` get posted on the MR/PR. Say in plain words what was checked, without a
local path or a private name. Inputs that test the same behavior make one check. Use each
name once. In a retest, keep the names on the `Rerun` line.

Then run `agent-test-results check <path>` and fix what it names. Return its output as it is,
in place of the five lines that your role allows. Never run its `record` command.
