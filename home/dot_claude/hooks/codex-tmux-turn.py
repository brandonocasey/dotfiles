"""Watch for Codex usage-limit failures, which skip the Stop hook."""

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time


def turn_outcome(transcript, turn, offset):
    with transcript.open("rb") as stream:
        stream.seek(offset)
        for line in stream:
            if not line.endswith(b"\n"):
                break
            offset += len(line)
            try:
                record = json.loads(line)
            except ValueError:
                continue
            if record.get("type") != "event_msg":
                continue
            event = record["payload"]
            if event.get("turn_id") != turn:
                continue
            if event.get("type") in ("task_complete", "turn_aborted"):
                error = event.get("error") or {}
                return error.get("codex_error_info") == "usage_limit_exceeded", offset
    return None, offset


def watch_turn(tmux, pane, turn, owner, transcript, offset):
    if not re.fullmatch(r"%[0-9]+", pane) or not re.fullmatch(r"[a-zA-Z0-9-]+", turn):
        return
    while True:
        os.kill(owner, 0)
        current_turn = subprocess.check_output([tmux, "show-options", "-pqv", "-t", pane, "@codex_turn"], text=True)
        if current_turn.rstrip("\n") != turn:
            return
        if transcript.is_file():
            limit_reached, offset = turn_outcome(transcript, turn, offset)
            if limit_reached:
                # Check the turn again inside tmux before changing pane state.
                current_work = f"#{{&&:#{{==:#{{@codex_turn}},{turn}}},#{{==:#{{@agent_state}},working}}}}"
                subprocess.run([tmux, "if-shell", "-F", "-t", pane, current_work,
                                f"set-option -p -t {pane} @agent_state input"], check=True)
            if limit_reached is not None:
                return
        time.sleep(1)


if __name__ == "__main__":
    tmux, pane, turn, owner, transcript, offset = sys.argv[1:]
    try:
        watch_turn(tmux, pane, turn, int(owner), Path(transcript), int(offset))
    except (OSError, subprocess.CalledProcessError):
        pass
