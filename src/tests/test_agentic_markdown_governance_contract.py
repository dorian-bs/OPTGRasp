"""Regression and contract coverage for agentic markdown governance.

Role in runtime architecture:
    Protects deterministic LLM-agent workflow navigation by validating markdown
    governance contracts across `.github` and mirrored workflow notes.
Key collaborators:
    - `.github/agentic-assets-registry.md`
    - `docs/llm/agent-workflow.md`
Invariants and safety constraints:
    - Active agentic assets must remain indexed and discoverable.
    - Agent, prompt, instruction, and skill filenames stay lowercase kebab-case.
    - Markdown governance metadata remains explicit and machine-readable.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
GITHUB_ROOT = REPO_ROOT / ".github"

BASIC_KEYS = ("type", "status", "updated", "tags")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

FRONTMATTER_EXEMPT = {
    ".github/copilot-instructions.md",
}

ASSET_PATTERNS = {
    ".agent.md": re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$"),
    ".prompt.md": re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$"),
    ".instructions.md": re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$"),
    ".skill.md": re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$"),
}


def _rel(path: Path) -> str:
    return path.relative_to(REPO_ROOT).as_posix()


def _iter_github_markdown_files() -> list[Path]:
    return sorted(GITHUB_ROOT.rglob("*.md"))


def _parse_frontmatter(path: Path) -> tuple[dict[str, str], str | None]:
    rel = _rel(path)
    if rel in FRONTMATTER_EXEMPT:
        return {}, None

    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        return {}, "missing YAML frontmatter opener"

    end_idx = text.find("\n---\n", 4)
    if end_idx == -1:
        return {}, "missing YAML frontmatter closer"

    parsed: dict[str, str] = {}
    for line in text[4:end_idx].splitlines():
        if not line or line.lstrip().startswith("#"):
            continue
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        parsed[key.strip()] = value.strip()
    return parsed, None


def _extract_links(text: str) -> list[str]:
    return re.findall(r"\[[^\]]+\]\(([^)]+)\)", text)


def _resolve_link(path: Path, target: str) -> Path:
    clean = target.split("#", 1)[0]
    if clean.startswith("/"):
        return REPO_ROOT / clean.lstrip("/")
    return (path.parent / clean).resolve()


class TestAgenticMarkdownGovernanceContract(unittest.TestCase):
    """Validate markdown governance contracts for .github agentic assets."""

    def test_github_markdown_files_have_basic_frontmatter(self) -> None:
        """Require canonical metadata keys on .github markdown files."""
        for path in _iter_github_markdown_files():
            rel = _rel(path)
            frontmatter, error = _parse_frontmatter(path)
            self.assertIsNone(error, f"{rel}: {error}")
            if rel in FRONTMATTER_EXEMPT:
                continue

            for key in BASIC_KEYS:
                self.assertIn(key, frontmatter, f"{rel}: missing key '{key}'")

            updated = frontmatter.get("updated", "")
            self.assertRegex(updated, DATE_RE, f"{rel}: invalid updated date")

            tags = frontmatter.get("tags", "")
            self.assertTrue(tags.startswith("[") and tags.endswith("]"), f"{rel}: tags must be list literal")

    def test_agent_metadata_schema(self) -> None:
        """Require schema-specific frontmatter fields for agent files."""
        required = ("name", "description", "tools", "user-invocable", "version")
        for path in _iter_github_markdown_files():
            rel = _rel(path)
            if not rel.endswith(".agent.md"):
                continue
            frontmatter, _ = _parse_frontmatter(path)
            for key in required:
                self.assertIn(key, frontmatter, f"{rel}: missing key '{key}'")

    def test_prompt_metadata_schema(self) -> None:
        """Require schema-specific frontmatter fields for prompt files."""
        required = ("name", "description")
        for path in _iter_github_markdown_files():
            rel = _rel(path)
            if not rel.endswith(".prompt.md"):
                continue
            frontmatter, _ = _parse_frontmatter(path)
            for key in required:
                self.assertIn(key, frontmatter, f"{rel}: missing key '{key}'")

    def test_instruction_metadata_schema(self) -> None:
        """Require schema-specific frontmatter fields for instruction files."""
        required = ("name", "description", "applyTo", "version")
        for path in _iter_github_markdown_files():
            rel = _rel(path)
            if not rel.endswith(".instructions.md"):
                continue
            frontmatter, _ = _parse_frontmatter(path)
            for key in required:
                self.assertIn(key, frontmatter, f"{rel}: missing key '{key}'")

    def test_skill_metadata_schema(self) -> None:
        """Require schema-specific frontmatter fields for skill files."""
        required = ("name", "description", "inputs", "outputs", "trigger-patterns", "version")
        for path in _iter_github_markdown_files():
            rel = _rel(path)
            if not rel.endswith(".skill.md"):
                continue
            frontmatter, _ = _parse_frontmatter(path)
            for key in required:
                self.assertIn(key, frontmatter, f"{rel}: missing key '{key}'")

    def test_asset_filenames_use_kebab_case(self) -> None:
        """Require lowercase kebab-case stems for agentic markdown asset files."""
        for path in _iter_github_markdown_files():
            rel = _rel(path)
            name = path.name
            for suffix, pattern in ASSET_PATTERNS.items():
                if rel.endswith(suffix):
                    stem = name[: -len(suffix)]
                    self.assertRegex(stem, pattern, f"{rel}: invalid kebab-case stem")

    def test_active_assets_are_indexed(self) -> None:
        """Require active assets to be listed in the agentic-assets-registry."""
        top_index = (REPO_ROOT / ".github" / "agentic-assets-registry.md").read_text(encoding="utf-8")

        for path in _iter_github_markdown_files():
            rel = _rel(path)
            if rel in FRONTMATTER_EXEMPT:
                continue

            frontmatter, _ = _parse_frontmatter(path)
            if frontmatter.get("status", "").lower() == "archived":
                continue

            self.assertIn(rel, top_index, f"{rel}: missing from .github/agentic-assets-registry.md")

    def test_github_markdown_links_resolve(self) -> None:
        """Require internal markdown links to resolve to existing paths."""
        for path in _iter_github_markdown_files():
            rel = _rel(path)
            text = path.read_text(encoding="utf-8")
            for target in _extract_links(text):
                if target.startswith(("http://", "https://", "mailto:", "#")):
                    continue
                clean = target.split("#", 1)[0]
                if not clean:
                    continue
                resolved = _resolve_link(path, clean)
                self.assertTrue(resolved.exists(), f"{rel}: broken link target '{clean}'")

    def test_reference_workflow_doc_exists(self) -> None:
        """Require consolidated workflow doc to exist."""
        self.assertTrue((REPO_ROOT / "docs" / "llm" / "agent-workflow.md").exists())

    def test_docs_index_exists(self) -> None:
        """Require docs/index.md navigation index to exist."""
        self.assertTrue((REPO_ROOT / "docs" / "index.md").exists())


DOCS_ROOT = REPO_ROOT / "docs"

ALLOWED_DOCS_SUBDIRS = {
    "setup",
    "design",
    "reference",
    "guides",
    "testing",
    "llm",
    "reports",
    "prompt-packs",
}

DOCS_FRONTMATTER_EXEMPT = {
    "docs/reference/paper-hardman-2025.md",
    "docs/reference/n1-equation-sheet.md",
}

DOCS_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class TestDocsStructureGovernance(unittest.TestCase):
    """Enforce documentation directory structure and naming conventions."""

    def test_no_loose_docs_in_root(self) -> None:
        """Require all docs to live in subdirectories, except index.md."""
        loose = [
            p.name
            for p in DOCS_ROOT.glob("*.md")
            if p.name != "index.md"
        ]
        self.assertEqual(
            loose,
            [],
            f"Loose markdown files in docs/ root (must be in a subdirectory): {loose}",
        )

    def test_docs_subdirectories_are_allowed(self) -> None:
        """Reject unknown subdirectories under docs/."""
        actual_dirs = {
            p.name
            for p in DOCS_ROOT.iterdir()
            if p.is_dir() and not p.name.startswith(".")
        }
        unexpected = actual_dirs - ALLOWED_DOCS_SUBDIRS
        self.assertEqual(
            unexpected,
            set(),
            f"Unexpected docs/ subdirectories (update ALLOWED_DOCS_SUBDIRS or move): {unexpected}",
        )

    def test_docs_filenames_are_kebab_case(self) -> None:
        """Require kebab-case filenames for all docs (excluding prompt-packs)."""
        kebab_re = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*\.md$")
        for subdir in ALLOWED_DOCS_SUBDIRS - {"prompt-packs", "reports"}:
            subdir_path = DOCS_ROOT / subdir
            if not subdir_path.exists():
                continue
            for path in subdir_path.rglob("*.md"):
                self.assertRegex(
                    path.name,
                    kebab_re,
                    f"{path.relative_to(REPO_ROOT)}: filename must be kebab-case",
                )

    def test_docs_have_frontmatter(self) -> None:
        """Require YAML frontmatter on all docs (excluding prompt-packs and exempt files)."""
        for subdir in ALLOWED_DOCS_SUBDIRS - {"prompt-packs", "reports"}:
            subdir_path = DOCS_ROOT / subdir
            if not subdir_path.exists():
                continue
            for path in subdir_path.rglob("*.md"):
                rel = path.relative_to(REPO_ROOT).as_posix()
                if rel in DOCS_FRONTMATTER_EXEMPT:
                    continue
                text = path.read_text(encoding="utf-8")
                self.assertTrue(
                    text.startswith("---\n"),
                    f"{rel}: missing YAML frontmatter",
                )
                end_idx = text.find("\n---\n", 4)
                self.assertNotEqual(end_idx, -1, f"{rel}: missing frontmatter closer")

    def test_key_paths_in_claude_md_resolve(self) -> None:
        """Require every Key Paths entry in CLAUDE.md to point to an existing file."""
        claude_text = (REPO_ROOT / "CLAUDE.md").read_text(encoding="utf-8")
        in_key_paths = False
        for line in claude_text.splitlines():
            if line.startswith("## Key Paths"):
                in_key_paths = True
                continue
            if in_key_paths and line.startswith("## "):
                break
            if not in_key_paths:
                continue
            if "`docs/" in line:
                match = re.search(r"`(docs/[^`]+)`", line)
                if match:
                    doc_path = REPO_ROOT / match.group(1)
                    self.assertTrue(
                        doc_path.exists(),
                        f"CLAUDE.md Key Paths: broken path '{match.group(1)}'",
                    )


if __name__ == "__main__":
    unittest.main()
