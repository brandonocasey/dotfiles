"""Exercise the registered Codex title hook against an isolated tmux server."""
import re
import shlex
import signal
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest

REPO = Path(__file__).resolve().parents[2]
HOOKS = json.loads((REPO / "home/dot_codex/hooks.json").read_text())["hooks"]
SCRATCH = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "agents/scratch"


class TmuxCase(unittest.TestCase):
    """An isolated tmux server with the hooks copied under a temporary HOME."""
    prefix = "agent-tmux-test-"
    hooks = ()

    def setUp(self):
        SCRATCH.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(prefix=self.prefix, dir=SCRATCH)
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        # Unix socket paths MUST fit the platform limit even with a long XDG root.
        sockets = tempfile.TemporaryDirectory(prefix="agent-tmux-", dir="/tmp")
        self.addCleanup(sockets.cleanup)
        self.socket = Path(sockets.name) / "tmux.sock"
        self.env = dict(os.environ, HOME=str(self.home), CODEX_HOME=str(self.home / ".codex"),
                        XDG_CACHE_HOME=str(self.home / ".cache"),
                        XDG_CONFIG_HOME=str(self.home / ".config"),
                        XDG_STATE_HOME=str(self.home / ".local/state"),
                        TMUX="", TMUX_PANE="", SSH_TTY="", CLAUDECODE="")
        self.tmux("new-session", "-d", "-s", "original", "sleep 60")
        self.addCleanup(lambda: self.tmux("kill-server", check=False))
        pane = self.tmux("display-message", "-p", "#{pane_id}").strip()
        self.env.update(TMUX=f"{self.socket},0,0", TMUX_PANE=pane)
        hooks = self.home / ".claude/hooks"
        hooks.mkdir(parents=True)
        for name in ("agent-tmux-session", *self.hooks):
            shutil.copyfile(REPO / f"home/dot_claude/hooks/executable_{name}.sh", hooks / f"{name}.sh")
        scripts = self.home / ".config/tmux/scripts"
        scripts.mkdir(parents=True)
        shutil.copyfile(REPO / "home/dot_config/tmux/scripts/executable_tmux-client.sh",
                        scripts / "tmux-client.sh")

    def tmux(self, *args, check=True):
        return subprocess.run(["tmux", "-S", str(self.socket), *args], env=self.env,
                              text=True, capture_output=True, check=check, timeout=5).stdout

    def name(self):
        return self.tmux("display-message", "-p", "-t", self.env["TMUX_PANE"], "#{session_name}").strip()

    def wait_name(self, expected):
        deadline = time.monotonic() + 4
        while time.monotonic() < deadline:
            if self.name() == expected:
                return
            time.sleep(0.03)
        self.assertEqual(self.name(), expected)

    def worktree(self, branch="feat/x-y.1"):
        """A repository with a linked worktree on <branch>; returns (main, worktree)."""
        main = self.home / "repo"
        main.mkdir()
        git = ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-C", str(main)]
        for args in (["init", "-q", "-b", "main"], ["commit", "-q", "--allow-empty", "-m", "init"],
                     ["worktree", "add", "-q", "-b", branch, str(main / ".worktrees" / branch)]):
            subprocess.run(git + args, env=self.env, check=True, capture_output=True, timeout=10)
        return main, main / ".worktrees" / branch

    def worktree_in(self, main, branch):
        tree = main / ".worktrees" / branch
        subprocess.run(["git", "-C", str(main), "worktree", "add", "-q", "-b", branch, str(tree)],
                       env=self.env, check=True, capture_output=True, timeout=10)
        return main, tree


