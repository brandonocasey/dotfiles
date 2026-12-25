## Claude Code

- Run waits (`agt wait --timeout <seconds> -- <check command>`, `agt ci wait`, `gh run watch`, long sub-agent calls) and commands likely to take over ~20s (test suites, builds, browser runs) with `run_in_background: true`, writing a log file, then stop until the exit notification. Keep short commands in the foreground. Never lead with `sleep`; a hook moves or blocks foreground polling and says why.
- Keep each Bash call's total output under 6,000 characters (`BASH_MAX_OUTPUT_LENGTH`); above that it is saved to a file and a second call must read it.
- View the lines you will change before editing, with any tool. Open the first file in each directory with the Read tool: only that loads a nested `AGENTS.md`. If Edit or Write says the file was not read, use the Read tool and retry. Use that tool also for skill files and for reads longer than the output limit. Read other ranges with `sed -n` or `rg`; the tool's line-numbered output costs more tokens.
- If a stop-hook objection repeats and needs my decision, reply with the decision needed and call no tools.
