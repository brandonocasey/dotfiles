## Claude Code

- Run waits (`agt wait --timeout <seconds> -- <check command>`, long sub-agent calls) and the long commands in **General** with `run_in_background: true`, writing a log file, then stop until the exit notification, which wakes you without Monitor. Keep short commands in the foreground. Use Monitor only to start a new event-stream command. End a turn on “I'll continue when X finishes” only when a Monitor or background task will wake you.
- View the lines you will change before editing, with any tool. Open the first file in each directory with the Read tool: only that loads a nested `AGENTS.md`. If Edit or Write says the file was not read, use the Read tool and retry. Use that tool also for skill files and for reads longer than the output limit. Read other ranges with `sed -n` or `rg`; the tool's line-numbered output costs more tokens.
- If a stop-hook objection repeats and needs my decision, reply with the decision needed and call no tools.