@unittest.skipUnless(shutil.which("tmux") and shutil.which("jq"), "tmux and jq required")
class CodexTmuxSessionTests(TmuxCase):
    prefix = "codex-tmux-test-"
    hooks = ("session-port",)

    def setUp(self):
        super().setUp()
        self.index = self.home / ".codex/session_index.jsonl"
        self.index.parent.mkdir()
        self.ports = self.home / ".cache/claude-statusline"
        self.ports.mkdir(parents=True)
        (self.ports / "port-one").write_text("40000\n")
        (self.ports / "port-two").write_text("40010\n")
        self.parents = []
        self.addCleanup(self.stop_parents)
        driver = self.home / "codex"
        driver.write_text("#!/usr/bin/python3\n" +
                          "import json, subprocess, sys\n" +
                          "for line in sys.stdin:\n" +
                          "    request = json.loads(line)\n" +
                          "    result = subprocess.run(['sh', '-c', request['command']], " +
                          "input=json.dumps(request['payload']), text=True, capture_output=True, timeout=5)\n" +
                          "    print(json.dumps({'code': result.returncode, 'stderr': result.stderr}), flush=True)\n")
        driver.chmod(0o755)
        self.driver = driver
        self.parent = self.start_parent()

    def start_parent(self, pane=None):
        env = dict(self.env)
        if pane:
            env["TMUX_PANE"] = pane
        parent = subprocess.Popen([str(self.driver)], env=env, text=True,
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.parents.append(parent)
        return parent

    def stop_parents(self):
        for parent in self.parents:
            if parent.poll() is None:
                parent.stdin.close()
                parent.wait(timeout=5)
            parent.stdout.close()

    def fire(self, sid="one", event="SessionStart", parent=None, source="startup"):
        command = next(hook["command"] for group in HOOKS[event] for hook in group["hooks"]
                       if "agent-tmux-session.sh codex" in hook["command"])
        payload = dict(session_id=sid, hook_event_name=event, source=source,
                       transcript_path=str(self.home / f"{sid}.jsonl"), cwd=str(self.home))
        parent = parent or self.parent
        parent.stdin.write(json.dumps(dict(command=command, payload=payload)) + "\n")
        parent.stdin.flush()
        self.assertEqual(json.loads(parent.stdout.readline()), dict(code=0, stderr=""))

    def title(self, value, sid="one"):
        with self.index.open("a") as stream:
            stream.write(json.dumps(dict(id=sid, thread_name=value)) + "\n")

    def watcher_pid(self, sid="one"):
        pattern = "^sh " + re.escape(str(self.home / ".claude/hooks/agent-tmux-session.sh"))
        deadline = time.monotonic() + 4
        while True:
            found = subprocess.run(["pgrep", "-f", pattern + " watch-codex " + sid + " "],
                                   text=True, capture_output=True, timeout=5)
            if found.stdout.strip() or time.monotonic() > deadline:
                break
            time.sleep(0.03)
        watchers = found.stdout.splitlines()
        self.assertEqual(len(watchers), 1)
        return int(watchers[0])

    def test_watcher_restores_reservation_pruned_during_suspension(self):
        self.fire()
        reservation = self.ports / "port-one"
        watcher = self.watcher_pid()
        os.kill(watcher, signal.SIGSTOP)
        try:
            os.utime(reservation, (1, 1))
            subprocess.run(["sh", str(self.home / ".claude/hooks/session-port.sh"), "codex"],
                           input=json.dumps(dict(session_id="other", source="startup")),
                           text=True, env=self.env, capture_output=True, check=True, timeout=5)
            self.assertFalse(reservation.exists(), "Suspended reservation was not pruned")
        finally:
            os.kill(watcher, signal.SIGCONT)
        deadline = time.monotonic() + 4
        while not reservation.exists() and time.monotonic() < deadline:
            time.sleep(0.03)
        self.assertTrue(reservation.exists(), "Watcher did not restore its reservation")
        port = reservation.read_text().strip()
        self.assertNotEqual(port, (self.ports / "port-other").read_text().strip())
        self.title("After waking")
        self.wait_name("HOME#After-waking")

    def test_allocates_port_before_title_and_keeps_it_on_resume(self):
        inherited = self.home / "claude-env"
        inherited.write_text("parent environment\n")
        self.stop_parents()
        self.env["CLAUDE_ENV_FILE"] = str(inherited)
        self.parent = self.start_parent()
        self.fire("new")
        deadline = time.monotonic() + 4
        reservation = self.ports / "port-new"
        while not reservation.exists() and time.monotonic() < deadline:
            time.sleep(0.03)
        self.assertTrue(reservation.exists(), "Codex did not reserve a port")
        port = reservation.read_text().strip()
        self.assertRegex(port, r"^4[0-8][0-9][0-9]0$")
        self.assertNotIn(port, ("40000", "40010"))
        self.assertEqual(self.name(), "original")
        self.title("47950 Fix login", "new")
        self.wait_name("HOME#Fix-login")
        self.fire("new", source="resume")
        self.fire("new", event="Stop")
        self.wait_name("HOME#Fix-login")
        self.assertEqual(reservation.read_text().strip(), port)
        self.assertEqual(inherited.read_text(), "parent environment\n")
        os.utime(reservation, (1, 1))
        deadline = time.monotonic() + 4
        while reservation.stat().st_mtime == 1 and time.monotonic() < deadline:
            time.sleep(0.03)
        self.assertGreater(reservation.stat().st_mtime, 1, "Live reservation expired")

    def test_hook_without_codex_parent_names_session(self):
        payload = self.home / "hook-input.json"
        payload.write_text(json.dumps(dict(session_id="one", source="resume", cwd=str(self.home))))
        output = self.home / "hook-output"
        errors = self.home / "hook-errors"
        keys = ("HOME", "CODEX_HOME", "XDG_CACHE_HOME", "XDG_STATE_HOME", "TMUX", "TMUX_PANE")
        command = shlex.join(["env", *(f"{key}={self.env[key]}" for key in keys),
                              "sh", str(self.home / ".claude/hooks/agent-tmux-session.sh"), "codex"])
        for title, name in (("Fix direct hook", "HOME#Fix-direct-hook"), ("", "HOME")):
            with self.subTest(title=title):
                self.title(title)
                self.tmux("run-shell", command + " < " + shlex.quote(str(payload)) +
                          " > " + shlex.quote(str(output)) + " 2> " + shlex.quote(str(errors)))
                self.assertEqual(output.read_text(), "")
                self.assertEqual(errors.read_text(), "")
                self.assertEqual(self.name(), name)

    def test_title_created_after_startup_and_idle_rename(self):
        self.fire()
        self.title("Fix late title")
        self.wait_name("HOME#Fix-late-title")
        self.title("Renamed while idle")
        self.wait_name("HOME#Renamed-while-idle")

    def test_resume_supersedes_previous_session(self):
        self.title("First session")
        self.fire()
        self.wait_name("HOME#First-session")
        self.title("Second session", "two")
        self.fire("two")
        self.wait_name("HOME#Second-session")
        self.title("Stale first title")
        self.title("Current second title", "two")
        self.wait_name("HOME#Current-second-title")
        time.sleep(1.2)
        self.assertEqual(self.name(), "HOME#Current-second-title")

    def test_active_pane_selects_session_title(self):
        self.title("First pane")
        self.fire()
        self.wait_name("HOME#First-pane")
        pane = self.tmux("split-window", "-d", "-P", "-F", "#{pane_id}", "sleep 60").strip()
        self.title("Second pane", "two")
        self.fire("two", parent=self.start_parent(pane))
        time.sleep(1.2)
        self.assertEqual(self.name(), "HOME#First-pane")
        self.tmux("select-pane", "-t", pane)
        self.wait_name("HOME#Second-pane")
        self.tmux("select-pane", "-t", self.env["TMUX_PANE"])
        self.wait_name("HOME#First-pane")

    def test_fast_pane_switch_restores_title_between_watcher_ticks(self):
        first = self.env["TMUX_PANE"]
        second = self.tmux("split-window", "-d", "-P", "-F", "#{pane_id}", "sleep 60").strip()
        self.title("First pane")
        self.title("Second pane", "two")
        self.fire()
        self.wait_name("HOME#First-pane")
        deadline = time.monotonic() + 4
        while self.tmux("display-message", "-p", "#{@codex_title_pane}").strip() != first:
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.01)
        watcher = self.watcher_pid()
        # The first watcher MUST never observe its pane inactive during this switch.
        os.kill(watcher, signal.SIGSTOP)
        try:
            self.fire("two", parent=self.start_parent(second))
            self.tmux("select-pane", "-t", second)
            self.wait_name("HOME#Second-pane")
            self.tmux("select-pane", "-t", first)
        finally:
            os.kill(watcher, signal.SIGCONT)
        self.wait_name("HOME#First-pane")

    def test_manual_name_survives_until_title_changes(self):
        self.title("Agent title")
        self.fire()
        self.wait_name("HOME#Agent-title")
        self.tmux("rename-session", "Manual name")
        time.sleep(1.2)
        self.assertEqual(self.name(), "Manual name")
        self.title("Changed agent title")
        self.wait_name("HOME#Changed-agent-title")

    def test_duplicate_and_unsafe_title(self):
        self.tmux("new-session", "-d", "-s", "HOME##Fix-v1_2-issue", "sleep 60")
        self.title("Fix v1.2: #issue!")
        self.fire()
        self.wait_name("HOME#Fix-v1_2-issue-2")

    def test_partial_index_recovers(self):
        self.index.write_text('{"id":')
        self.fire()
        self.index.write_text('{"id":\n{"id":"one","thread_name":"Recovered title"}\n')
        self.wait_name("HOME#Recovered-title")

    def test_empty_and_invalid_titles_wait_for_valid_title(self):
        self.index.write_text('{"id":"one","thread_name":null}\n')
        self.fire()
        self.title("")
        time.sleep(1.2)
        self.assertEqual(self.name(), "HOME")
        self.title("Valid title")
        self.wait_name("HOME#Valid-title")

    def test_claude_custom_title_still_wins(self):
        transcript = self.home / "claude.jsonl"
        transcript.write_text('{"type":"ai-title","aiTitle":"Automatic"}\n'
                              '{"type":"custom-title","customTitle":"Claude custom title"}\n')
        subprocess.run(["sh", str(self.home / ".claude/hooks/agent-tmux-session.sh"), "claude"],
                       input=json.dumps(dict(session_id="claude", transcript_path=str(transcript))),
                       text=True, env=self.env, cwd=self.home, check=True, timeout=5)
        self.assertEqual(self.name(), "HOME#Claude-custom-title")

    def test_parent_exit_stops_syncing(self):
        self.title("Before exit")
        self.fire()
        self.wait_name("HOME#Before-exit")
        self.parent.stdin.close()
        self.parent.wait(timeout=5)
        self.title("After exit")
        time.sleep(1.2)
        self.assertEqual(self.name(), "HOME#Before-exit")


