#!/usr/bin/env python3
"""PreToolUse guard for Agent: review agents start only with a prompt that `agent-review-prompt` wrote.

A hand-written prompt can add hints or leave out lines. Reviews of one change then differ. The start line names a
prompt file. Its name holds the role and the hash of the text. An edited file, or the file of another role, is refused.
A tester also works outside reviews. Such a prompt starts with `Not a review:`.

Exit 2 cancels the call and shows the message to the model. When the hook cannot read its input, the start goes through.
"""

# Hooks run on the python3 on PATH, which can be Apple's Python 3.9.
from __future__ import annotations

import hashlib
import json
import os
import re
import sys

ROLES = ("reviewer", "writing-reviewer", "tester")
START_LINE = re.compile(r"Follow the prompt in (.+[/\\]prompt-([a-z-]+)-([0-9a-f]{12})\.md)\.?")
OUTSIDE_A_REVIEW = "Not a review:"


def refusal(role: str, prompt: str) -> str | None:
    """Why the hook refuses this prompt for the role, or None."""
    start = START_LINE.fullmatch(prompt.strip())
    if start is None:
        return "its prompt is not the line that agent-review-prompt prints"
    path, role_of_file, digest = start.groups()
    if role_of_file != role:
        return f"{path} is the prompt of a {role_of_file}"
    if not os.path.isabs(path):
        return f"{path} is not an absolute path"
    try:
        with open(path, "rb") as file:
            text = file.read()
    except OSError as error:
        return f"{path} cannot be read: {error.strerror}"
    if hashlib.sha256(text).hexdigest()[: len(digest)] != digest:
        return f"{path} changed after it was written"
    return None


def main() -> int:
    try:
        data = json.load(sys.stdin)
        role, prompt = data["tool_input"]["subagent_type"], data["tool_input"]["prompt"]
    except (ValueError, KeyError, TypeError, RecursionError):
        return 0
    if data.get("tool_name") != "Agent" or role not in ROLES or not isinstance(prompt, str):
        return 0
    if role == "tester" and prompt.lstrip().startswith(OUTSIDE_A_REVIEW):
        return 0
    reason = refusal(role, prompt)
    if reason is None:
        return 0
    message = (
        f"review-prompt-guard: the {role} did not start: {reason}. Save the setup result with "
        "`agt review setup <target> --packet-dir <scratch> | tee <scratch>/setup.json` (agt 0.52.0 or newer; `mise which "
        "agt` finds it), run `agent-review-prompt` on it (`--help` lists the kinds), and pass the line it prints as "
        "the whole prompt."
    )
    if role == "tester":
        message += (
            f" Only for work outside a review, such as a doc reader pass or visual checks, start the prompt with "
            f"`{OUTSIDE_A_REVIEW}`."
        )
    print(message, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
