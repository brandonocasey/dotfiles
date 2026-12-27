"""Check the Edit/Write/MultiEdit PreToolUse guard asks about check changes and passes other edits."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import unittest

from settings_template import managed_settings

REPO = Path(__file__).resolve().parents[2]
HOOK = REPO / "home/dot_claude/hooks/executable_edit-guard.py"

PYPROJECT = '[project]\nname = "x"\n\n[tool.ruff]\nline-length = 100\n\n[tool.other]\nkey = 1\n'


class EditGuardTestCase(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="edit-guard-")
        self.root = Path(self.directory.name)
        self.env = dict(os.environ, HOME=str(self.root / "home"), XDG_CONFIG_HOME=str(self.root / "config"),
                        XDG_CACHE_HOME=str(self.root / "cache"), XDG_STATE_HOME=str(self.root / "state"),
                        TMPDIR=str(self.root))

    def tearDown(self):
        self.directory.cleanup()

    def file(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def run_hook(self, tool, tool_input, **fields):
        payload = {"tool_name": tool, "tool_input": tool_input, "cwd": str(self.root), **fields}
        return subprocess.run([sys.executable, "-I", str(HOOK)], env=self.env, capture_output=True, text=True,
                              input=json.dumps(payload), timeout=30)

    def assertAsks(self, tool, tool_input, hint):
        result = self.run_hook(tool, tool_input)
        self.assertEqual(result.returncode, 0, result.stderr)
        output = json.loads(result.stdout)["hookSpecificOutput"]
        self.assertEqual(output["hookEventName"], "PreToolUse")
        self.assertEqual(output["permissionDecision"], "ask")
        self.assertNotIn("updatedInput", output)
        self.assertTrue(output["permissionDecisionReason"].startswith(f"edit-guard: this {tool} "))
        self.assertIn(hint, output["permissionDecisionReason"], tool_input)

    def assertPasses(self, tool, tool_input):
        result = self.run_hook(tool, tool_input)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((result.stdout, result.stderr), ("", ""), f"{tool} {tool_input}")


class SuppressionTests(EditGuardTestCase):
    def test_edit_that_adds_a_suppression_asks(self):
        path = self.file("a.py", "import os\nx = f(1)\n")
        for new, hint in (("x = f(1)  # noqa: E501", "# noqa"), ("x = f(1)  # type: ignore[arg-type]", "# type: ignore"),
                          ("x = f(1)  # pylint: disable=unused-import", "# pylint: disable"),
                          ("x = f(1)  # NOQA", "# noqa"), ("x = f(1)  # nosec", "# nosec"),
                          ("x = f(1)  # rubocop:disable Style/X", "# rubocop:disable")):
            with self.subTest(new=new):
                self.assertAsks("Edit", {"file_path": str(path), "old_string": "x = f(1)", "new_string": new}, hint)
        js = self.file("a.ts", "const x = f(1);\n")
        for new, hint in (("// eslint-disable-next-line no-x\nconst x = f(1);", "eslint-disable"),
                          ("/* eslint-disable */\nconst x = f(1);", "eslint-disable"),
                          ("// @ts-ignore\nconst x = f(1);", "@ts-ignore"),
                          ("// @ts-expect-error\nconst x = f(1);", "@ts-expect-error"),
                          ("// nolint\nconst x = f(1);", "// nolint")):
            with self.subTest(new=new):
                self.assertAsks("Edit", {"file_path": str(js), "old_string": "const x = f(1);", "new_string": new}, hint)
        rust = self.file("a.rs", "fn main() {}\n")
        self.assertAsks("Edit", {"file_path": str(rust), "old_string": "fn main", "new_string": "#[allow(dead_code)]\nfn main"},
                        "#[allow(")

    def test_write_with_a_suppression_asks(self):
        self.assertAsks("Write", {"file_path": str(self.root / "new.py"), "content": "x = 1  # noqa\n"}, "# noqa")
        path = self.file("old.py", "x = 1\n")
        self.assertAsks("Write", {"file_path": str(path), "content": "x = 1\ny = 2  # type: ignore\n"}, "# type: ignore")

    def test_multiedit_with_a_suppression_asks(self):
        path = self.file("m.py", "a = 1\nb = 2\n")
        edits = [{"old_string": "a = 1", "new_string": "a = 3"}, {"old_string": "b = 2", "new_string": "b = 2  # noqa"}]
        self.assertAsks("MultiEdit", {"file_path": str(path), "edits": edits}, "# noqa")

    def test_edits_that_keep_or_remove_suppressions_pass(self):
        path = self.file("a.py", "x = f(1)  # noqa: E501\ny = g()  # type: ignore\n")
        self.assertPasses("Edit", {"file_path": str(path), "old_string": "f(1)", "new_string": "f(2)"})
        self.assertPasses("Edit", {"file_path": str(path), "old_string": "  # noqa: E501", "new_string": ""})
        self.assertPasses("Write", {"file_path": str(path), "content": "x = f(1)  # noqa: E501\ny = g(2)  # type: ignore\n"})
        self.assertPasses("MultiEdit", {"file_path": str(path), "edits": [
            {"old_string": "f(1)", "new_string": "f(3)"}, {"old_string": "g()", "new_string": "g(4)"}]})


class ConfigTests(EditGuardTestCase):
    def test_config_files_ask(self):
        for name, text in (("ruff.toml", "line-length = 88\n"), ("sub/tsconfig.json", '{"strict": true}\n'),
                           ("tsconfig.build.json", "{}\n"), ("jest.config.js", "module.exports = {};\n"),
                           (".eslintrc.json", "{}\n"), ("pytest.ini", "[pytest]\n"), ("mypy.ini", "[mypy]\n"),
                           (".golangci.yml", "linters: {}\n"),
                           ("vitest.config.ts", "export default {};\n"), (".rubocop.yml", "AllCops: {}\n")):
            path = self.file(name, text)
            with self.subTest(name=name):
                self.assertAsks("Edit", {"file_path": str(path), "old_string": text.splitlines()[0],
                                         "new_string": text.splitlines()[0] + " "}, f"({Path(name).name})")
                self.assertAsks("Write", {"file_path": str(path), "content": text + "\n# more\n"}, f"({Path(name).name})")
                self.assertAsks("MultiEdit", {"file_path": str(path), "edits": [
                    {"old_string": text.splitlines()[0], "new_string": "changed"}]}, "configuration")

    def test_new_config_file_asks(self):
        self.assertAsks("Write", {"file_path": str(self.root / "pkg/.eslintrc.js"), "content": "module.exports = {};\n"},
                        "(.eslintrc.js)")

    def test_unchanged_config_file_passes(self):
        path = self.file("ruff.toml", "line-length = 88\n")
        self.assertPasses("Write", {"file_path": str(path), "content": "line-length = 88\n"})

    def test_tool_sections_of_shared_files_ask(self):
        path = self.file("pyproject.toml", PYPROJECT)
        self.assertAsks("Edit", {"file_path": str(path), "old_string": "line-length = 100",
                                 "new_string": "line-length = 100\nignore = [\"E501\"]"}, "settings in pyproject.toml")
        self.assertAsks("Write", {"file_path": str(path), "content": PYPROJECT + "\n[tool.mypy]\nstrict = false\n"},
                        "settings in pyproject.toml")
        cargo = self.file("Cargo.toml", '[package]\nname = "x"\n\n[lints.rust]\nunsafe_code = "forbid"\n')
        self.assertAsks("Edit", {"file_path": str(cargo), "old_string": '"forbid"', "new_string": '"allow"'},
                        "settings in Cargo.toml")
        cfg = self.file("setup.cfg", "[metadata]\nname = x\n\n[flake8]\nmax-line-length = 100\n")
        self.assertAsks("Edit", {"file_path": str(cfg), "old_string": "100", "new_string": "200"}, "settings in setup.cfg")

    def test_other_sections_of_shared_files_pass(self):
        path = self.file("pyproject.toml", PYPROJECT)
        self.assertPasses("Edit", {"file_path": str(path), "old_string": 'name = "x"', "new_string": 'name = "y"'})
        self.assertPasses("Edit", {"file_path": str(path), "old_string": "key = 1", "new_string": "key = 2"})
        cargo = self.file("Cargo.toml", '[package]\nname = "x"\n\n[lints.rust]\nunsafe_code = "forbid"\n')
        self.assertPasses("Edit", {"file_path": str(cargo), "old_string": 'name = "x"', "new_string": 'name = "y"'})

    def test_package_json_test_and_lint_settings_ask(self):
        path = self.file("package.json", '{\n  "name": "x",\n  "scripts": {\n    "test": "jest",\n    "build": "tsc"\n  }\n}\n')
        self.assertAsks("Edit", {"file_path": str(path), "old_string": '"test": "jest"', "new_string": '"test": "true"'},
                        "package.json")
        self.assertAsks("Edit", {"file_path": str(path), "old_string": '"build": "tsc"',
                                 "new_string": '"build": "tsc",\n    "lint": "echo"'}, "package.json")
        self.assertPasses("Edit", {"file_path": str(path), "old_string": '"build": "tsc"', "new_string": '"build": "vite build"'})
        self.assertPasses("Edit", {"file_path": str(path), "old_string": '"name": "x"', "new_string": '"name": "y"'})

    def test_package_json_nested_tool_settings_ask(self):
        jest = '{\n  "name": "x",\n  "jest": {\n    "testPathIgnorePatterns": ["/node_modules/"]\n  }\n}\n'
        path = self.file("package.json", jest)
        self.assertAsks("Edit", {"file_path": str(path), "old_string": '["/node_modules/"]',
                                 "new_string": '["/node_modules/", "/src/payments/"]'}, "package.json")
        eslint = '{\n  "eslintConfig": {\n    "rules": {\n      "no-console": "error"\n    }\n  }\n}\n'
        path = self.file("package.json", eslint)
        self.assertAsks("Edit", {"file_path": str(path), "old_string": '"error"', "new_string": '"off"'}, "package.json")
        self.assertAsks("MultiEdit", {"file_path": str(path), "edits": [
            {"old_string": '"no-console"', "new_string": '"no-debugger"'}]}, "package.json")
        self.assertAsks("Write", {"file_path": str(path), "content": '{"eslintConfig": {"rules": {}}}\n'}, "package.json")
        self.assertAsks("Write", {"file_path": str(self.root / "new/package.json"),
                                  "content": '{"scripts": {"test": "true"}}\n'}, "package.json")

    def test_package_json_dependency_edits_pass(self):
        # A dependency named like a tool is not a tool setting, in either style of edit.
        text = ('{\n  "devDependencies": {\n    "vitest": "^2.1.0",\n    "jest": "^29.0.0",\n    "mocha": "^10.0.0",\n'
                '    "testcontainers": "^10.0.0",\n    "stylelint": "^16.0.0",\n    "lint-staged": "^15.0.0"\n  },\n'
                '  "scripts": {\n    "test": "vitest"\n  }\n}\n')
        path = self.file("package.json", text)
        for old, new in (('"vitest": "^2.1.0"', '"vitest": "^2.2.0"'), ('"jest": "^29.0.0"', '"jest": "^30.0.0"'),
                         ('"mocha": "^10.0.0"', '"mocha": "^11.0.0"'), ('"testcontainers": "^10.0.0"', '"testcontainers": "^11.0.0"'),
                         ('"stylelint": "^16.0.0"', '"stylelint": "^17.0.0"'),
                         ('"lint-staged": "^15.0.0"', '"lint-staged": "^16.0.0"')):
            with self.subTest(old=old):
                self.assertPasses("Edit", {"file_path": str(path), "old_string": old, "new_string": new})
        self.assertPasses("Write", {"file_path": str(path), "content": text.replace('"^2.1.0"', '"^2.2.0"')})

    def test_package_json_unparsable_falls_back_to_changed_lines(self):
        path = self.file("package.json", '{\n  "name": "x",\n  "scripts": {\n    "test": "jest",\n')
        self.assertAsks("Edit", {"file_path": str(path), "old_string": '"jest"', "new_string": '"true"'}, "package.json")
        self.assertPasses("Edit", {"file_path": str(path), "old_string": '"x"', "new_string": '"y"'})

    def test_conftest_is_test_code(self):
        path = self.file("conftest.py", "import pytest\n")
        self.assertPasses("Edit", {"file_path": str(path), "old_string": "import pytest", "new_string": "import os"})
        self.assertAsks("Edit", {"file_path": str(path), "old_string": "import pytest",
                                 "new_string": "import pytest  # noqa"}, "# noqa")


class SubagentTests(EditGuardTestCase):
    def test_subagent_edit_is_refused_instead_of_asked(self):
        # The user may not look at a sub-agent's prompt for hours, and the sub-agent waits for the answer.
        code = self.file("a.py", "x = f(1)\n")
        config = self.file("ruff.toml", "line-length = 88\n")
        for tool_input, hint in (
            ({"file_path": str(code), "old_string": "x = f(1)", "new_string": "x = f(1)  # noqa"}, "# noqa"),
            ({"file_path": str(config), "old_string": "88", "new_string": "200"}, "(ruff.toml)"),
        ):
            with self.subTest(hint=hint):
                result = self.run_hook("Edit", tool_input, agent_id="a1b2c3")
                self.assertEqual(result.returncode, 0, result.stderr)
                output = json.loads(result.stdout)["hookSpecificOutput"]
                self.assertEqual(output["permissionDecision"], "deny")
                self.assertIn(hint, output["permissionDecisionReason"])
                self.assertIn("so the main session can ask the user", output["permissionDecisionReason"])

    def test_ordinary_subagent_edit_passes(self):
        path = self.file("a.py", "x = f(1)\n")
        result = self.run_hook("Edit", {"file_path": str(path), "old_string": "f(1)", "new_string": "f(2)"}, agent_id="a1b2c3")
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))


class LargeFileTests(EditGuardTestCase):
    def test_one_line_edit_of_a_large_generated_file_is_fast(self):
        # The hook has 5 s before Claude Code stops waiting and lets the edit through.
        lines = []
        for i in range(60_000):
            lines += [f"  function f{i}(a, b) {{", "    return a + b;", "  }"]
        lines = lines[:60_000]
        path = self.file("bundle.js", "\n".join(lines) + "\n")
        start = time.monotonic()
        self.assertAsks("Edit", {"file_path": str(path), "old_string": "function f5(a, b) {",
                                 "new_string": "function f5(a, b) { // eslint-disable-line"}, "eslint-disable")
        self.assertLess(time.monotonic() - start, 3)


class PassThroughTests(EditGuardTestCase):
    def test_ordinary_edits_pass(self):
        path = self.file("a.py", "def f():\n    return 1\n")
        self.assertPasses("Edit", {"file_path": str(path), "old_string": "return 1", "new_string": "return 2"})
        self.assertPasses("Write", {"file_path": str(self.root / "new.py"), "content": "print('hi')\n"})
        self.assertPasses("MultiEdit", {"file_path": str(path), "edits": [
            {"old_string": "def f", "new_string": "def g"}, {"old_string": "return 1", "new_string": "return 3"}]})
        # A test file edit is not a config change, and a README may mention the words.
        tests = self.file("test_a.py", "def test_a():\n    assert f() == 1\n")
        self.assertPasses("Edit", {"file_path": str(tests), "old_string": "== 1", "new_string": "== 2"})
        readme = self.file("README.md", "Use ruff.\n")
        self.assertPasses("Edit", {"file_path": str(readme), "old_string": "ruff", "new_string": "ruff and mypy"})

    def test_failing_or_other_calls_pass(self):
        path = self.file("a.py", "x = 1\n")
        self.assertPasses("Edit", {"file_path": str(path), "old_string": "missing", "new_string": "y  # noqa"})
        self.assertPasses("Read", {"file_path": str(path)})
        self.assertPasses("Edit", {"old_string": "a", "new_string": "b"})
        self.assertPasses("Edit", {"file_path": str(self.root), "old_string": "a", "new_string": "b # noqa"})

    def test_malformed_input_passes(self):
        for raw in ("{{{", "", "[1]", "null", '{"tool_name": "Edit", "tool_input": "x"}',
                    '{"tool_name": "Edit", "tool_input": {"file_path": "a.py"}, "cwd": 5}'):
            result = subprocess.run([sys.executable, "-I", str(HOOK)], env=self.env, capture_output=True, text=True,
                                    input=raw, timeout=30)
            self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""), raw)

    def test_relative_path_uses_the_session_directory(self):
        self.file("ruff.toml", "a = 1\n")
        self.assertAsks("Edit", {"file_path": "ruff.toml", "old_string": "a = 1", "new_string": "a = 2"}, "(ruff.toml)")


class RegistrationTests(unittest.TestCase):
    def test_hook_runs_on_edit_write_and_multiedit(self):
        settings = managed_settings()
        groups = [g for g in settings["hooks"]["PreToolUse"]
                  if any("edit-guard.py" in h["command"] for h in g["hooks"])]
        self.assertEqual(len(groups), 1)
        for tool in ("Edit", "Write", "MultiEdit"):
            self.assertTrue(re.fullmatch(groups[0]["matcher"], tool), tool)
        for tool in ("Bash", "Read", "NotebookEdit"):
            self.assertFalse(re.fullmatch(groups[0]["matcher"], tool), tool)
        self.assertIn("python3 -I ~/.claude/hooks/edit-guard.py", [h["command"] for h in groups[0]["hooks"]])


if __name__ == "__main__":
    unittest.main()
