"""Release a small repository against a fake GitHub, and stop the release at each step to see that a rerun continues."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "home/private_dot_local/bin/executable_agt-release"
GITHUB = "https://github.com/brandonocasey/agt.git"
RUN = """
import importlib.machinery, importlib.util, sys
loader = importlib.machinery.SourceFileLoader("agt_release", sys.argv[1])
module = importlib.util.module_from_spec(importlib.util.spec_from_loader("agt_release", loader))
loader.exec_module(module)
module.POLL_SECONDS = 0
module.RUN_MINUTES = module.MERGE_MINUTES = 2
sys.exit(module.main(sys.argv[2:]))
"""
# Runs end as listed in state["runs"], by workflow and event, one entry per attempt. The first look at an attempt shows
# it unfinished, and the first look after a restart still shows the old one. With "restarted_elsewhere", something else
# restarts the first failed run right after the look that shows its failure. A pull request merges when its checks passed
# and its auto-merge is on.
FAKE_GH = f'#!{sys.executable} -SE\n' + '''
import json, os, subprocess, sys
path, words = os.environ["FAKE_GITHUB"], sys.argv[1:]
state = json.load(open(path))
line = " ".join(words)
def save(): json.dump(state, open(path, "w"))
def git(*a): return subprocess.run(["git", "-C", state["origin"], *a], check=True, capture_output=True, text=True).stdout.strip()
def value(name): return words[words.index(name) + 1]
state["calls"].append(line)
for failing in state["fail"]:
    if failing in line:
        state["fail"].remove(failing); save(); sys.exit("gh: the network is down")
pr, answer = state["pr"], None
def merge():
    if pr and pr["state"] == "OPEN" and pr["autoMergeRequest"] and state["passed"]:
        tree, main = git("rev-parse", pr["head"] + "^{tree}"), git("rev-parse", "main")
        commit = git("commit-tree", tree, "-p", main, "-m", pr["title"] + " (#1)")
        later = git("commit-tree", tree, "-p", commit, "-m", "fix: a later change")
        git("update-ref", "refs/heads/main", later)
        pr["state"], state["release_commit"] = "MERGED", commit
if line.startswith("pr list"):
    answer = [pr] if pr and pr["state"] == "OPEN" else []
elif line.startswith("pr create"):
    assert not pr, "a second pull request"
    state["pr"] = {"url": "https://github.com/brandonocasey/agt/pull/1", "state": "OPEN", "autoMergeRequest": None,
                   "title": value("--title"), "body": value("--body"), "head": git("rev-parse", value("--head"))}
elif line.startswith("pr merge"):
    assert value("--match-head-commit") == pr["head"] and "--squash" in words and "--auto" in words
    pr["autoMergeRequest"] = {"mergeMethod": "SQUASH"}
    merge()
elif line.startswith("pr view"):
    merge(); answer = {"state": pr["state"]}
elif line.startswith("run list"):
    name = value("--workflow") + " " + value("--event")
    outcomes, run = state["runs"][name], state["seen"].setdefault(name, {"attempt": 1, "looks": 0})
    commit = value("--commit")
    tagged = value("--workflow") != "release.yml" or git("tag", "--list", "v*", "--points-at", commit)
    if not tagged or git("rev-parse", commit + "^{commit}") != commit:
        answer = []
    else:
        run["looks"] += 1
        old = run["looks"] == 0
        done, attempt = old or run["looks"] > 1, run["attempt"] - old
        result = outcomes[attempt - 1] if done else ""
        answer = [{"databaseId": name, "attempt": attempt, "status": "completed" if done else "queued",
                   "conclusion": "success" if result == "success" else "failure" if done else "", "url": "https://runs/" + name}]
        state["passed"] = state["passed"] or (name == "ci.yml pull_request" and result == "success")
        if state["restarted_elsewhere"] and done and not old and result != "success":
            state["restarted_elsewhere"], run["attempt"], run["looks"] = False, attempt + 1, -1
elif line.startswith("api repos/"):
    name, _, attempt = words[1].split("/runs/")[1].split("/jobs")[0].partition("/attempts/")
    kind = state["runs"][name][int(attempt or state["seen"][name]["attempt"]) - 1]
    lost = {"name": "mac", "conclusion": "cancelled", "runner_id": 0, "steps": []}
    broken = {"name": "test", "conclusion": "failure", "runner_id": 7, "steps": [{}]}
    skipped = {"name": "release", "conclusion": "skipped", "runner_id": None, "steps": []}
    answer = {"jobs": [skipped] + {"lost": [lost], "broken": [broken], "both": [lost, broken]}[kind]}
elif line.startswith("run rerun"):
    run = state["seen"][words[2]]
    if run["looks"] < 0:
        save(); sys.exit("This workflow is already running")
    run["attempt"], run["looks"] = run["attempt"] + 1, -1
elif line.startswith("run view"):
    answer = {"status": "queued"}
elif line.startswith("release view"):
    answer = {"url": "https://github.com/brandonocasey/agt/releases/tag/" + words[2], "assets": [{}, {}, {}]}
else:
    sys.exit("unexpected: " + line)
save()
if answer is not None: print(json.dumps(answer))
'''

GIT_ENV = {
    "PATH": os.environ["PATH"], "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t",
}


def git(folder, *arguments):
    run = subprocess.run(["git", "-C", str(folder), *arguments], env=GIT_ENV, check=True, capture_output=True, text=True)
    return run.stdout.strip()


def commit(checkout, message):
    git(checkout, "add", ".")
    git(checkout, "commit", "-qm", message)


def write_versions(checkout, version):
    (checkout / "Cargo.toml").write_text(
        f'[package]\nname = "agt"\nversion = "{version}"\n\n[dependencies]\nclap = {{ version = "0.2.0" }}\n',
        encoding="utf-8")
    (checkout / "Cargo.lock").write_text(
        f'[[package]]\nname = "agt"\nversion = "{version}"\n\n[[package]]\nname = "clap"\nversion = "0.2.0"\n',
        encoding="utf-8")


class AgtReleaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """One repository with two old releases and a change since. Each test gets a copy."""
        temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        cls.sample = Path(temporary.name).resolve() / "sample"
        cls.sample.mkdir()
        origin, checkout = cls.sample / "origin.git", cls.sample / "agt"
        git(cls.sample, "init", "-q", "--bare", "-b", "main", str(origin))
        git(cls.sample, "init", "-q", "-b", "main", str(checkout))
        for version in ("0.1.9", "0.1.10"):
            write_versions(checkout, version)
            commit(checkout, f"build: release {version}")
            git(checkout, "tag", f"v{version}")
        (checkout / "main.rs").write_text("one\n", encoding="utf-8")
        commit(checkout, "feat: count rows (#9)")
        git(checkout, "push", "-q", str(origin), "main", "v0.1.9", "v0.1.10")
        # A release pushes its tag without making a local one.
        git(checkout, "tag", "-d", "v0.1.9", "v0.1.10")
        git(checkout, "remote", "add", "origin", GITHUB)

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name).resolve() / "copy"
        shutil.copytree(self.sample, root)
        self.origin, self.checkout, self.bin = root / "origin.git", root / "agt", root / "bin"
        self.pin, self.state = root / "config.toml", root / "github.json"
        git(self.checkout, "config", f"url.{self.origin}.insteadOf", GITHUB)
        self.bin.mkdir()
        self.executable("gh", FAKE_GH)
        self.executable("chezmoi", f"#!/bin/sh\necho '{self.pin}'\n")
        self.pin.write_text("[tools]\nnode = '26'\n'github:brandonocasey/agt' = { version = '0.1.10', os = ['macos'] }\n",
                            encoding="utf-8")
        self.env = {**GIT_ENV, "HOME": str(root), "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}",
                    "FAKE_GITHUB": str(self.state)}
        self.github = {"origin": str(self.origin), "calls": [], "fail": [], "pr": None, "passed": False, "seen": {},
                       "restarted_elsewhere": False,
                       "runs": {name: ["success"] for name in ("ci.yml pull_request", "ci.yml push", "release.yml push")}}

    def executable(self, name, text):
        path = self.bin / name
        path.write_text(text, encoding="utf-8")
        path.chmod(0o755)

    def release(self, version="0.2.0", folder="."):
        self.state.write_text(json.dumps(self.github), encoding="utf-8")
        run = subprocess.run([sys.executable, "-c", RUN, str(SCRIPT), version], cwd=self.checkout / folder, env=self.env,
                             capture_output=True, text=True, check=False)
        self.github = json.loads(self.state.read_text(encoding="utf-8"))
        return run

    def tags(self):
        return git(self.origin, "tag").split()

    def assert_released(self, run):
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(self.tags(), ["v0.1.10", "v0.1.9", "v0.2.0"])
        self.assertEqual(git(self.origin, "rev-parse", "v0.2.0^{commit}"), self.github["release_commit"])
        self.assertIn("'github:brandonocasey/agt' = { version = '0.2.0', os = ['macos'] }", self.pin.read_text())
        self.assertEqual(len(git(self.checkout, "worktree", "list").splitlines()), 1)

    def assert_stopped(self, run, reason):
        self.assertEqual(run.returncode, 1, run.stdout)
        self.assertIn(reason, run.stderr)
        self.assertEqual(self.tags(), ["v0.1.10", "v0.1.9"])
        self.assertIn("'0.1.10'", self.pin.read_text())

    def test_whole_release(self):
        self.assert_released(self.release())
        request = self.github["pr"]
        self.assertEqual(request["title"], "build: release 0.2.0")
        self.assertIn("\n- feat: count rows (#9)\n", request["body"])
        self.assertNotIn("0.1.10", request["body"])
        changes = git(self.origin, "diff", "main~2", "main", "--unified=0").splitlines()
        self.assertEqual([line for line in changes if line[0] in "+-" and line[:3] not in ("+++", "---")],
                         ['-version = "0.1.10"', '+version = "0.2.0"'] * 2)
        before = len(self.github["calls"])
        again = self.release()
        self.assert_released(again)
        self.assertIn("the pin is already at 0.2.0", again.stdout)
        self.assertFalse([call for call in self.github["calls"][before:] if call.startswith(("pr", "run rerun"))])

    def test_a_rerun_continues_after_each_failed_step(self):
        hook = self.origin / "hooks/update"
        for step in ("refs/heads/build/release-0.2.0", "pr list", "pr create", "pr merge", "refs/tags/v0.2.0", "release view"):
            hook.write_text(f'#!/bin/sh\n[ "$1" != {step.replace(" ", "")} ]\n', encoding="utf-8")
            hook.chmod(0o755)
            self.github["fail"] = [step]
            run = self.release()
            self.assertEqual(run.returncode, 1, step)
            self.assertIn("hook declined" if step.startswith("refs/") else "the network is down", run.stderr)
            self.assertNotIn("'0.2.0'", self.pin.read_text())
        self.assert_released(self.release())

    def test_a_failed_lookup_does_not_end_a_wait(self):
        self.github["fail"] = ["run list", "pr view"]
        run = self.release()
        self.assert_released(run)
        self.assertEqual(run.stderr.count("not read"), 2)

    def test_restarts_only_jobs_without_a_machine(self):
        self.github["runs"]["ci.yml push"] = ["lost", "success"]
        self.github["runs"]["release.yml push"] = ["lost"] * 4 + ["success"]
        self.github["restarted_elsewhere"] = True
        run = self.release()
        self.assert_released(run)
        self.assertEqual(run.stdout.count("GitHub had no machine for mac; restarting"), 5)

        self.setUp()
        self.github["runs"]["release.yml push"] = ["lost"] * 6
        run = self.release()
        self.assertEqual((run.returncode, run.stdout.count("restarting")), (1, 4))
        self.assertIn("release.yml did not pass: https://runs/", run.stderr)
        self.assertIn("'0.1.10'", self.pin.read_text())

    def test_a_failed_check_stops_before_the_tag(self):
        self.github["runs"]["ci.yml pull_request"] = ["broken", "success"]
        self.assert_stopped(self.release(), "ci.yml did not pass")
        self.setUp()
        self.github["runs"]["ci.yml push"] = ["both", "success"]
        self.assert_stopped(self.release(), "ci.yml did not pass")

    def test_a_closed_pull_request_stops(self):
        self.executable("gh", FAKE_GH.replace('merge(); answer = {"state"', 'pr["state"] = "CLOSED"; answer = {"state"')
                        .replace('    pr["autoMergeRequest"] = {"mergeMethod": "SQUASH"}\n    merge()\n', "    pass\n"))
        self.assert_stopped(self.release(), "was closed without a merge")

    def test_refuses_before_any_push(self):
        for version in ("0.1.8", "0.1.12", "0.2.1", "0.3.0", "2.0.0"):
            with self.subTest(version):
                self.assert_stopped(self.release(version), "is one of 0.1.11, 0.2.0, 1.0.0")
        for version in ("0.2", "v0.2.0", "0.2.0-rc1"):
            self.assertEqual(self.release(version).returncode, 2, version)
        git(self.checkout, "remote", "set-url", "origin", "https://github.com/someone/agt.git")
        self.assert_stopped(self.release(), "belongs to https://github.com/someone/agt.git")
        self.assertEqual(self.github["calls"], [])
        self.assertEqual(git(self.origin, "branch", "--list"), "* main")

    def test_refuses_a_branch_that_changes_more_than_the_version(self):
        write_versions(self.checkout, "0.2.0")
        (self.checkout / "main.rs").write_text("two\n", encoding="utf-8")
        commit(self.checkout, "build: release 0.2.0")
        git(self.checkout, "push", "-q", "origin", "HEAD:refs/heads/build/release-0.2.0")
        self.assert_stopped(self.release(), "changes more than the version")
        self.assertIsNone(self.github["pr"])

    def test_tags_a_version_that_was_merged_by_hand(self):
        git(self.checkout, "switch", "-qc", "bump")
        write_versions(self.checkout, "0.2.0")
        commit(self.checkout, "build: release 0.2.0")
        git(self.checkout, "switch", "-q", "main")
        git(self.checkout, "merge", "-q", "--no-ff", "-m", "Merge the release", "bump")
        git(self.checkout, "push", "-q", "origin", "main")
        self.github["release_commit"] = git(self.checkout, "rev-parse", "main")
        (self.checkout / "src").mkdir()
        self.assert_released(self.release(folder="src"))
        self.assertFalse([call for call in self.github["calls"] if call.startswith("pr")])

    def test_continues_after_an_annotated_tag_made_by_hand(self):
        write_versions(self.checkout, "0.2.0")
        commit(self.checkout, "build: release 0.2.0")
        git(self.checkout, "tag", "-a", "v0.2.0", "-m", "by hand")
        git(self.checkout, "push", "-q", "origin", "main", "v0.2.0")
        self.github["release_commit"] = git(self.checkout, "rev-parse", "main")
        self.assert_released(self.release())

    def test_changes_only_a_pin_to_an_older_version(self):
        older = self.pin.read_text(encoding="utf-8")
        for pin, code, message in (("0.10.0", 0, ""), ("latest", 1, "set it to 0.2.0 by hand")):
            with self.subTest(pin):
                self.pin.write_text(older.replace("0.1.10", pin), encoding="utf-8")
                run = self.release()
                self.assertEqual(run.returncode, code, run.stderr)
                self.assertIn(message, run.stderr)
                self.assertIn(f"'{pin}'", self.pin.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
