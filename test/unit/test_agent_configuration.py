"""Exercise agent configuration scripts with isolated user data."""
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import tomllib
import unittest

from settings_template import TEMPLATE, managed_settings

REPO = Path(__file__).resolve().parents[2]
CODEX_MODIFIER = REPO / "home/dot_codex/modify_private_config.toml.tmpl"
OPENCODE_CONFIG = REPO / "home/dot_config/opencode/private_opencode.json"
SYNTHETIC_CLAUDE_CONFIG = REPO / "home/dot_config/synthetic-claude/settings.json"
SCRATCH = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "agents/scratch"


def render_codex_modifier(directory):
    """Render the Codex modify template into a runnable script."""
    script = Path(directory) / "modify_private_config.toml"
    config = Path(directory) / "chezmoi.toml"
    config.write_text("")
    script.write_text(subprocess.run(
        ["chezmoi", "--source", str(REPO), "--config", str(config), "execute-template"],
        input=CODEX_MODIFIER.read_text(), text=True, capture_output=True,
        check=True, timeout=10).stdout)
    return script


def render_claude_settings(directory, data=None):
    """Render the Claude settings modifier with data that overrides private.toml.

    Without data, the source is an empty folder, as on a machine with no private.toml.
    """
    config = Path(directory) / "chezmoi.toml"
    config.write_text("")
    source = Path(directory) / "empty-source"
    source.mkdir(exist_ok=True)
    override = ["--override-data", json.dumps(data)] if data is not None else []
    return subprocess.run(
        ["chezmoi", "--source", str(REPO if data is not None else source), "--config", str(config),
         *override, "execute-template"],
        input=TEMPLATE.read_text(), text=True, capture_output=True, timeout=10)


