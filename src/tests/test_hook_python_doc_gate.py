"""Regression and edge-case coverage for the Python documentation post-tool gate.

Role in runtime architecture:
    Validates deterministic post-edit docstring/test gating behavior for changed
    Python files before iterative coding continues.
Key collaborators:
    - `.github/hooks/scripts/post_tool_python_doc_gate.py`
    - Targeted runtime and UI safety tests in `src/tests/` selected by path routing.
Invariants and safety constraints:
    - Edit-only payloads trigger validation; read-only payloads fail open.
    - Changed-file extraction must remain robust for direct paths and patch payloads.
    - Public symbol documentation and module section contracts stay explicit.
"""

from __future__ import annotations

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


REPO_ROOT = Path(__file__).resolve().parents[2]
PY_DOC_GATE_SCRIPT = REPO_ROOT / ".github" / "hooks" / "scripts" / "post_tool_python_doc_gate.py"


def _run_command(command: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    """Run a subprocess command and return captured output."""
    return subprocess.run(command, cwd=cwd, capture_output=True, text=True)


@contextmanager
def _temporary_git_repo() -> Iterator[Path]:
    """Yield an isolated temporary git repository path for integration testing."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        repo = Path(tmp_dir)
        init_proc = _run_command(["git", "init"], cwd=repo)
        if init_proc.returncode != 0:
            raise RuntimeError(f"git init failed: {init_proc.stderr.strip()}")
        yield repo


def _write_file(repo_root: Path, rel_path: str, content: str) -> Path:
    """Write a UTF-8 text file into an isolated repository."""
    path = repo_root / rel_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def _run_hook(repo_root: Path, payload: dict[str, object]) -> subprocess.CompletedProcess[str]:
    """Execute the Python doc gate script with a JSON payload."""
    return subprocess.run(
        [sys.executable, str(PY_DOC_GATE_SCRIPT)],
        input=json.dumps(payload),
        text=True,
        capture_output=True,
        cwd=repo_root,
    )


def _load_python_doc_gate_module():
    """Load the hook script as a module for direct helper-function tests."""
    spec = importlib.util.spec_from_file_location("post_tool_python_doc_gate_test_module", PY_DOC_GATE_SCRIPT)
    if spec is None or spec.loader is None:
        raise RuntimeError("Unable to load post_tool_python_doc_gate module")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _good_module_with_sections() -> str:
    """Return a minimal valid non-test module satisfying section/doc contracts."""
    return """\"\"\"Valid test module.

Role in runtime architecture:
    Minimal module for gate validation.
Key collaborators:
    - None.
Invariants and safety constraints:
    - Deterministic behavior only.
\"\"\"\n

def documented_function() -> int:
    \"\"\"Return a deterministic constant for validation tests.\"\"\"
    return 1
"""


class TestPostToolPythonDocGateIntegration(unittest.TestCase):
    """Validate end-to-end gate behavior via subprocess execution."""

    def test_gate_skips_non_edit_events(self) -> None:
        """Return success when the payload tool name is not edit-like."""
        with _temporary_git_repo() as repo:
            bad_file = _write_file(repo, "src/robot_grasp/bad.py", "def x():\n    return 1\n")
            payload = {"tool_name": "read_file", "path": str(bad_file)}
            proc = _run_hook(repo, payload)
            self.assertEqual(proc.returncode, 0)

    def test_gate_skips_when_payload_targets_only_non_python_files(self) -> None:
        """Skip validation when payload explicitly references non-Python files."""
        with _temporary_git_repo() as repo:
            _write_file(repo, "src/robot_grasp/bad.py", "def x():\n    return 1\n")
            readme = _write_file(repo, "README.md", "# docs\n")
            payload = {"tool_name": "apply_patch", "path": str(readme)}
            proc = _run_hook(repo, payload)
            self.assertEqual(proc.returncode, 0)

    def test_gate_falls_back_to_git_changes_when_payload_has_no_paths(self) -> None:
        """Use git-diff fallback when payload has edit intent but no file paths."""
        with _temporary_git_repo() as repo:
            _write_file(repo, "src/robot_grasp/bad.py", "def x():\n    return 1\n")
            payload = {"tool_name": "apply_patch"}
            proc = _run_hook(repo, payload)
            output = proc.stdout + proc.stderr
            self.assertEqual(proc.returncode, 2)
            self.assertIn("missing module docstring", output)

    def test_gate_reports_missing_module_docstring(self) -> None:
        """Reject changed Python modules that have no module-level docstring."""
        with _temporary_git_repo() as repo:
            bad_path = _write_file(repo, "src/robot_grasp/docs_gate/bad_module.py", "def x():\n    return 1\n")
            payload = {"tool_name": "apply_patch", "path": str(bad_path)}
            proc = _run_hook(repo, payload)
            output = proc.stdout + proc.stderr
            self.assertEqual(proc.returncode, 2)
            self.assertIn("src/robot_grasp/docs_gate/bad_module.py: missing module docstring", output)

    def test_gate_allows_package_init_without_required_sections(self) -> None:
        """Allow package __init__.py files to use lightweight non-empty docstrings."""
        with _temporary_git_repo() as repo:
            init_path = _write_file(
                repo,
                "src/robot_grasp/docs_gate/__init__.py",
                "\"\"\"Package exports for docs-gate tests.\"\"\"\n",
            )
            payload = {"tool_name": "apply_patch", "path": str(init_path)}
            proc = _run_hook(repo, payload)
            self.assertEqual(proc.returncode, 0)

    def test_gate_requires_module_sections_for_non_test_modules(self) -> None:
        """Require canonical module section headers outside test modules."""
        with _temporary_git_repo() as repo:
            file_path = _write_file(
                repo,
                "src/robot_grasp/docs_gate/missing_sections.py",
                """\"\"\"Module docstring without required sections.\"\"\"\n

def documented() -> int:
    \"\"\"Return a deterministic constant.\"\"\"
    return 1
""",
            )
            payload = {"tool_name": "apply_patch", "path": str(file_path)}
            proc = _run_hook(repo, payload)
            output = proc.stdout + proc.stderr

            self.assertEqual(proc.returncode, 2)
            self.assertIn("module docstring missing section 'Role in runtime architecture:'", output)

    def test_gate_reports_public_symbol_docstring_violations(self) -> None:
        """Reject public functions without docstrings when module docs are valid."""
        with _temporary_git_repo() as repo:
            file_path = _write_file(
                repo,
                "src/robot_grasp/docs_gate/public_symbol_docs.py",
                """\"\"\"Public symbol documentation test module.

Role in runtime architecture:
    Validates public symbol checks.
Key collaborators:
    - None.
Invariants and safety constraints:
    - Deterministic checks only.
\"\"\"\n

def undocumented_public() -> int:
    return 1
""",
            )
            payload = {"tool_name": "apply_patch", "path": str(file_path)}
            proc = _run_hook(repo, payload)
            output = proc.stdout + proc.stderr

            self.assertEqual(proc.returncode, 2)
            self.assertIn("public function 'undocumented_public' missing docstring", output)

    def test_gate_ignores_test_function_docstrings_in_test_modules(self) -> None:
        """Allow test_* functions in src/tests modules without function docstrings."""
        with _temporary_git_repo() as repo:
            test_file = _write_file(
                repo,
                "src/tests/test_doc_gate_behavior.py",
                """\"\"\"Test module for python doc gate behavior.\"\"\"\n

def test_doc_gate_behavior() -> None:
    assert True
""",
            )
            payload = {"tool_name": "apply_patch", "path": str(test_file)}
            proc = _run_hook(repo, payload)
            self.assertEqual(proc.returncode, 0)

    def test_gate_parses_patch_file_paths_from_payload_text(self) -> None:
        """Recover changed Python file paths from patch text when path keys are absent."""
        with _temporary_git_repo() as repo:
            file_path = _write_file(repo, "src/robot_grasp/docs_gate/good.py", _good_module_with_sections())
            payload = {
                "tool_name": "apply_patch",
                "input": (
                    "*** Begin Patch\n"
                    f"*** Update File: {file_path}\n"
                    "@@\n"
                    "-return 1\n"
                    "+return 1\n"
                    "*** End Patch"
                ),
            }
            proc = _run_hook(repo, payload)
            self.assertEqual(proc.returncode, 0)


class TestPostToolPythonDocGateHelpers(unittest.TestCase):
    """Validate helper behavior without executing subprocess-level integration."""

    def test_select_pytest_targets_routes_and_deduplicates(self) -> None:
        """Route changed paths to deterministic, deduplicated target test lists."""
        module = _load_python_doc_gate_module()
        changed_files = [
            "src/robot_grasp/robotics/control/pid.py",
            "src/robot_grasp/ui/dashboard/manager.py",
            "src/robot_grasp/robotics/sensing/factory.py",
            "src/robot_grasp/optimization/headless_runner.py",
            ".github/hooks/scripts/post_tool_python_doc_gate.py",
            "src/robot_grasp/simulator/pinch_task.py",
        ]

        targets = module._select_pytest_targets(changed_files)

        expected: list[str] = []
        for group in (
            module.CONTROL_TESTS,
            module.UI_TESTS,
            module.SENSOR_TESTS,
            module.OPTIMIZATION_TESTS,
            module.AGENTIC_TESTS,
        ):
            for test_path in group:
                if test_path not in expected:
                    expected.append(test_path)

        self.assertEqual(targets, expected)

    def test_main_dispatches_targeted_tests_for_control_path(self) -> None:
        """Ensure main() invokes targeted pytest runs for routed control edits."""
        module = _load_python_doc_gate_module()
        with _temporary_git_repo() as repo:
            control_file = _write_file(repo, "src/robot_grasp/robotics/control/good.py", _good_module_with_sections())
            payload = {"tool_name": "apply_patch", "path": str(control_file)}

            observed_targets: list[list[str]] = []

            def _fake_run_pytests(_repo_root: Path, targets: list[str]) -> tuple[bool, str]:
                observed_targets.append(targets)
                return True, "ok"

            with patch.object(module, "_repo_root", return_value=repo), patch.object(
                module, "_run_pytests", side_effect=_fake_run_pytests
            ), patch("sys.stdin", io.StringIO(json.dumps(payload))):
                return_code = module.main()

            self.assertEqual(return_code, 0)
            self.assertEqual(len(observed_targets), 1)
            self.assertEqual(observed_targets[0], list(module.CONTROL_TESTS))

    def test_run_with_fail_open_handles_internal_exception(self) -> None:
        """Fail open when an unexpected internal exception escapes main()."""
        module = _load_python_doc_gate_module()

        with patch.object(module, "main", side_effect=RuntimeError("boom")):
            stderr_stream = io.StringIO()
            with patch("sys.stderr", stderr_stream):
                return_code = module._run_with_fail_open()

        self.assertEqual(return_code, 0)
        self.assertIn("Python doc gate internal error (fail-open):", stderr_stream.getvalue())


if __name__ == "__main__":
    unittest.main()