@unittest.skipUnless(shutil.which("tmux") and shutil.which("jq"), "tmux and jq required")
class ClaudePortNameTests(TmuxCase):
    prefix = "claude-port-test-"
    hooks = ("auto-title", "session-port")

    def setUp(self):
        super().setUp()
        self.state = self.home / ".local/state/agents/auto-title"
        self.state.mkdir(parents=True)
        self.ports = self.home / ".cache/claude-statusline"
        self.ports.mkdir(parents=True)
        # Haiku MUST never run here; these cases all end before it would.
        bindir = self.home / "bin"
        bindir.mkdir()
        (bindir / "claude").write_text("#!/bin/sh\nexit 1\n")
        (bindir / "claude").chmod(0o755)
        self.env["PATH"] = str(bindir) + os.pathsep + self.env["PATH"]
        self.env.pop("CLAUDE_CODE_SESSION_ATTENDED", None)
        self.env.pop("CLAUDE_JOB_DIR", None)
        self.port("one", "47950")

    def port(self, sid, value):
        (self.ports / f"port-{sid}").write_text(value + "\n")

    def run_hook(self, hook, *args, payload=None):
        return subprocess.run(["sh", str(self.home / f".claude/hooks/{hook}.sh"), *args],
                              input=json.dumps(payload or {}), text=True, env=self.env,
                              capture_output=True, cwd=self.home, check=True, timeout=10).stdout

    def plain(self, title):
        return self.run_hook("agent-tmux-session", "plain", title)

    def prompt(self, old, text="hi", sid="one", transcript="missing.jsonl"):
        out = self.run_hook("auto-title", payload=dict(
            session_id=sid, session_title=old, prompt=text, cwd=str(self.home),
            transcript_path=str(self.home / transcript)))
        return json.loads(out)["hookSpecificOutput"]["sessionTitle"] if out else None

    def test_plain_titles(self):
        cases = {"Fix login": "Fix-login", "": "", "47950": "", "41230 Fix login": "Fix-login",
                 "47950  Two spaces": "Two-spaces", "40005 Not a block": "40005-Not-a-block",
                 "123 apples": "123-apples", "49000 Out of range": "49000-Out-of-range",
                 "419990 Six digits": "419990-Six-digits", "Fix  login": "Fix-login",
                 "Fix - login": "Fix-login", "Fix login. ": "Fix-login", "47950-feat/x": "feat/x"}
        for title, expected in cases.items():
            self.assertEqual(self.plain(title), expected, title)
        self.assertEqual(self.run_hook("agent-tmux-session", "bare", "41230 Fix"), "Fix")

    def test_headless_session_keeps_its_title(self):
        self.env["CLAUDE_CODE_SESSION_ATTENDED"] = "0"
        out = self.run_hook("session-port", payload=dict(
            session_id="two", source="startup", session_title="Fix-login"))
        self.assertEqual(out, "")
        transcript = self.home / "claude.jsonl"
        transcript.write_text("")
        self.run_hook("agent-tmux-session", "claude",
                      payload=dict(session_id="one", transcript_path=str(transcript)))
        self.assertEqual(self.name(), "original")

    def test_headless_run_leaves_parent_session_name(self):
        self.tmux("rename-session", "47950 Fix login")
        self.tmux("set-option", "@agent_orig_name", "main")
        self.tmux("set-option", "@agent_name", "47950 Fix login")
        self.env["CLAUDE_CODE_SESSION_ATTENDED"] = "0"
        self.run_hook("agent-tmux-session", "restore", payload=dict(session_id="child", reason="other"))
        self.assertEqual(self.name(), "47950 Fix login")
        del self.env["CLAUDE_CODE_SESSION_ATTENDED"]
        self.run_hook("agent-tmux-session", "restore", payload=dict(session_id="one", reason="other"))
        self.assertEqual(self.name(), "main")

    def test_background_session_is_named(self):
        self.env.update(CLAUDE_CODE_SESSION_ATTENDED="0", CLAUDE_JOB_DIR=str(self.home / "job"))
        transcript = self.home / "claude.jsonl"
        transcript.write_text('{"type":"custom-title","customTitle":"Fix login"}\n')
        self.run_hook("agent-tmux-session", "claude",
                      payload=dict(session_id="one", transcript_path=str(transcript)))
        self.assertEqual(self.name(), "HOME#Fix-login")

    def test_claude_hook_names_tmux_session_without_port(self):
        transcript = self.home / "claude.jsonl"
        transcript.write_text("")
        self.run_hook("agent-tmux-session", "claude",
                      payload=dict(session_id="one", transcript_path=str(transcript)))
        self.assertEqual(self.name(), "HOME")
        transcript.write_text('{"type":"custom-title","customTitle":"41230 Fix v1.2: login"}\n')
        self.run_hook("agent-tmux-session", "claude",
                      payload=dict(session_id="one", transcript_path=str(transcript)))
        self.assertEqual(self.name(), "HOME#Fix-v1_2-login")

    def test_port_only_custom_title_is_no_title(self):
        transcript = self.home / "claude.jsonl"
        transcript.write_text('{"type":"ai-title","aiTitle":"Native title"}\n'
                              '{"type":"custom-title","customTitle":"47950"}\n')
        payload = dict(session_id="one", transcript_path=str(transcript))
        self.run_hook("agent-tmux-session", "claude", payload=payload)
        self.assertEqual(self.name(), "HOME#native-title")
        self.titled("haiku title")
        self.run_hook("agent-tmux-session", "claude", payload=payload)
        self.assertEqual(self.name(), "HOME#haiku-title")

    def test_set_and_sync_drop_port(self):
        self.run_hook("agent-tmux-session", "set", "Haiku title", "HOME")
        self.assertEqual(self.name(), "HOME#Haiku-title")
        self.run_hook("agent-tmux-session", "sync", "47950", "one")
        self.assertEqual(self.name(), "HOME#Haiku-title")
        self.run_hook("agent-tmux-session", "sync", "Renamed", "one")
        self.assertEqual(self.name(), "HOME#Renamed")

    def test_session_start_reserves_port_without_naming(self):
        env_file = self.home / "claude-env"
        self.env["CLAUDE_ENV_FILE"] = str(env_file)
        for source in ("startup", "resume", "compact"):
            with self.subTest(source=source):
                out = self.run_hook("session-port", payload=dict(
                    session_id="two", source=source, session_title="40000 Old name"))
                self.assertEqual(out, "")
        port = (self.ports / "port-two").read_text().strip()
        self.assertIn(f"export PORT={port}\n", env_file.read_text())

    def test_user_name_stays_as_typed_and_is_never_refreshed(self):
        self.haiku("a haiku title")
        self.assertEqual(self.prompt("47950 My name"), "My name")
        for _ in range(12):
            self.assertIsNone(self.prompt("My name", text="please fix the login page bug"))
        self.assertEqual(self.asked(), [])

    def test_pasted_text_is_a_prompt(self):
        self.haiku("fix failing build")
        paste = '<pasted_content id="a1">\n<b>ERROR</b> ' + "x" * 3000 + '\n</pasted_content id="a1">\nwhy does this fail'
        self.prompt("", text=paste)
        self.settle()
        self.assertIn("ERROR", self.asked()[0])
        self.assertIn("why does this fail", self.asked()[0])
        self.assertNotIn("pasted_content", self.asked()[0])
        self.assertEqual(self.prompt("", text="ok"), "HOME: fix failing build")
        self.prompt("", text="<div> is not centered on the page", sid="two")
        self.settle("two")
        self.assertEqual(len(self.asked()), 2)

    def test_title_about_usage_limits_is_kept(self):
        for number, (answer, kept) in enumerate({"fix usage limit display": True, "You've hit your limit": False,
                                                 "Claude AI usage limit reached": False}.items()):
            self.haiku(answer)
            self.prompt("", text="please fix the limit display", sid=f"s{number}")
            self.settle(f"s{number}")
            self.assertEqual((self.state / f"s{number}.title").exists(), kept, answer)

    def haiku(self, answer):
        """Haiku answers <answer>; what it was asked is added to haiku.log."""
        (self.home / "bin/claude").write_text(
            f"#!/bin/sh\n{{ printf -- '---\\n'; cat; }} >>{self.home}/haiku.log\necho {shlex.quote(answer)}\n")

    def asked(self):
        log = self.home / "haiku.log"
        return log.read_text().split("---\n")[1:] if log.exists() else []

    def settle(self, sid="one"):
        deadline = time.monotonic() + 8
        while (self.state / f"{sid}.busy").exists() and time.monotonic() < deadline:
            time.sleep(0.03)
        self.assertFalse((self.state / f"{sid}.busy").exists())

    def titled(self, topic="fix login page", project="HOME", sid="one"):
        """Session <sid> already has an automatic title."""
        title = f"{project}: {topic}"
        (self.state / f"{sid}.haiku").write_text(topic + "\n")
        (self.state / f"{sid}.title").write_text(title + "\n")
        (self.state / f"{sid}.autos").write_text(self.plain(title).rstrip("\n") + "\n")
        return title

    def test_topic_names_claude_and_tmux(self):
        self.haiku("Edit Battle Network saves.")
        self.assertIsNone(self.prompt("", text="please support battle network saves"))
        self.settle()
        self.wait_name("HOME#edit-Battle-Network-saves")
        self.assertEqual(self.prompt("", text="ok"), "HOME: edit Battle Network saves")
        self.assertIsNone(self.prompt("HOME: edit Battle Network saves", text="ok"))
        self.assertEqual(len(self.asked()), 1)

    def test_notices_and_greetings_do_not_name(self):
        self.haiku("a wrong title")
        for text in ("<task-notification> <task-id>b8</task-id> disk scan has completed",
                     '<agent-message from="a1">the build is done and green</agent-message>',
                     '<channel source="x">please look at this now</channel>',
                     "Another Claude session sent a message about the build",
                     "[Request interrupted by user for tool use]", "/clear now and start over", "hi there"):
            self.assertIsNone(self.prompt("", text=text), text)
        self.assertEqual(self.asked(), [])

    def test_slash_command_is_named_by_its_pull_request(self):
        agt = self.home / "bin/agt"
        agt.write_text(f"#!/bin/sh\necho \"$@\" >>{self.home}/agt.log\necho 'fix: keep checksum'\n")
        agt.chmod(0o755)
        self.haiku("review PR 41, keep checksum")
        url = "https://git.example/o/r/pulls/41"
        cases = {"/review-auto 41": "41", "/review-fix --fix #41 now": "41", f"/pr-fix {url} please": url,
                 "/plugin:review 41": "41", "/review PR 41": "41",
                 "/review the last 3 commits": None, "/ship bump node to 22": None, "/preview 8080": None, "/disk-cleanup": None, "/goal fix 41 bugs": None}
        for number, (text, wanted) in enumerate(cases.items()):
            (self.home / "agt.log").write_text("")
            self.prompt("", text=text, sid=f"s{number}")
            self.settle(f"s{number}")
            looked_up = (self.home / "agt.log").read_text()
            self.assertEqual(f" pr show {wanted} --pick title" in looked_up, wanted is not None, text)
            self.assertEqual("<pull_request>PR 41: fix: keep checksum</pull_request>" in self.asked()[-1],
                             wanted is not None, text)
            self.assertIn(text, self.asked()[-1])
        self.assertEqual(self.prompt("", sid="s0"), "HOME: review PR 41, keep checksum")

    def test_every_tenth_prompt_refreshes_the_title(self):
        title = self.titled()
        self.haiku("add dark mode")
        for _ in range(9):
            self.assertIsNone(self.prompt(title, text="ok"))
            self.prompt(title, text="<task-notification>not a prompt</task-notification>")
        self.assertEqual(self.asked(), [])
        self.prompt(title, text="now add dark mode")
        self.settle()
        self.assertIn("<current_title>fix login page</current_title>", self.asked()[0])
        self.wait_name("HOME#add-dark-mode")
        # The replaced title is still known as automatic.
        self.assertEqual(self.prompt(title, text="ok"), "HOME: add dark mode")
        self.assertEqual(len(self.asked()), 1)

    def test_refresh_keeps_a_title_that_fits(self):
        title = self.titled()
        (self.state / "one.count").write_text("9\n")
        self.haiku("KEEP")
        self.prompt(title, text="ok")
        self.settle()
        self.assertEqual(len(self.asked()), 1)
        self.assertIsNone(self.prompt(title, text="ok"))

    def test_failed_haiku_call_is_retried(self):
        self.prompt("", text="please fix the login page bug")
        self.settle()
        self.assertFalse((self.state / "one.title").exists())
        self.haiku("fix login page")
        self.prompt("", text="please fix the login page bug")
        self.settle()
        self.assertEqual(self.prompt("", text="ok"), "HOME: fix login page")

    def test_rename_while_haiku_works_wins(self):
        transcript = self.home / "claude.jsonl"
        transcript.write_text("")
        self.haiku("haiku title")
        fake = self.home / "bin/claude"
        fake.write_text(fake.read_text().replace("echo ", "sleep 0.5\necho "))
        self.prompt("", text="please fix the login page bug", transcript="claude.jsonl")
        transcript.write_text('{"type":"custom-title","customTitle":"Mine"}\n')
        self.settle()
        self.assertFalse((self.state / "one.title").exists())
        self.assertEqual(self.name(), "original")
        self.assertIsNone(self.prompt("Mine", transcript="claude.jsonl"))

    def test_haiku_sees_recent_prompts_from_the_transcript(self):
        rows = ["make saves editable", "<task-notification>noise</task-notification>",
                "<command-message>goal</command-message> <command-name>/goal</command-name> "
                "<command-args>support exports</command-args>"]
        (self.home / "claude.jsonl").write_text("".join(
            json.dumps(dict(type="user", message=dict(content=row))) + "\n" for row in rows)
            + json.dumps(dict(type="user", isMeta=True, message=dict(content="hidden"))) + "\n")
        self.haiku("edit saves")
        self.prompt("", text="and now the last one", transcript="claude.jsonl")
        self.settle()
        self.assertIn("<prompts>\nmake saves editable\n/goal support exports\nand now the last one\n</prompts>",
                      self.asked()[0])

    def pr_opened(self, command, stdout, transcript="missing.jsonl", **extra):
        self.run_hook("auto-title", "branch", payload=dict(
            session_id="one", hook_event_name="PostToolUse", tool_name="Bash", cwd=str(self.home),
            transcript_path=str(self.home / transcript), tool_input=dict(command=command),
            tool_response=dict(stdout=stdout), **extra))
        self.settle()

    def test_opening_a_pull_request_refreshes_once(self):
        title = self.titled()
        agt = self.home / "bin/agt"
        agt.write_text("#!/bin/sh\necho 'feat: dark mode'\n")
        agt.chmod(0o755)
        self.haiku("add dark mode")
        url = "https://git.example/o/r/pull/7"
        self.pr_opened("gh pr view 7", url)
        self.pr_opened("echo 'pr create'", url)
        self.pr_opened("gh pr create --fill", "failed")
        self.pr_opened("rg 'gh pr create ' test", f'one.py: url = "{url}"\n+  "url": "{url}",\n {url}\n{url} is open\n')
        self.pr_opened("gh pr create --help; gh pr view --json url --jq .url", url)
        self.pr_opened("agt pr create --title x; agt pr list", json.dumps(dict(items=[dict(number=7, url=url)])))
        self.assertEqual(self.asked(), [])
        earlier = "https://git.example/o/r/pull/6"
        self.pr_opened("git push && gh pr create --fill; agt -C /x pr create --title x",
                       f"{earlier}\n{json.dumps(dict(number=7, url=url))}\n")
        self.assertEqual((self.state / "one.prs").read_text(), f"{earlier}\n{url}\n")
        self.assertIn("<opened_pull_request>PR 7: feat: dark mode</opened_pull_request>", self.asked()[0])
        self.pr_opened("gh pr create --fill", url)
        self.assertEqual(len(self.asked()), 1)
        self.assertEqual(self.prompt(title, text="ok"), "HOME: add dark mode")

    def test_missed_pull_request_refresh_is_made_up_for(self):
        title = self.titled()
        url = "https://git.example/o/r/pulls/7"
        self.pr_opened("tea pulls create --title x", url)
        self.assertEqual((self.state / "one.prs").read_text(), url + "\n")
        self.assertTrue((self.state / "one.pr").exists())
        self.haiku("KEEP")
        self.prompt(title, text="ok")
        self.settle()
        self.assertFalse((self.state / "one.pr").exists())
        self.prompt(title, text="ok")
        self.settle()
        self.assertEqual(len(self.asked()), 1)

    def test_pull_request_of_a_user_named_session_is_recorded(self):
        (self.home / "claude.jsonl").write_text('{"type":"custom-title","customTitle":"Mine"}\n')
        self.haiku("a haiku title")
        url = "https://git.example/o/r/pull/7"
        self.pr_opened("gh pr create --fill", url, transcript="claude.jsonl")
        self.assertEqual(self.asked(), [])
        self.assertEqual((self.state / "one.prs").read_text(), url + "\n")

    def test_pull_request_of_a_failed_call_is_recorded(self):
        self.haiku("KEEP")
        url = "https://git.example/o/r/pull/7"
        self.run_hook("auto-title", "branch", payload=dict(
            session_id="one", hook_event_name="PostToolUseFailure", tool_name="Bash", cwd=str(self.home),
            tool_input=dict(command="gh pr create --fill && gh pr checks"), error=f"Exit code 8\n{url}\nlint pending"))
        self.settle()
        self.assertEqual((self.state / "one.prs").read_text(), url + "\n")

    def test_names_from_the_old_hook_are_replaced(self):
        (self.state / "one.haiku").write_text("Fix-login\n")
        (self.state / "one.named").write_text("feat/x-y.1\n")
        self.haiku("add dark mode")
        self.prompt("feat/x-y.1", text="please add a dark mode")
        self.settle()
        self.assertEqual(self.prompt("feat/x-y.1", text="ok"), "HOME: add dark mode")

    def test_haiku_title_starts_lowercase_but_keeps_names(self):
        cases = {"Fix login page": "fix login page", "GitHub sync fails": "GitHub sync fails",
                 "PROJ-123 is open": "PROJ-123 is open", "iOS build breaks": "iOS build breaks",
                 "HOME: Fix it": "fix it"}
        for number, (answer, expected) in enumerate(cases.items()):
            self.haiku(answer)
            self.prompt("47950", text="please fix the login page bug", sid=f"s{number}")
            self.settle(f"s{number}")
            self.assertEqual((self.state / f"s{number}.title").read_text(), f"HOME: {expected}\n", answer)

    def test_part_names(self):
        cases = {"45060 Fix login": "Fix login Part 2", "Fix login Part 2": "Fix login Part 3",
                 "Fix-login-Part-2": "Fix-login Part 3", "47950 feat/x Part 9": "feat/x Part 10",
                 "Part 2": "Part 2 Part 2", "Fix Part 0": "Fix Part 0 Part 2", "": "", "45060": ""}
        for title, expected in cases.items():
            self.assertEqual(self.run_hook("agent-tmux-session", "part", title), expected, title)
        long = self.run_hook("agent-tmux-session", "part", "word " * 20 + "Part 99")
        self.assertTrue(long.endswith(" Part 100"), long)
        self.assertLessEqual(len(long), 60)
        self.assertLessEqual(len(self.run_hook("agent-tmux-session", "part", "x" * 80)), 60)

    def cleared(self, old="HOME: fix login page"):
        self.run_hook("auto-title", "new", payload=dict(session_id="one", source="clear", session_title=old))
        return old

    def test_clear_names_new_work_from_its_prompt(self):
        old = self.cleared()
        self.haiku("add dark mode")
        interim = self.prompt(old, text="please add a dark mode to it")
        self.assertEqual(interim, "HOME: please add a dark mode to it")
        self.settle()
        self.assertIn("<previous_session>fix login page</previous_session>", self.asked()[0])
        self.assertEqual(self.prompt(interim, text="ok"), "HOME: add dark mode")

    def test_clear_continues_as_next_part(self):
        old = self.cleared()
        self.haiku("CONTINUE")
        self.assertIsNone(self.prompt(old, text="continue"))
        self.settle()
        self.assertEqual(self.prompt(old, text="ok"), "HOME: fix login page Part 2")

    def test_startup_records_no_cleared_name(self):
        self.run_hook("auto-title", "new", payload=dict(
            session_id="one", source="startup", session_title="Named with -n"))
        self.assertFalse((self.state / "one.cleared").exists())

    def test_part_drops_the_project_of_another_worktree(self):
        main, _ = self.worktree()
        self.env["CLAUDE_PID"] = "4242"
        # Resuming in a new process restores the worktree's project.
        (self.state / "zero.named-project").write_text("other\n")
        self.run_hook("auto-title", "new", payload=dict(session_id="zero", source="resume", cwd=str(main)))
        old = self.cleared("other: edit saves")
        self.haiku("CONTINUE")
        self.run_hook("auto-title", payload=dict(session_id="one", session_title=old, prompt="continue", cwd=str(main)))
        self.settle()
        self.assertEqual((self.state / "one.title").read_text(), "repo: edit saves Part 2\n")

    def test_second_pull_request_opened_meanwhile_is_kept(self):
        self.titled()
        self.haiku("KEEP")
        fake = self.home / "bin/claude"
        fake.write_text(fake.read_text().replace("echo ", "sleep 1\necho "))
        for number in (1, 2):
            self.run_hook("auto-title", "branch", payload=dict(
                session_id="one", hook_event_name="PostToolUse", cwd=str(self.home),
                tool_input=dict(command="gh pr create"),
                tool_response=dict(stdout=f"https://git.example/o/r/pull/{number}")))
        self.settle()
        self.assertEqual((self.state / "one.pr").read_text(), "https://git.example/o/r/pull/2\n")

    def test_tmux_drops_the_old_name_after_clear(self):
        transcript = self.home / "claude.jsonl"
        transcript.write_text('{"type":"custom-title","customTitle":"45060 Old"}\n')
        payload = dict(session_id="one", transcript_path=str(transcript))
        self.run_hook("agent-tmux-session", "claude",
                      payload=dict(payload, source="clear", session_title="45060 Old"))
        self.assertEqual(self.name(), "HOME")
        self.cleared("45060 Old")
        self.run_hook("agent-tmux-session", "claude", payload=payload)
        self.assertEqual(self.name(), "HOME")
        self.run_hook("agent-tmux-session", "sync", "45060 Old", "one")
        self.assertEqual(self.name(), "HOME")
        self.run_hook("agent-tmux-session", "sync", "Renamed", "one")
        self.assertEqual(self.name(), "HOME#Renamed")

    def test_sync_shows_the_newest_automatic_title(self):
        title = self.titled("add dark mode")
        with (self.state / "one.autos").open("a") as stream:
            stream.write("HOME:-fix-login-page\n")
        for shown in ("HOME: fix login page", title):
            self.run_hook("agent-tmux-session", "sync", shown, "one")
            self.assertEqual(self.name(), "HOME#add-dark-mode")

    def bash_done(self, stdout, sid="one", transcript="missing.jsonl"):
        self.run_hook("auto-title", "branch", payload=dict(
            session_id=sid, hook_event_name="PostToolUse", tool_name="Bash",
            transcript_path=str(self.home / transcript),
            tool_input=dict(command="agt worktree create x"),
            tool_response=dict(stdout=stdout, stderr="", interrupted=False)))

    def test_cut_never_splits_a_character(self):
        for title in ("é" * 40, "€" * 30, "😀" * 20, "a" + "é" * 40):
            out = self.run_hook("agent-tmux-session", "tidy", title, "55").rstrip("\n")
            self.assertTrue(title.startswith(out) and len(out.encode()) <= 55, out)

    def test_subagent_worktree_leaves_session_name(self):
        _, tree = self.worktree()
        line = json.dumps(dict(path=str(tree), branch="feat/x-y.1", reused=False))
        self.run_hook("auto-title", "branch", payload=dict(
            session_id="one", agent_id="a1", hook_event_name="PostToolUse",
            tool_response=dict(stdout=line + "\n")))
        self.assertFalse((self.state / "one.named-project").exists())
        self.assertEqual(self.name(), "original")

    def test_agt_lookalike_output_is_ignored(self):
        main, tree = self.worktree()
        decoys = [dict(path=str(tree), branch="other", reused=True),
                  dict(path=str(main), branch="main", reused=True),
                  dict(path=str(self.home / "gone"), branch="feat/x-y.1", reused=True),
                  dict(path=str(tree), branch="feat/x-y.1", reused="yes"),
                  dict(path=str(tree), branch="feat/x-y.1")]
        for decoy in decoys:
            self.bash_done(json.dumps(decoy) + "\n")
            self.assertFalse((self.state / "one.named-project").exists(), decoy)
        self.bash_done("[1, 2]\n reused \nnot json {\n")
        self.assertFalse((self.state / "one.named-project").exists())
        self.assertEqual(self.name(), "original")

    def test_cwd_into_linked_worktree_sets_the_project(self):
        main, tree = self.worktree()
        change = dict(session_id="one", hook_event_name="CwdChanged", old_cwd=str(self.home))
        self.run_hook("auto-title", "branch", payload=dict(change, new_cwd=str(main)))
        self.assertFalse((self.state / "one.named-project").exists())
        (tree / "sub dir").mkdir()
        self.run_hook("auto-title", "branch", payload=dict(change, new_cwd=str(tree / "sub dir")))
        self.assertEqual((self.state / "one.named-project").read_text(), "repo\n")

    def test_user_name_from_start_survives_worktree_moves(self):
        main, tree = self.worktree()
        self.env["CLAUDE_PID"] = "4242"
        (tree / "src").mkdir()
        transcript = self.home / "claude.jsonl"
        transcript.write_text('{"type":"custom-title","customTitle":"Auth spike"}\n')
        start = dict(session_id="one", source="startup", cwd=str(tree), session_title="Auth spike",
                     transcript_path=str(transcript))
        self.run_hook("auto-title", "new", payload=start)
        cd = dict(session_id="one", hook_event_name="CwdChanged", old_cwd=str(tree),
                  transcript_path=str(transcript))
        self.run_hook("auto-title", "branch", payload=dict(cd, new_cwd=str(tree / "src")))
        _, other = self.worktree_in(main, "feat/other")
        self.run_hook("auto-title", "branch", payload=dict(cd, new_cwd=str(other)))
        self.assertEqual(self.name(), "original")
        self.assertIsNone(self.prompt("Auth-spike", transcript="claude.jsonl"))

    def test_worktree_sets_the_project_not_the_name(self):
        self.titled()
        _, tree = self.worktree()
        line = json.dumps(dict(path=str(tree), branch="feat/x-y.1", reused=False, warnings=[]))
        self.bash_done(f"Preparing\n{line}\ndone\n")
        transcript = self.home / "claude.jsonl"
        transcript.write_text('{"type":"custom-title","customTitle":"HOME: fix login page"}\n')
        self.stop(transcript)
        self.assertEqual(self.name(), "repo#fix-login-page")
        self.assertEqual(self.prompt("HOME: fix login page", text="ok"), "repo: fix login page")

    def test_start_in_linked_worktree_sets_the_project(self):
        main, tree = self.worktree()
        for directory, recorded in ((main, False), (tree, True), (main, False)):
            self.run_hook("auto-title", "new", payload=dict(
                session_id="one", source="startup", cwd=str(directory)))
            self.assertEqual((self.state / "one.named-project").exists(), recorded)

    def stop(self, transcript, sid="one", **extra):
        self.run_hook("agent-tmux-session", "claude", payload=dict(
            session_id=sid, transcript_path=str(transcript), **extra))

    def test_rename_survives_a_worktree(self):
        _, tree = self.worktree()
        transcript = self.home / "claude.jsonl"
        transcript.write_text('{"type":"custom-title","customTitle":"Mine"}\n')
        self.bash_done(json.dumps(dict(path=str(tree), branch="feat/x-y.1", reused=False)) + "\n",
                       transcript="claude.jsonl")
        self.stop(transcript)
        self.assertEqual(self.name(), "repo#Mine")
        self.assertIsNone(self.prompt("Mine", transcript="claude.jsonl"))

    def test_resume_keeps_user_name_in_linked_worktree(self):
        _, tree = self.worktree()
        transcript = self.home / "claude.jsonl"
        transcript.write_text('{"type":"custom-title","customTitle":"Mine"}\n')
        self.run_hook("auto-title", "new", payload=dict(
            session_id="one", source="resume", cwd=str(tree), session_title="Mine",
            transcript_path=str(transcript)))
        self.assertIsNone(self.prompt("Mine", transcript="claude.jsonl"))
        self.stop(transcript)
        self.assertEqual(self.name(), "repo#Mine")

    def codex_hook(self, agent, payload):
        self.run_hook("agent-tmux-session", agent, payload=payload)

    def test_agy_summary_title_loses_to_worktree(self):
        _, tree = self.worktree()
        agy_home = self.home / "agy"
        agy_home.mkdir()
        self.env["AGY_HOME"] = str(agy_home)
        # Hide a real agy that runs these tests: the hook would hand off to a watcher.
        fake_bin = self.home / "fake-ps"
        fake_bin.mkdir()
        (fake_bin / "ps").write_text(
            "#!/bin/sh\ncase $* in *ppid=*) echo 1 ;; *) echo sh ;; esac\n")
        (fake_bin / "ps").chmod(0o755)
        self.env["PATH"] = str(fake_bin) + os.pathsep + self.env["PATH"]
        subprocess.run(["sqlite3", str(agy_home / "conversation_summaries.db"),
                        "CREATE TABLE conversation_summaries (conversation_id TEXT, title TEXT);"
                        "INSERT INTO conversation_summaries VALUES ('c1', 'Agy summary 47950');"],
                       check=True, timeout=5)
        self.codex_hook("agy", dict(conversationId="c1", cwd=str(self.home)))
        self.assertEqual(self.name(), "HOME#Agy-summary-47950")
        self.codex_hook("agy", dict(conversationId="c1", cwd=str(tree)))
        self.assertEqual(self.name(), "repo#feat/x-y_1")

    def project(self, directory):
        return self.run_hook("agent-tmux-session", "project", str(directory))

    def test_project_comes_from_the_repository_or_folder(self):
        main, tree = self.worktree()
        (main / "sub dir").mkdir()
        bare = self.home / "web-player.git"
        subprocess.run(["git", "init", "-q", "--bare", str(bare)], env=self.env, check=True, timeout=10)
        plain = self.home / "notes"
        plain.mkdir()
        cases = {main: "repo", main / "sub dir": "repo", tree: "repo", bare: "web-player",
                 plain: "notes", self.home: "HOME"}
        for directory, expected in cases.items():
            self.assertEqual(self.project(directory), expected, str(directory))

    def test_tmux_name_starts_with_the_session_directory_project(self):
        main, _ = self.worktree()
        transcript = self.home / "claude.jsonl"
        transcript.write_text('{"type":"custom-title","customTitle":"Fix login"}\n')
        self.run_hook("agent-tmux-session", "claude", payload=dict(
            session_id="one", transcript_path=str(transcript), cwd=str(main)))
        self.assertEqual(self.name(), "repo#Fix-login")
        self.codex_hook("codex", dict(session_id="c2", cwd=str(self.home)))
        self.assertEqual(self.name(), "HOME")

    def test_worktree_project_is_kept_after_leaving_the_worktree(self):
        _, tree = self.worktree()
        transcript = self.home / "claude.jsonl"
        transcript.write_text("")
        self.run_hook("auto-title", "branch", payload=dict(
            session_id="one", hook_event_name="CwdChanged", new_cwd=str(tree),
            transcript_path=str(transcript)))
        self.run_hook("agent-tmux-session", "claude", payload=dict(
            session_id="one", transcript_path=str(transcript), cwd=str(self.home)))
        self.assertEqual(self.name(), "repo")

    def test_name_typed_with_the_project_is_not_prefixed_twice(self):
        transcript = self.home / "claude.jsonl"
        transcript.write_text('{"type":"custom-title","customTitle":"HOME#Mine"}\n')
        self.run_hook("agent-tmux-session", "claude", payload=dict(
            session_id="one", transcript_path=str(transcript), cwd=str(self.home)))
        self.assertEqual(self.name(), "HOME#Mine")

    def test_codex_thread_name_wins_over_worktree(self):
        _, tree = self.worktree()
        index = self.home / ".codex/session_index.jsonl"
        index.parent.mkdir()
        self.codex_hook("codex", dict(session_id="c1", cwd=str(tree)))
        self.assertEqual(self.name(), "repo#feat/x-y_1")
        index.write_text('{"id":"c1","thread_name":"47950 Mine"}\n')
        self.codex_hook("codex", dict(session_id="c1", cwd=str(tree)))
        self.assertEqual(self.name(), "repo#Mine")


if __name__ == "__main__":
    unittest.main()
