"""Tests for the post-tool architecture gate.

Validates layer constraints, thread-safety, lock-discipline,
and DPG tag-stability checks enforced by post_architecture_gate.py.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
GATE_SCRIPT = REPO_ROOT / ".github" / "hooks" / "scripts" / "post_architecture_gate.py"


@contextmanager
def _temporary_git_repo() -> Iterator[Path]:
    """Yield an empty temporary git repository path."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        repo = Path(tmp_dir)
        subprocess.run(["git", "init"], cwd=repo, capture_output=True, check=True)
        yield repo


def _write_file(repo: Path, rel: str, content: str) -> Path:
    """Write a file inside the repo."""
    p = repo / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")
    return p


def _run_gate(repo: Path, payload: dict) -> subprocess.CompletedProcess[str]:
    """Run the architecture gate with a JSON payload."""
    return subprocess.run(
        [sys.executable, str(GATE_SCRIPT)],
        input=json.dumps(payload),
        text=True,
        capture_output=True,
        cwd=repo,
    )


def _edit_payload(file_path: str) -> dict:
    """Build a minimal edit-tool payload."""
    return {"tool_name": "edit", "input": {"file_path": file_path}}


# ── Gate 1: Layer constraints ──────────────────────────────────────────


class TestLayerConstraints:
    """Layer constraint enforcement at edit time."""

    def test_forbidden_import_blocked(self) -> None:
        """Config importing from ui is a layer violation."""
        with _temporary_git_repo() as repo:
            _write_file(repo, "src/robot_grasp/config/bad.py", (
                '"""Module.\n\n'
                'Role in runtime architecture:\n    X\n'
                'Key collaborators:\n    X\n'
                'Invariants and safety constraints:\n    X\n"""\n\n'
                "from robot_grasp.ui.dashboard import manager\n"
            ))
            result = _run_gate(repo, _edit_payload("src/robot_grasp/config/bad.py"))
            assert result.returncode == 2
            assert "layer violation" in result.stdout

    def test_valid_import_passes(self) -> None:
        """Config importing from stdlib is fine."""
        with _temporary_git_repo() as repo:
            _write_file(repo, "src/robot_grasp/config/good.py", (
                '"""Module.\n\n'
                'Role in runtime architecture:\n    X\n'
                'Key collaborators:\n    X\n'
                'Invariants and safety constraints:\n    X\n"""\n\n'
                "import os\nimport json\n"
            ))
            result = _run_gate(repo, _edit_payload("src/robot_grasp/config/good.py"))
            assert result.returncode == 0

    def test_downward_import_allowed(self) -> None:
        """Simulator importing from robotics is allowed."""
        with _temporary_git_repo() as repo:
            _write_file(repo, "src/robot_grasp/simulator/ok.py", (
                '"""Module.\n\n'
                'Role in runtime architecture:\n    X\n'
                'Key collaborators:\n    X\n'
                'Invariants and safety constraints:\n    X\n"""\n\n'
                "from robot_grasp.robotics.control import base\n"
            ))
            result = _run_gate(repo, _edit_payload("src/robot_grasp/simulator/ok.py"))
            assert result.returncode == 0

    def test_optimization_importing_ui_blocked(self) -> None:
        """Optimization importing from ui is blocked."""
        with _temporary_git_repo() as repo:
            _write_file(repo, "src/robot_grasp/optimization/core/bad.py", (
                '"""Module.\n\n'
                'Role in runtime architecture:\n    X\n'
                'Key collaborators:\n    X\n'
                'Invariants and safety constraints:\n    X\n"""\n\n'
                "from robot_grasp.ui.runtime import shared\n"
            ))
            result = _run_gate(repo, _edit_payload(
                "src/robot_grasp/optimization/core/bad.py",
            ))
            assert result.returncode == 2
            assert "optimization/" in result.stdout
            assert "ui/" in result.stdout


