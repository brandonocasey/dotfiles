## Claude Code

- Waiting (a hook moves most foreground waits to the background; still, never lead with `sleep`):
  - `sleep` of 20s+, a loop that sleeps, `sleep N; cat log`, `agt wait --timeout <seconds> -- <check command>`, `agt ci wait`, `gh run watch`, or a long sub-agent call in the foreground → run it in the background (`run_in_background: true`; jobs write a log file), then stop until its exit notification.
  - Commands likely to take over ~20s (test suites, builds, browser runs) start in the background; short commands stay foreground.
- Keep each Bash call's total output under 6,000 characters (`BASH_MAX_OUTPUT_LENGTH`); above that it is saved to a file and a second call must read it.
- View the lines you will change before editing, with any tool. Open the first file in each directory with the Read tool: only that loads a nested `AGENTS.md`. If Edit or Write says the file was not read, use the Read tool and retry. Use that tool also for skill files and for reads longer than the output limit. Read other ranges with `sed -n` or `rg`; the tool's line-numbered output costs more tokens.
- If a stop-hook objection repeats and needs my decision, reply with the decision needed and call no tools.
