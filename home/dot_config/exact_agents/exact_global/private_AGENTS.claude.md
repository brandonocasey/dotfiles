## Claude Code

- Waiting (Claude Code's hook moves most foreground waits to the background, but a call that starts with `sleep N`, N >= 25, is rejected before the hook runs, so never lead with `sleep`):
  - `sleep` of 20s+, a loop that sleeps, `sleep N; cat log`, `agt wait --timeout <seconds> -- <check command>`, `agt ci wait`, `gh run watch`, or a long sub-agent call in the foreground → run it in the background (`run_in_background: true`; jobs write a log file), then stop until its exit notification.
  - Commands likely to take over ~20s (test suites, builds, browser runs) start in the background; short commands stay foreground.
- Keep each Bash call's total output under 6,000 characters (`BASH_MAX_OUTPUT_LENGTH`); above that it is saved to a file and a second call must read it.
- Read a file you will edit with the file-read tool first; Edit and Write reject files seen only through Bash. Use that tool also for skill files and for reads longer than the output limit. Read other ranges with `sed -n` or `rg`; the tool's line-numbered output costs more tokens.
- If a stop-hook objection repeats and needs my decision, reply with the decision needed and call no tools.
