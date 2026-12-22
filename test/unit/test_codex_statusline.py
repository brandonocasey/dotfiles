"""Unit tests for the Codex statusline MCP provider."""

import importlib.util
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from contextlib import closing
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "home/dot_codex/statusline.py"


def load_module(path=SCRIPT):
    spec = importlib.util.spec_from_file_location(f"codex_statusline_{time.monotonic_ns()}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def make_executable(path, content):
    path.write_text(content, encoding="utf-8")
    path.chmod(0o755)


def make_state(thread_id="thread-1", cwd="/tmp"):
    return {
        "thread": {
            "id": thread_id,
            "workspace": {"cwd": str(cwd)},
            "model": {"display_name": "GPT-6.3-astra", "reasoning_level": "low"},
            "agent": {"state": "ready"},
            "usage": {"context": {"context_window_size": 256000, "used_tokens": 50000}},
        },
        "account": {"rate_limits": []},
    }


def flatten_text(node):
    if isinstance(node, str):
        return node
    if isinstance(node, dict):
        return "".join(flatten_text(child) for child in node.get("children", []))
    return ""


class CodexStatuslineTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.home = self.root / "home"
        self.codex = self.home / ".codex"
        self.bin_dir = self.root / "bin"
        self.local_bin = self.home / ".local/bin"
        for directory in (self.codex, self.bin_dir, self.local_bin):
            directory.mkdir(parents=True)
        self.env = {
            **os.environ,
            "HOME": str(self.home),
            "CODEX_HOME": str(self.codex),
            "PATH": f"{self.bin_dir}:{os.environ.get('PATH', '')}",
        }
        self.env.pop("TMUX_PANE", None)

    def _create_thread_db(self, thread_id, rollout_path):
        db_path = self.codex / "state_5.sqlite"
        with closing(sqlite3.connect(db_path)) as db:
            db.execute("CREATE TABLE IF NOT EXISTS threads (id TEXT PRIMARY KEY, rollout_path TEXT)")
            db.execute(
                "INSERT OR REPLACE INTO threads (id, rollout_path) VALUES (?, ?)",
                (thread_id, str(rollout_path)),
            )
            db.commit()

    def _call_stdio(self, script_path, requests, timeout=5.0):
        proc = subprocess.Popen(
            [sys.executable, "-u", str(script_path)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=self.env,
        )
        timings = []
        replies = []
        try:
            for req in requests:
                start = time.monotonic()
                proc.stdin.write(json.dumps(req) + "\n")
                proc.stdin.flush()
                if "id" in req:
                    line = proc.stdout.readline()
                    timings.append(time.monotonic() - start)
                    replies.append(json.loads(line))
        finally:
            proc.stdin.close()
            try:
                proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=2)
            proc.stdout.close()
            proc.stderr.close()
        return replies, timings

    def test_resources_read_does_not_block_on_slow_rollout_or_subprocesses(self):
        # Hold the SQLite DB lock in another connection and install slow git/lsof/lan-ip/codex stubs.
        rollout = self.codex / "rollout-slow.jsonl"
        rollout.write_text("", encoding="utf-8")
        self._create_thread_db("thread-1", rollout)
        make_executable(self.local_bin / "lan-ip", "#!/bin/sh\nsleep 2\necho 192.0.2.10\n")
        make_executable(self.bin_dir / "lsof", "#!/bin/sh\nsleep 2\n")
        make_executable(self.bin_dir / "git", "#!/bin/sh\nsleep 2\n")
        make_executable(self.bin_dir / "codex", "#!/bin/sh\nsleep 10\n")
        repo_dir = self.root / "repo"
        repo_dir.mkdir()

        lock_conn = sqlite3.connect(self.codex / "state_5.sqlite")
        lock_conn.execute("BEGIN EXCLUSIVE")
        self.addCleanup(lock_conn.close)

        requests = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "resources/read",
                "params": {
                    "uri": "ui://claude-footer/footer",
                    "_meta": {"com.openai/codex-statusline-state": make_state("thread-1", repo_dir)},
                },
            },
        ]
        # subprocess.run(timeout=0.45) sleeps ~0.45s per command sequentially on the old main thread
        # (git rev-parse + lan-ip + lsof + git remote + git branch = ~2.25s, plus sqlite busy wait).
        replies, timings = self._call_stdio(SCRIPT, requests)
        self.assertLess(
            timings[1],
            0.5,
            f"resources/read blocked for {timings[1]:.3f}s",
        )
        tree = json.loads(replies[1]["result"]["contents"][0]["text"])
        self.assertIn("A6.3l", flatten_text(tree))

    def test_follow_up_render_populates_background_results(self):
        repo_dir = self.root / "demo-repo"
        repo_dir.mkdir()
        rollout = self.codex / "rollout-demo.jsonl"
        events = [
            {"type": "compacted", "payload": {}},
            {"type": "event_msg", "payload": {"type": "task_started"}},
            {
                "type": "token_usage_record",
                "payload": {"turn_token_usage": {"output_tokens": 200}},
            },
            {
                "type": "event_msg",
                "timestamp": "2026-12-18T19:00:00+00:00",
                "payload": {"type": "task_complete", "duration_ms": 2000},
            },
        ]
        rollout.write_text(
            "\n".join(json.dumps(event) for event in events) + "\n",
            encoding="utf-8",
        )
        self._create_thread_db("thread-1", rollout)
        make_executable(self.local_bin / "lan-ip", "#!/bin/sh\necho 192.0.2.42\n")
        make_executable(self.bin_dir / "lsof", "#!/bin/sh\nexit 0\n")
        make_executable(
            self.bin_dir / "git",
            f"""#!/bin/sh
case "$*" in
  *"rev-parse --show-toplevel"*) echo "{repo_dir}" ;;
  *"config --get remote.origin.url"*) echo "https://github.com/example/demo-repo.git" ;;
  *"branch --show-current"*) echo "main" ;;
esac
""",
        )
        make_executable(
            self.bin_dir / "codex",
            """#!/bin/sh
exec python3 -c '
import json, sys
for line in sys.stdin:
    req = json.loads(line)
    if req.get("id") == 2:
        print(json.dumps({"id": 2, "result": {"account": {"email": "tester@example.com"}}}), flush=True)
'
""",
        )
        state = make_state("thread-1", repo_dir)
        module = load_module()
        module.HOME = self.home
        expected_ip = module.lan_ip()
        expected_tokens = ("tester", expected_ip, "ϟ100", "⟳1", "demo-repo#main")
        requests = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "resources/read",
                "params": {
                    "uri": "ui://claude-footer/footer",
                    "_meta": {"com.openai/codex-statusline-state": state},
                },
            },
        ]
        proc = subprocess.Popen(
            [sys.executable, "-u", str(SCRIPT)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=self.env,
        )
        try:
            for req in requests:
                proc.stdin.write(json.dumps(req) + "\n")
                proc.stdin.flush()
                proc.stdout.readline()
            deadline = time.monotonic() + 3.0
            rendered = ""
            req_id = 3
            while time.monotonic() < deadline:
                time.sleep(0.1)
                proc.stdin.write(
                    json.dumps(
                        {
                            "jsonrpc": "2.0",
                            "id": req_id,
                            "method": "resources/read",
                            "params": {
                                "uri": "ui://claude-footer/footer",
                                "_meta": {"com.openai/codex-statusline-state": state},
                            },
                        }
                    )
                    + "\n"
                )
                proc.stdin.flush()
                reply = json.loads(proc.stdout.readline())
                req_id += 1
                rendered = flatten_text(json.loads(reply["result"]["contents"][0]["text"]))
                if all(token in rendered for token in expected_tokens):
                    break
            for token in expected_tokens:
                self.assertIn(token, rendered)
        finally:
            proc.stdin.close()
            proc.wait(timeout=3)
            proc.stdout.close()
            proc.stderr.close()

    def test_background_cache_guards_in_flight_and_eviction(self):
        module = load_module()
        cache = module.BackgroundCache(maxsize=1, interval=0.0)
        started = threading.Event()
        release = threading.Event()
        calls = 0

        def slow_compute():
            nonlocal calls
            calls += 1
            started.set()
            release.wait(timeout=2)
            return "stale-value"

        self.assertEqual(cache.get("first", slow_compute, "initial"), "initial")
        self.assertTrue(started.wait(timeout=1))
        # Repeat calls for the same key and evict it with a second key while running.
        self.assertEqual(cache.get("first", slow_compute, "initial"), "initial")
        self.assertEqual(cache.get("second", lambda: "second-val", "pending"), "pending")
        self.assertEqual(calls, 1)
        release.set()
        # Wait for slow_compute to finish after eviction.
        deadline = time.monotonic() + 1.0
        while cache._busy and time.monotonic() < deadline:
            time.sleep(0.01)
        # Re-inserting "first" must start fresh rather than resurrecting the evicted result.
        self.assertEqual(cache.get("first", lambda: "fresh", "initial"), "initial")
        deadline = time.monotonic() + 1.0
        while time.monotonic() < deadline:
            if cache.get("first", lambda: "fresh", "initial") == "fresh":
                return
            time.sleep(0.02)
        self.fail("evicted entry was not refreshed after the prior worker finished")

    def test_account_cache_retries_empty_with_backoff_then_stops(self):
        module = load_module()
        now = 100.0
        orig_monotonic = module.time.monotonic
        module.time.monotonic = lambda: now
        self.addCleanup(setattr, module.time, "monotonic", orig_monotonic)
        cache = module.BackgroundCache(
            maxsize=1, interval=None, next_delay=module._account_delay
        )
        attempts = []

        def compute():
            attempts.append(now)
            return "" if len(attempts) == 1 else "acct"

        self.assertEqual(cache.get("account", compute, ""), "")
        deadline = orig_monotonic() + 1.0
        while cache._busy and orig_monotonic() < deadline:
            time.sleep(0.01)
        self.assertEqual(len(attempts), 1)
        # Before the 5s retry delay, no retry starts.
        now = 104.9
        self.assertEqual(cache.get("account", compute, ""), "")
        self.assertEqual(len(attempts), 1)
        # At 5s, retry runs and caches the non-empty account name permanently.
        now = 105.0
        self.assertEqual(cache.get("account", compute, ""), "")
        deadline = orig_monotonic() + 1.0
        while cache._busy and orig_monotonic() < deadline:
            time.sleep(0.01)
        self.assertEqual(len(attempts), 2)
        now = 999.0
        self.assertEqual(cache.get("account", compute, ""), "acct")
        self.assertEqual(len(attempts), 2)

    def test_extract_account_name_skips_blank_and_bad_json_lines(self):
        module = load_module()
        lines = [
            b"",
            b"not-json",
            b'["array"]',
            b'{"id": 1, "result": {}}',
            b'{"id": 2, "result": {"account": {"email": "dev@example.com"}}}',
        ]
        self.assertEqual(module._extract_account_name(lines), "dev")
        self.assertIsNone(module._extract_account_name([b"", b"bad"]))

    def test_session_skips_unchanged_recovers_on_truncate_replace_and_bad_line(self):
        module = load_module()
        module.CODEX = self.codex
        rollout = self.codex / "rollout-edge.jsonl"
        line_ok = json.dumps({"type": "compacted", "payload": {}}) + "\n"
        rollout.write_text("not-json\n" + line_ok, encoding="utf-8")
        self._create_thread_db("t-edge", rollout)

        first = module.session("t-edge")
        self.assertEqual(first["count"], 1)
        # Unchanged file must skip opening/reading completely.
        orig_open = Path.open

        def forbid_open(path_self, *args, **kwargs):
            if path_self == rollout.resolve():
                raise AssertionError("unchanged rollout file was reopened")
            return orig_open(path_self, *args, **kwargs)

        Path.open = forbid_open
        try:
            self.assertEqual(module.session("t-edge")["count"], 1)
        finally:
            Path.open = orig_open

        # Truncate to a smaller size: stats must reset and re-read from offset 0.
        rollout.write_text(line_ok, encoding="utf-8")
        self.assertEqual(module.session("t-edge")["count"], 1)
        # Replace inode with two compaction events.
        replacement = self.codex / "rollout-edge.new"
        replacement.write_text(line_ok + line_ok, encoding="utf-8")
        os.replace(replacement, rollout)
        self.assertEqual(module.session("t-edge")["count"], 2)

    def test_format_server_ports_caps_and_prefers_wildcard_ip(self):
        module = load_module()
        project = self.root / "tid-1" / "proj"
        other = self.root / "other"
        endpoints = [(("127.0.0.1", str(3000 + i))) for i in range(10)]
        endpoints.append(("0.0.0.0", "3000"))
        entries = [
            (project, endpoints),
            (other, [("0.0.0.0", "9999")]),
        ]
        parts = module._format_server_ports(entries, project, "tid-1", "192.0.2.5")
        rendered = flatten_text({"children": parts})
        self.assertIn("192.0.2.5:3000", rendered)
        self.assertIn("localhost:3001", rendered)
        self.assertIn("+2", rendered)
        self.assertNotIn("3008", rendered)
        self.assertNotIn("9999", rendered)
        self.assertEqual(module._format_proc_host("0100007F", False), "127.0.0.1")
        self.assertEqual(
            module._format_proc_host("0000000000000000FFFF00000100007F", True),
            "127.0.0.1",
        )
        self.assertEqual(
            module._format_proc_host("00000000000000000000000000000000", True),
            "[::]",
        )

    def test_read_git_skips_remote_and_branch_outside_repo(self):
        module = load_module()
        log = self.root / "git.log"
        make_executable(
            self.bin_dir / "git",
            f'#!/bin/sh\necho "$*" >> "{log}"\nexit 128\n',
        )
        orig_path = os.environ["PATH"]
        os.environ["PATH"] = self.env["PATH"]
        self.addCleanup(os.environ.__setitem__, "PATH", orig_path)
        info = module.read_git(str(self.root), True)
        self.assertEqual(info, {"root": self.root, "url": None, "branch": ""})
        calls = log.read_text(encoding="utf-8").splitlines()
        self.assertEqual(calls, ["--no-optional-locks rev-parse --show-toplevel"])

    def test_render_handles_malformed_snapshot_and_stays_under_limits(self):
        module = load_module()
        bad_state = {
            "thread": {
                "id": "t-bad",
                "workspace": None,
                "model": {"display_name": "GPT-6.3-astra", "reasoning_level": 123},
                "agent": None,
                "usage": {"context": {"context_window_size": 256000, "used_tokens": None}},
            },
            "account": {
                "workspace": None,
                "rate_limits": [
                    None,
                    {
                        "limit_id": "codex",
                        "primary_limit": {
                            "used_percent": 42.0,
                            "window_minutes": 0,
                            "resets_at": time.time() + 3665.5,
                        },
                        "secondary_limit": {
                            "used_percent": float("nan"),
                            "window_minutes": 10080,
                            "resets_at": "bad",
                        },
                    },
                ],
            },
        }
        tree = module.render(bad_state)
        rendered = flatten_text(tree)
        self.assertIn("A6.3", rendered)
        self.assertIn("1h01m", rendered)
        encoded = json.dumps(tree, ensure_ascii=False).encode("utf-8")
        self.assertLessEqual(len(encoded), 65536)

        def count_nodes(node):
            if isinstance(node, dict):
                return 1 + sum(count_nodes(child) for child in node.get("children", []))
            return 1 if node is not None else 0

        self.assertLessEqual(count_nodes(tree), 256)
        self.assertEqual(
            flatten_text(module.gauge({"used_percent": 42.0}, -5, time.time())),
            "-",
        )
        self.assertEqual(
            module.respond("resources/read", {"uri": module.URI, "_meta": None})["contents"][0]["uri"],
            module.URI,
        )

    def test_lan_ip_falls_back_to_script_on_socket_error(self):
        module = load_module()
        module.HOME = self.home
        make_executable(self.local_bin / "lan-ip", "#!/bin/sh\necho 192.0.2.42\n")
        orig_socket = module.socket.socket

        def fail_socket(*_args, **_kwargs):
            raise OSError("no route")

        module.socket.socket = fail_socket
        try:
            self.assertEqual(module.lan_ip(), "192.0.2.42")
        finally:
            module.socket.socket = orig_socket

    def test_broken_pipe_exits_zero(self):
        # Close stdout immediately after sending a request; server must not print a traceback.
        proc = subprocess.Popen(
            [sys.executable, "-u", str(SCRIPT)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=self.env,
        )
        proc.stdout.close()
        try:
            proc.stdin.write(b'{"jsonrpc":"2.0","id":1,"method":"ping"}\n')
            proc.stdin.flush()
        except BrokenPipeError:
            pass
        proc.stdin.close()
        stderr = proc.stderr.read().decode("utf-8", errors="replace")
        proc.stderr.close()
        rc = proc.wait(timeout=3)
        self.assertEqual(rc, 0)
        self.assertEqual(stderr, "")


if __name__ == "__main__":
    unittest.main()
