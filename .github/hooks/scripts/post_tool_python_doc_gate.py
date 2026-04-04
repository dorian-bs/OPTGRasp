#!/usr/bin/env python3
"""Post-tool quality gate for Python documentation and safety-focused tests.

Role in runtime architecture:
        Runs after edit-like tool events to enforce documentation contracts on
        changed Python files before additional iterations continue.
Key collaborators:
        - `.github/instructions/python-documentation-convention.instructions.md`
            defines the baseline convention this hook validates.
        - `docs/reference/40_llm-workflow/python-documentation-convention.md`
            stores the canonical sectioned convention for ongoing overhaul batches.
        - `pytest` targets in `src/tests/` validate control/runtime and UI/shared
            invariants when touched modules change.
Invariants and safety constraints:
        - The hook only blocks on changed files, avoiding repository-wide noise.
        - Control/runtime and UI/shared-state edits trigger focused safety suites.
        - Validation failures are explicit and fail-fast.
"""

from __future__ import annotations

import ast
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Iterable


EDIT_TOOL_NAMES = {
    "apply_patch",
    "create_file",
    "create_new_jupyter_notebook",
    "edit",
    "edit_notebook_file",
    "insert",
    "multi_edit",
    "rename",
    "vscode_renamesymbol",
    "write",
}

CONTROL_PATH_PREFIXES = (
    "src/robot_grasp/robotics/control/",
    "src/robot_grasp/simulator/",
    "src/robot_grasp/ui/runtime/physics/",
    "src/robot_grasp/config/scenarios/",
    "src/robot_grasp/config/xml/",
)

UI_PATH_PREFIXES = (
    "src/robot_grasp/ui/dashboard/",
    "src/robot_grasp/ui/runtime/shared/",
    "run/testing_ui/",
)

SENSOR_PATH_PREFIXES = (
    "src/robot_grasp/robotics/sensing/",
    "src/robot_grasp/simulator/",
    "src/robot_grasp/config/xml/",
)

OPTIMIZATION_PATH_PREFIXES = (
    "src/robot_grasp/optimization/",
    "run/optimization/",
    "run/model_validation/",
)

AGENTIC_PATH_PREFIXES = (
    ".github/hooks/",
)

CONTROL_TESTS = (
    "src/tests/test_mpc_controller.py",
    "src/tests/test_pid_controller.py",
    "src/tests/test_controller_lifecycle_mpc_horizon_refresh.py",
    "src/tests/test_runtime_sample_queue.py",
)

UI_TESTS = (
    "src/tests/test_shared_state_controller_io.py",
    "src/tests/test_dashboard_helpers.py",
    "src/tests/test_dashboard_mixin_characterization.py",
)

SENSOR_TESTS = (
    "src/tests/test_sensor_presets.py",
    "src/tests/test_sensor_physics_models.py",
    "src/tests/test_sensor_channel_bounds.py",
    "src/tests/test_sensor_sign_inference.py",
    "src/tests/test_pinch_task_xml_paths.py",
)

OPTIMIZATION_TESTS = (
    "src/tests/test_optimization_runtime_speed_scale.py",
    "src/tests/test_optimization_scale_normalization.py",
    "src/tests/test_optimization_fitness_components.py",
    "src/tests/test_optimization_scenario_sampling.py",
    "src/tests/test_optimization_evolution_plot_data.py",
)

AGENTIC_TESTS = (
    "src/tests/test_agentic_markdown_governance_contract.py",
)

REQUIRED_MODULE_DOC_SECTIONS = (
    "Role in runtime architecture:",
    "Key collaborators:",
    "Invariants and safety constraints:",
)


def _requires_sectioned_module_docstring(rel_path: str) -> bool:
    """Return whether module docstring section headers are mandatory.

    Package ``__init__.py`` files often serve as lightweight export surfaces,
    so they only require a non-empty module docstring.
    """
    return not rel_path.endswith("/__init__.py")


