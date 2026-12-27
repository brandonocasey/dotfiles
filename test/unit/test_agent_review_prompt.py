"""Check the text of each review prompt, and what stops one from being written."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "home/private_dot_local/bin/executable_agent-review-prompt"
URL = "https://github.com/acme/app/pull/7"
FINDING = "- rv-ab12.c1p0.r1.f1 [bug/medium] src/a.py:3: Loses the last row."
# Like agt, it finds a run by its ID. It looks only in the target that a flag names.
FAKE_AGT = """#!/bin/sh
printf '%s\\n' "$*" >> "$AGT_LOG"
case "$*" in
  *"issue show"*) [ -z "$ISSUE_BODY" ] && { echo 'no such issue' >&2; exit 6; }; printf '%b' "$ISSUE_BODY" ;;
  *"review list"*--target* | *"review list"*--range*) echo 'Threads (0):' ;;
  *"review list"*) printf '%s\\n' "$FINDINGS" ;;
esac
"""


class ReviewPromptTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.worktree, self.scratch = self.root / "work tree", self.root / "scratch"
        for folder in (self.worktree, self.scratch, self.root / "bin"):
            folder.mkdir()
        agt = self.root / "bin/agt"
        agt.write_text(FAKE_AGT, encoding="utf-8")
        agt.chmod(0o755)
        self.log = self.root / "agt.log"
        self.log.touch()
        self.env = {
            "HOME": str(self.root), "PATH": f"{agt.parent}{os.pathsep}{os.environ['PATH']}",
            "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "AGT_LOG": str(self.log),
            "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t",
            "FINDINGS": FINDING,
        }
        self.git("init", "-q")
        self.base, self.head = self.commit("one"), self.commit("two")
        self.steps = self.root / ".config/agents/skills/review/references"

    def git(self, *arguments):
        run = subprocess.run(["git", "-C", str(self.worktree), *arguments], env=self.env, check=True,
                             capture_output=True, text=True)
        return run.stdout.strip()

    def commit(self, text):
        (self.worktree / "file").write_text(text, encoding="utf-8")
        self.git("add", ".")
        self.git("commit", "-qm", text)
        return self.git("rev-parse", "HEAD")

    def setup_result(self, **changes):
        """The parts of a real `agt review setup` result that the prompts use."""
        result = {
            "target": {"kind": "pull", "given": "7", "url": URL, "branch": "feat/x"},
            "range": {"base": self.base, "head": self.head},
            "store": {"flags": ["--target", "gh-7"]},
            "worktree": {"path": str(self.worktree)},
            "pr": {"squash": "yes"},
            "writing_prs": [],
            "issues": [],
            "rules": ["AGENTS.md", "docs/REVIEW.md", ".github/pull_request_template.md"],
            "packet": {"path": "/scratch/packet.md"},
        }
        path = self.scratch / "setup.json"
        path.write_text(json.dumps({**result, **changes}), encoding="utf-8")
        return str(path)

    def run_script(self, kind, setup, *arguments, text=None):
        return subprocess.run([sys.executable, str(SCRIPT), kind, setup, *arguments], env=self.env, input=text,
                              capture_output=True, text=True, check=False)

    def prompt(self, kind, setup, *arguments, text=None):
        run = self.run_script(kind, setup, *arguments, text=text)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.warnings = run.stderr
        return Path(run.stdout.strip().removeprefix("Follow the prompt in ")).read_text(encoding="utf-8")

    def refusal(self, kind, setup, *arguments):
        run = self.run_script(kind, setup, *arguments)
        self.assertEqual((run.returncode, run.stdout), (1, ""))
        self.assertEqual(list(self.scratch.glob("prompt-*")), [])
        return run.stderr

    def test_whole_prompts_for_a_pull_request(self):
        pin, tree = f"(pinned {self.base}..{self.head})", self.worktree
        cases = {
            ("review",): f"""\
Review {URL} {pin} for verified defects.
Worktree: {tree}
Packet: /scratch/packet.md
Steps: follow {self.steps}/reviewer-steps.md, steps 0-2.
Repository rules: {tree}/AGENTS.md, {tree}/docs/REVIEW.md
""",
            ("writing", "--scope", "claims"): f"""\
Review the writing of {URL} {pin}.
Worktree: {tree}
Steps: follow {self.steps}/writing-steps.md, steps 0-3.
Scope: claims
Squash: yes
Repository rules: {tree}/AGENTS.md, {tree}/docs/REVIEW.md, {tree}/.github/pull_request_template.md
""",
            ("writing", "--scope", "all", "--skip-commits", "--squash", "no"): f"""\
