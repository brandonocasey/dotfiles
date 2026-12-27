"""Check that review agents start only with a prompt that agent-review-prompt wrote."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[2]
HOOK = REPO / "home/dot_claude/hooks/executable_review-prompt-guard.py"
ROLES = ("reviewer", "writing-reviewer", "tester")


def run_hook(text):
    return subprocess.run([sys.executable, "-I", str(HOOK)], input=text, capture_output=True, text=True, check=False)


def start(role, prompt, tool="Agent"):
    return run_hook(json.dumps({"tool_name": tool, "tool_input": {"subagent_type": role, "prompt": prompt}}))


class ReviewPromptGuardTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name).resolve() / "a folder"
        self.folder.mkdir()

    def prompt_file(self, role):
        text = f"Prompt of the {role}. Ünïcode.\n".encode()
        path = self.folder / f"prompt-{role}-{hashlib.sha256(text).hexdigest()[:12]}.md"
        path.write_bytes(text)
        return path

    def assert_refused(self, role, prompt, reason):
        result = start(role, prompt)
        self.assertEqual(result.returncode, 2, prompt)
        self.assertIn(reason, result.stderr)
        self.assertIn("agent-review-prompt", result.stderr)

    def test_written_prompts_start_their_role_only(self):
        for role in ROLES:
            line = f"Follow the prompt in {self.prompt_file(role)}"
            for prompt in (line, f"{line}\n", f"{line}."):
                self.assertEqual(start(role, prompt).returncode, 0, prompt)
            for other in set(ROLES) - {role}:
                self.assert_refused(other, line, f"is the prompt of a {role}")

    def test_everything_else_is_refused(self):
        path = self.prompt_file("reviewer")
        line = f"Follow the prompt in {path}"
        by_hand = "is not the line"
        for prompt, reason in [
            ("Review https://github.com/acme/app/pull/7 (pinned a..b) for verified defects.", by_hand),
            (f"{line}\nCheck the parser in particular.", by_hand),
            (f"Do not spawn agents. {line}", by_hand),
            (str(path), by_hand),
            ("", by_hand),
            ("Not a review: read the page", by_hand),
            (f"Follow the prompt in {path.name}", by_hand),
            (f"Follow the prompt in ./{path.name}", "is not an absolute path"),
            (f"Follow the prompt in {self.folder}/prompt-reviewer-000000000000.md", "cannot be read"),
        ]:
            with self.subTest(prompt=prompt):
                self.assert_refused("reviewer", prompt, reason)
        path.write_text(path.read_text(encoding="utf-8") + "Focus on the parser.\n", encoding="utf-8")
        self.assert_refused("reviewer", line, "changed after it was written")

    def test_a_tester_may_work_outside_a_review(self):
        self.assertEqual(start("tester", "Not a review: follow the steps in docs/setup.md").returncode, 0)
        self.assert_refused("tester", "Check that the page loads", "Not a review:")
        self.assert_refused("writing-reviewer", "Not a review: read docs/setup.md", "is not the line")

    def test_other_calls_go_through(self):
        for role in ("worker", "cheap", "general-purpose", None, ["reviewer"]):
            self.assertEqual(start(role, "Review this by hand").returncode, 0, role)
        self.assertEqual(start("reviewer", "Review this by hand", tool="Task").returncode, 0)
        for text in ("", "[]", "{", '{"tool_name": "Agent", "tool_input": "x"}', '{"tool_name": "Agent", "tool_input": {}}'):
            self.assertEqual(run_hook(text).returncode, 0, text)


if __name__ == "__main__":
    unittest.main()
