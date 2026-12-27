#!/usr/bin/env python3
"""Stop hook: show the link of the session's pull request under a reply that lacks it.

The pull request, or the merge request on GitLab, is the newest one that a command of this session made. A reply that
links one of them gets no line. Only the user sees the line, so it costs no model turn.
"""

# Hooks run on the python3 on PATH, which can be Apple's Python 3.9.
from __future__ import annotations

import json
import re
import shlex
import sys
from collections.abc import Iterable

LINK = r"https://[^\s\"'<>()\[\]\\]+/(?:pull|merge_requests)/\d+"
# `gh` and `glab` print the link of a new pull request on its own line. `agt` prints it as JSON.
NEW_LINK = re.compile(rf'^\s*({LINK})\s*$|"url": ?"({LINK})"', re.MULTILINE)
HEREDOC = re.compile(r"<<-?[ \t]*(['\"]?)(\w+)\1([^\n]*)\n[\s\S]*?\n[ \t]*\2[ \t]*(?=\n|$)")
SEPARATORS = ";&|()\n"
# shlex takes this for the start of a comment, but the shell does so only between words, not in `${name#prefix}`.
HASH_IN_WORD = re.compile(r"(?<=[^\s;&|()])#")
# The cache-keepalive hook asks for this reply, and nobody reads it.
KEEPALIVE_REPLY = "ok"


def simple_commands(command: str) -> list[list[str]]:
    """The words of each command in a shell line. A quoted text is one word, and a here-document is left out."""
    text = HASH_IN_WORD.sub("_", HEREDOC.sub(r"\3\n", command))
    lexer = shlex.shlex(text, posix=True, punctuation_chars=SEPARATORS)
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    commands: list[list[str]] = [[]]
    try:
        for word in lexer:
            if set(word) <= set(SEPARATORS):
                commands.append([])
            else:
                commands[-1].append(word)
    except ValueError:
        pass  # An open quote: the commands before it still count.
    return commands


def makes_pull_request(words: list[str]) -> bool:
    """Whether this is `gh pr create`, `glab mr create`, `agt pr create`, or a command around one of them."""
    makes_one = any(noun in ("pr", "mr") and verb == "create" for noun, verb in zip(words, words[1:]))
    return makes_one and "--help" not in words


def blocks(line: bytes, kind: str) -> list[dict]:
    """The content blocks of this kind in one entry of the session file."""
    try:
        content = json.loads(line)["message"]["content"]
    except (ValueError, KeyError, TypeError):
        return []
    if not isinstance(content, list):
        return []
    return [block for block in content if isinstance(block, dict) and block.get("type") == kind]


def creating_calls(line: bytes) -> list[str]:
    commands = {block["id"]: str(block["input"].get("command")) for block in blocks(line, "tool_use")}
    return [call for call, command in commands.items()
            if any(makes_pull_request(words) for words in simple_commands(command))]


def printed_links(result: dict) -> list[str]:
    content = result.get("content")
    texts = [content] if isinstance(content, str) else [part.get("text", "") for part in content or []]
    return [alone or in_json for text in texts for alone, in_json in NEW_LINK.findall(text)]


def made_links(session: Iterable[bytes]) -> list[str]:
    """The links of the pull requests that the session made, in the order of its commands."""
    calls: list[str] = []
    links: list[str] = []
    for line in session:
        if b" create" in line and b'"tool_use"' in line:
            calls += creating_calls(line)
        # Entries of hooks name a call too, so only a result counts. Most lines are skipped unparsed, for speed.
        elif b'"tool_result"' in line and any(call.encode() in line for call in calls):
            results = [block for block in blocks(line, "tool_result") if block.get("tool_use_id") in calls]
            links += [link for result in results for link in printed_links(result)]
    return links


def labelled(link: str) -> str:
    project, _, number = link.replace("/-/", "/").rsplit("/", 2)
    kind = "PR" if "/pull/" in link else "MR"
    return f"{project.rsplit('/', 1)[-1]} {kind} {number}: {link}"


def main() -> None:
    data = json.load(sys.stdin)
    reply = data.get("last_assistant_message") or ""
    if reply.strip() in ("", KEEPALIVE_REPLY):
        return
    try:
        with open(data["transcript_path"], "rb") as session:
            links = made_links(session)
    except FileNotFoundError:
        return  # The session is not saved.
    if links and not set(links) & set(re.findall(LINK, reply)):
        print(json.dumps({"systemMessage": labelled(links[-1])}))


if __name__ == "__main__":
    main()
