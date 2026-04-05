"""Contract tests for post-tool hook pipeline wiring configuration.

Role in runtime architecture:
    Guards deterministic execution order of specialized post-tool quality gates.
Key collaborators:
    - `.github/hooks/python-documentation-quality.json`
    - Hook scripts under `.github/hooks/scripts/`
Invariants and safety constraints:
    - Post-tool command chain must preserve fail-fast ordering.
    - All referenced specialized hook scripts must exist.
    - Timeout contract remains explicitly bounded.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
HOOK_CONFIG_PATH = REPO_ROOT / ".github" / "hooks" / "python-documentation-quality.json"


class TestHookPipelineContract(unittest.TestCase):
    """Validate static wiring for the specialized post-tool hook pipeline."""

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
        self.assertEqual(entry.get("timeout"), 300)
        self.assertIsInstance(entry.get("command"), str)

    def test_pipeline_executes_specialized_gates_in_fail_fast_order(self) -> None:
        """Require markdown -> integrity -> python-doc -> memory ordering in the hook chain."""
        data = json.loads(HOOK_CONFIG_PATH.read_text(encoding="utf-8"))
        command = data["hooks"]["PostToolUse"][0]["command"]

        markdown_name = "post_tool_markdown_governance_gate.py"
        integrity_name = "post_tool_agentic_asset_integrity_gate.py"
        python_doc_name = "post_tool_python_doc_gate.py"
        memory_name = "post_tool_reference_memory_capture.py"

        markdown_idx = command.find(markdown_name)
        integrity_idx = command.find(integrity_name)
        python_doc_idx = command.find(python_doc_name)
        memory_idx = command.find(memory_name)

        self.assertGreaterEqual(markdown_idx, 0)
        self.assertGreaterEqual(integrity_idx, 0)
        self.assertGreaterEqual(python_doc_idx, 0)
        self.assertGreaterEqual(memory_idx, 0)
        self.assertLess(markdown_idx, integrity_idx)
        self.assertLess(integrity_idx, python_doc_idx)
        self.assertLess(python_doc_idx, memory_idx)
        self.assertGreaterEqual(command.count("&&"), 3)

    def test_pipeline_command_uses_shared_payload_and_repo_python_fallback(self) -> None:
        """Require shared payload piping and deterministic interpreter fallback wiring."""
        data = json.loads(HOOK_CONFIG_PATH.read_text(encoding="utf-8"))
        command = data["hooks"]["PostToolUse"][0]["command"]

        self.assertIn('PAYLOAD="$(cat)"', command)
        self.assertIn('PY_BIN="$REPO_ROOT/.venv/bin/python"', command)
        self.assertIn('if [ ! -x "$PY_BIN" ]; then PY_BIN="python3"; fi', command)
        self.assertGreaterEqual(command.count("printf '%s' \"$PAYLOAD\" |"), 4)

    def test_pipeline_referenced_gate_scripts_exist(self) -> None:
        """Ensure every specialized hook script referenced by the pipeline exists."""
        expected_scripts = (
            REPO_ROOT / ".github" / "hooks" / "scripts" / "post_tool_markdown_governance_gate.py",
            REPO_ROOT / ".github" / "hooks" / "scripts" / "post_tool_agentic_asset_integrity_gate.py",
            REPO_ROOT / ".github" / "hooks" / "scripts" / "post_tool_python_doc_gate.py",
            REPO_ROOT / ".github" / "hooks" / "scripts" / "post_tool_reference_memory_capture.py",
        )
        for script_path in expected_scripts:
            self.assertTrue(script_path.exists(), f"Missing hook script: {script_path}")


if __name__ == "__main__":
    unittest.main()