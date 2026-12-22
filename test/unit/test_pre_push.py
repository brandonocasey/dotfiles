"""Check that the pre-push hook runs the affected tests of the pushed commit."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

HOOK = Path(__file__).resolve().parents[1] / "pre-push.sh"
NO_COMMIT = "0" * 40
PASSING = "import unittest\nclass T(unittest.TestCase):\n    def test_it(self): pass\n"
FAILING = PASSING.replace("pass\n", "self.fail('broken')\n")


class PrePushTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="pre-push-")
        self.addCleanup(directory.cleanup)
        self.repo = Path(directory.name) / "repo"
        self.repo.mkdir()
        self.env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        self.env.update(HOME=directory.name, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull)
        self.git("init", "-q")

    def git(self, *args):
        identity = ("-c", "user.name=t", "-c", "user.email=t@example.com")
        return subprocess.run(["git", *identity, *args], cwd=self.repo, env=self.env, check=True,
                              capture_output=True, text=True).stdout.strip()

    def commit(self, files):
        for name, content in files.items():
            path = self.repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)
        self.git("add", "-A")
        self.git("commit", "-qm", "change")
        return self.git("rev-parse", "HEAD")

    def push(self, local, remote):
        # Git sets GIT_DIR for hooks.
        return subprocess.run(["sh", str(HOOK), "origin", "url"], cwd=self.repo,
                              env={**self.env, "GIT_DIR": str(self.repo / ".git")},
                              input=f"refs/heads/main {local} refs/heads/main {remote}\n",
                              capture_output=True, text=True, timeout=30)

    def test_failing_test_blocks_the_push(self):
        base = self.commit({"test/unit/test_a.py": PASSING})
        head = self.commit({"test/unit/test_a.py": FAILING})
        self.assertEqual(self.push(base, NO_COMMIT).returncode, 0)
        blocked = self.push(head, base)
        self.assertEqual(blocked.returncode, 1)
        self.assertIn("broken", blocked.stderr)

    def test_slow_test_runs_only_when_a_covered_file_changed(self):
        guard = "home/dot_claude/hooks/executable_bash-guard.py"
        base = self.commit({"test/unit/test_bash_guard.py": FAILING, guard: "1\n", "README.md": "1\n"})
        docs = self.commit({"README.md": "2\n"})
        covered = self.commit({guard: "2\n"})
        self.assertEqual(self.push(docs, base).returncode, 0)
        self.assertEqual(self.push(covered, docs).returncode, 1)
        self.assertEqual(self.push(docs, NO_COMMIT).returncode, 1)
        self.assertEqual(self.push(docs, "1" * 40).returncode, 1)

    def test_uncommitted_edits_are_not_tested(self):
        base = self.commit({"test/unit/test_a.py": PASSING})
        (self.repo / "test/unit/test_a.py").write_text(FAILING)
        self.assertEqual(self.push(base, NO_COMMIT).returncode, 0)

    def test_tests_do_not_see_the_hook_repository(self):
        check = PASSING.replace("pass\n", "self.assertNotIn('GIT_DIR', __import__('os').environ)\n")
        self.assertEqual(self.push(self.commit({"test/unit/test_a.py": check}), NO_COMMIT).returncode, 0)

    def test_branch_deletion_runs_nothing(self):
        base = self.commit({"test/unit/test_a.py": FAILING})
        self.assertEqual(self.push(NO_COMMIT, base).returncode, 0)


if __name__ == "__main__":
    unittest.main()
