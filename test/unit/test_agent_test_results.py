"""Check what a tester's results file must hold, and what gets recorded from it."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "home/private_dot_local/bin/executable_agent-test-results"
STEPS = REPO / "home/dot_config/exact_agents/exact_skills/exact_review/exact_references/tester-steps.md"
AGENT = ["--round", "2", "--model", "m-1", "--effort", "high", "--harness", "h"]
# It logs its arguments and stdin, and refuses a call with an argument that REFUSED names.
FAKE_AGT = """#!/usr/bin/env python3
import json, os, sys
arguments = sys.argv[1:]
with open(os.environ["AGT_LOG"], "a", encoding="utf-8") as log:
    log.write(json.dumps([arguments, sys.stdin.read()]) + "\\n")
if set(os.environ["REFUSED"].split()) & set(arguments):
    sys.exit("disk full")
print("qa-ab12" if "start" in arguments else "qa-ab12.k1")
"""


def passed(name="a", **more):
    return {"name": name, "outcome": "pass", "kind": "automated", "command": "x", **more}


class TestResultsTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        agt = self.root / "bin/agt"
        agt.parent.mkdir()
        agt.write_text(FAKE_AGT, encoding="utf-8")
        agt.chmod(0o755)
        self.log = self.root / "agt.log"
        self.log.touch()
        self.env = {
            "HOME": str(self.root), "PATH": f"{agt.parent}{os.pathsep}{os.environ['PATH']}", "AGT_LOG": str(self.log),
            "REFUSED": "none", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t",
        }

    def run_script(self, job, results, *options):
        text = results if isinstance(results, str) else json.dumps(results)
        return subprocess.run([sys.executable, str(SCRIPT), job, "-", *options], input=text, env=self.env,
                              capture_output=True, text=True, check=False)

    def calls(self):
        """Each call of agt after its `-C <dir> qa`, and what it read from stdin."""
        logged = [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()]
        return [(arguments[3:], text) for arguments, text in logged]

    def test_the_documented_example_is_valid(self):
        example = json.loads(STEPS.read_text(encoding="utf-8").split("```json\n")[1].split("```")[0])
        for check in example["checks"]:
            check["evidence"] = [str(SCRIPT)]
        run = self.run_script("check", example)
        self.assertEqual((run.returncode, run.stderr), (0, ""))
        summary, environment, failure, *rest, last = run.stdout.splitlines()
        self.assertEqual(summary, "-: 2 checks: 1 fail, 1 pass")
        self.assertEqual(environment, "Environment: os=macOS 27, browser=Chrome 150")
        self.assertEqual(failure, "- fail: saving an empty title keeps the old one")
        self.assertIn("Expected the old title.", rest[0])
        self.assertEqual(last, "- pass: unit tests")
        self.assertEqual(self.calls(), [])

    def test_records_one_run_with_every_check(self):
        # The outcomes that agt has, and the nearest one for the others.
        recorded = {"pass": "pass", "fail": "fail", "blocked": "blocked", "skipped": "skipped",
                    "flaky": "fail", "pre-existing": "fail", "question": "skipped"}
        checks = [{"name": outcome, "outcome": outcome, "kind": "manual", "steps": "- Open.\n- Save.", "note": "- why",
                   "evidence": ["https://x/1"], "env": {"theme": "dark"}} for outcome in recorded]
        run = self.run_script("record", {"env": {"os": "macOS"}, "checks": checks}, "--target", "gh-7", *AGENT,
                              "--implementer", "m-2", "--tokens", "5", "--duration-ms", "6", "--tool-uses", "7")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("qa-ab12 recorded 7 checks: 1 fail,", run.stdout)
        self.assertIn("\n- qa-ab12.k1 pre-existing: pre-existing\n", run.stdout)
        self.assertNotIn(" pass: ", run.stdout)

        (start, _), *made, (end, usage) = self.calls()
        for option in ("--target=gh-7", "--round=2", "--model=m-1", "--effort=high", "--harness=h",
                       "--implementer=m-2", "--env=os=macOS"):
            self.assertIn(option, start)
        for (arguments, _), (outcome, nearest) in zip(made, recorded.items(), strict=True):
            with self.subTest(outcome):
                note = "- why" if nearest == outcome else f"{outcome}: - why"
                for option in ("--target=gh-7", "--run=qa-ab12", f"--name={outcome}", f"--outcome={nearest}",
                               "--kind=manual", "--steps=- Open.\n- Save.", f"--note={note}",
                               "--evidence=https://x/1", "--env=theme=dark"):
                    self.assertIn(option, arguments)
        self.assertEqual(end[:2], ["run", "end"])
        self.assertIn("--usage=-", end)
        self.assertEqual(json.loads(usage), [{"role": "tester", "tokens": 5, "duration_ms": 6, "tool_uses": 7}])

    def test_refuses_a_wrong_file_before_it_records(self):
        home = str(self.root)
        cases = [
            ('{"checks": [}', "is not readable JSON"),
            ([], "must hold"),
            ({"checks": []}, "must hold"),
            ({"checks": [passed()], "check": 1}, "unknown field `check`"),
            ({"checks": [passed(result="ok")]}, "check 1 has an unknown field `result`"),
            ({"checks": ["a"]}, "check 1 is not an object"),
            ({"checks": [passed(evidence="x")]}, "check 1 needs a list as `evidence`"),
            ({"checks": [passed(" ")]}, "check 1 needs a `name` of one line"),
            ({"checks": [passed("a\nb")]}, "check 1 needs a `name` of one line"),
            ({"checks": [passed(f"opens {home}/x")]}, "check 1 has a `name` with your home path"),
            ({"checks": [passed(env={"dir": home})]}, "check 1 `env` value of `dir` is posted"),
            ({"checks": [passed()], "env": {"dir": home}}, "- `env` value of `dir` is posted"),
            ({"checks": [passed()], "env": {"width": 5}}, "- `env` value of `width` is not text"),
            ({"checks": [passed(outcome="ok")]}, "check 1 needs an `outcome` from: fail,"),
            ({"checks": [passed(kind="unit")]}, "check 1 needs a `kind` from: automated,"),
            ({"checks": [passed(command="")]}, "check 1 needs a `command` or `steps`"),
            ({"checks": [passed(), passed("b", outcome="skipped")]}, "check 2 needs a `note`, unless it passed"),
            ({"checks": [passed(evidence=[f"{home}/none.log"])]}, "no absolute path of a file"),
            ({"checks": [passed(evidence=["README.md"])]}, "no absolute path of a file"),
            ({"checks": [passed(command=" ")]}, "check 1 needs a `command` or `steps`"),
            ({"checks": [passed(outcome="fail", note="\n")]}, "check 1 needs a `note`, unless it passed"),
            ({"checks": [passed(), passed("a ")]}, "the name `a` is used 2 times"),
        ]
        for results, problem in cases:
            with self.subTest(problem=problem, results=results):
                run = self.run_script("record", results, *AGENT)
                self.assertEqual((run.returncode, run.stdout), (1, ""))
                self.assertIn(problem, run.stderr)
        self.assertEqual(self.run_script("check", results).stderr, run.stderr)
        self.assertEqual(self.calls(), [])

    def test_names_every_problem_at_once(self):
        checks = [passed(result="fail", outcome="bad"), passed(), "b", {"name": ["a"], "kind": 5}, {"name": 5, "result": "fail"}]
        run = self.run_script("check", {"checks": checks, "env": {"width": 5}})
        for problem in ("`env` value of `width`", "check 1 has an unknown field `result`", "check 1 needs an `outcome`",
                        "check 3 is not an object", "check 4 needs text as `name`", "check 4 needs text as `kind`",
                        "check 5 has an unknown field `result`", "check 5 needs text as `name`",
                        "the name `a` is used 2 times"):
            with self.subTest(problem):
                self.assertIn(problem, run.stderr)

    def test_a_run_that_stops_halfway_ends(self):
        results = {"checks": [passed("a"), passed("b"), passed("c")]}
        self.env["REFUSED"] = "--name=b"
        run = self.run_script("record", results, *AGENT)
        self.assertEqual((run.returncode, run.stdout), (1, ""))
        self.assertIn("qa-ab12 lacks checks", run.stderr)
        self.assertIn("disk full", run.stderr)
        self.assertEqual([arguments[:2] for arguments, _ in self.calls()],
                         [["run", "start"], ["check", "--pick=id"], ["check", "--pick=id"], ["run", "end"]])

    def test_names_a_run_that_stays_open(self):
        for refused, state in (("end", "qa-ab12 has every check, but it is still open"),
                               ("--name=a end", "qa-ab12 is still open")):
            with self.subTest(refused):
                self.env["REFUSED"] = refused
                run = self.run_script("record", {"checks": [passed()]}, *AGENT)
                self.assertEqual((run.returncode, run.stdout), (1, ""))
                self.assertIn(state, run.stderr)

    def test_a_range_names_the_tested_commit(self):
        def git(*arguments):
            return subprocess.run(["git", "-C", str(self.root / "repo"), *arguments], env=self.env, check=True,
                                  capture_output=True, text=True).stdout.strip()

        (self.root / "repo").mkdir()
        git("init", "-q")
        git("commit", "-q", "--allow-empty", "-m", "one")
        head = git("rev-parse", "HEAD")
        options = ["-C", str(self.root / "repo"), *AGENT]
        self.run_script("record", {"checks": [passed()]}, *options)
        self.run_script("record", {"checks": [passed()]}, "--range", "a..b", *options)
        (self.root / "repo/fix").touch()
        self.run_script("record", {"checks": [passed()]}, "--range", "a..b", *options)
        self.assertNotIn("--usage=-", [option for arguments, _ in self.calls() for option in arguments])
        starts = [arguments for arguments, _ in self.calls() if arguments[:2] == ["run", "start"]]
        heads = [[option for option in arguments if option.startswith("--env")] for arguments in starts]
        self.assertEqual(heads, [[], [f"--env=head={head}"], [f"--env=head={head}+uncommitted"]])


if __name__ == "__main__":
    unittest.main()