Review the writing of {URL} {pin}.
Worktree: {tree}
Steps: follow {self.steps}/writing-steps.md, steps 0-3.
Scope: all
Commits: skip
Squash: no
Repository rules: {tree}/AGENTS.md, {tree}/docs/REVIEW.md, {tree}/.github/pull_request_template.md
""",
            ("test", "--risk", "high", "--check", "npm test", "--check", "npm run lint", "--expected", "-"): f"""\
Test {URL} {pin}.
Worktree: {tree}
Packet: /scratch/packet.md
Scope: whole change
Rerun: none
Checks: npm test; npm run lint
Cases: manual and UX
Risk: high
Expected: 1. Keeps rows.
2. Says so.
Steps: follow {self.steps}/tester-steps.md.
Repository rules: {tree}/AGENTS.md
""",
        }
        for arguments, expected in cases.items():
            with self.subTest(arguments=arguments):
                setup = self.setup_result()
                got = self.prompt(arguments[0], setup, *arguments[1:], text="1. Keeps rows.\n2. Says so.\n")
                self.assertEqual(got.split("Results: ")[0], expected)

    def test_each_tester_prompt_names_its_own_results_file(self):
        setup = self.setup_result()

        def results_file(expected):
            return self.prompt("test", setup, "--risk", "low", "--expected", expected).split("\nResults: ")[1]

        first = results_file("x")
        self.assertRegex(first, rf"^{self.scratch}/results-[0-9a-f]{{12}}-1\.json\n$")
        self.assertNotEqual(results_file("y"), first)
        Path(first.strip()).touch()
        self.assertEqual(results_file("x"), first.replace("-1.json", "-2.json"))

    def test_names_other_targets(self):
        cases = [
            ({"kind": "branch", "given": "feat/x", "url": None, "branch": "feat/x"}, [], "feat/x"),
            ({"kind": "branch", "given": None, "url": None, "branch": "feat/x"}, [], "branch feat/x"),
            ({"kind": "range", "given": "a..b", "url": None, "branch": None}, [], "a..b"),
            ({"kind": "range", "given": "a..b", "url": None, "branch": None}, ["--target", "x against y"], "x against y"),
        ]
        for target, arguments, name in cases:
            with self.subTest(name=name):
                got = self.prompt("review", self.setup_result(target=target), *arguments)
                self.assertTrue(got.startswith(f"Review {name} (pinned "), got)

    def test_missing_facts(self):
        setup = self.setup_result(packet=None, rules=[], pr=None, writing_prs=[URL])
        self.assertNotIn("Packet", self.prompt("review", setup))
        writing = self.prompt("writing", setup, "--scope", "all")
        self.assertIn(f"\nSquash: unknown\nMR/PR: {URL}\nRepository rules: none\n", writing)
        later = self.prompt("writing", self.setup_result(), "--scope", "all", "--pr", URL)
        self.assertIn(f"\nSquash: yes\nMR/PR: {URL}\n", later)
        test = self.prompt("test", setup, "--risk", "low", "--expected", "x", "--skip-cases", "text only")
        self.assertIn("\nChecks: none documented; choose relevant ones\nCases: skipped: text only\n", test)

    def test_first_commit_of_a_repository(self):
        setup = self.setup_result(range={"base": None, "head": self.head})
        got = self.prompt("review", setup)
        pin = got.split("(pinned ")[1].split(")")[0]
        self.assertTrue(pin.endswith(f"..{self.head}"), pin)
        self.assertIn("+two", self.git("diff", pin))

        self.commit("three")
        refusal = self.run_script("review", setup).stderr
        self.assertIn("--diff", refusal)
        self.assertNotIn("..HEAD", refusal, "agt takes no range without a base")

    def test_linked_issue(self):
        setup = self.setup_result(issues=[{"key": "APP-1", "title": "Rows vanish", "url": "https://x/APP-1"}])
        self.env["ISSUE_BODY"] = "one\\n\\ntwo\\nthree\\nfour\\nfive\\nsix\\n"
        self.assertIn("\nLinked issue: APP-1 Rows vanish https://x/APP-1\n  one\n  two\n  three\n  four\n  five\nRepo",
                      self.prompt("review", setup))
        self.env["ISSUE_BODY"] = ""
        self.assertIn("\nLinked issue: APP-1 Rows vanish https://x/APP-1\nRepo", self.prompt("review", setup))
        self.assertIn("no such issue", self.warnings)

    def test_fix_check(self):
        arguments = ["--run", "rv-ab12", "--cycle", "1", "--since", self.base[:9]]
        got = self.prompt("fix-check", self.setup_result(), *arguments)
        packet = self.scratch / f"packet-{self.base[:12]}-{self.head[:12]}.md"
        self.assertTrue(got.startswith(f"Review {URL} (pinned {self.base}..{self.head}) for verified defects.\n"), got)
        self.assertIn(f"\nPacket: {packet}\n", got)
        self.assertIn(f"\n\n{FINDING}\n\nMark each surviving finding", got)
        self.assertEqual(self.warnings, "")
        listing, packing = self.log.read_text(encoding="utf-8").splitlines()
        self.assertIn(" --cycle 1", listing)
        self.assertNotIn("--head", listing)
        self.assertTrue(packing.endswith(f"review packet {self.base}..{self.head} --output {packet}"), packing)

        commit_range = self.setup_result(store={"flags": ["--range", "a..b"]})
        self.assertIn(FINDING, self.prompt("fix-check", commit_range, *arguments))
        self.assertIn(" --head HEAD", self.log.read_text(encoding="utf-8"))
        self.prompt("fix-check", self.setup_result(store={"flags": ["--default-branch", "feat"]}), *arguments)
        self.assertIn(" --default-branch feat", self.log.read_text(encoding="utf-8"))
        self.env["FINDINGS"] = "Threads (0):"
        self.prompt("fix-check", commit_range, *arguments)
        self.assertIn("rv-ab12 has no finding in cycle 1", self.warnings)

    def test_retest_covers_what_changed(self):
        arguments = ["--risk", "low", "--expected", "x", "--since"]
        setup, uncommitted = self.setup_result(), f"uncommitted fixes on {self.head}"
        self.assertIn("nothing changed", self.refusal("retest", setup, *arguments, self.head))
        cases = [("commits", self.base, f"{self.base}..{self.head}"),
                 ("fixes", self.head, uncommitted),
                 ("both", self.base, f"{self.base}..{self.head} and {uncommitted}")]
        for name, since, scope in cases:
            with self.subTest(name):
                (self.worktree / "file").write_text("two" if name == "commits" else "fixed", encoding="utf-8")
                got = self.prompt("retest", setup, *arguments, since, "--rerun", "npm test", "--rerun", "case 2")
                self.assertIn(f"\nScope: changed code only: {scope}\nRerun: npm test; case 2\n", got)
        fix = self.commit("fixed")
        self.assertIn(f"(pinned {self.base}..{fix})", self.prompt("retest", setup, *arguments, self.head))

    def test_uncommitted_work_is_pinned_by_its_diff(self):
        target = {"kind": "worktree", "given": None, "url": None, "branch": "feat/x"}
        setup = self.setup_result(target=target, range={"base": self.base, "head": None})
        self.assertIn("pass it with --diff", self.refusal("review", setup))
        self.assertIn("no diff at", self.refusal("review", setup, "--diff", str(self.scratch / "none.diff")))
        diff = self.scratch / "diff-2.diff"
        diff.touch()
        got = self.prompt("review", setup, "--diff", str(diff))
        self.assertTrue(got.startswith(f"Review the uncommitted work (pinned {diff}) for"), got)
        self.assertIn("\nPacket: /scratch/packet.md\n", got)
        self.assertNotIn("Packet", self.prompt("review", self.setup_result(), "--diff", str(diff)),
                         "the packet of a range lacks the uncommitted work that the diff adds")
        old = self.scratch / "diff-1.diff"
        got = self.prompt("retest", setup, "--diff", str(diff), "--risk", "low", "--expected", "x", "--since", str(old))
        self.assertIn(f"\nScope: changed code only: {old} to {diff}\n", got)
        got = self.prompt("fix-check", setup, "--diff", str(diff), "--run", "rv-ab12", "--cycle", "1", "--since", str(old))
        self.assertIn(f"\nThis is a fix check of {old} to {diff}. ", got)

    def test_refuses_an_old_or_wrong_setup_result(self):
        tests = ["--risk", "low", "--expected", " "]
        self.assertIn("--expected is empty", self.refusal("test", self.setup_result(), *tests))
        self.assertIn("--worktree", self.refusal("review", self.setup_result(worktree=None)))
        broken = self.scratch / "error.json"
        for text in ('{"error": {"message": "no such PR"}}', "", "[]"):
            broken.write_text(text, encoding="utf-8")
            self.assertIn("is not a result of", self.refusal("review", str(broken)))
        old = self.setup_result()
        self.commit("three")
        fix_check = ["--run", "r", "--cycle", "1", "--since", self.base]
        for arguments in (["review"], ["writing", "--scope", "all"], ["test", *tests], ["fix-check", *fix_check]):
            with self.subTest(arguments[0]):
                reason = self.refusal(arguments[0], old, *arguments[1:])
                self.assertIn("run `agt review setup` again", reason)
                self.assertIn(f"`{self.base}..HEAD`", reason)


if __name__ == "__main__":
    unittest.main()
