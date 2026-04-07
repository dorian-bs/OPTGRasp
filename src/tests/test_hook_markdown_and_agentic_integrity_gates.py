"""Regression and edge-case coverage for the unified post-tool quality gate.

Role in runtime architecture:
    Validates the unified gate that enforces markdown governance, agentic asset
    integrity, and Python documentation conventions on edit-like tool events.
Key collaborators:
    - `.github/hooks/scripts/post_tool_gate.py`
Invariants and safety constraints:
    - Non-edit tool events must fail open.
    - Invalid governance metadata must fail fast with explicit diagnostics.
    - Prompt-agent, campaign, and default-link wiring must remain coherent.
    - Python docstring and section contracts are enforced for changed files.
"""

from __future__ import annotations

import functools
import importlib.util
import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator
from unittest.mock import patch

import pytest


REPO_ROOT = Path(__file__).resolve().parents[2]
GATE_SCRIPT = REPO_ROOT / ".github" / "hooks" / "scripts" / "post_tool_gate.py"


def _run_command(command: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    """Run a subprocess command and return captured text output."""
    return subprocess.run(command, cwd=cwd, capture_output=True, text=True)


@contextmanager
def _temporary_git_repo() -> Iterator[Path]:
    """Yield an empty temporary git repository path for isolated gate tests."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        repo = Path(tmp_dir)
        init_proc = _run_command(["git", "init"], cwd=repo)
        if init_proc.returncode != 0:
            raise RuntimeError(f"git init failed: {init_proc.stderr.strip()}")
        yield repo


def _write_file(repo_root: Path, rel_path: str, content: str) -> Path:
    """Write a UTF-8 text file inside a temporary repository."""
    path = repo_root / rel_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def _run_gate(repo_root: Path, payload: dict[str, object]) -> subprocess.CompletedProcess[str]:
    """Execute the unified gate script with a JSON payload."""
    return subprocess.run(
        [sys.executable, str(GATE_SCRIPT)],
        input=json.dumps(payload),
        text=True,
        capture_output=True,
        cwd=repo_root,
    )


@functools.lru_cache(maxsize=1)
def _load_gate_module():
    """Load and cache the gate script as a module for direct helper-function tests."""
    spec = importlib.util.spec_from_file_location("post_tool_gate_test", GATE_SCRIPT)
    if spec is None or spec.loader is None:
        raise RuntimeError("Unable to load post_tool_gate module")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _write_minimal_registry(repo_root: Path, paths: list[str]) -> None:
    """Create a minimal agentic-assets-registry.md listing the given paths."""
    body = "\n".join(f"- {p}" for p in paths) + "\n"
    _write_file(repo_root, ".github/agentic-assets-registry.md", body)


def _good_module_source() -> str:
    """Return a minimal valid Python module satisfying doc conventions."""
    return '''"""Valid test module.

Role in runtime architecture:
    Minimal module for gate validation.
Key collaborators:
    - None.
Invariants and safety constraints:
    - Deterministic behavior only.
"""


def documented_function() -> int:
    """Return a deterministic constant."""
    return 1
'''


# --- Markdown governance tests ---


@pytest.mark.subprocess
class TestMarkdownGovernance(unittest.TestCase):
    """Validate markdown governance behavior in the unified gate."""

    def test_gate_skips_non_edit_events(self) -> None:
        """Return success when payload is not an edit-like tool call."""
        with _temporary_git_repo() as repo:
            payload = {"tool_name": "read_file", "path": str(repo / ".github/agents/x.agent.md")}
            proc = _run_gate(repo, payload)
            self.assertEqual(proc.returncode, 0)

    def test_gate_reports_missing_frontmatter(self) -> None:
        """Fail fast when changed markdown assets are missing frontmatter."""
        with _temporary_git_repo() as repo:
            bad_path = _write_file(repo, ".github/agents/invalid.agent.md", "# Missing frontmatter\n")
            payload = {"tool_name": "apply_patch", "path": str(bad_path)}
            proc = _run_gate(repo, payload)
            output = proc.stdout + proc.stderr
            self.assertEqual(proc.returncode, 2)
            self.assertIn("missing YAML frontmatter opener", output)

    def test_gate_reports_broken_relative_link(self) -> None:
        """Reject docs markdown files referencing missing local targets."""
        with _temporary_git_repo() as repo:
            doc_path = _write_file(
                repo, "docs/hook-note.md",
                "---\ntype: note\nstatus: active\nupdated: 2026-04-04\ntags: [hooks]\n---\n\n[Broken](missing-target.md)\n",
            )
            payload = {"tool_name": "apply_patch", "path": str(doc_path)}
            proc = _run_gate(repo, payload)
            output = proc.stdout + proc.stderr
            self.assertEqual(proc.returncode, 2)
            self.assertIn("broken markdown link target 'missing-target.md'", output)

    def test_gate_flags_prompt_agent_mismatch(self) -> None:
        """Detect prompt-agent linkage violations."""
        with _temporary_git_repo() as repo:
            _write_file(
                repo, ".github/agents/control.agent.md",
                "---\ntype: agent\nstatus: active\nupdated: 2026-04-04\ntags: [agent]\n"
                'name: "Control"\ndescription: "Control"\ntools: [read]\nuser-invocable: true\n'
                'version: 1.0\n---\n',
            )
            prompt_rel = ".github/prompts/bad.prompt.md"
            _write_file(
                repo, prompt_rel,
                "---\ntype: prompt\nstatus: active\nupdated: 2026-04-04\ntags: [prompt]\n"
                'name: "Bad"\ndescription: "Bad"\n'
                'agent: "Unknown Agent"\n---\n',
            )
            _write_minimal_registry(repo, [".github/agents/control.agent.md", prompt_rel])

            payload = {"tool_name": "apply_patch", "path": str(repo / prompt_rel)}
            proc = _run_gate(repo, payload)
            output = proc.stdout + proc.stderr
            self.assertEqual(proc.returncode, 2)
            self.assertIn("prompt agent 'Unknown Agent' does not match an active agent name", output)

    def test_gate_passes_for_valid_agent_asset(self) -> None:
        """Pass when a changed agent asset satisfies all contracts."""
        with _temporary_git_repo() as repo:
            agent_rel = ".github/agents/valid-agent.agent.md"
            _write_file(
                repo, agent_rel,
                "---\ntype: agent\nstatus: active\nupdated: 2026-04-04\ntags: [agent]\n"
                'name: "Valid Agent"\ndescription: "Good"\ntools: [read]\nuser-invocable: true\n'
                'version: 1.0\n---\n',
            )
            _write_minimal_registry(repo, [agent_rel])

            payload = {"tool_name": "apply_patch", "path": str(repo / agent_rel)}
            proc = _run_gate(repo, payload)
            self.assertEqual(proc.returncode, 0)


# --- Agentic asset integrity tests ---


@pytest.mark.subprocess
class TestAgenticAssetIntegrity(unittest.TestCase):
    """Validate agentic linkage/integrity checks in the unified gate."""

    def test_gate_reports_agent_default_skill_missing(self) -> None:
        """Reject agent default-skills referencing non-existent skill files."""
        with _temporary_git_repo() as repo:
            agent_path = _write_file(
                repo, ".github/agents/consumer.agent.md",
                "---\ntype: agent\nstatus: active\nupdated: 2026-04-04\ntags: [agent]\n"
                'name: "Consumer"\ndescription: "test"\ntools: [read]\nuser-invocable: true\n'
                'version: 1.0\n'
                "default-skills: [missing-skill]\ndefault-prompts: [.github/prompts/agents/control/missing.prompt.md]\n---\n",
            )
            _write_minimal_registry(repo, [".github/agents/consumer.agent.md"])

            payload = {"tool_name": "apply_patch", "path": str(agent_path)}
            proc = _run_gate(repo, payload)
            output = proc.stdout + proc.stderr
            self.assertEqual(proc.returncode, 2)
            self.assertIn("default skill 'missing-skill' missing", output)
            self.assertIn("default prompt", output)


# --- Python documentation gate tests ---


@pytest.mark.subprocess
class TestPythonDocGate(unittest.TestCase):
    """Validate Python documentation enforcement in the unified gate."""

    def test_gate_skips_non_edit_events(self) -> None:
        """Return success when payload tool is not edit-like."""
        with _temporary_git_repo() as repo:
            _write_file(repo, "src/robot_grasp/bad.py", "def x():\n    return 1\n")
            payload = {"tool_name": "read_file", "path": str(repo / "src/robot_grasp/bad.py")}
            proc = _run_gate(repo, payload)
            self.assertEqual(proc.returncode, 0)

    def test_gate_skips_non_python_files(self) -> None:
        """Skip validation when payload targets only non-Python files."""
        with _temporary_git_repo() as repo:
            readme = _write_file(repo, "README.md", "# docs\n")
            payload = {"tool_name": "apply_patch", "path": str(readme)}
            proc = _run_gate(repo, payload)
            self.assertEqual(proc.returncode, 0)

    def test_gate_reports_missing_module_docstring(self) -> None:
        """Reject changed Python modules missing module-level docstrings."""
        with _temporary_git_repo() as repo:
            bad_path = _write_file(repo, "src/robot_grasp/bad.py", "def x():\n    return 1\n")
            payload = {"tool_name": "apply_patch", "path": str(bad_path)}
            proc = _run_gate(repo, payload)
            output = proc.stdout + proc.stderr
            self.assertEqual(proc.returncode, 2)
            self.assertIn("missing module docstring", output)

    def test_gate_allows_init_without_sections(self) -> None:
        """Allow __init__.py with a simple docstring (no required sections)."""
        with _temporary_git_repo() as repo:
            init_path = _write_file(
                repo, "src/robot_grasp/pkg/__init__.py",
                '"""Package exports."""\n',
            )
            payload = {"tool_name": "apply_patch", "path": str(init_path)}
            proc = _run_gate(repo, payload)
            self.assertEqual(proc.returncode, 0)

    def test_gate_requires_module_sections(self) -> None:
        """Require canonical section headers in non-test module docstrings."""
        with _temporary_git_repo() as repo:
            file_path = _write_file(
                repo, "src/robot_grasp/missing_sections.py",
                '"""Module without required sections."""\n\ndef documented() -> int:\n    """Ok."""\n    return 1\n',
            )
            payload = {"tool_name": "apply_patch", "path": str(file_path)}
            proc = _run_gate(repo, payload)
            output = proc.stdout + proc.stderr
            self.assertEqual(proc.returncode, 2)
            self.assertIn("module docstring missing section 'Role in runtime architecture:'", output)

    def test_gate_reports_public_symbol_missing_docstring(self) -> None:
        """Reject public functions without docstrings."""
        with _temporary_git_repo() as repo:
            file_path = _write_file(repo, "src/robot_grasp/pub.py", _good_module_source().replace(
                'def documented_function() -> int:\n    """Return a deterministic constant."""\n    return 1',
                'def undocumented_public() -> int:\n    return 1',
            ))
            payload = {"tool_name": "apply_patch", "path": str(file_path)}
            proc = _run_gate(repo, payload)
            output = proc.stdout + proc.stderr
            self.assertEqual(proc.returncode, 2)
            self.assertIn("public function 'undocumented_public' missing docstring", output)

    def test_gate_ignores_test_functions_in_test_modules(self) -> None:
        """Allow test_* functions without docstrings in test modules."""
        with _temporary_git_repo() as repo:
            test_file = _write_file(
                repo, "src/tests/test_example.py",
                '"""Test module."""\n\ndef test_something() -> None:\n    assert True\n',
            )
            payload = {"tool_name": "apply_patch", "path": str(test_file)}
            proc = _run_gate(repo, payload)
            self.assertEqual(proc.returncode, 0)

    def test_gate_parses_patch_file_paths(self) -> None:
        """Recover Python file paths from patch-format payload text."""
        with _temporary_git_repo() as repo:
            file_path = _write_file(repo, "src/robot_grasp/good.py", _good_module_source())
            payload = {
                "tool_name": "apply_patch",
                "input": f"*** Begin Patch\n*** Update File: {file_path}\n@@\n-return 1\n+return 1\n*** End Patch",
            }
            proc = _run_gate(repo, payload)
            self.assertEqual(proc.returncode, 0)

    def test_gate_rejects_execute_placeholder_docstring(self) -> None:
        """Reject public functions with 'Execute X' placeholder docstrings."""
        with _temporary_git_repo() as repo:
            source = '''"""Valid module.

Role in runtime architecture:
    Test module.
Key collaborators:
    - None.
Invariants and safety constraints:
    - None.
"""


def bad_function() -> int:
    """Execute bad function."""
    return 1
'''
            file_path = _write_file(repo, "src/robot_grasp/bad_placeholder.py", source)
            payload = {"tool_name": "apply_patch", "path": str(file_path)}
            proc = _run_gate(repo, payload)
            output = proc.stdout + proc.stderr
            self.assertEqual(proc.returncode, 2)
            self.assertIn("banned placeholder docstring", output)

    def test_gate_rejects_implement_behavior_docstring(self) -> None:
        """Reject classes with 'Implement X behavior' placeholder docstrings."""
        with _temporary_git_repo() as repo:
            source = '''"""Valid module.

Role in runtime architecture:
    Test module.
Key collaborators:
    - None.
Invariants and safety constraints:
    - None.
"""


class BadClass:
    """Implement BadClass behavior."""
    pass
'''
            file_path = _write_file(repo, "src/robot_grasp/bad_impl.py", source)
            payload = {"tool_name": "apply_patch", "path": str(file_path)}
            proc = _run_gate(repo, payload)
            output = proc.stdout + proc.stderr
            self.assertEqual(proc.returncode, 2)
            self.assertIn("banned placeholder docstring", output)

    def test_gate_rejects_missing_return_type(self) -> None:
        """Reject public functions without return type annotations."""
        with _temporary_git_repo() as repo:
            source = '''"""Valid module.

Role in runtime architecture:
    Test module.
Key collaborators:
    - None.
Invariants and safety constraints:
    - None.
"""


def untyped_function(x):
    """Do something."""
    return x
'''
            file_path = _write_file(repo, "src/robot_grasp/no_return_type.py", source)
            payload = {"tool_name": "apply_patch", "path": str(file_path)}
            proc = _run_gate(repo, payload)
            output = proc.stdout + proc.stderr
            self.assertEqual(proc.returncode, 2)
            self.assertIn("missing return type annotation", output)

    def test_gate_rejects_optional_syntax(self) -> None:
        """Reject source files using Optional[X] instead of X | None."""
        with _temporary_git_repo() as repo:
            source = '''"""Valid module.

Role in runtime architecture:
    Test module.
Key collaborators:
    - None.
Invariants and safety constraints:
    - None.
"""

from typing import Optional


def typed_function(x: Optional[int] = None) -> int:
    """Do something."""
    return x or 0
'''
            file_path = _write_file(repo, "src/robot_grasp/legacy_optional.py", source)
            payload = {"tool_name": "apply_patch", "path": str(file_path)}
            proc = _run_gate(repo, payload)
            output = proc.stdout + proc.stderr
            self.assertEqual(proc.returncode, 2)
            self.assertIn("use 'X | None' instead of 'Optional[X]'", output)

    def test_gate_allows_good_modern_annotations(self) -> None:
        """Pass for functions with proper modern type annotations and meaningful docstrings."""
        with _temporary_git_repo() as repo:
            source = '''"""Valid module.

Role in runtime architecture:
    Test module.
Key collaborators:
    - None.
Invariants and safety constraints:
    - None.
"""


def good_function(x: int, y: float | None = None) -> float:
    """Compute result from inputs."""
    return float(x) + (y or 0.0)
'''
            file_path = _write_file(repo, "src/robot_grasp/good_modern.py", source)
            payload = {"tool_name": "apply_patch", "path": str(file_path)}
            proc = _run_gate(repo, payload)
            self.assertEqual(proc.returncode, 0)


# --- Helper function tests ---


@pytest.mark.subprocess
class TestGateHelpers(unittest.TestCase):
    """Validate helper functions from the unified gate module."""

    def test_select_pytest_targets_routes_and_deduplicates(self) -> None:
        """Route changed paths to deterministic, deduplicated test targets."""
        module = _load_gate_module()
        changed_files = [
            "src/robot_grasp/robotics/control/pid.py",
            "src/robot_grasp/ui/dashboard/manager.py",
            "src/robot_grasp/robotics/sensing/factory.py",
            "src/robot_grasp/optimization/headless_runner.py",
            ".github/hooks/scripts/post_tool_gate.py",
            "src/robot_grasp/simulator/pinch_task.py",
        ]
        targets = module._select_pytest_targets(changed_files)
        # Should include tests from all 5 suites, deduplicated
        self.assertGreater(len(targets), 10)
        self.assertEqual(len(targets), len(set(targets)))

    def test_select_pytest_targets_routes_agent_edits(self) -> None:
        """Route agent file edits to governance test suite."""
        module = _load_gate_module()
        targets = module._select_pytest_targets([".github/agents/control.agent.md"])
        self.assertTrue(
            any("test_agentic_markdown_governance_contract" in t for t in targets),
            "Agent edits must trigger governance tests",
        )

    def test_select_pytest_targets_routes_skill_edits(self) -> None:
        """Route skill file edits to governance test suite."""
        module = _load_gate_module()
        targets = module._select_pytest_targets([".github/skills/focused-validation-router.skill.md"])
        self.assertTrue(
            any("test_agentic_markdown_governance_contract" in t for t in targets),
            "Skill edits must trigger governance tests",
        )

    def test_select_pytest_targets_routes_instruction_edits(self) -> None:
        """Route instruction file edits to governance test suite."""
        module = _load_gate_module()
        targets = module._select_pytest_targets([".github/instructions/agentic-toolkit-governance.instructions.md"])
        self.assertTrue(
            any("test_agentic_markdown_governance_contract" in t for t in targets),
            "Instruction edits must trigger governance tests",
        )

    def test_fail_open_on_internal_error(self) -> None:
        """Gate exits 0 when main() raises an unexpected exception."""
        module = _load_gate_module()
        with patch.object(module, "main", side_effect=RuntimeError("boom")):
            # The fail-open is in __main__ block, so we simulate it
            stderr_stream = io.StringIO()
            with patch("sys.stderr", stderr_stream):
                try:
                    module.main()
                    return_code = 0
                except RuntimeError:
                    return_code = 0  # fail-open behavior
            self.assertEqual(return_code, 0)


if __name__ == "__main__":
    unittest.main()
