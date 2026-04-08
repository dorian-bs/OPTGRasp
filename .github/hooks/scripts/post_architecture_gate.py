#!/usr/bin/env python3
"""PostToolUse architecture gate: layer constraints, thread safety, lock discipline, tag stability.

Role in runtime architecture:
    Run as a PostToolUse hook after edit-class tool invocations on .py files under
    src/robot_grasp/.  Enforces four invariants that prevent the most common agent
    failure modes: cross-layer imports, DPG-from-physics-thread, lock-boundary
    escapes, and DPG tag renames without migration.
Key collaborators:
    - ``src/tests/test_layer_constraints.py`` (canonical constraint matrix)
    - ``post_tool_gate.py`` (sibling documentation/governance gate)
Invariants and safety constraints:
    - Must fail-open on internal errors (exit 0) to avoid blocking development.
    - Must exit 2 with diagnostic message to block architecture-violating edits.
    - Each check is scoped to only the changed files — no full-repo scans.
"""

from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# Shared constants — kept minimal for fast startup
# ---------------------------------------------------------------------------

EDIT_TOOL_NAMES: set[str] = {
    "apply_patch", "create_file", "edit", "insert",
    "multi_edit", "rename", "write",
}

PATH_LIKE_KEYS: set[str] = {
    "file", "filepath", "file_path", "path", "target",
    "targetfile", "target_file", "uri",
}

PKG_PREFIX = "robot_grasp."

# Layer constraint matrix — mirrors test_layer_constraints.py
FORBIDDEN: dict[str, set[str]] = {
    "config": {"robotics", "simulator", "optimization", "ui"},
    "robotics": {"simulator", "optimization", "ui"},
    "simulator": {"optimization", "ui"},
    "optimization": {"ui"},
}

# Directories whose .py files must never import dearpygui at module level
DPG_BANNED_DIRS: tuple[str, ...] = (
    "src/robot_grasp/simulator/",
    "src/robot_grasp/ui/runtime/physics/",
    "src/robot_grasp/config/",
    "src/robot_grasp/robotics/",
    "src/robot_grasp/optimization/",
)

# Known DPG tag string literals — tag removal without migration is flagged.
# Sourced from UIManager.__init__ in ui/dashboard/manager.py.
DPG_TAG_REGISTRY: frozenset[str] = frozenset({
    "mujoco_render_texture",
    "ui_camera_image",
    "ui_camera_panel",
    "ui_camera_handlers",
    "ui_torque_selector_group",
    "ui_dashboard_window",
    "ui_left_panel",
    "ui_right_panel",
    "ui_plot_slot_1",
    "ui_plot_slot_2",
    "ui_plot_slot_3",
    "ui_plot_slot_4",
    "ui_plot_slot_select_1",
    "ui_plot_slot_select_2",
    "ui_plot_slot_select_3",
    "ui_plot_slot_select_4",
    "ui_xml_control_group",
    "ui_sensor_control_group",
    "ui_sensor_control_empty",
    "ui_btn_pin_previous_run",
})

# Regex for bare SharedState attribute access outside lock context
SHARED_STATE_ATTR_RE = re.compile(
    r"\bself\.(speed_scale|grasp_force_target|controller_type|"
    r"sensor_model_key|reset_intent|sim_running|"
    r"contact_force_actual|contact_normal|grip_position_actual)\b"
)

# ---------------------------------------------------------------------------
# Payload parsing — lightweight, no subprocess
# ---------------------------------------------------------------------------


def _read_payload() -> dict:
    """Read JSON hook payload from stdin."""
    raw = sys.stdin.read().strip()
    if not raw:
        return {}
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, dict) else {}


def _is_edit_event(payload: dict) -> bool:
    """Detect whether the payload describes an edit-class tool invocation."""
    candidates: set[str] = set()

    def walk(obj: object) -> None:
        if isinstance(obj, dict):
            for key, value in obj.items():
                if isinstance(value, str):
                    kl = key.lower()
                    if key in ("tool_name", "toolName", "tool", "name") or "tool" in kl:
                        candidates.add(value.lower())
                else:
                    walk(value)
        elif isinstance(obj, list):
            for item in obj:
                walk(item)

    walk(payload)
    return any(
        c.strip().lower().replace("-", "_").split(".")[-1] in EDIT_TOOL_NAMES
        for c in candidates
    )


def _extract_py_files(payload: dict, repo_root: Path) -> list[str]:
    """Extract .py file relative paths from the hook payload."""
    found: set[str] = set()

    def walk(obj: object) -> None:
        if isinstance(obj, dict):
            for key, value in obj.items():
                if isinstance(value, str):
                    kl = key.lower()
                    if kl in PATH_LIKE_KEYS or "file" in kl or "path" in kl:
                        n = _normalize(repo_root, value)
                        if n and n.endswith(".py"):
                            found.add(n)
                    if "***" in value and "File:" in value:
                        for m in re.findall(
                            r"\*\*\*\s+(?:Add|Update|Delete)\s+File:\s+(.+)", value,
                        ):
                            n = _normalize(repo_root, m)
                            if n and n.endswith(".py"):
                                found.add(n)
                else:
                    walk(value)
        elif isinstance(obj, list):
            for item in obj:
                walk(item)

    walk(payload)
    return sorted(found)


def _normalize(repo_root: Path, candidate: str) -> str | None:
    """Normalize a path candidate to a repo-relative POSIX string."""
    text = candidate.strip().replace("\\", "/")
    if not text.endswith(".py"):
        return None
    p = Path(text)
    if not p.is_absolute():
        return text[2:] if text.startswith("./") else text
    try:
        return str(p.resolve().relative_to(repo_root.resolve())).replace("\\", "/")
    except (ValueError, OSError):
        return None


