import fcntl
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

POOL = Path(__file__).resolve().parents[2] / "home/private_dot_local/bin/executable_pool"

# Stands in for the network: each machine is a folder used as its HOME.
FAKE_SSH = """#!/bin/sh
key=
while :; do
  case "$1" in -i) key=$2; shift 2 ;; -o) shift 2 ;; -T) shift ;; *) break ;; esac
done
host=$1; shift
[ -d "$MACHINES/$host" ] || { echo "connect to host $host: timed out" >&2; exit 255; }
[ ! -f "$MACHINES/$host/wanted-key" ] || [ "$key" = "$(cat "$MACHINES/$host/wanted-key")" ] ||
  { echo "Permission denied (publickey)." >&2; exit 255; }
export HOME="$MACHINES/$host"
unset XDG_CACHE_HOME XDG_CONFIG_HOME
cd "$HOME" && exec sh -c "$*"
"""
FAKE_WSL = '#!/bin/sh\ntouch "$MACHINES/wsl-used"\n[ "$1 $3" = "--cd -e" ] || exit 9\nshift 3\nexec "$@"\n'


class PoolTest(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.base)
        self.machines = self.base / "machines"
        self.script(self.base / "bin/ssh", FAKE_SSH)
        self.script(self.base / "bin/wsl.exe", FAKE_WSL)
        self.home = self.base / "home"
        self.home.mkdir()
        self.env = {
            "PATH": f"{self.base / 'bin'}:{os.environ['PATH']}",
            "HOME": str(self.home),
            "MACHINES": str(self.machines),
            "GIT_CONFIG_GLOBAL": "/dev/null",
        }
        self.project = self.base / "my project"
        self.write("kept.txt", "one")
        self.write("sub/it's; odd.txt", "odd")
        self.write(".gitignore", ".env\nbuild/\n")
        self.write(".env", "secret")
        self.git("init", "-q")
        self.git("add", ".")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x")

    def script(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        path.chmod(0o755)

    def write(self, name, text):
        path = self.project / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def git(self, *arguments):
        subprocess.run(["git", "-C", self.project, *arguments], check=True, env=self.env)

    def machine(self, name, load="0.10", system=None):
        tools = self.machines / name / ".local/bin"
        self.script(tools / "uptime", f"#!/bin/sh\necho ' up, load averages: {load} 1.00 1.00'\n")
        if system:
            self.script(tools / "uname", f"#!/bin/sh\necho {system}\n")

    def configure(self, text):
        path = self.home / ".config/agent-pool/pool.toml"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def pool(self, *arguments, cwd=None):
        return subprocess.run(
            [sys.executable, POOL, *arguments],
            cwd=cwd or self.project, env=self.env, capture_output=True, text=True, timeout=30,
            check=False,
        )  # fmt: skip

    def test_uses_least_busy_awake_machine_and_keeps_exit_code(self):
        self.machine("busy", load="9.00")
        self.machine("idle", load="0.10")
        self.configure(
            '[hosts.asleep]\nssh="asleep"\n[hosts.busy]\nssh="busy"\n[hosts.idle]\nssh="idle"\n'
        )
        result = self.pool("run", "--", "sh", "-c", "pwd; exit 7")
        self.assertEqual(result.returncode, 7, result.stderr)
        self.assertIn("/machines/idle/", result.stdout)
        self.assertIn("skipping asleep", result.stderr)

    def test_copies_unignored_files_and_brings_results_back(self):
        self.machine("one")
        (self.machines / "one/wanted-key").write_text(f"{self.home}/my key")
        self.configure('[hosts.one]\nssh="one"\nkey="~/my key"\nwsl=true\n')
        build = "ls -A . ..; mkdir -p ../build && cat *odd.txt > '../build/a b'"
        result = self.pool(
            "run", "--out", "build/a b", "--", "sh", "-c", build, cwd=self.project / "sub"
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn(".env", result.stdout)
        self.assertEqual((self.project / "build/a b").read_text(), "odd")
        self.assertTrue((self.machines / "wsl-used").exists())

    def test_copies_comment_like_names_and_runs_in_an_ignored_directory(self):
        self.machine("one")
        self.configure('[hosts.one]\nssh="one"\n')
        self.write("#notes.md", "hash")
        self.write(";x/file", "semicolon")
        self.write("build/local-only", "")
        result = self.pool(
            "run", "--", "sh", "-c", "cat '../#notes.md' '../;x/file'; ls",
            cwd=self.project / "build",
        )  # fmt: skip
        self.assertEqual((result.returncode, result.stdout), (0, "hashsemicolon"), result.stderr)

    def test_copy_with_a_leftover_job_is_not_reused_or_deleted(self):
        self.machine("one")
        self.configure('[hosts.one]\nssh="one"\n')
        copy, _ = self.leave_job_running()
        self.assertEqual(self.pool("run", "--", "pwd").stdout.strip(), str(self.project))
        self.assertEqual(self.pool("clean", f"one/{copy.name}").returncode, 1)
        self.assertTrue((copy / "src/kept.txt").exists())

    def test_second_run_updates_content_and_drops_deleted_files(self):
        self.machine("one")
        self.configure('[hosts.one]\nssh="one"\n')
        self.pool("run", "--", "sh", "-c", "mkdir build; touch build/cache")
        times = os.stat(self.project / "kept.txt")
        self.write("kept.txt", "two")
        os.utime(self.project / "kept.txt", (times.st_atime, times.st_mtime))
        shutil.rmtree(self.project / "sub")
        self.write("sub", "now a file")
        result = self.pool("run", "--", "sh", "-c", "cat kept.txt sub; ls build")
        self.assertEqual(result.stdout, "twonow a filecache\n", result.stderr)
        [copy] = (self.machines / "one/.cache/agent-pool").glob("*/src")
        changed, built = (os.stat(copy / name).st_mtime_ns for name in ("kept.txt", "build/cache"))
        self.assertGreater(changed, built)

    def test_job_limit_sends_the_next_job_here(self):
        self.machine("one")
        self.configure('[hosts.one]\nssh="one"\n')
        first = subprocess.Popen(
            [sys.executable, POOL, "run", "--no-sync", "--", "sh", "-c", "echo up; exec sleep 20"],
            cwd=self.project, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        )  # fmt: skip
        self.addCleanup(first.wait)
        self.addCleanup(first.stdout.close)
        self.addCleanup(first.kill)
        self.assertEqual(first.stdout.readline(), b"up\n")
        result = self.pool("run", "--", "pwd")
        self.assertEqual(result.stdout.strip(), str(self.project), result.stderr)

    def test_priority_beats_load(self):
        self.machine("busy", load="9.00")
        self.machine("idle", load="0.10")
        self.configure('[hosts.idle]\nssh="idle"\n[hosts.busy]\nssh="busy"\npriority=1\n')
        result = self.pool("run", "--", "pwd")
        self.assertIn("/machines/busy/", result.stdout, result.stderr)

    def start_waiting_run(self, *arguments):
        run = subprocess.Popen(
            [sys.executable, POOL, "run", *arguments],
            cwd=self.project, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True,
        )  # fmt: skip
        self.addCleanup(run.communicate)
        self.addCleanup(run.kill)
        for line in run.stderr:
            if "waiting for a free job slot on one" in line:
                return run
        self.fail("the run did not wait")

    def test_run_here_false_waits_for_a_slot_and_copies_current_files(self):
        self.machine("one")
        self.configure('run_here=false\n[hosts.one]\nssh="one"\n')
        slots = self.home / ".cache/agent-pool/slots"
        slots.mkdir(parents=True)
        with open(slots / "one.0", "w") as slot:
            fcntl.flock(slot, fcntl.LOCK_EX)
            run = self.start_waiting_run("--host", "one", "--", "sh", "-c", "pwd; ls")
            self.write("added.txt", "new")
            (self.project / "kept.txt").unlink()
        output, _ = run.communicate(timeout=20)
        self.assertEqual(run.returncode, 0)
        self.assertIn("/machines/one/", output)
        self.assertEqual(output.split()[1:], ["added.txt", "sub"])

    def test_project_error_after_a_wait_is_not_blamed_on_the_machine(self):
        self.machine("one")
        self.configure('run_here=false\n[hosts.one]\nssh="one"\n')
        slots = self.home / ".cache/agent-pool/slots"
        slots.mkdir(parents=True)
        with open(slots / "one.0", "w") as slot:
            fcntl.flock(slot, fcntl.LOCK_EX)
            run = self.start_waiting_run("--", "echo", "ran")
            self.write("a\nb", "new")
        output, _ = run.communicate(timeout=20)
        self.assertEqual((run.returncode, output), (2, ""))

    def leave_job_running(self):
        self.pool("run", "--", "true")
        [copy] = (self.machines / "one/.cache/agent-pool").iterdir()
        leftover = subprocess.Popen(["sleep", "20"], start_new_session=True)
        self.addCleanup(leftover.wait)
        self.addCleanup(leftover.kill)
        (copy / "job").write_text(f"{leftover.pid}\n")
        return copy, leftover

    def test_leftover_job_leaves_the_other_slot_usable(self):
        self.machine("one")
        self.configure('run_here=false\n[hosts.one]\nssh="one"\njobs=2\n')
        copy, _ = self.leave_job_running()
        result = self.pool("run", "--", "pwd")
        self.assertIn(f"{copy.name[:-1]}1/src", result.stdout, result.stderr)

    def test_run_here_false_waits_for_a_leftover_job(self):
        self.machine("one")
        self.configure('run_here=false\n[hosts.one]\nssh="one"\n')
        _, leftover = self.leave_job_running()
        run = self.start_waiting_run("--", "pwd")
        leftover.kill()
        leftover.wait()
        output, _ = run.communicate(timeout=20)
        self.assertIn("/machines/one/", output)

    def test_run_here_false_never_runs_here(self):
        self.configure('run_here=false\n[hosts.asleep]\nssh="asleep"\n')
        refused = self.pool("run", "--", "pwd")
        self.assertEqual((refused.returncode, refused.stdout), (75, ""))

    def test_killed_run_stops_the_remote_job(self):
        self.machine("one")
        self.configure('[hosts.one]\nssh="one"\n')
        job = subprocess.Popen(
            [sys.executable, POOL, "run", "--no-sync", "--", "sh", "-c", "echo $$; exec sleep 20"],
            cwd=self.project, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        )  # fmt: skip
        remote = int(job.stdout.readline())
        job.send_signal(signal.SIGKILL)
        job.wait()
        job.stdout.close()
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            try:
                os.kill(remote, 0)
            except ProcessLookupError:
                return
            time.sleep(0.05)
        self.fail("the remote job kept running")

    def test_other_systems_are_used_only_on_request(self):
        other = "Linux" if sys.platform == "darwin" else "Darwin"
        name = {"Linux": "linux", "Darwin": "macos"}[other]
        self.machine("other", system=other)
        self.configure('[hosts.other]\nssh="other"\n')
        self.assertEqual(self.pool("run", "--", "pwd").stdout.strip(), str(self.project))
        self.assertIn("/machines/", self.pool("run", "--os", name, "--", "pwd").stdout)
        self.configure('[hosts.other]\nssh="other"\nenabled=false\n')
        refused = self.pool("run", "--os", name, "--", "pwd")
        self.assertEqual((refused.returncode, refused.stdout), (75, ""))

    def test_clean_deletes_only_named_idle_copies_made_here(self):
        self.machine("one")
        self.configure('[hosts.one]\nssh="one"\njobs=2\n')
        self.pool("run", "--", "true")
        copies = self.machines / "one/.cache/agent-pool"
        [mine] = copies.iterdir()
        other = copies / "my-project-0123456789ab-0"
        shutil.copytree(mine, other)
        (other / "origin").write_text("elsewhere:/x\n")
        idle = copies / "idle-0123456789ab-1"
        shutil.copytree(mine, idle)
        listed = self.pool("clean")
        self.assertEqual(listed.stdout.count("one/"), 3, listed.stderr)
        busy = subprocess.Popen(
            [sys.executable, POOL, "run", "--", "sh", "-c", "echo up; exec sleep 20"],
            cwd=self.project, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        )  # fmt: skip
        self.addCleanup(busy.wait)
        self.addCleanup(busy.stdout.close)
        self.addCleanup(busy.kill)
        self.assertEqual(busy.stdout.readline(), b"up\n")
        self.assertIn("1 of 2 job slots in use", self.pool("status").stdout)
        result = self.pool("clean", *(f"one/{copy.name}" for copy in (mine, other, idle)))
        self.assertEqual(result.returncode, 1)
        self.assertEqual({copy.name for copy in copies.iterdir()}, {mine.name, other.name})
        for unsafe in ("one/..", "one/", "one/x;y-0123456789ab-0", "two/" + mine.name):
            self.assertEqual(self.pool("clean", unsafe).returncode, 2, unsafe)
        self.assertTrue(mine.is_dir())

    def test_rejects_unsafe_input_before_running(self):
        self.machine("one")
        for config, arguments in [
            ('[hosts.one]\nssh="-oProxyCommand=x"\n', []),
            ('[hosts.one]\nssh="one"\njobs=0\n', []),
            ('[hosts.one]\nssh="one"\nspeed=1\n', []),
            ('run_here="no"\n[hosts.one]\nssh="one"\n', []),
            ('[hosts.one]\nssh="one"\n', ["--out", "../x"]),
        ]:
            with self.subTest(config=config, arguments=arguments):
                self.configure(config)
                result = self.pool("run", *arguments, "--", "echo", "ran")
                self.assertEqual((result.returncode, result.stdout), (2, ""))


if __name__ == "__main__":
    unittest.main()
