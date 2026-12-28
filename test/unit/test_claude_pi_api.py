"""Tests for claude-pi-api wrapper argument and pass handling."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "home/private_dot_local/bin/executable_claude-pi-api"


def scratch_root():
    scratch = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "agents/scratch"
    scratch.mkdir(parents=True, exist_ok=True)
    return scratch


class ClaudePiApiTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="claude-pi-api-", dir=scratch_root())
        self.root = Path(self.directory.name)
        self.home = self.root / "home"
        self.home.mkdir()
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.log = self.root / "pi-invocation.json"
        self._write_stub("pass", '#!/bin/sh\nprintf "sk-ant-test-key\\nsecond-line\\n"\n')
        self._write_stub(
            "pi",
            f"""#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
has_provider = "--provider" in args
has_model = False
i = 0
while i < len(args):
    if args[i] == "--":
        break
    if args[i] == "--model" and i + 1 < len(args):
        has_model = True
        i += 2
        continue
    i += 1
if has_provider and not has_model:
    sys.stderr.write("Error: --provider requires --model (for example: --provider anthropic --model <pattern>)\\n")
    sys.exit(1)
with open({str(self.log)!r}, "w") as f:
    cache = [os.environ.get("PI_CACHE_RETENTION"), os.environ.get("PI_SUBAGENT_CACHE_RETENTION")]
    json.dump({{"args": args, "key": os.environ.get("ANTHROPIC_API_KEY"), "cache": cache}}, f)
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

    def test_bare_and_resume_launches_provide_default_model(self):
        for argv in ((), ("--resume",), ("--system-prompt", "--model"), ("--", "--model")):
            with self.subTest(argv=argv):
                if self.log.exists():
                    self.log.unlink()
                res = self._run(*argv)
                self.assertEqual(res.returncode, 0, res.stderr)
                recorded = json.loads(self.log.read_text())
                self.assertEqual(recorded["key"], "sk-ant-test-key")
                self.assertEqual(recorded["args"][:4], ["--provider", "anthropic", "--model", "claude-sonnet-5-5"])
                self.assertEqual(recorded["args"][4:], list(argv))

    def test_explicit_model_and_env_override_are_respected(self):
        res = self._run("--continue", "--model", "claude-opus-5-5")
        self.assertEqual(res.returncode, 0, res.stderr)
        recorded = json.loads(self.log.read_text())
        self.assertEqual(recorded["cache"], ["long", "short"])
        self.assertEqual(recorded["args"], ["--provider", "anthropic", "--continue", "--model", "claude-opus-5-5"])

        res_env = self._run(extra_env={"PI_API_MODEL": "claude-haiku-5-5"})
        self.assertEqual(res_env.returncode, 0, res_env.stderr)
        recorded_env = json.loads(self.log.read_text())
        self.assertEqual(recorded_env["args"], ["--provider", "anthropic", "--model", "claude-haiku-5-5"])

    def test_pi_subcommands_pass_through_without_key_or_flags(self):
        self._write_stub("pass", "#!/bin/sh\nexit 1\n")
        for argv in (("list",), ("update", "self"), ("auth", "check")):
            with self.subTest(argv=argv):
                res = self._run(*argv)
                self.assertEqual(res.returncode, 0, res.stderr)
                recorded = json.loads(self.log.read_text())
                self.assertEqual(recorded["args"], list(argv))
                self.assertIsNone(recorded["key"])

    def test_missing_pass_entry_exits_nonzero(self):
        self._write_stub("pass", "#!/bin/sh\nexit 1\n")
        res = self._run()
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("claude-pi-api: no key in pass entry", res.stderr)


if __name__ == "__main__":
    unittest.main()
