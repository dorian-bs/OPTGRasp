"""Contract tests for the PostToolUse hook pipeline configuration.

Role in runtime architecture:
    Guard deterministic wiring of the unified post-tool quality gate.
Key collaborators:
    - `.github/hooks/python-documentation-quality.json`
    - `.github/hooks/scripts/post_tool_gate.py`
Invariants and safety constraints:
    - Post-tool command must reference the unified gate script.
    - Timeout contract remains explicitly bounded.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
HOOK_CONFIG_PATH = REPO_ROOT / ".github" / "hooks" / "python-documentation-quality.json"


class TestHookPipelineContract(unittest.TestCase):
    """Validate static wiring for the post-tool hook pipeline."""

    def test_hook_config_file_exists(self) -> None:
        """Ensure the post-tool hook configuration artifact exists."""
        self.assertTrue(HOOK_CONFIG_PATH.exists(), f"Missing hook config: {HOOK_CONFIG_PATH}")

    def test_post_tool_use_pipeline_contains_single_command(self) -> None:
        """Require one canonical PostToolUse command entry with bounded timeout."""
        data = json.loads(HOOK_CONFIG_PATH.read_text(encoding="utf-8"))
        post_tool_use = data.get("hooks", {}).get("PostToolUse", [])
        self.assertEqual(len(post_tool_use), 1)

        entry = post_tool_use[0]
        self.assertEqual(entry.get("type"), "command")
        self.assertEqual(entry.get("timeout"), 30)
        self.assertIsInstance(entry.get("command"), str)

    def test_no_pre_tool_use_hook(self) -> None:
        """Confirm PreToolUse hook is removed (redundant with settings.json deny list)."""
        data = json.loads(HOOK_CONFIG_PATH.read_text(encoding="utf-8"))
        pre_tool_use = data.get("hooks", {}).get("PreToolUse", [])
        self.assertEqual(len(pre_tool_use), 0, "PreToolUse hook should not exist")

    def test_pipeline_references_unified_gate_script(self) -> None:
        """Require pipeline command to invoke the unified gate script."""
        data = json.loads(HOOK_CONFIG_PATH.read_text(encoding="utf-8"))
        command = data["hooks"]["PostToolUse"][0]["command"]
        self.assertIn("post_tool_gate.py", command)

    def test_pipeline_command_uses_shared_payload_and_repo_python_fallback(self) -> None:
        """Require shared payload piping and deterministic interpreter fallback wiring."""
        data = json.loads(HOOK_CONFIG_PATH.read_text(encoding="utf-8"))
        command = data["hooks"]["PostToolUse"][0]["command"]

        self.assertIn('PAYLOAD="$(cat)"', command)
        self.assertIn('PY_BIN="$REPO_ROOT/.venv/bin/python"', command)
        self.assertIn('if [ ! -x "$PY_BIN" ]; then PY_BIN="python3"; fi', command)

    def test_pipeline_referenced_gate_script_exists(self) -> None:
        """Ensure the unified hook script referenced by the pipeline exists."""
        gate_script = REPO_ROOT / ".github" / "hooks" / "scripts" / "post_tool_gate.py"
        self.assertTrue(gate_script.exists(), f"Missing hook script: {gate_script}")


if __name__ == "__main__":
    unittest.main()
