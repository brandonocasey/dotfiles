"""Check the Agent guard: sub-agents spawn nothing except `orchestrator`, which spawns only named roles."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

REPO = Path(__file__).resolve().parents[2]
HOOK = REPO / "home/dot_claude/hooks/executable_agent-nesting-guard.py"
ROLES = ["worker", "tester", "reviewer", "writing-reviewer", "cheap", "explorer", "consult"]


def run_hook(payload):
    return subprocess.run([sys.executable, "-I", str(HOOK)], input=json.dumps(payload),
                          capture_output=True, text=True, check=False)


def spawn(target, caller=None, **extra):
    tool_input = {"prompt": "x", "description": "x"}
    if target is not None:
        tool_input["subagent_type"] = target
    payload = {"tool_name": "Agent", "tool_input": tool_input, **extra}
    if caller is not None:
        payload.update(agent_id="a1", agent_type=caller)
    return run_hook(payload)


class AgentNestingGuardTests(unittest.TestCase):
    def test_main_session_spawns_any_agent(self):
        for target in ROLES + ["orchestrator", "general-purpose", "fork", None]:
            with self.subTest(target=target):
                self.assertEqual(spawn(target).returncode, 0)

    def test_orchestrator_spawns_each_named_role(self):
        for target in ROLES:
            with self.subTest(target=target):
                self.assertEqual(spawn(target, "orchestrator").returncode, 0)

    def test_orchestrator_cannot_spawn_other_agents(self):
        for target in ["orchestrator", "general-purpose", "claude", "fork", "", None,
                       "Worker", "worker ", "worker,orchestrator", ["worker"]]:
            with self.subTest(target=target):
                result = spawn(target, "orchestrator")
                self.assertEqual(result.returncode, 2)
                self.assertIn("may spawn only", result.stderr)

    def test_other_sub_agents_cannot_spawn(self):
        for caller in ROLES + ["general-purpose", "Orchestrator", "orchestrator2", ""]:
            with self.subTest(caller=caller):
                result = spawn("cheap", caller)
                self.assertEqual(result.returncode, 2)
                self.assertIn("do not spawn", result.stderr)

    def test_sub_agent_without_a_role_cannot_spawn(self):
        result = run_hook({"tool_name": "Agent", "agent_id": "a1",
                           "tool_input": {"subagent_type": "cheap"}})
        self.assertEqual(result.returncode, 2)

    def test_malformed_input_is_blocked(self):
        for text in ["", "not json", "[]", '"worker"', "null", "[" * 1500 + "]" * 1500]:
            with self.subTest(text=text):
                result = subprocess.run([sys.executable, "-I", str(HOOK)], input=text,
                                        capture_output=True, text=True, check=False)
                self.assertEqual(result.returncode, 2)
                self.assertIn("not a JSON object", result.stderr)
        for tool_input in ["worker", ["worker"], None]:
            with self.subTest(tool_input=tool_input):
                result = run_hook({"tool_name": "Agent", "agent_id": "a1",
                                   "agent_type": "orchestrator", "tool_input": tool_input})
                self.assertEqual(result.returncode, 2)
                self.assertIn("may spawn only", result.stderr)

    def test_other_tools_pass(self):
        result = run_hook({"tool_name": "SendMessage", "agent_id": "a1", "agent_type": "cheap",
                           "tool_input": {"to": "x"}})
        self.assertEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
