"""Regression and contract coverage for tests.test_python_documentation_convention_contract.

Role in runtime architecture:
    Verifies deterministic behavior and regression contracts for runtime-critical modules.
Key collaborators:
    - `robot_grasp.config.runtime_logging.configure_runtime_logging`
    - `robot_grasp.config.paths.ROOT_DIR`
Invariants and safety constraints:
    - Tests should encode deterministic and realism-critical contracts as explicit assertions.
    - Avoid brittle checks that depend on nondeterministic ordering or timing side effects.
"""


from __future__ import annotations

import ast
import re
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
CONVENTION_PATH = REPO_ROOT / "docs" / "reference" / "40_llm-workflow" / "python-documentation-convention.md"
QUEUE_PATH = REPO_ROOT / "docs" / "reference" / "40_llm-workflow" / "python-documentation-overhaul-queue.md"

TARGET_MODULES = (
    "src/robot_grasp/config/paths.py",
    "src/robot_grasp/config/runtime_logging.py",
)

REQUIRED_MODULE_SECTIONS = (
    "Role in runtime architecture:",
    "Key collaborators:",
    "Invariants and safety constraints:",
)

QUEUE_ENTRY_RE = re.compile(r"^\d+\.\s+\[[^\]]+\]\s+(.+\.py)$")


def _read_source(rel_path: str) -> str:
    return (REPO_ROOT / rel_path).read_text(encoding="utf-8")


def _parse_module(rel_path: str) -> ast.Module:
    return ast.parse(_read_source(rel_path))


class TestPythonDocumentationConventionContract(unittest.TestCase):
    """Verify canonical documentation artifacts and first-batch compliance."""

    def test_canonical_convention_artifacts_exist(self) -> None:
        """Ensure canonical convention and queue documents are present."""

        self.assertTrue(CONVENTION_PATH.exists(), f"Missing convention file: {CONVENTION_PATH}")
        self.assertTrue(QUEUE_PATH.exists(), f"Missing queue file: {QUEUE_PATH}")

    def test_queue_covers_all_python_files(self) -> None:
        """Ensure the persisted one-by-one queue covers every repository Python file."""

        queue_entries: set[str] = set()
        for line in QUEUE_PATH.read_text(encoding="utf-8").splitlines():
            match = QUEUE_ENTRY_RE.match(line.strip())
            if match:
                queue_entries.add(match.group(1).strip().replace("\\", "/"))

        repo_files: set[str] = set()
        for path in REPO_ROOT.rglob("*.py"):
            if any(part in {".git", ".venv", "__pycache__", ".mypy_cache", ".pytest_cache"} for part in path.parts):
                continue
            repo_files.add(path.relative_to(REPO_ROOT).as_posix())

        self.assertSetEqual(queue_entries, repo_files)

    def test_target_modules_have_structured_module_docstrings(self) -> None:
        """Require canonical module-section headers on completed target modules."""

        for rel_path in TARGET_MODULES:
            module = _parse_module(rel_path)
            doc = ast.get_docstring(module, clean=False)
            self.assertIsNotNone(doc, f"Missing module docstring: {rel_path}")
            for section in REQUIRED_MODULE_SECTIONS:
                self.assertIn(section, str(doc), f"Missing section '{section}' in {rel_path}")

    def test_target_modules_include_cross_file_symbol_references(self) -> None:
        """Require explicit collaborator symbol references in module docstrings."""

        for rel_path in TARGET_MODULES:
            module = _parse_module(rel_path)
            doc = str(ast.get_docstring(module, clean=False) or "")
            self.assertIn("robot_grasp.", doc, f"Expected symbol reference in {rel_path}")

    def test_target_module_public_symbols_have_docstrings(self) -> None:
        """Require docstrings on public symbols defined in completed target modules."""

        for rel_path in TARGET_MODULES:
            module = _parse_module(rel_path)
            for node in module.body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith("_"):
                    self.assertIsNotNone(
                        ast.get_docstring(node, clean=False),
                        f"Missing docstring for function {node.name} in {rel_path}",
                    )
                if isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
                    self.assertIsNotNone(
                        ast.get_docstring(node, clean=False),
                        f"Missing docstring for class {node.name} in {rel_path}",
                    )
                    for member in node.body:
                        if isinstance(member, (ast.FunctionDef, ast.AsyncFunctionDef)):
                            if member.name.startswith("_"):
                                continue
                            if member.name.startswith("__") and member.name.endswith("__"):
                                continue
                            self.assertIsNotNone(
                                ast.get_docstring(member, clean=False),
                                f"Missing docstring for method {node.name}.{member.name} in {rel_path}",
                            )


if __name__ == "__main__":
    unittest.main()
