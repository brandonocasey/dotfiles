"""Check which replies get the link of the session's pull request, and which link it is."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from settings_template import managed_settings

HOOK = Path(__file__).resolve().parents[2] / "home/dot_claude/hooks/executable_pr-link.sh"
SEVEN, EIGHT = "https://github.com/acme/app/pull/7", "https://github.com/acme/app/pull/8"


class PullRequestLinkTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.env = dict(os.environ, XDG_STATE_HOME=temporary.name)
        self.opened = Path(temporary.name) / "agents/auto-title/one.prs"
        self.opened.parent.mkdir(parents=True)

    def line_under(self, reply):
        """The line that the hook adds to this reply, or None."""
        payload = json.dumps({"session_id": "one", "last_assistant_message": reply})
        run = subprocess.run(["sh", str(HOOK)], input=payload, env=self.env, capture_output=True, text=True, check=True)
        self.assertEqual(run.stderr, "")
        return json.loads(run.stdout)["systemMessage"] if run.stdout else None

    def test_names_the_project_and_the_number(self):
        cases = [
            (SEVEN, "app PR 7"),
            ("https://git.example/acme/app/pulls/7", "app PR 7"),
            ("https://git.example/acme/web/app/-/merge_requests/3", "app MR 3"),
        ]
        for link, name in cases:
            with self.subTest(link=link):
                self.opened.write_text(f"{EIGHT}\n{link}\n", encoding="utf-8")
                self.assertEqual(self.line_under("It is done."), f"{name}: {link}")

    def test_only_a_reply_without_a_link_gets_the_line(self):
        self.opened.write_text(f"{SEVEN}\n{EIGHT}\n", encoding="utf-8")
        cases = [
            ("Waiting for the \"tests\".\n\n- `a`\\n", True),
            (f"Another one: {SEVEN}1", True),
            (f"Merged: {EIGHT}", False),
            (f"The first one ([app]({SEVEN}/files)) is merged.", False),
            ("ok", False),
            ("", False),
        ]
        for reply, gets_line in cases:
            with self.subTest(reply=reply):
                self.assertEqual(self.line_under(reply), f"app PR 8: {EIGHT}" if gets_line else None)

    def test_a_session_without_a_pull_request_gets_no_line(self):
        self.assertIsNone(self.line_under("It is done."))

    def test_claude_runs_the_hooks(self):
        """One hook records the pull requests of each command, failed ones too. The other shows the line."""
        record, show = "sh ~/.claude/hooks/auto-title.sh branch", "sh ~/.claude/hooks/pr-link.sh"
        for event, command in (("PostToolUse", record), ("PostToolUseFailure", record), ("Stop", show)):
            with self.subTest(event):
                commands = [hook["command"] for group in managed_settings()["hooks"][event] for hook in group["hooks"]]
                self.assertIn(command, commands)


if __name__ == "__main__":
    unittest.main()
