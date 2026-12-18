#!/usr/bin/env python3
"""PreToolUse guard for Agent: only `orchestrator` may spawn, and only named roles.

A sub-agent that spawns sub-agents can fan out without limit. The role files
deny `Agent`, but an `Agent(...)` list in a role's `tools:` is not enforced for
sub-agents, so `orchestrator` could start another `orchestrator` or a generic
agent. This hook holds the rule: the main session spawns freely; `orchestrator`
spawns only the roles below; every other sub-agent spawns nothing.

Exit 2 cancels the call and shows the message to the model.
"""

# Hooks run on the python3 on PATH, which can be Apple's Python 3.9.
from __future__ import annotations

import json
import sys

SPAWNER = "orchestrator"
ALLOWED = frozenset(
    {"worker", "tester", "reviewer", "writing-reviewer", "cheap", "explorer", "consult"}
)


def main() -> int:
    try:
        data = json.load(sys.stdin)
    except (ValueError, RecursionError):  # deep nesting overflows the decoder on Python 3.9
        data = None
    if not isinstance(data, dict):
        # Any other exit code would let the spawn through.
        print("agent-nesting-guard: the hook input is not a JSON object.", file=sys.stderr)
        return 2
    if data.get("tool_name") != "Agent" or not data.get("agent_id"):
        return 0  # not a spawn, or the main session
    caller = str(data.get("agent_type") or "")
    tool_input = data.get("tool_input")
    target = tool_input.get("subagent_type") if isinstance(tool_input, dict) else None
    if caller == SPAWNER and isinstance(target, str) and target in ALLOWED:
        return 0
    if caller == SPAWNER:
        reason = (
            f"the orchestrator role may spawn only {', '.join(sorted(ALLOWED))}, "
            f"each by role name, not {target!r}"
        )
    else:
        reason = f"sub-agents do not spawn agents (caller role: {caller or 'unknown'})"
    print(
        f"agent-nesting-guard: {reason}. Do the work yourself, or report it "
        "as an open problem.",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    sys.exit(main())