def _read_hook_payload() -> dict:
    raw = sys.stdin.read().strip()
    if not raw:
        return {}
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, dict) else {}


def _extract_tool_name_candidates(payload: dict) -> set[str]:
    candidates: set[str] = set()
    priority_keys = (
        "tool_name",
        "toolName",
        "tool",
        "name",
    )

    def walk(obj: object) -> None:
        if isinstance(obj, dict):
            for key, value in obj.items():
                key_lower = key.lower()
                if isinstance(value, str):
                    if key in priority_keys or "tool" in key_lower:
                        candidates.add(value.lower())
                else:
                    walk(value)
        elif isinstance(obj, list):
            for item in obj:
                walk(item)

    walk(payload)
    return candidates


def _is_edit_event(payload: dict) -> bool:
    names = _extract_tool_name_candidates(payload)
    for candidate in names:
        normalized = candidate.strip().lower().replace("-", "_")
        normalized = normalized.split(".")[-1]
        if normalized in EDIT_TOOL_NAMES:
            return True
    return False


def _run(command: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, cwd=cwd, capture_output=True, text=True)


def _repo_root() -> Path:
    proc = _run(["git", "rev-parse", "--show-toplevel"], Path.cwd())
    if proc.returncode != 0:
        return Path.cwd()
    return Path(proc.stdout.strip())


def _relative_paths(lines: Iterable[str]) -> set[str]:
    out: set[str] = set()
    for line in lines:
        clean = line.strip().replace("\\", "/")
        if clean and clean.endswith(".py") and not clean.startswith("zarchival/"):
            out.add(clean)
    return out


def _normalize_path_to_repo(repo_root: Path, candidate: str) -> str | None:
    text = candidate.strip().replace("\\", "/")
    if not text.endswith(".py"):
        return None

    as_path = Path(text)
    if not as_path.is_absolute():
        rel = text[2:] if text.startswith("./") else text
        if rel.startswith("zarchival/"):
            return None
        return rel

    try:
        rel = as_path.resolve().relative_to(repo_root.resolve())
    except (ValueError, OSError):
        return None

    rel_text = str(rel).replace("\\", "/")
    if rel_text.startswith("zarchival/"):
        return None
    return rel_text


def _extract_repo_files_from_payload(payload: dict, repo_root: Path) -> list[str]:
    """Extract repository-relative file paths from hook payload values.

    This includes patch payload paths so non-Python edits can be distinguished
    from missing-path events before any git-diff fallback logic runs.
    """
    candidates: set[str] = set()
    path_like_keys = {
        "file",
        "filepath",
        "file_path",
        "path",
        "target",
        "targetfile",
        "target_file",
        "uri",
    }

    def normalize_any_path(candidate: str) -> str | None:
        text = candidate.strip().replace("\\", "/")
        as_path = Path(text)
        if not as_path.is_absolute():
            rel = text[2:] if text.startswith("./") else text
            if not rel or rel.startswith("zarchival/"):
                return None
            return rel

        try:
            rel = as_path.resolve().relative_to(repo_root.resolve())
        except (ValueError, OSError):
            return None

        rel_text = str(rel).replace("\\", "/")
        if rel_text.startswith("zarchival/"):
            return None
        return rel_text

    def walk(obj: object) -> None:
        if isinstance(obj, dict):
            for key, value in obj.items():
                key_lower = key.lower()
                if isinstance(value, str):
                    if key_lower in path_like_keys or "file" in key_lower or "path" in key_lower:
                        normalized = normalize_any_path(value)
                        if normalized:
                            candidates.add(normalized)

                    # Parse patch-style payload text to recover edited file paths.
                    if "***" in value and "File:" in value:
                        matches = re.findall(
                            r"\*\*\*\s+(?:Add|Update|Delete)\s+File:\s+(.+)",
                            value,
                        )
                        for match in matches:
                            normalized = normalize_any_path(match)
                            if normalized:
                                candidates.add(normalized)
                else:
                    walk(value)
        elif isinstance(obj, list):
            for item in obj:
                walk(item)

    walk(payload)
    return sorted(candidates)


