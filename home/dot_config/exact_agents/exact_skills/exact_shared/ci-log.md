# Read a failed job's log

Search the log instead of printing it. This needs `agt` 0.53.0 or newer ([agt.md](agt.md)). When that
version cannot be installed, use `gh run view RUN_ID --log-failed` or `glab ci trace JOB_ID` with capped output.

1. `agt ci failures PR` lists the id of each failed job.
2. `agt ci log JOB_ID --match '(?i)error|fail|panic' --context 3 --tail 60` searches the whole log. It prints
   only the last 60 found lines, with their line numbers.
3. When agt says that it left lines out, the first error can be among them. Print the first found lines: the
   same command with `--tail 100000` and `| head -60`.
4. When no found line shows the cause, search for other text, or print the last 200 lines
   with `agt ci log JOB_ID`.