# ── Gate 2: Thread safety ──────────────────────────────────────────────


class TestThreadSafety:
    """DPG import detection in physics-thread code."""

    def test_dpg_import_in_physics_thread_blocked(self) -> None:
        """Importing dearpygui in physics thread files is blocked."""
        with _temporary_git_repo() as repo:
            _write_file(repo, "src/robot_grasp/ui/runtime/physics/bad.py", (
                '"""Module.\n\n'
                'Role in runtime architecture:\n    X\n'
                'Key collaborators:\n    X\n'
                'Invariants and safety constraints:\n    X\n"""\n\n'
                "import dearpygui.dearpygui as dpg\n"
            ))
            result = _run_gate(repo, _edit_payload(
                "src/robot_grasp/ui/runtime/physics/bad.py",
            ))
            assert result.returncode == 2
            assert "thread-safety" in result.stdout

    def test_dpg_in_simulator_blocked(self) -> None:
        """Importing dearpygui in simulator code is blocked."""
        with _temporary_git_repo() as repo:
            _write_file(repo, "src/robot_grasp/simulator/bad.py", (
                '"""Module.\n\n'
                'Role in runtime architecture:\n    X\n'
                'Key collaborators:\n    X\n'
                'Invariants and safety constraints:\n    X\n"""\n\n'
                "from dearpygui import dearpygui\n"
            ))
            result = _run_gate(repo, _edit_payload(
                "src/robot_grasp/simulator/bad.py",
            ))
            assert result.returncode == 2
            assert "thread-safety" in result.stdout

    def test_dpg_in_dashboard_allowed(self) -> None:
        """DPG import in dashboard code is fine — that's the UI thread."""
        with _temporary_git_repo() as repo:
            _write_file(repo, "src/robot_grasp/ui/dashboard/ok.py", (
                '"""Module.\n\n'
                'Role in runtime architecture:\n    X\n'
                'Key collaborators:\n    X\n'
                'Invariants and safety constraints:\n    X\n"""\n\n'
                "import dearpygui.dearpygui as dpg\n"
            ))
            result = _run_gate(repo, _edit_payload(
                "src/robot_grasp/ui/dashboard/ok.py",
            ))
            assert result.returncode == 0

    def test_non_edit_event_skipped(self) -> None:
        """Non-edit tool events pass through."""
        with _temporary_git_repo() as repo:
            payload = {"tool_name": "read", "input": {"file": "x.py"}}
            result = _run_gate(repo, payload)
            assert result.returncode == 0


# ── Gate 3: Lock discipline ────────────────────────────────────────────


class TestLockDiscipline:
    """SharedState lock discipline heuristic checks."""

    def test_unlocked_field_access_warned(self) -> None:
        """Public method accessing shared fields without lock is flagged."""
        with _temporary_git_repo() as repo:
            _write_file(repo, "src/robot_grasp/ui/runtime/shared/state.py", (
                '"""SharedState module.\n\n'
                'Role in runtime architecture:\n    X\n'
                'Key collaborators:\n    X\n'
                'Invariants and safety constraints:\n    X\n"""\n\n'
                "class SharedState:\n"
                '    """Manage shared simulation state."""\n\n'
                "    def get_speed(self) -> float:\n"
                '        """Return speed scale."""\n'
                "        return self.speed_scale\n"
            ))
            result = _run_gate(repo, _edit_payload(
                "src/robot_grasp/ui/runtime/shared/state.py",
            ))
            assert result.returncode == 2
            assert "lock-discipline" in result.stdout

    def test_locked_access_passes(self) -> None:
        """Public method with 'with self.lock' block passes."""
        with _temporary_git_repo() as repo:
            _write_file(repo, "src/robot_grasp/ui/runtime/shared/state.py", (
                '"""SharedState module.\n\n'
                'Role in runtime architecture:\n    X\n'
                'Key collaborators:\n    X\n'
                'Invariants and safety constraints:\n    X\n"""\n\n'
                "class SharedState:\n"
                '    """Manage shared simulation state."""\n\n'
                "    def get_speed(self) -> float:\n"
                '        """Return speed scale."""\n'
                "        with self.lock:\n"
                "            return self.speed_scale\n"
            ))
            result = _run_gate(repo, _edit_payload(
                "src/robot_grasp/ui/runtime/shared/state.py",
            ))
            assert result.returncode == 0