def _extract_python_files_from_payload(payload: dict, repo_root: Path) -> list[str]:
    candidates: set[str] = set()
    path_like_keys = {
        "file",
        "filepath",
        "file_path",
        "path",
        "target",
        "targetfile",
        "target_file",
        "uri",
    }

    def walk(obj: object) -> None:
        if isinstance(obj, dict):
            for key, value in obj.items():
                key_lower = key.lower()
                if isinstance(value, str):
                    if key_lower in path_like_keys or "file" in key_lower or "path" in key_lower:
                        normalized = _normalize_path_to_repo(repo_root, value)
                        if normalized:
                            candidates.add(normalized)

                    # Parse patch-style payload text to recover edited python file paths.
                    if "***" in value and ".py" in value:
                        matches = re.findall(
                            r"\*\*\*\s+(?:Add|Update|Delete)\s+File:\s+(.+)",
                            value,
                        )
                        for match in matches:
                            normalized = _normalize_path_to_repo(repo_root, match)
                            if normalized:
                                candidates.add(normalized)
                else:
                    walk(value)
        elif isinstance(obj, list):
            for item in obj:
                walk(item)

    walk(payload)
    return sorted(candidates)


def _changed_python_files(repo_root: Path) -> list[str]:
    pathspec = ":(glob)**/*.py"
    commands = (
        ["git", "diff", "--name-only", "--", pathspec],
        ["git", "diff", "--cached", "--name-only", "--", pathspec],
        ["git", "ls-files", "--others", "--exclude-standard", "--", pathspec],
    )
    changed: set[str] = set()
    for command in commands:
        proc = _run(command, repo_root)
        if proc.returncode == 0:
            changed.update(_relative_paths(proc.stdout.splitlines()))
    return sorted(changed)


def _is_public(name: str) -> bool:
    return not name.startswith("_")


def _is_public_method(name: str) -> bool:
    return _is_public(name) and not (name.startswith("__") and name.endswith("__"))


def _module_docstring_failure(rel_path: str) -> str:
    return f"{rel_path}: missing module docstring"


