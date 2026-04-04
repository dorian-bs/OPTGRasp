"""Regression and contract coverage for tests.test_agentic_markdown_governance_contract.

Role in runtime architecture:
    Protects deterministic LLM-agent workflow navigation by validating markdown
    governance contracts across `.github` and mirrored workflow notes.
Key collaborators:
    - `.github/GOVERNANCE-POLICY.md`
    - `.github/agentic-assets-registry.md`
    - `docs/reference/40_llm-workflow/llm-workflow-index.md`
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

    def test_agent_prompt_instruction_skill_metadata_schema(self) -> None:
        """Require schema-specific frontmatter fields for asset file types."""

        required = {
            ".agent.md": ("name", "description", "tools", "user-invocable", "argument-hint", "version"),
            ".prompt.md": ("name", "description", "campaign", "phase"),
            ".instructions.md": ("name", "description", "applyTo", "version"),
            ".skill.md": ("name", "description", "inputs", "outputs", "trigger-patterns", "version"),
        }

        for path in _iter_github_markdown_files():
            rel = _rel(path)
            frontmatter, _ = _parse_frontmatter(path)

            for suffix, keys in required.items():
                if rel.endswith(suffix):
                    for key in keys:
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
        """Require active assets to be listed in top-level and category indexes."""

        top_index = (REPO_ROOT / ".github" / "agentic-assets-registry.md").read_text(encoding="utf-8")
        agents_index = (REPO_ROOT / ".github" / "registry" / "agent-registry.md").read_text(encoding="utf-8")
        prompts_index = (REPO_ROOT / ".github" / "prompts" / "prompt-registry.md").read_text(encoding="utf-8")
        instructions_index = (REPO_ROOT / ".github" / "instructions" / "instruction-registry.md").read_text(encoding="utf-8")
        skills_index = (REPO_ROOT / ".github" / "skills" / "skill-registry.md").read_text(encoding="utf-8")

        for path in _iter_github_markdown_files():
            rel = _rel(path)
            if rel in FRONTMATTER_EXEMPT:
                continue

            frontmatter, _ = _parse_frontmatter(path)
            if frontmatter.get("status", "").lower() == "archived":
                continue

            self.assertIn(rel, top_index, f"{rel}: missing from .github/agentic-assets-registry.md")

            if rel.endswith(".agent.md"):
                self.assertIn(rel, agents_index, f"{rel}: missing from .github/registry/agent-registry.md")
            if rel.endswith(".prompt.md"):
                self.assertIn(rel, prompts_index, f"{rel}: missing from .github/prompts/prompt-registry.md")
            if rel.endswith(".instructions.md"):
                self.assertIn(rel, instructions_index, f"{rel}: missing from .github/instructions/instruction-registry.md")
            if rel.endswith(".skill.md"):
                self.assertIn(rel, skills_index, f"{rel}: missing from .github/skills/skill-registry.md")

    def test_github_markdown_links_resolve(self) -> None:
        """Require internal markdown links in .github docs to resolve to existing paths."""

        for path in _iter_github_markdown_files():
            rel = _rel(path)
            text = path.read_text(encoding="utf-8")
            for target in _extract_links(text):
                if target.startswith("http://") or target.startswith("https://") or target.startswith("mailto:"):
                    continue
                if target.startswith("#"):
                    continue

                clean = target.split("#", 1)[0]
                if not clean:
                    continue

                resolved = _resolve_link(path, clean)
                self.assertTrue(resolved.exists(), f"{rel}: broken link target '{clean}'")

    def test_reference_workflow_index_and_registry_exist(self) -> None:
        """Require in-vault workflow index and .github mirror notes to exist."""

        workflow_index = REPO_ROOT / "docs" / "reference" / "40_llm-workflow" / "llm-workflow-index.md"
        mirror_note = REPO_ROOT / "docs" / "reference" / "40_llm-workflow" / "agentic-assets-registry.md"

        self.assertTrue(workflow_index.exists(), "Missing docs/reference/40_llm-workflow/llm-workflow-index.md")
        self.assertTrue(mirror_note.exists(), "Missing docs/reference/40_llm-workflow/agentic-assets-registry.md")


if __name__ == "__main__":
    unittest.main()