# ── Gate 4: Tag stability ─────────────────────────────────────────────


class TestTagStability:
    """DPG tag stability detection in dashboard manager."""

    def test_missing_tag_detected(self) -> None:
        """Removing a known tag from manager.py is flagged."""
        with _temporary_git_repo() as repo:
            # Write a manager.py that is missing some known tags
            _write_file(repo, "src/robot_grasp/ui/dashboard/manager.py", (
                '"""Dashboard manager.\n\n'
                'Role in runtime architecture:\n    X\n'
                'Key collaborators:\n    X\n'
                'Invariants and safety constraints:\n    X\n"""\n\n'
                "TAG = \"ui_camera_image\"\n"
                # Missing most other tags
            ))
            result = _run_gate(repo, _edit_payload(
                "src/robot_grasp/ui/dashboard/manager.py",
            ))
            assert result.returncode == 2
            assert "DPG tag" in result.stdout
            assert "tag removal/rename" in result.stdout

    def test_all_tags_present_passes(self) -> None:
        """Manager.py with all known tags passes."""
        with _temporary_git_repo() as repo:
            # Build source containing all known tags
            lines = [
                '"""Dashboard manager.\n\n',
                'Role in runtime architecture:\n    X\n',
                'Key collaborators:\n    X\n',
                'Invariants and safety constraints:\n    X\n"""\n\n',
            ]
            # Import the tag registry from the gate to stay in sync
            from importlib.util import module_from_spec, spec_from_file_location
            spec = spec_from_file_location("arch_gate", str(GATE_SCRIPT))
            mod = module_from_spec(spec)  # type: ignore[arg-type]
            spec.loader.exec_module(mod)  # type: ignore[union-attr]

            for tag in mod.DPG_TAG_REGISTRY:
                lines.append(f'X = "{tag}"\n')

            _write_file(
                repo,
                "src/robot_grasp/ui/dashboard/manager.py",
                "".join(lines),
            )
            result = _run_gate(repo, _edit_payload(
                "src/robot_grasp/ui/dashboard/manager.py",
            ))
            assert result.returncode == 0


# ── Edge cases ─────────────────────────────────────────────────────────


class TestEdgeCases:
    """Edge cases and fail-open behavior."""

    def test_empty_payload_passes(self) -> None:
        """Empty stdin produces exit 0."""
        with _temporary_git_repo() as repo:
            result = subprocess.run(
                [sys.executable, str(GATE_SCRIPT)],
                input="",
                text=True,
                capture_output=True,
                cwd=repo,
            )
            assert result.returncode == 0

    def test_non_python_file_skipped(self) -> None:
        """Editing a non-.py file produces exit 0."""
        with _temporary_git_repo() as repo:
            _write_file(repo, "README.md", "# Hello\n")
            result = _run_gate(repo, _edit_payload("README.md"))
            assert result.returncode == 0

    def test_file_outside_robot_grasp_skipped(self) -> None:
        """Files outside src/robot_grasp/ are not layer-checked."""
        with _temporary_git_repo() as repo:
            _write_file(repo, "scripts/helper.py", (
                '"""Helper.\n\n'
                'Role in runtime architecture:\n    X\n'
                'Key collaborators:\n    X\n'
                'Invariants and safety constraints:\n    X\n"""\n\n'
                "from robot_grasp.ui import something\n"
            ))
            result = _run_gate(repo, _edit_payload("scripts/helper.py"))
            assert result.returncode == 0