def _docstring_failures_for_file(repo_root: Path, rel_path: str) -> list[str]:
    path = repo_root / rel_path
    if not path.exists():
        # Deletions should not be treated as docstring violations.
        return []
    try:
        source = path.read_text(encoding="utf-8")
    except OSError as exc:
        return [f"{rel_path}: cannot read file ({exc})"]

    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        return [f"{rel_path}:{exc.lineno}: syntax error during doc check ({exc.msg})"]

    failures: list[str] = []
    module_doc = ast.get_docstring(tree, clean=False)
    if not module_doc:
        failures.append(_module_docstring_failure(rel_path))
    elif not rel_path.startswith("src/tests/") and _requires_sectioned_module_docstring(rel_path):
        for section in REQUIRED_MODULE_DOC_SECTIONS:
            if section not in module_doc:
                failures.append(
                    f"{rel_path}: module docstring missing section '{section}'"
                )

    test_mode = rel_path.startswith("src/tests/")

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if test_mode and node.name.startswith("test_"):
                continue
            if _is_public(node.name) and not ast.get_docstring(node, clean=False):
                failures.append(
                    f"{rel_path}:{node.lineno}: public function '{node.name}' missing docstring"
                )
        elif isinstance(node, ast.ClassDef):
            if _is_public(node.name) and not ast.get_docstring(node, clean=False):
                failures.append(
                    f"{rel_path}:{node.lineno}: public class '{node.name}' missing docstring"
                )
            for member in node.body:
                if isinstance(member, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    if _is_public_method(member.name) and not ast.get_docstring(member, clean=False):
                        failures.append(
                            (
                                f"{rel_path}:{member.lineno}: "
                                f"public method '{node.name}.{member.name}' missing docstring"
                            )
                        )

    return failures


def _collect_doc_failures(repo_root: Path, changed_files: list[str]) -> list[str]:
    failures: list[str] = []
    for rel_path in changed_files:
        failures.extend(_docstring_failures_for_file(repo_root, rel_path))
    return failures


def _select_pytest_targets(changed_files: list[str]) -> list[str]:
    run_control = any(
        rel_path.startswith(prefix)
        for rel_path in changed_files
        for prefix in CONTROL_PATH_PREFIXES
    )
    run_ui = any(
        rel_path.startswith(prefix)
        for rel_path in changed_files
        for prefix in UI_PATH_PREFIXES
    )
    run_sensor = any(
        rel_path.startswith(prefix)
        for rel_path in changed_files
        for prefix in SENSOR_PATH_PREFIXES
    )
    run_optimization = any(
        rel_path.startswith(prefix)
        for rel_path in changed_files
        for prefix in OPTIMIZATION_PATH_PREFIXES
    )
    run_agentic = any(
        rel_path.startswith(prefix)
        for rel_path in changed_files
        for prefix in AGENTIC_PATH_PREFIXES
    )
    targets: list[str] = []

    def add_targets(test_paths: tuple[str, ...]) -> None:
        for test_path in test_paths:
            if test_path not in targets:
                targets.append(test_path)

    if run_control:
        add_targets(CONTROL_TESTS)
    if run_ui:
        add_targets(UI_TESTS)
    if run_sensor:
        add_targets(SENSOR_TESTS)
    if run_optimization:
        add_targets(OPTIMIZATION_TESTS)
    if run_agentic:
        add_targets(AGENTIC_TESTS)

    return targets


def _run_pytests(repo_root: Path, targets: list[str]) -> tuple[bool, str]:
    if not targets:
        return True, ""

    cmd = [sys.executable, "-m", "pytest", *targets, "-q"]
    proc = _run(cmd, repo_root)
    if proc.returncode == 0:
        return True, proc.stdout.strip()

    output = (proc.stdout + "\n" + proc.stderr).strip()
    if len(output) > 12000:
        output = output[-12000:]
    return False, output


def main() -> int:
    """Run the post-tool documentation and targeted test gate."""
    payload = _read_hook_payload()
    if not payload:
        # Fail open when hook hosts do not provide a payload.
        return 0

    # Only enforce this gate for edit-like tool events. Read-only tools such
    # as read_file can include Python paths in payload fields but must not be
    # treated as changed-file edits.
    if not _is_edit_event(payload):
        return 0

    repo_root = _repo_root()
    payload_files = _extract_repo_files_from_payload(payload, repo_root)
    changed_files = _extract_python_files_from_payload(payload, repo_root)
    if not changed_files:
        # If payload identifies files and none are Python, skip this gate.
        if payload_files:
            return 0
        changed_files = _changed_python_files(repo_root)
    if not changed_files:
        return 0

    doc_failures = _collect_doc_failures(repo_root, changed_files)
    if doc_failures:
        print("Python documentation convention violations detected:")
        for failure in doc_failures:
            print(f"- {failure}")
        return 2

    pytest_targets = _select_pytest_targets(changed_files)
    tests_ok, test_output = _run_pytests(repo_root, pytest_targets)
    if not tests_ok:
        print("Targeted pytest validation failed for changed Python files.")
        print(test_output)
        return 2

    if pytest_targets:
        print("Documentation gate passed. Targeted tests executed:")
        for target in pytest_targets:
            print(f"- {target}")
    return 0


def _run_with_fail_open() -> int:
    """Execute the hook and fail open on unexpected internal exceptions."""
    try:
        return main()
    except Exception as exc:  # pragma: no cover - defensive runtime guard
        print(f"Python doc gate internal error (fail-open): {exc}", file=sys.stderr)
        return 0


if __name__ == "__main__":
    raise SystemExit(_run_with_fail_open())
