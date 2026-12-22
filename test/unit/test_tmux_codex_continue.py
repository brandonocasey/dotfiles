"""Unit and tmux integration tests for tmux-codex-continue and sesh-list ranking."""

from __future__ import annotations

import importlib.machinery
import importlib.util
import json
import os
import plistlib
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "home/private_dot_local/bin/executable_tmux-codex-continue"
TMUX_CONF = REPO / "home/dot_config/tmux/tmux.conf"
SESH_LIST = REPO / "home/dot_config/tmux/scripts/executable_sesh-list.sh"
TMUX = next(
    (
        str(path)
        for path in (
            Path("/opt/homebrew/bin/tmux"),
            Path("/home/linuxbrew/.linuxbrew/bin/tmux"),
            Path("/usr/local/bin/tmux"),
        )
        if path.is_file()
    ),
    shutil.which("tmux"),
)


def load_module():
    loader = importlib.machinery.SourceFileLoader(
        "tmux_codex_continue_mod", str(SCRIPT)
    )
    spec = importlib.util.spec_from_loader(loader.name, loader)
    assert spec is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[loader.name] = mod
    loader.exec_module(mod)
    return mod


def has_user_systemd() -> bool:
    if sys.platform == "darwin":
        return False
    if not shutil.which("systemd-run") or not shutil.which("systemctl"):
        return False
    res = subprocess.run(
        ["systemctl", "--user", "show-environment"],
        capture_output=True,
        check=False,
    )
    return res.returncode == 0


class ParseAndArgTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.mod = load_module()

    def test_parse_codex_reset_variants(self) -> None:
        now = datetime(2026, 12, 19, 1, 20, 40)
        cases = [
            (
                "■ You’ve hit your usage limit. Upgrade to Pro,\n"
                "visit https://chatgpt.com/settings/usage or try again\n"
                "at 4:43 AM.\n",
                now,
                datetime(2026, 12, 19, 4, 44, 0),
            ),
            (
                "You've hit your usage limit for GPT-5.3-Codex. "
                "Switch to another model now, or try again at 3:45 PM.",
                datetime(2026, 12, 19, 10, 0, 0),
                datetime(2026, 12, 19, 15, 46, 0),
            ),
            (
                "You've hit your usage limit. Try again at Dec 20, 3:45 PM.",
                datetime(2026, 12, 19, 10, 0, 0),
                datetime(2026, 12, 20, 15, 46, 0),
            ),
            (
                "You’ve hit your usage limit. Try again at 4:43 AM.",
                datetime(2026, 12, 19, 4, 43, 30),
                datetime(2026, 12, 19, 4, 44, 0),
            ),
            (
                "You’ve hit your usage limit. Try again at 4:43 AM.",
                datetime(2026, 12, 19, 4, 44, 0),
                datetime(2026, 12, 20, 4, 44, 0),
            ),
            (
                "You’ve hit your usage limit. Try again at 12:00 AM.",
                datetime(2026, 12, 19, 23, 59, 30),
                datetime(2026, 12, 20, 0, 1, 0),
            ),
            (
                "You've hit your usage limit. Try again on Dec 24, 2026 at 3:12 PM.",
                now,
                datetime(2026, 12, 24, 15, 13, 0),
            ),
            (
                "You've hit your usage limit. Try again on Jan 2 at 8:00 AM.",
                datetime(2026, 12, 31, 22, 0, 0),
                datetime(2027, 1, 2, 8, 1, 0),
            ),
        ]
        for text, ref, expected in cases:
            with self.subTest(text=text, ref=ref):
                self.assertEqual(self.mod.parse_reset_time(text, ref), expected)

        multi = (
            "■ You've hit your usage limit. Try again at 2:00 AM.\n"
            "work\n"
            "■ You’ve hit your usage limit. Try again at 7:15 AM.\n"
        )
        self.assertEqual(
            self.mod.parse_reset_time(multi, now), datetime(2026, 12, 19, 7, 16, 0)
        )
        self.assertIsNone(self.mod.parse_reset_time("Let's try again at 3:00 PM.", now))
        far = "You've hit your usage limit. " + ("x " * 160) + "try again at 3:00 PM."
        self.assertIsNone(self.mod.parse_reset_time(far, now))
        with self.assertRaisesRegex(ValueError, "in the past"):
            self.mod.parse_reset_time(
                "You've hit your usage limit. Try again on Dec 10, 2026 at 3:12 PM.",
                now,
            )

    def test_parse_feb29_rollover(self) -> None:
        text = "You've hit your usage limit. Try again at Feb 29, 3:00 PM."
        self.assertEqual(
            self.mod.parse_reset_time(text, datetime(2026, 3, 1, 10, 0, 0)),
            datetime(2028, 2, 29, 15, 1, 0),
        )
        self.assertEqual(
            self.mod.parse_reset_time(text, datetime(2028, 2, 29, 16, 0, 0)),
            datetime(2032, 2, 29, 15, 1, 0),
        )

    def test_parse_claude_reset_variants_and_dst(self) -> None:
        now = datetime(2026, 12, 19, 10, 0, 0)
        ny_expected = (
            datetime(2026, 12, 19, 17, 1, 0, tzinfo=ZoneInfo("America/New_York"))
            .astimezone()
            .replace(tzinfo=None)
        )
        cases = [
            (
                "You've hit your session limit · resets 5pm (America/New_York)",
                now,
                ny_expected,
            ),
            (
                "You've hit your limit · resets at 5pm",
                now,
                datetime(2026, 12, 19, 17, 1, 0),
            ),
            (
                "You've hit your limit · resets on Mon 5pm",
                datetime(2026, 12, 19, 10, 0, 0),
                datetime(2026, 12, 21, 17, 1, 0),
            ),
            (
                "You've hit your Opus limit · resets Mon at 5pm",
                datetime(2026, 12, 21, 18, 0, 0),
                datetime(2026, 12, 28, 17, 1, 0),
            ),
            (
                "You’ve hit your limit · resets 5:30 PM (Etc/Unknown)",
                now,
                datetime(2026, 12, 19, 17, 31, 0),
            ),
            (
                "5-hour limit reached · resets at 2:15 PM",
                now,
                datetime(2026, 12, 19, 14, 16, 0),
            ),
        ]
        for text, ref, expected in cases:
            with self.subTest(text=text, ref=ref):
                self.assertEqual(
                    self.mod.parse_reset_time(text, ref, agent="claude"), expected
                )

        # Convert UTC banner into local time across the system offset.
        utc_expected = (
            datetime(2026, 12, 24, 15, 31, 0, tzinfo=ZoneInfo("UTC"))
            .astimezone()
            .replace(tzinfo=None)
        )
        self.assertEqual(
            self.mod.parse_reset_time(
                "You've hit your weekly limit · resets Dec 24, 3:30pm (UTC)",
                now,
                agent="claude",
            ),
            utc_expected,
        )

        # Verify DST spring-forward conversion under TZ=America/New_York.
        code = (
            "import importlib.machinery, importlib.util; "
            "from datetime import datetime; "
            f"l = importlib.machinery.SourceFileLoader('m', {str(SCRIPT)!r}); "
            "s = importlib.util.spec_from_loader('m', l); "
            "m = importlib.util.module_from_spec(s); "
            "import sys; sys.modules['m'] = m; l.exec_module(m); "
            "print(m.parse_reset_time("
            '"You\'ve hit your limit · resets 5am (America/New_York)", '
            "datetime(2026, 3, 7, 23, 0, 0), agent='claude').isoformat())"
        )
        env = dict(os.environ, TZ="America/New_York")
        res = subprocess.run(
            [sys.executable, "-c", code],
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertEqual(res.stdout.strip(), "2026-03-08T05:01:00")

        self.assertIsNone(
            self.mod.parse_reset_time(
                "The cache resets 5pm tomorrow.", now, agent="claude"
            )
        )

    def test_parse_agy_reset_variants(self) -> None:
        now = datetime(2026, 12, 19, 1, 30, 0)
        self.assertEqual(
            self.mod.parse_reset_time(
                "⚠ Individual quota reached. Resets in\n2h 14m 5s.", now, agent="agy"
            ),
            datetime(2026, 12, 19, 3, 45, 5),
        )
        self.assertEqual(
            self.mod.parse_reset_time(
                "Limit reached. Resets in 1d 2h.", now, agent="agy"
            ),
            datetime(2026, 12, 20, 3, 31, 0),
        )
        self.assertIsNone(
            self.mod.parse_reset_time("The timer resets in 5m.", now, agent="agy")
        )
        with self.assertRaisesRegex(ValueError, "duration"):
            self.mod.parse_reset_time("Quota reached. Resets in 0s.", now, agent="agy")

    def test_parse_explicit_time_and_rounding(self) -> None:
        now = datetime(2026, 12, 19, 10, 0, 0)
        self.assertEqual(
            self.mod.parse_explicit_time("2026-12-20 08:30", now),
            datetime(2026, 12, 20, 8, 30, 0),
        )
        self.assertEqual(
            self.mod.parse_explicit_time("09:00", now),
            datetime(2026, 12, 20, 9, 0, 0),
        )
        with self.assertRaisesRegex(ValueError, "invalid --at"):
            self.mod.parse_explicit_time("", now)
        with self.assertRaisesRegex(ValueError, "future"):
            self.mod.parse_explicit_time("2026-12-19 09:59:59", now)
        self.assertEqual(
            self.mod.round_up_to_minute(datetime(2026, 12, 19, 4, 44, 0)),
            datetime(2026, 12, 19, 4, 44, 0),
        )
        self.assertEqual(
            self.mod.round_up_to_minute(datetime(2026, 12, 19, 3, 45, 5)),
            datetime(2026, 12, 19, 3, 46, 0),
        )

    def test_detect_agent_ignores_sticky_options(self) -> None:
        self.assertEqual(self.mod.detect_agent("codex"), "codex")
        self.assertEqual(self.mod.detect_agent("agy"), "agy")
        self.assertEqual(self.mod.detect_agent("claude"), "claude")
        self.assertEqual(self.mod.detect_agent("2.1.353"), "claude")
        self.assertIsNone(self.mod.detect_agent("fish"))
        self.assertIsNone(self.mod.detect_agent("vim"))
        self.assertIsNone(self.mod.detect_agent("pi"))

    def test_deliver_args_roundtrip_leading_dash_message(self) -> None:
        tools = self.mod.Tools(
            backend="systemd",
            tmux="/usr/bin/tmux",
            scheduler_bin="/usr/bin/systemd-run",
            systemctl="/usr/bin/systemctl",
        )
        pane = self.mod.PaneInfo(
            pane_id="%1",
            command="codex",
            socket_path="/tmp/sock",
            session_name="s",
            pane_pid="123",
            agent="codex",
        )
        req = self.mod.ScheduleRequest(
            script_path=SCRIPT,
            tools=tools,
            pane=pane,
            run_at=datetime(2099, 1, 1, 0, 0, 0),
            message="-y",
            unit="tmux-codex-continue-1-deadbeef",
        )
        parsed = self.mod.build_parser().parse_args(self.mod._deliver_args(req))
        self.assertEqual(parsed.message, "-y")
        self.assertEqual(parsed.pane, "%1")

    def test_unit_name_and_socket_env(self) -> None:
        a = self.mod.unit_name_for("/tmp/sock-a", "%527")
        b = self.mod.unit_name_for("/tmp/sock-b", "%527")
        self.assertNotEqual(a, b)
        self.assertTrue(a.startswith("tmux-codex-continue-527-"))
        with self.assertRaises(ValueError):
            self.mod.unit_name_for("/tmp/sock-a", "527")
        self.assertEqual(
            self.mod.socket_from_env("/tmp/tmux-1000/default,123,0"),
            "/tmp/tmux-1000/default",
        )
        self.assertIsNone(self.mod.socket_from_env(""))


@unittest.skipUnless(TMUX, "tmux is required")
class TmuxIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        scratch = (
            Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
            / "agents/scratch"
        )
        scratch.mkdir(parents=True, exist_ok=True)
        self.tmp_obj = tempfile.TemporaryDirectory(prefix="codex-cont-", dir=scratch)
        self.addCleanup(self.tmp_obj.cleanup)
        self.tmp = Path(self.tmp_obj.name)

        sock_tmp = tempfile.TemporaryDirectory(prefix="codex-sock-", dir="/tmp")
        self.addCleanup(sock_tmp.cleanup)
        # Include a space in the socket path to check quoting end-to-end.
        self.sock_dir = Path(sock_tmp.name) / "sock dir"
        self.sock_dir.mkdir()
        self.sock = self.sock_dir / "test.sock"
        self.addCleanup(self._kill_server)

        self.out_file = self.tmp / "received.txt"
        self.fake_codex = self._make_fake_agent("codex")
        subprocess.run(
            [
                TMUX,
                "-S",
                str(self.sock),
                "new-session",
                "-d",
                "-s",
                "t#1",
                "--",
                "/bin/sh",
                "-c",
                f"printf 'You’ve hit your usage limit. Try again\\nat 11:59 PM.\\n'; "
                f"exec '{self.fake_codex}' -c "
                '\'while IFS= read -r line; do printf "%s\\n" "$line"; done\' '
                f"> '{self.out_file}'",
            ],
            check=True,
        )
        self.codex_pane = self._pane_fmt("t#1:0.0", "#{pane_id}")
        subprocess.run(
            [
                TMUX,
                "-S",
                str(self.sock),
                "new-session",
                "-d",
                "-s",
                "other",
                "sleep 60",
            ],
            check=True,
        )
        self.other_pane = self._pane_fmt("other:0.0", "#{pane_id}")
        self._wait_cmd(self.codex_pane, "codex")

    def _kill_server(self) -> None:
        if has_user_systemd():
            for pane in getattr(self, "_cancel_panes", ()):
                self._run_cli("--cancel", pane)
        subprocess.run(
            [TMUX, "-S", str(self.sock), "kill-server"],
            capture_output=True,
            check=False,
        )

    def _pane_fmt(self, target: str, fmt: str) -> str:
        res = subprocess.run(
            [TMUX, "-S", str(self.sock), "display-message", "-t", target, "-p", fmt],
            capture_output=True,
            text=True,
            check=True,
        )
        return res.stdout.strip()

    def _make_fake_agent(self, name: str) -> Path:
        # Copy a shell rather than /bin/cat: uutils coreutils dispatches on
        # argv[0] and exits on unknown names like "codex" or "agy".
        fake = self.tmp / name
        # macOS refuses to copy a system shell's file flags, kills the copy unless it is signed again,
        # and has a /bin/sh that only starts another shell, which would change the process name.
        is_macos = sys.platform == "darwin"
        shutil.copyfile("/bin/bash" if is_macos else "/bin/sh", fake)
        fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
        if is_macos:
            subprocess.run(["codesign", "--force", "--sign", "-", str(fake)], check=True, capture_output=True)
        return fake

    def _wait_cmd(self, pane: str, want: str) -> None:
        deadline = time.time() + 3
        last = ""
        while time.time() < deadline:
            last = self._pane_fmt(pane, "#{pane_current_command}")
            if last == want:
                return
            time.sleep(0.1)
        self.fail(f"pane {pane} never reached command {want!r} (last={last!r})")

    def _run_cli(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--socket", str(self.sock), *args],
            capture_output=True,
            text=True,
            check=False,
        )

    def test_sticky_agent_kind_refused_on_non_agent_pane(self) -> None:
        subprocess.run(
            [
                TMUX,
                "-S",
                str(self.sock),
                "set-option",
                "-p",
                "-t",
                self.other_pane,
                "@agent_kind",
                "codex",
            ],
            check=True,
        )
        pid = self._pane_fmt(self.other_pane, "#{pane_pid}")
        res = self._run_cli(
            "--deliver",
            f"--tmux={TMUX}",
            f"--pane={self.other_pane}",
            f"--pane-pid={pid}",
            "--agent=codex",
            "--message=nope",
        )
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("expected codex", res.stderr)

    def test_pid_mismatch_clears_stale_continue_at(self) -> None:
        subprocess.run(
            [
                TMUX,
                "-S",
                str(self.sock),
                "set-option",
                "-p",
                "-t",
                self.codex_pane,
                "@continue_at",
                "04:44",
            ],
            check=True,
        )
        res = self._run_cli(
            "--deliver",
            f"--tmux={TMUX}",
            f"--pane={self.codex_pane}",
            "--pane-pid=99999999",
            "--agent=codex",
            "--message=nope",
        )
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("pane pid changed", res.stderr)
        self.assertEqual(self._pane_fmt(self.codex_pane, "#{@continue_at}"), "")
        self.assertEqual(self.out_file.read_text(encoding="utf-8"), "")

    def test_copy_mode_is_exited_before_delivery(self) -> None:
        subprocess.run(
            [TMUX, "-S", str(self.sock), "copy-mode", "-t", self.codex_pane],
            check=True,
        )
        self.assertEqual(self._pane_fmt(self.codex_pane, "#{pane_in_mode}"), "1")
        pid = self._pane_fmt(self.codex_pane, "#{pane_pid}")
        res = self._run_cli(
            "--deliver",
            f"--tmux={TMUX}",
            f"--pane={self.codex_pane}",
            f"--pane-pid={pid}",
            "--agent=codex",
            "--message=from-copy-mode",
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(self._pane_fmt(self.codex_pane, "#{pane_in_mode}"), "0")
        self.assertEqual(self.out_file.read_text(encoding="utf-8"), "from-copy-mode\n")

    def test_capture_pane_joins_soft_wrapped_agy_duration(self) -> None:
        mod = load_module()
        agy_bin = self._make_fake_agent("agy")
        subprocess.run(
            [
                TMUX,
                "-S",
                str(self.sock),
                "new-session",
                "-d",
                "-x",
                "25",
                "-y",
                "10",
                "-s",
                "narrow",
                "--",
                "/bin/sh",
                "-c",
                f"printf 'Quota reached. Resets in 4h32m10s\\n'; "
                f"exec '{agy_bin}' -c 'while IFS= read -r _; do :; done'",
            ],
            check=True,
        )
        pane_id = self._pane_fmt("narrow:0.0", "#{pane_id}")
        self._wait_cmd(pane_id, "agy")
        pane = mod.resolve_pane(TMUX, str(self.sock), pane_id)
        text = mod.capture_pane_text(TMUX, pane)
        now = datetime(2026, 12, 19, 1, 0, 0)
        self.assertEqual(
            mod.parse_reset_time(text, now, agent="agy"),
            datetime(2026, 12, 19, 5, 33, 10),
        )

    def test_sesh_list_and_tmux_conf_rank_scheduled_blue(self) -> None:
        conf_sock = Path(self.sock).parent / "conf.sock"
        self.addCleanup(
            lambda: subprocess.run(
                [TMUX, "-S", str(conf_sock), "kill-server"],
                capture_output=True,
                check=False,
            )
        )
        subprocess.run(
            [
                TMUX,
                "-S",
                str(conf_sock),
                "-f",
                str(TMUX_CONF),
                "new-session",
                "-d",
                "-s",
                "rank",
                "sleep 30",
            ],
            check=True,
        )
        subprocess.run(
            [TMUX, "-S", str(conf_sock), "split-window", "-t", "rank", "sleep 30"],
            check=True,
        )
        subprocess.run(
            [
                TMUX,
                "-S",
                str(conf_sock),
                "set-option",
                "-p",
                "-t",
                "%0",
                "@continue_at",
                "04:44",
            ],
            check=True,
        )
        subprocess.run(
            [
                TMUX,
                "-S",
                str(conf_sock),
                "set-option",
                "-p",
                "-t",
                "%1",
                "@agent_state",
                "working",
            ],
            check=True,
        )
        state = subprocess.run(
            [
                TMUX,
                "-S",
                str(conf_sock),
                "display-message",
                "-t",
                "rank",
                "-p",
                "#{E:@session_state}",
            ],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        self.assertEqual(state, "#[fg=#00AFFF]●")

        subprocess.run(
            [
                TMUX,
                "-S",
                str(conf_sock),
                "set-option",
                "-p",
                "-t",
                "%1",
                "@agent_state",
                "background",
            ],
            check=True,
        )
        state = subprocess.run(
            [
                TMUX,
                "-S",
                str(conf_sock),
                "display-message",
                "-t",
                "rank",
                "-p",
                "#{E:@session_state}",
            ],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        self.assertEqual(state, "#[fg=#D7AF00]●")

        subprocess.run(
            [
                TMUX,
                "-S",
                str(conf_sock),
                "set-option",
                "-p",
                "-t",
                "%1",
                "@agent_state",
                "input",
            ],
            check=True,
        )
        state = subprocess.run(
            [
                TMUX,
                "-S",
                str(conf_sock),
                "display-message",
                "-t",
                "rank",
                "-p",
                "#{E:@session_state}",
            ],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        self.assertEqual(state, "#[fg=#D70000]●")

    def test_launchd_lifecycle_dry_run_and_cleanup_order(self) -> None:
        mod = load_module()
        fake_home = self.tmp / "fake_home"
        fake_bin = self.tmp / "fake_bin"
        fake_bin.mkdir()
        state_file = self.tmp / "launchd_state.json"
        log_file = self.tmp / "launchd_log.jsonl"
        fake_launchctl = fake_bin / "launchctl"
        fake_launchctl.write_text(
            "#!/usr/bin/env python3\n"
            "import json, plistlib, sys\n"
            "from pathlib import Path\n"
            f"state_p = Path({str(state_file)!r})\n"
            f"log_p = Path({str(log_file)!r})\n"
            "raw = state_p.read_text() if state_p.exists() else '[]'\n"
            "loaded = set(json.loads(raw))\n"
            "args = sys.argv[1:]\n"
            "cmd = args[0]\n"
            "target = args[2] if cmd == 'bootstrap' else args[1]\n"
            "plist_exists = False\n"
            "if cmd == 'bootstrap':\n"
            "    plist_exists = Path(target).exists()\n"
            "    label = plistlib.loads(Path(target).read_bytes())['Label']\n"
            "    loaded.add(f'{args[1]}/{label}')\n"
            "elif cmd == 'print':\n"
            "    if target not in loaded:\n"
            "        sys.exit(113)\n"
            "elif cmd == 'bootout':\n"
            "    label = target.split('/', 2)[2]\n"
            f"    p = Path({str(fake_home)!r}) / 'Library/LaunchAgents'\n"
            "    plist_exists = (p / f'{label}.plist').exists()\n"
            "    if target not in loaded:\n"
            "        sys.exit(3)\n"
            "    loaded.remove(target)\n"
            "state_p.write_text(json.dumps(sorted(loaded)))\n"
            "entry = {'args': args, 'plist_exists': plist_exists}\n"
            "with log_p.open('a') as f:\n"
            "    f.write(json.dumps(entry) + '\\n')\n",
            encoding="utf-8",
        )
        fake_launchctl.chmod(fake_launchctl.stat().st_mode | stat.S_IXUSR)
        env_patch = {
            "HOME": str(fake_home),
            "PATH": f"{fake_bin}:{os.environ['PATH']}",
        }
        agents_dir = fake_home / "Library" / "LaunchAgents"
        with (
            patch.dict(os.environ, env_patch),
            patch.object(mod.sys, "platform", "darwin"),
        ):
            self.assertEqual(
                mod.main(
                    [
                        "--socket",
                        str(self.sock),
                        "--dry-run",
                        "--at",
                        "2099-01-02 03:04:05",
                        self.codex_pane,
                    ]
                ),
                0,
            )
            self.assertFalse(agents_dir.exists())

            self.assertEqual(
                mod.main(
                    [
                        "--socket",
                        str(self.sock),
                        "--toggle",
                        "--at",
                        "2099-01-02 03:04:05",
                        "--message=-y",
                        self.codex_pane,
                    ]
                ),
                0,
            )
            plists = list(agents_dir.glob("local.tmux-codex-continue-*.plist"))
            self.assertEqual(len(plists), 1)
            self.assertEqual(
                self._pane_fmt(self.codex_pane, "#{@continue_at}"), "03:05"
            )

            # Dry-run on --toggle and --cancel must leave the active timer alone.
            self.assertEqual(
                mod.main(
                    [
                        "--socket",
                        str(self.sock),
                        "--toggle",
                        "--dry-run",
                        self.codex_pane,
                    ]
                ),
                0,
            )
            self.assertEqual(
                mod.main(
                    [
                        "--socket",
                        str(self.sock),
                        "--cancel",
                        "--dry-run",
                        self.codex_pane,
                    ]
                ),
                0,
            )
            self.assertTrue(plists[0].exists())

            # Real cancel: bootout runs BEFORE plist deletion.
            self.assertEqual(
                mod.main(["--socket", str(self.sock), "--toggle", self.codex_pane]), 0
            )
            self.assertFalse(plists[0].exists())
            events = [json.loads(line) for line in log_file.read_text().splitlines()]
            self.assertTrue(
                [e for e in events if e["args"][0] == "bootout"][-1]["plist_exists"]
            )

            # Schedule with leading-dash message and execute plist ProgramArguments.
            self.assertEqual(
                mod.main(
                    [
                        "--socket",
                        str(self.sock),
                        "--at",
                        "2099-01-02 03:04:05",
                        "--message=-y",
                        self.codex_pane,
                    ]
                ),
                0,
            )
            data = plistlib.loads(plists[0].read_bytes())
            deliver = subprocess.run(
                data["ProgramArguments"], capture_output=True, text=True, check=False
            )
            self.assertEqual(deliver.returncode, 0, deliver.stderr)
            self.assertEqual(self.out_file.read_text(encoding="utf-8"), "-y\n")
            self.assertFalse(plists[0].exists())
            events = [json.loads(line) for line in log_file.read_text().splitlines()]
            self.assertFalse(
                [e for e in events if e["args"][0] == "bootout"][-1]["plist_exists"]
            )

    @unittest.skipUnless(has_user_systemd(), "user systemd required")
    def test_systemd_empty_at_dry_run_and_delivery(self) -> None:
        self._cancel_panes = (self.codex_pane,)
        bad_at = self._run_cli("--at", "", self.codex_pane)
        self.assertNotEqual(bad_at.returncode, 0)
        self.assertIn("invalid --at", bad_at.stderr)

        msg = "-continue; 'quote' $HOME #hash"
        run_at = (datetime.now() + timedelta(seconds=2)).strftime("%Y-%m-%d %H:%M:%S")
        res = self._run_cli("--at", run_at, f"--message={msg}", self.codex_pane)
        self.assertEqual(res.returncode, 0, res.stderr)

        dry_cancel = self._run_cli("--toggle", "--dry-run", self.codex_pane)
        self.assertEqual(dry_cancel.returncode, 0, dry_cancel.stderr)
        self.assertIn("would cancel", dry_cancel.stdout)

        deadline = time.time() + 10
        while time.time() < deadline:
            if self.out_file.exists() and msg + "\n" in self.out_file.read_text(
                encoding="utf-8"
            ):
                break
            time.sleep(0.25)
        self.assertEqual(self.out_file.read_text(encoding="utf-8"), msg + "\n")
        self.assertEqual(self._pane_fmt(self.codex_pane, "#{@continue_at}"), "")

    def test_sesh_list_remote_scheduled_state(self) -> None:
        # Exercise sesh-list.sh remote_agents() awk ranking with a fake ssh pane.
        fake_bin = self.tmp / "ssh_bin"
        fake_bin.mkdir()
        fake_sesh = fake_bin / "sesh"
        fake_sesh.write_text("#!/bin/sh\nprintf 'remote-a\\n'\n", encoding="utf-8")
        fake_sesh.chmod(0o755)
        fake_ssh = fake_bin / "ssh"
        fake_ssh.write_text(
            "#!/bin/sh\n"
            'for a in "$@"; do [ "$a" = -G ] && exit 0; done\n'
            "printf '1|input|codex|codex|04:44\\n'\n",
            encoding="utf-8",
        )
        fake_ssh.chmod(0o755)
        fake_ps = fake_bin / "ps"
        fake_ps.write_text(
            "#!/bin/sh\nprintf '/usr/bin/ssh example-host\\n'\n", encoding="utf-8"
        )
        fake_ps.chmod(0o755)
        fake_tmux = fake_bin / "tmux"
        fake_tmux.write_text(
            "#!/bin/sh\n"
            'case "$1" in\n'
            "  list-panes) printf 'remote-a\\t1\\t\\t\\t\\t\\t/dev/pts/99\\n' ;;\n"
            "  list-sessions) printf 'remote-a\\t1\\n' ;;\n"
            "esac\n",
            encoding="utf-8",
        )
        fake_tmux.chmod(0o755)
        env = dict(os.environ, PATH=f"{fake_bin}:{os.environ['PATH']}")
        res = subprocess.run(
            ["sh", str(SESH_LIST), "list", "-t"],
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn("\033[38;5;39m●", res.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
