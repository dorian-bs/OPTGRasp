"""Enforce dependency layer rules across robot_grasp packages.

Parses all .py files in src/robot_grasp/ and extracts top-level imports.
Verifies that no module imports from a layer it should not depend on.
Lazy imports inside functions are permitted and excluded from analysis.

Constraint matrix (module-level imports only):
  - config/      must NOT import from robotics/, simulator/, optimization/, ui/
  - robotics/    must NOT import from simulator/, optimization/, ui/
  - simulator/   must NOT import from optimization/, ui/
  - optimization/ must NOT import from ui/
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

import pytest

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

_SRC_ROOT = Path(__file__).resolve().parent.parent / "robot_grasp"

# Each key is a layer prefix; value is the set of layer prefixes it must NOT
# import from at module level.
_FORBIDDEN: dict[str, set[str]] = {
    "config": {"robotics", "simulator", "optimization", "ui"},
    "robotics": {"simulator", "optimization", "ui"},
    "simulator": {"optimization", "ui"},
    "optimization": {"ui"},
}

# Whitelist: (source_module_dotted, imported_module_dotted) pairs that are
# justified exceptions.  Add entries here with an inline comment explaining why.
_WHITELIST: set[tuple[str, str]] = set()

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_PKG_PREFIX = "robot_grasp."


def _layer_of(dotted: str) -> str | None:
    """Return the top-level layer name for a robot_grasp dotted path, or None."""
    if dotted.startswith(_PKG_PREFIX):
        rest = dotted[len(_PKG_PREFIX) :]
        return rest.split(".")[0] if rest else None
    return None


def _top_level_import_targets(tree: ast.Module) -> list[str]:
    """Extract module-level import targets from an AST.

    Only considers ``import X`` and ``from X import ...`` statements that
    appear at the module body level (not inside functions or classes).
    """
    targets: list[str] = []
    for node in ast.iter_child_nodes(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                targets.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                targets.append(node.module)
    return targets


def _collect_violations() -> list[tuple[str, str, str, str]]:
    """Walk all .py files and return (file, source_layer, target_layer, import)."""
    violations: list[tuple[str, str, str, str]] = []
    for py_file in sorted(_SRC_ROOT.rglob("*.py")):
        rel = py_file.relative_to(_SRC_ROOT)
        parts = rel.parts
        if not parts:
            continue
        source_layer = parts[0]
        if source_layer not in _FORBIDDEN:
            continue

        source_dotted = _PKG_PREFIX + ".".join(
            rel.with_suffix("").parts
        )

        try:
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        except SyntaxError:
            continue

        forbidden_layers = _FORBIDDEN[source_layer]
        for target in _top_level_import_targets(tree):
            target_layer = _layer_of(target)
            if target_layer is None:
                continue
            if target_layer not in forbidden_layers:
                continue
            if (source_dotted, target) in _WHITELIST:
                continue
            violations.append(
                (str(rel), source_layer, target_layer, target)
            )
    return violations


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestLayerConstraints:
    """Verify that dependency layer rules are respected."""

    def test_no_forbidden_cross_layer_imports(self) -> None:
        """No module-level imports violate the layer constraint matrix."""
        violations = _collect_violations()
        if violations:
            lines = ["Layer constraint violations found:\n"]
            for file, src, tgt, imp in violations:
                lines.append(f"  {file}: {src}/ must not import from {tgt}/ (import {imp})")
            pytest.fail("\n".join(lines))

    def test_constraint_matrix_covers_all_layers(self) -> None:
        """Ensure every expected layer is present in the constraint matrix."""
        expected_layers = {"config", "robotics", "simulator", "optimization", "ui"}
        # ui has no outward restrictions so it is not in _FORBIDDEN keys
        constrained = set(_FORBIDDEN.keys()) | {"ui"}
        assert constrained == expected_layers

    def test_whitelist_entries_are_still_needed(self) -> None:
        """Each whitelist entry should correspond to an actual import.

        If a whitelisted pair no longer exists, it should be removed.
        """
        if not _WHITELIST:
            return  # nothing to check

        # Build set of all (source_dotted, target) actually found
        actual_pairs: set[tuple[str, str]] = set()
        for py_file in sorted(_SRC_ROOT.rglob("*.py")):
            rel = py_file.relative_to(_SRC_ROOT)
            parts = rel.parts
            if not parts:
                continue
            source_layer = parts[0]
            if source_layer not in _FORBIDDEN:
                continue
            source_dotted = _PKG_PREFIX + ".".join(
                rel.with_suffix("").parts
            )
            try:
                tree = ast.parse(
                    py_file.read_text(encoding="utf-8"), filename=str(py_file)
                )
            except SyntaxError:
                continue
            for target in _top_level_import_targets(tree):
                actual_pairs.add((source_dotted, target))

        stale = _WHITELIST - actual_pairs
        if stale:
            lines = ["Stale whitelist entries (remove them):\n"]
            for src, tgt in sorted(stale):
                lines.append(f"  ({src!r}, {tgt!r})")
            pytest.fail("\n".join(lines))
