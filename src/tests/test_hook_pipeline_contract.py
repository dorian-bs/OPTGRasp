"""Contract tests for the hook pipeline configuration.

Role in runtime architecture:
    Guard deterministic wiring of the post-tool quality gates and pre-tool safety gate.
Key collaborators:
    - `.github/hooks/python-documentation-quality.json`
    - `.github/hooks/scripts/post_tool_gate.py`
    - `.github/hooks/scripts/post_architecture_gate.py`
    - `.github/hooks/scripts/pre_tool_safety_gate.py`
Invariants and safety constraints:
    - Post-tool commands must reference the unified gate scripts.
    - PreToolUse command must reference the safety gate script.
    - Timeout contracts remain explicitly bounded.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
HOOK_CONFIG_PATH = REPO_ROOT / ".github" / "hooks" / "python-documentation-quality.json"


class TestHookPipelineContract(unittest.TestCase):
    """Validate static wiring for the hook pipeline."""

    def test_hook_config_file_exists(self) -> None:
        """Ensure the hook configuration artifact exists."""
        self.assertTrue(HOOK_CONFIG_PATH.exists(), f"Missing hook config: {HOOK_CONFIG_PATH}")

    def test_pre_tool_use_pipeline(self) -> None:
        """Require one PreToolUse command entry for the safety gate."""
        data = json.loads(HOOK_CONFIG_PATH.read_text(encoding="utf-8"))
        pre_tool_use = data.get("hooks", {}).get("PreToolUse", [])
        self.assertEqual(len(pre_tool_use), 1)

        entry = pre_tool_use[0]
        self.assertEqual(entry.get("type"), "command")
        self.assertEqual(entry.get("matcher"), "Bash")
        self.assertIn("pre_tool_safety_gate.py", entry.get("command", ""))
        self.assertLessEqual(entry.get("timeout", 999), 15)

    def test_post_tool_use_pipeline_contains_two_commands(self) -> None:
        """Require two PostToolUse entries: documentation gate and architecture gate."""
        data = json.loads(HOOK_CONFIG_PATH.read_text(encoding="utf-8"))
        post_tool_use = data.get("hooks", {}).get("PostToolUse", [])
        self.assertEqual(len(post_tool_use), 2)

        doc_gate = post_tool_use[0]
        self.assertEqual(doc_gate.get("type"), "command")
        self.assertIn("post_tool_gate.py", doc_gate.get("command", ""))
        self.assertLessEqual(doc_gate.get("timeout", 999), 30)

        arch_gate = post_tool_use[1]
        self.assertEqual(arch_gate.get("type"), "command")
        self.assertIn("post_architecture_gate.py", arch_gate.get("command", ""))
        self.assertLessEqual(arch_gate.get("timeout", 999), 15)

    def test_pipeline_references_unified_gate_script(self) -> None:
        """Require pipeline command to invoke the unified gate script."""
        data = json.loads(HOOK_CONFIG_PATH.read_text(encoding="utf-8"))
        command = data["hooks"]["PostToolUse"][0]["command"]
        self.assertIn("post_tool_gate.py", command)

    def test_pipeline_commands_use_shell_neutral_python_invocation(self) -> None:
        """Require python-based command wiring without Bash-specific syntax."""
        data = json.loads(HOOK_CONFIG_PATH.read_text(encoding="utf-8"))
        commands = [
            data["hooks"]["PreToolUse"][0]["command"],
            data["hooks"]["PostToolUse"][0]["command"],
            data["hooks"]["PostToolUse"][1]["command"],
        ]
        expected_scripts = [
            "pre_tool_safety_gate.py",
            "post_tool_gate.py",
            "post_architecture_gate.py",
        ]

        for command, expected_script in zip(commands, expected_scripts):
            self.assertTrue(command.strip().startswith("python "))
            self.assertIn(expected_script, command)
            self.assertNotIn('PAYLOAD="$(cat)"', command)
            self.assertNotIn('if [ ! -x "$PY_BIN" ]; then PY_BIN="python3"; fi', command)

    def test_pipeline_referenced_gate_scripts_exist(self) -> None:
        """Ensure all hook scripts referenced by the pipeline exist."""
        scripts = [
            REPO_ROOT / ".github" / "hooks" / "scripts" / "post_tool_gate.py",
            REPO_ROOT / ".github" / "hooks" / "scripts" / "post_architecture_gate.py",
            REPO_ROOT / ".github" / "hooks" / "scripts" / "pre_tool_safety_gate.py",
        ]
        for script in scripts:
            self.assertTrue(script.exists(), f"Missing hook script: {script}")


if __name__ == "__main__":
    unittest.main()