class AgentConfigurationTests(unittest.TestCase):
    def test_claude_auto_mode_environment_from_private_data(self):
        cases = [({"claudeAutoModeEnvironment": "a\nTEXT\nprintf injected >&2"},
                  ["$defaults", "a\nTEXT\nprintf injected >&2"]),
                 ({"claudeAutoModeEnvironment": " \t"}, ["$defaults"]),
                 (None, ["$defaults"])]
        SCRATCH.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="agent-config-test-", dir=SCRATCH) as directory:
            for data, expected in cases:
                with self.subTest(data=data):
                    rendered = render_claude_settings(directory, data)
                    self.assertEqual(rendered.returncode, 0, rendered.stderr)
                    result = subprocess.run(["bash", "-c", rendered.stdout], input="{}", text=True,
                                            capture_output=True, check=True, timeout=10)
                    self.assertEqual(result.stderr, "")
                    self.assertEqual(json.loads(result.stdout)["autoMode"]["environment"], expected)
            rendered = render_claude_settings(directory, {"claudeAutoModeEnvironment": 5})
            self.assertNotEqual(rendered.returncode, 0)
            self.assertIn("claudeAutoModeEnvironment", rendered.stderr)

    def test_claude_cleanup_skips_compaction(self):
        settings = managed_settings()

        def commands(event):
            return [hook["command"] for group in settings["hooks"]["SessionStart"]
                    if re.search(group.get("matcher", ".*"), event)
                    for hook in group["hooks"]]

        self.assertFalse(any("agt cleanup" in command for command in commands("compact")))
        for event in ("startup", "resume", "fork", "clear"):
            with self.subTest(event=event):
                # File cleanup scales with backlog, so it runs detached at SessionEnd instead.
                self.assertFalse(any("agt cleanup" in command for command in commands(event)))
        self.assertIn("sh ~/.claude/hooks/session-port.sh", commands("compact"))
        session_end = [hook["command"] for group in settings["hooks"]["SessionEnd"] for hook in group["hooks"]]
        self.assertTrue(any(command.startswith("nohup ") and "--only files" in command
                            for command in session_end), session_end)

    def test_claude_worktree_naming_runs_at_resume(self):
        settings = managed_settings()
        for event, expected in (("startup", True), ("resume", True), ("clear", True), ("compact", False)):
            with self.subTest(event=event):
                commands = [hook["command"] for group in settings["hooks"]["SessionStart"]
                            if re.search(group.get("matcher", ".*"), event)
                            for hook in group["hooks"]]
                self.assertEqual("sh ~/.claude/hooks/auto-title.sh new" in commands, expected)

    def test_codex_visibility_preserves_live_settings(self):
        scratch = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "agents/scratch"
        scratch.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="agent-config-test-", dir=scratch) as directory:
            home = Path(directory) / 'quoted "home" with spaces'
            expected = set()
            for account in ("account-one", "account-two"):
                for name in ("docs", "google-workspace", "skill-creator",
                             "docx", "xlsx", "pptx", "pdf", "unrelated"):
                    path = home / ".config/agents/skills/synced" / account / name / "SKILL.md"
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text("fixture")
                    expected.add(str(path))
            live = ('model = "test-model"\nmodel_reasoning_effort = "medium"\n'
                    '[projects."/example"]\ntrust_level = "trusted"\n'
                    '[hooks.state.example]\nenabled = true\n')
            modifier = render_codex_modifier(directory)
            env = dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(home / ".config"),
                       XDG_CACHE_HOME=str(home / ".cache"), XDG_STATE_HOME=str(home / ".local/state"))
            def render(value):
                return subprocess.run(["bash", str(modifier)], input=value, text=True,
                                      capture_output=True, env=env, check=True, timeout=10).stdout
            output = render(live)
            config = tomllib.loads(output)
            self.assertEqual(config["model"], "test-model")
            self.assertEqual(config["model_reasoning_effort"], "medium")
            self.assertEqual(config["projects"]["/example"]["trust_level"], "trusted")
            self.assertTrue(config["hooks"]["state"]["example"]["enabled"])
            entries = config["skills"]["config"]
            self.assertEqual({entry["path"] for entry in entries}, expected)
            self.assertTrue(all(entry["enabled"] is False for entry in entries))
            self.assertEqual(render(output), output)

    def test_codex_config_without_synced_skills(self):
        scratch = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "agents/scratch"
        scratch.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="agent-config-test-", dir=scratch) as directory:
            result = subprocess.run(
                ["bash", str(render_codex_modifier(directory))],
                input="", text=True, capture_output=True, check=True, timeout=10,
                env=dict(os.environ, HOME=directory, XDG_CONFIG_HOME=directory,
                         XDG_CACHE_HOME=directory, XDG_STATE_HOME=directory))
            config = tomllib.loads(result.stdout)
            self.assertEqual(config["skills"]["max_context_tokens"], 1000)
            self.assertNotIn("config", config["skills"])

    def test_codex_tester_can_run_checks(self):
        # The tester needs network and writes outside the workspace; explorer and consult stay read-only.
        linux = os.uname().sysname == "Linux"
        expected = {"tester": "danger-full-access", "explorer": "read-only", "consult": "read-only"}
        with tempfile.TemporaryDirectory(prefix="agent-config-test-") as directory:
            config = Path(directory) / "chezmoi.toml"
            config.write_text("")
            for role, sandbox in expected.items():
                with self.subTest(role=role):
                    template = REPO / f"home/dot_codex/exact_agents/{role}.toml.tmpl"
                    rendered = subprocess.run(
                        ["chezmoi", "--source", str(REPO), "--config", str(config), "execute-template"],
                        input=template.read_text(), text=True, capture_output=True, check=True, timeout=10).stdout
                    self.assertEqual(tomllib.loads(rendered)["sandbox_mode"],
                                     "danger-full-access" if linux else sandbox)

    def test_other_agents_ask_before_the_scripts_that_claude_asks_about(self):
        synthetic_claude = json.loads(SYNTHETIC_CLAUDE_CONFIG.read_text())["permissions"]["ask"]
        # Linux installs opencode 1. It does not start when the settings hold the newer `permissions` list.
        opencode = json.loads(OPENCODE_CONFIG.read_text())["permission"]["bash"]
        for rule in managed_settings()["permissions"]["ask"]:
            command = rule.removeprefix("Bash(").removesuffix(")")
            with self.subTest(command):
                self.assertIn(rule, synthetic_claude)
                self.assertEqual(opencode[command], "ask")

if __name__ == "__main__":
    unittest.main()
