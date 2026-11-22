---
name: ux-verify
description: "Verify user-facing output: CLI and service output, messages, errors, generated files, and UI changes, responsive layouts, themes, and interaction states in a browser."
---

Check the affected user journeys against the requested behavior. A user-facing
result is anything a person reads or acts on: UI, command output, help text,
prompts, logs meant for people, error messages, notifications, and generated
files or reports. Scale coverage to the change: a shared navigation change needs
more routes than a local label edit. Keep the existing design direction unless a
redesign is part of the task.

When resuming from a `session-resume` record, follow its **Reuse rules**; for UI
checks, also require the same browser, viewport, and theme.

## Check every user-facing output

Run the changed path with representative inputs, plus empty, long, invalid, and
error inputs. For each output the change touches, check:

- **Accuracy:** it states what actually happened, with correct names, counts,
  paths, and units. Compare it against the resulting state.
- **Clarity:** a user can tell what happened and what to do next. Errors name
  the cause and a fix, not only a code or stack trace.
- **Consistency:** wording, casing, and format match nearby output, and docs or
  help text match the behavior. Text comes from the locale catalog where the
  project has one, never hard-coded, and a message that quotes a label uses each
  locale's real label.
- **Format:** wrapping at narrow terminal widths, alignment, colors with and
  without a TTY (`NO_COLOR`), machine-readable output (JSON, exit status), and
  generated files that open in their target tool.

Run each output where the user meets it. For a terminal UI, status line,
prompt, or slash command, start the real interactive program in a detached
`tmux` session of its own (`tmux new-session -d -s <name> -x <cols> -y <rows>`),
never a pane of the user's session, at the user's width and theme. Type what
the user types, read the screen with `tmux capture-pane -p -e -t <name>`, and
end with `tmux kill-session -t <name>`, also on failure. Headless, piped, and print-mode runs skip
drawing, colors, widths, and link handling. Compare a row meant to match
built-in output character by character. For a chat app or other service, view
the result in the real client or read it back from the service (post only where
the task authorizes it), and check the service's documented limits, such as
label length or block count, for text you wrote. A fake harness proves only
your side. If you cannot reach the real surface, report `unverified: <surface>`
instead of claiming it works.

Quote the observed output in the evidence. When the change has no UI, stop here
and return the evidence.

## Choose the UI checks

Record the checkout or preview URL and the changed code revision. Read the
relevant components, styles, and existing browser tests. Select the viewports,
themes, and states affected by the change; avoid a full Cartesian product when
the same behavior can be checked with a smaller set.

When the request names a breakpoint or state, the change must affect only that
scope. Check one other breakpoint to prove that it did not change.

For a reported defect, first reproduce it at the user's viewport and theme.
Take a before screenshot. A phone screenshot from the user means a phone width.

Check each state the change affects, not only the main one: empty, loading,
error, paused, static, and populated, plus frames in the middle of an
animation. Follow `browser` **Screenshots**: check text, state, and layout in
the DOM first, capture screenshots only for visual judgments or requested
evidence (at most one per state; do not multiply states by viewports), save
them with `filePath`, and `Read` back only the ones you must judge by eye,
naming what you checked (legible, aligned, matching nearby UI and any user
reference). In the main session, delegate more than three visual checks to
`tester`. Screenshots show
appearance, so back layout claims with the measurements below. For responsive
changes, check narrow and wide layouts and sizes immediately around the actual
CSS breakpoints, with long content. Check every shipped locale at the narrowest
width (320 px unless the project sets one); translations run longer and clip.
Check light/dark themes and reduced motion when their styling or transitions
changed.

## Exercise the UI

Load the `browser` skill before browser MCP calls. Use a repository run/test skill when
available to start the app with its required headers and assets. Stop servers you start per [task-resources.md](../host-preflight/references/task-resources.md).

Name the observable that proves each claim: rendered frames, pixels, or a DOM
measure, not a proxy such as `currentTime`. Assert the preconditions first, such
as the state, viewport, and build. Run one control that must fail, such as the
old build or the unset flag, to show the check can detect the defect.

Inspect the rendered DOM before choosing selectors. Prefer roles and accessible
names. Wait for the state under test, such as a visible result or completed
download; do not use arbitrary sleeps or network-idle as proof that a page is
ready. Exercise the real control and assert the result.

For the affected controls, check clipping, unintended horizontal scrolling,
overlap, reachable actions, tab order, visible focus, and accessible names.
Check pointer and touch behavior when the interaction changes. Screenshots show
appearance; assertions and observed actions establish behavior. A resized
desktop window does not prove mobile keyboard or real Safari behavior. Record
those limits and use the `real-safari` skill when that specific check is needed.

Measure each layout claim with a DOM script, not only by eye. Examples: the
offset between two centers, the right edges of aligned items, equal heights,
`scrollWidth > clientWidth`, and a tap target of at least the project's target
size, or 44 px when the project sets none. Report the numbers. If no browser script is available, mark the measurement "unverified:".

Save representative screenshots with their viewport, theme, state, and revision.
Use the repository's output convention, or the task scratch directory for new
artifacts. Capture relevant console or network failures with the reproduction.

When the user reports no visible change, make sure that the URL serves the
current build. Compare a bundle hash or version string to the revision. If a
service worker or immutable cache serves old files, tell the user how to clear
site data.

## Return the evidence

Report the checked journey and states, concrete failures, screenshots,
measurements, and untested device or engine coverage. For a reported defect,
include before and after screenshots at the same viewport. Fix in-scope
defects and rerun the affected checks; a role that cannot edit files reports them instead.
Reuse results for unchanged code and inputs.

Return evidence to the requesting task or `review`. This skill checks the
implemented result; option galleries belong to [preview](../preview/SKILL.md),
and design direction to `frontend-design`.
