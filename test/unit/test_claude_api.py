"""Tests for claude-api wrapper argument and pass handling."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "home/private_dot_local/bin/executable_claude-api"


def scratch_root():
    scratch = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "agents/scratch"
    scratch.mkdir(parents=True, exist_ok=True)
    return scratch


class ClaudeApiTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="claude-api-", dir=scratch_root())
        self.root = Path(self.directory.name)
        self.home = self.root / "home"
        self.home.mkdir()
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.log = self.root / "claude-invocation.json"
        self._write_stub("pass", '#!/bin/sh\nprintf "sk-ant-test-key\\nsecond-line\\n"\n')
        self._write_stub(
            "claude",
            f"""#!/usr/bin/env python3
import json, os, sys
with open({str(self.log)!r}, "w") as f:
    json.dump({{
        "args": sys.argv[1:],
        "key": os.environ.get("ANTHROPIC_API_KEY"),
        "auth_token": os.environ.get("ANTHROPIC_AUTH_TOKEN"),
    }}, f)
""",
        )

    def tearDown(self):
        self.directory.cleanup()

    def _write_stub(self, name, content):
        path = self.bin / name
        path.write_text(content)
        path.chmod(0o755)

    def _run(self, *args, extra_env=None):
        env = {"HOME": str(self.home), "PATH": f"{self.bin}:/usr/bin:/bin"}
        if extra_env:
            env.update(extra_env)
        return subprocess.run(
            ["/bin/bash", str(SCRIPT), *args],
            cwd=str(self.root),
            env=env,
            capture_output=True,
            text=True,
            timeout=15,
        )

    def test_passes_key_and_args_to_claude(self):
        res = self._run("--resume", "--model", "claude-opus-5-5")
        self.assertEqual(res.returncode, 0, res.stderr)
        recorded = json.loads(self.log.read_text())
        self.assertEqual(recorded["key"], "sk-ant-test-key")
        self.assertEqual(recorded["args"], ["--resume", "--model", "claude-opus-5-5"])

    def test_bare_invocation_and_existing_auth_override(self):
        res = self._run(extra_env={"ANTHROPIC_API_KEY": "stale-key", "ANTHROPIC_AUTH_TOKEN": "stale-token"})
        self.assertEqual(res.returncode, 0, res.stderr)
        recorded = json.loads(self.log.read_text())
        self.assertEqual(recorded["key"], "sk-ant-test-key")
        self.assertIsNone(recorded["auth_token"])
        self.assertEqual(recorded["args"], [])

    def test_pass_entry_override(self):
        pass_log = self.root / "pass-entry.txt"
        self._write_stub("pass", f'#!/bin/sh\nprintf "%s\\n" "$*" > {str(pass_log)!r}\nprintf "sk-ant-other\\n"\n')
        res = self._run(extra_env={"CLAUDE_API_PASS_ENTRY": "other/key"})
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(pass_log.read_text().strip(), "show other/key")
        recorded = json.loads(self.log.read_text())
        self.assertEqual(recorded["key"], "sk-ant-other")

    def test_missing_pass_entry_exits_nonzero(self):
        self._write_stub("pass", "#!/bin/sh\nexit 1\n")
        res = self._run()
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("claude-api: no key in pass entry", res.stderr)


if __name__ == "__main__":
    unittest.main()