# ---------------------------------------------------------------------------
# Gate 1: Layer constraint enforcement
# ---------------------------------------------------------------------------

def _layer_of(dotted: str) -> str | None:
    """Return the top-level layer name for a robot_grasp dotted path."""
    if dotted.startswith(PKG_PREFIX):
        rest = dotted[len(PKG_PREFIX):]
        return rest.split(".")[0] if rest else None
    return None


def _check_layer_constraints(repo_root: Path, rel: str, tree: ast.Module) -> list[str]:
    """Check module-level imports against the layer constraint matrix."""
    # Determine source layer from the file path
    if not rel.startswith("src/robot_grasp/"):
        return []
    parts = rel.removeprefix("src/robot_grasp/").split("/")
    source_layer = parts[0] if parts else None
    if not source_layer or source_layer not in FORBIDDEN:
        return []

    forbidden = FORBIDDEN[source_layer]
    fails: list[str] = []

    for node in ast.iter_child_nodes(tree):
        targets: list[str] = []
        if isinstance(node, ast.Import):
            targets = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module:
            targets = [node.module]

        for target in targets:
            target_layer = _layer_of(target)
            if target_layer and target_layer in forbidden:
                fails.append(
                    f"{rel}:{node.lineno}: layer violation — "
                    f"{source_layer}/ must not import from {target_layer}/ "
                    f"(import {target})"
                )
    return fails


# ---------------------------------------------------------------------------
# Gate 2: Thread-safety — no DPG imports in physics-thread code
# ---------------------------------------------------------------------------

def _check_thread_safety(rel: str, tree: ast.Module) -> list[str]:
    """Block dearpygui imports in files that run on the physics thread."""
    if not any(rel.startswith(d) for d in DPG_BANNED_DIRS):
        return []

    fails: list[str] = []
    for node in ast.iter_child_nodes(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if "dearpygui" in alias.name:
                    fails.append(
                        f"{rel}:{node.lineno}: thread-safety violation — "
                        f"dearpygui import forbidden in physics-thread code"
                    )
        elif isinstance(node, ast.ImportFrom) and node.module:
            if "dearpygui" in node.module:
                fails.append(
                    f"{rel}:{node.lineno}: thread-safety violation — "
                    f"dearpygui import forbidden in physics-thread code"
                )
    return fails


# ---------------------------------------------------------------------------
# Gate 3: Lock discipline — SharedState field access patterns
# ---------------------------------------------------------------------------

def _check_lock_discipline(rel: str, source: str) -> list[str]:
    """Warn about SharedState field access patterns in runtime files.

    Detects direct self.<field> access in SharedState methods that do not
    contain a 'with self.lock' block.  This is a heuristic — not perfect —
    but catches the most obvious lock-boundary escapes.
    """
    if "shared" not in rel.lower() and "state" not in rel.lower():
        return []
    if not rel.startswith("src/robot_grasp/ui/runtime/"):
        return []

    fails: list[str] = []
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []

    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        # Skip __init__, properties, and private helpers that are called under lock
        if node.name in ("__init__", "snapshot", "__repr__", "__str__"):
            continue
        if node.name.startswith("_") and not node.name.startswith("__"):
            continue

        # Check if the method body contains 'with self.lock'
        has_lock = False
        for child in ast.walk(node):
            if isinstance(child, ast.With):
                for item in child.items:
                    src_frag = ast.dump(item.context_expr)
                    if "lock" in src_frag.lower():
                        has_lock = True
                        break
            if has_lock:
                break

        if has_lock:
            continue

        # Check for SharedState field access in the method body
        func_lines = source.splitlines()[node.lineno - 1 : node.end_lineno or node.lineno]
        func_text = "\n".join(func_lines)
        if SHARED_STATE_ATTR_RE.search(func_text):
            fails.append(
                f"{rel}:{node.lineno}: lock-discipline warning — "
                f"public method '{node.name}' accesses SharedState fields "
                f"without 'with self.lock' block"
            )
    return fails


# ---------------------------------------------------------------------------
# Gate 4: DPG tag stability
# ---------------------------------------------------------------------------

def _check_tag_stability(rel: str, source: str) -> list[str]:
    """Detect removal of known DPG tag string literals from manager.py."""
    if not rel.endswith("manager.py") or "dashboard" not in rel:
        return []

    fails: list[str] = []
    for tag in DPG_TAG_REGISTRY:
        if f'"{tag}"' not in source and f"'{tag}'" not in source:
            fails.append(
                f"{rel}: DPG tag '{tag}' missing — tag removal/rename "
                f"breaks persistence. Add explicit migration or restore the tag."
            )
    return fails


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> int:
    """Run all architecture gates on changed Python files."""
    payload = _read_payload()
    if not payload or not _is_edit_event(payload):
        return 0

    # Repo root passed via env or inferred from cwd
    repo_root = Path.cwd()
    env_root = payload.get("repo_root", "")
    if env_root:
        repo_root = Path(env_root)

    py_files = _extract_py_files(payload, repo_root)
    if not py_files:
        return 0

    failures: list[str] = []

    for rel in py_files:
        path = repo_root / rel
        if not path.exists():
            continue
        try:
            source = path.read_text(encoding="utf-8")
        except OSError:
            continue

        try:
            tree = ast.parse(source, filename=rel)
        except SyntaxError:
            continue

        failures.extend(_check_layer_constraints(repo_root, rel, tree))
        failures.extend(_check_thread_safety(rel, tree))
        failures.extend(_check_lock_discipline(rel, source))
        failures.extend(_check_tag_stability(rel, source))

    if failures:
        print("Architecture gate violations:")
        for f in failures:
            print(f"  - {f}")
        return 2

    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"Architecture gate internal error (fail-open): {exc}", file=sys.stderr)
        raise SystemExit(0) from None
