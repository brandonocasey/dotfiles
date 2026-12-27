"""Check which replies get the link of the session's pull request, and which link it is."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from settings_template import managed_settings

HOOK = Path(__file__).resolve().parents[2] / "home/dot_claude/hooks/executable_pr-link.py"
SEVEN, EIGHT = "https://github.com/acme/app/pull/7", "https://github.com/acme/app/pull/8"
MERGE_REQUEST = "https://git.example.com/acme/web/app/-/merge_requests/3"
AS_JSON = json.dumps({"number": 7, "url": SEVEN, "title": "x"})


class PullRequestLinkTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.session = Path(temporary.name) / "session.jsonl"

    def save_session(self, *calls):
        """Write a session with these commands and their outputs, as Claude Code stores them."""
        entries = []
        for number, (command, output) in enumerate(calls):
            call = {"type": "tool_use", "id": f"toolu_{number}", "name": "Bash", "input": {"command": command}}
            result = {"type": "tool_result", "tool_use_id": f"toolu_{number}", "content": output}
            entries += [{"type": "assistant", "message": {"role": "assistant", "content": [call]}},
                        {"type": "call-started", "toolUseId": f"toolu_{number}", "input": {"command": command}},
                        {"type": "user", "message": {"role": "user", "content": [result]}}]
        text = "".join(json.dumps(entry, separators=(",", ":")) + "\n" for entry in entries)
        self.session.write_text(text, encoding="utf-8")

    def line_under(self, reply):
        data = {"hook_event_name": "Stop", "transcript_path": str(self.session), "last_assistant_message": reply}
        run = subprocess.run([sys.executable, "-I", str(HOOK)], input=json.dumps(data), capture_output=True, text=True,
                             check=False)
        self.assertEqual((run.returncode, run.stderr), (0, ""))
        return json.loads(run.stdout)["systemMessage"] if run.stdout else None

    def test_finds_the_newest_pull_request_that_the_session_made(self):
        seven, eight = f"app PR 7: {SEVEN}", f"app PR 8: {EIGHT}"
        cases = [
            ("gh pr create --fill", f"{SEVEN}\n", seven),
            ("cd web && glab mr create -y 2>&1 | tail -1", f"\n  {MERGE_REQUEST}", f"app MR 3: {MERGE_REQUEST}"),
            ("agt -C 'my app' pr create --body - <<'EOF'\nIt's done.\nEOF", AS_JSON, seven),
            ("git push # don't force\nenv A=1 ~/bin/gh pr create", SEVEN, seven),
            ("git push -q || exit 1; url=$(gh pr create --fill); echo \"$url\"", SEVEN, seven),
            ("for b in a:x b:y; do head=${b#*:}; gh pr create --head $head; done", f"{SEVEN}\n{EIGHT}\n", eight),
            ("agt pr edit --help | head -5; agt pr create --fill", AS_JSON, seven),
            ("if ! agt pr create; then echo no; fi", [{"type": "text", "text": AS_JSON}], seven),
            ("gh pr create --fill; echo $'it\\'s done'", SEVEN, seven),
            ("gh pr view 7 --json url --jq .url", SEVEN, None),
            ("gh pr create --help; gh pr view 7 --json url --jq .url", SEVEN, None),
            ("rg 'gh pr create' docs; gh pr view --json url", AS_JSON, None),
            ("cat > steps.md <<'EOF'\ngh pr create\nEOF\ngh pr view --json url", AS_JSON, None),
            ("gh issue create --title a; gh pr view 7 --json url --jq .url", SEVEN, None),
            ("gh pr create --fill", f"Warning: {SEVEN} is a draft", None),
        ]
        for command, output, line in cases:
            with self.subTest(command=command):
                self.save_session(("ls", "a"), (command, output), ("ls", "b"))
                self.assertEqual(self.line_under("It is done."), line)

    def test_only_the_result_of_the_command_counts(self):
        self.save_session(("gh pr create", ""))
        results = [{"type": "tool_result", "tool_use_id": "toolu_0", "content": SEVEN},
                   {"type": "tool_result", "tool_use_id": "toolu_1", "content": EIGHT}]
        entry = {"type": "user", "message": {"role": "user", "content": results}}
        with self.session.open("a", encoding="utf-8") as session:
            session.write(json.dumps(entry, separators=(",", ":")) + "\n")
        self.assertEqual(self.line_under("It is done."), f"app PR 7: {SEVEN}")

    def test_only_a_reply_without_a_link_gets_the_line(self):
        self.save_session(("gh pr create", SEVEN), ("gh pr create", EIGHT))
        cases = [
            ("Waiting for the tests.", True),
            (f"Another one: {SEVEN}1", True),
            (f"Merged: {EIGHT}", False),
            (f"The first one ([app]({SEVEN}/files)) is merged.", False),
            ("ok", False),
            ("", False),
        ]
        for reply, gets_line in cases:
            with self.subTest(reply=reply):
                self.assertEqual(self.line_under(reply), f"app PR 8: {EIGHT}" if gets_line else None)

    def test_a_session_without_a_file_gets_no_line(self):
        self.assertIsNone(self.line_under("It is done."))

    def test_runs_when_claude_stops(self):
        commands = [hook["command"] for group in managed_settings()["hooks"]["Stop"] for hook in group["hooks"]]
        self.assertIn("python3 -I ~/.claude/hooks/pr-link.py", commands)


if __name__ == "__main__":
    unittest.main()
