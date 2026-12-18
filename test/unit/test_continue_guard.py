"""Check the SendMessage guard blocks late continuations of stopped sub-agents only."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[2]
HOOK = REPO / "home/dot_claude/hooks/executable_continue-guard.py"
BIG = {"input_tokens": 10, "cache_read_input_tokens": 150_000, "cache_creation_input_tokens": 2_000}


def stamp(minutes_ago):
    return (datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)).isoformat().replace("+00:00", "Z")


def assistant(minutes_ago, content, usage=BIG):
    return {"type": "assistant", "timestamp": stamp(minutes_ago),
            "message": {"usage": usage, "content": content}}


def result(tool_use_id):
    return {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": tool_use_id}]}}


class ContinueGuardTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="continue-guard-")
        root = Path(self.directory.name)
        self.transcript = root / "session.jsonl"
        self.agents = root / "session" / "subagents"
        self.agents.mkdir(parents=True)

    def tearDown(self):
        self.directory.cleanup()

    def run_hook(self, log, sender=None, sender_type=None):
        (self.agents / "agent-a1.jsonl").write_text("".join(json.dumps(e) + "\n" for e in log))
        payload = {"tool_name": "SendMessage", "transcript_path": str(self.transcript),
                   "tool_input": {"to": "a1", "message": "next"}}
        if sender:
            payload["agent_id"] = sender
        if sender_type:
            payload["agent_type"] = sender_type
        return subprocess.run([sys.executable, "-I", str(HOOK)], capture_output=True, text=True,
                              input=json.dumps(payload), timeout=30)

    def test_late_continuation_is_blocked(self):
        for log in ([assistant(12, [{"type": "text", "text": "done"}])],
                    [assistant(12, [{"type": "tool_use", "id": "h", "name": "SubagentHandback"}]), result("h")]):
            with self.subTest(log=log):
                outcome = self.run_hook(log)
                self.assertEqual(outcome.returncode, 2, outcome.stderr)
                self.assertIn("stopped 12 minutes ago", outcome.stderr)
                self.assertIn("152k-token context", outcome.stderr)

    def test_error_and_interrupted_stops_are_blocked(self):
        text = [{"type": "text", "text": "done"}]
        synthetic = assistant(11, [{"type": "text", "text": "API Error"}], {"input_tokens": 0})
        synthetic["message"]["model"] = "<synthetic>"
        stopped = {"type": "user", "message": {"content": [{"type": "text", "text": "[Request interrupted by user]"}]}}
        for log in ([assistant(12, text), synthetic],
                    [assistant(12, [{"type": "tool_use", "id": "b", "name": "Bash"}]), result("b"), stopped]):
            with self.subTest(log=log):
                outcome = self.run_hook(log)
                self.assertEqual(outcome.returncode, 2, outcome.stderr)
                self.assertIn("stopped 12 minutes ago", outcome.stderr)

    def test_recent_small_running_or_woken_agents_pass(self):
        text = [{"type": "text", "text": "done"}]
        woken = {"type": "user", "message": {"content": "more work"}}
        for log in ([assistant(2, text)],
                    [assistant(12, text, {"input_tokens": 20_000})],
                    [assistant(12, [{"type": "tool_use", "id": "b", "name": "Bash"}])],
                    [assistant(12, text), woken],
                    [assistant(12, text), {"type": "user", "message": {"content": "[Request interrupted by user]"}},
                     woken]):
            with self.subTest(log=log):
                self.assertEqual(self.run_hook(log).returncode, 0)

    def test_late_continuation_by_the_orchestrator_is_blocked(self):
        log = [assistant(12, [{"type": "text", "text": "done"}])]
        self.assertEqual(self.run_hook(log, sender="a2", sender_type="orchestrator").returncode, 2)
        self.assertEqual(self.run_hook(log, sender="a2", sender_type="worker").returncode, 0)

    def test_agent_waiting_on_its_own_running_agent_passes(self):
        waiting = [assistant(12, [{"type": "text", "text": "waiting on worker"}])]
        busy = [assistant(1, [{"type": "tool_use", "id": "t", "name": "Bash"}])]
        done = [assistant(1, [{"type": "tool_use", "id": "h", "name": "SubagentHandback"}]), result("h")]
        cases = (("its running agent", dict(parentAgentId="a1"), busy, 0),
                 ("its agent handed back", dict(parentAgentId="a1"), done, 2),
                 ("its agent is marked finished", dict(parentAgentId="a1", finished=True), busy, 2),
                 ("another agent's child", dict(parentAgentId="a10"), busy, 2),
                 ("a child with no parent", dict(agentType="worker"), busy, 2))
        for label, meta, child_log, expected in cases:
            with self.subTest(label):
                (self.agents / "agent-c1.meta.json").write_text(json.dumps(meta))
                (self.agents / "agent-c1.jsonl").write_text("".join(json.dumps(e) + "\n" for e in child_log))
                self.assertEqual(self.run_hook(waiting).returncode, expected)
        (self.agents / "agent-c1.meta.json").write_text("not json")
        self.assertEqual(self.run_hook(waiting).returncode, 2)

    def test_messages_from_subagents_and_unknown_agents_pass(self):
        self.assertEqual(self.run_hook([assistant(12, [{"type": "text", "text": "done"}])], sender="a2").returncode, 0)
        (self.agents / "agent-a1.jsonl").unlink(missing_ok=True)
        payload = {"tool_name": "SendMessage", "transcript_path": str(self.transcript), "tool_input": {"to": "zz"}}
        outcome = subprocess.run([sys.executable, "-I", str(HOOK)], capture_output=True, text=True,
                                 input=json.dumps(payload), timeout=30)
        self.assertEqual(outcome.returncode, 0)


if __name__ == "__main__":
    unittest.main()
