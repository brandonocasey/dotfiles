---
name: browser
description: "Before browser MCP automation or browser test runs: page checks, screenshots, DOM/network inspection, playback. Real Safari: real-safari."
---

Never bring a browser window to the front or steal focus, also in headed mode. Never play audible sound unless the
task checks the audio itself.

## Test runners

- Run every browser test runner headless: Playwright, wdio, Karma, Cypress, or any other.
- Before a run, check its config for headed defaults, such as `headless: false` or a headed browser list.
- Override them for that run with a CLI flag, an env switch, or a headless project.
- If none exists, use a scratch config that extends the repo config. Never edit tracked test config.
- Run headed only for the headed cases in [Pick the MCP](#pick-the-mcp).
- Sub-agents never start headed browsers or real Safari. They report headed-only checks to the main session.

## Pick the MCP

| Engine | Server | Default |
| --- | --- | --- |
| Chrome | `chrome-devtools` | enabled, headless |
| Chrome | `chrome-headed` | disabled |
| Firefox | `firefox-devtools`, `firefox-headed` | disabled |
| WebKit | `safari`, `safari-headed` | disabled |
| Real Safari | `safari-native` (macOS with `safaridriver --mcp` only) | disabled |

Enable one disabled server per session:

- Codex: `codex -c mcp_servers.<name>.enabled=true`, or the same setting in the repository's `.codex/config.toml`.
- Claude Code: `claude --mcp-config ~/.config/agents/mcp/<name>.json`. A running session cannot add a server, so ask the user to restart it that way.

Do not enable extra engines globally; each enabled server adds startup work to every session.

Use headed mode only for DRM, fullscreen, picture-in-picture, casting, autoplay policy, audio checks, a real user gesture,
or when the user asks to watch.
The `safari` MCP uses Playwright WebKit; it has no FairPlay DRM.
For real Safari or Safari-only bugs, follow `real-safari` for driver selection and approval before starting the visible browser.

Only `chrome-headed` starts muted (`--mute-audio`). Mute other headed pages before playback.
For audio issues, where sound is allowed, read [audible-playback.md](references/audible-playback.md).

## Repeated checks

Each MCP call costs a model turn. Before you run the same Chrome check a second time in a task (the same steps or page
script, for another viewport, state, build, or retest), save it as one headless Playwright script and run that instead.
Stay on the MCP to explore, for one-off looks, for Firefox, WebKit, and Safari checks, and for the headed cases in
[Pick the MCP](#pick-the-mcp).

- Save it in the task's scratch directory. Take the URL as an argument, so retests and other agents can reuse it, and
  put its path in your report. Add it to the repository's tests only when the task calls for a test.
- Cover every viewport and state in one run. Print one `ok` or `FAIL` line per case, and exit 1 on any failure. Run the
  control that must fail (**Proof**) through the same script.
- Use the repository's own Playwright. Run from the package that declares it, and load `chromium` with
  `createRequire(process.cwd() + '/')('<package>')`, where `<package>` is the declared `@playwright/test` or
  `playwright`.
- Launch `chromium` with `headless: true`, `args: ['--mute-audio']`, and `executablePath: process.env.CHROME_BIN || undefined`.
  Keep pages open until the last case: with `CHROME_BIN`, closing the only page quits the browser.
- When the repository has no Playwright, install nothing. Put the steps and assertions of each case in one
  `evaluate_script` call.

## Hangs

A `chrome-devtools` call that times out has hung the page for about 3 minutes;
retrying on that page hangs again.

- After the first `timed out` error, close that page and continue on a `new_page`.
- In `emulate`, omit `networkConditions` unless the check needs throttling. It is the call that hangs most.

## Proof

Prove claims by frames, pixels, or DOM state, not `currentTime`, per `ux-verify` **Exercise the UI** (preconditions, a control that must fail).

## Screenshots

Every image stays in context and is re-read on each later turn. Tool names
below are `chrome-devtools`; use the matching tool on other engines.

- Check text, state, and layout with `take_snapshot` or `evaluate_script` first.
- Take a screenshot only for a visual judgment the DOM cannot give, or for evidence the user or an MR/PR needs.
- Save evidence screenshots with `filePath`. Do not `Read` them back unless you must judge them by eye.
- Browser MCPs write only inside allowed roots. In Claude Code, that is the session's project root: in a repo, save under `<worktree>/.cache/agents/scratch/<task>/`, never `~/.cache`. Codex offers no roots: save `chrome-devtools` and Firefox screenshots under `${TMPDIR:-/tmp}`, and `safari` or `safari-headed` ones under `~/.cache/agents/playwright-mcp`.
- Capture an element by `uid` or the viewport. Use `fullPage`, without `uid`, only when the check needs the whole page.
- In the main session, delegate more than three visual checks to the `tester` sub-agent. It returns findings and file paths, not images.

Clean up per [task-resources.md](../host-preflight/references/task-resources.md), on every exit path including failure.
