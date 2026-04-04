#!/usr/bin/env python3
"""Post-tool quality gate for markdown governance and asset consistency.

Role in runtime architecture:
    Enforces deterministic markdown governance contracts on edited assets so
    agentic workflow notes remain discoverable, canonical, and low-drift.
Key collaborators:
    - `.github/GOVERNANCE-POLICY.md` defines lifecycle, naming, and metadata rules.
    - `.github/agentic-assets-registry.md` and sub-index files provide canonical asset registries.
    - `docs/reference/00_home/VAULT-STRUCTURE.md` defines reference-vault structure.
Invariants and safety constraints:
    - Fail fast on missing frontmatter contracts for changed markdown files.
    - Validate relative markdown links to prevent silent navigation regressions.
    - Require active `.github` assets to be indexed in canonical registries.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path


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

REQUIRED_BASIC_FRONTMATTER = ("type", "status", "updated", "tags")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

FRONTMATTER_EXEMPT = {
    ".github/copilot-instructions.md",
}

AGENT_STEM_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
PROMPT_STEM_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
INSTRUCTION_STEM_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
SKILL_STEM_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def _run(command: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, cwd=cwd, capture_output=True, text=True)


def _repo_root() -> Path:
    proc = _run(["git", "rev-parse", "--show-toplevel"], Path.cwd())
    if proc.returncode != 0:
        return Path.cwd()
    return Path(proc.stdout.strip())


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
    priority_keys = ("tool_name", "toolName", "tool", "name")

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


def _normalize_path_to_repo(repo_root: Path, candidate: str) -> str | None:
    text = candidate.strip().replace("\\", "/")
    if not text.endswith(".md"):
        return None

    as_path = Path(text)
    if not as_path.is_absolute():
        rel = text[2:] if text.startswith("./") else text
        return rel

    try:
        rel = as_path.resolve().relative_to(repo_root.resolve())
    except (ValueError, OSError):
        return None

    return str(rel).replace("\\", "/")


def _extract_markdown_files_from_payload(payload: dict, repo_root: Path) -> list[str]:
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

                    if "***" in value and ".md" in value:
                        matches = re.findall(r"\*\*\*\s+(?:Add|Update|Delete)\s+File:\s+(.+)", value)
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


def _parse_frontmatter(text: str) -> tuple[dict[str, str], str | None]:
    if not text.startswith("---\n"):
        return {}, "missing YAML frontmatter opener"

    end_idx = text.find("\n---\n", 4)
    if end_idx == -1:
        return {}, "missing YAML frontmatter closer"

    raw = text[4:end_idx]
    parsed: dict[str, str] = {}
    for line in raw.splitlines():
        if not line or line.lstrip().startswith("#"):
            continue
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        parsed[key.strip()] = value.strip()
    return parsed, None


def _validate_basic_frontmatter(rel_path: str, frontmatter: dict[str, str]) -> list[str]:
    failures: list[str] = []
    for key in REQUIRED_BASIC_FRONTMATTER:
        if key not in frontmatter:
            failures.append(f"{rel_path}: missing frontmatter key '{key}'")

    updated = frontmatter.get("updated", "")
    if updated and not DATE_RE.fullmatch(updated):
        failures.append(f"{rel_path}: frontmatter 'updated' must be YYYY-MM-DD")

    tags = frontmatter.get("tags", "")
    if tags and not (tags.startswith("[") and tags.endswith("]")):
        failures.append(f"{rel_path}: frontmatter 'tags' must be a list literal")

    return failures


def _validate_specific_frontmatter(rel_path: str, frontmatter: dict[str, str]) -> list[str]:
    failures: list[str] = []

    if rel_path.startswith(".github/agents/") and rel_path.endswith(".agent.md"):
        required = ("name", "description", "tools", "user-invocable", "argument-hint", "version")
        for key in required:
            if key not in frontmatter:
                failures.append(f"{rel_path}: missing frontmatter key '{key}'")

    if rel_path.startswith(".github/prompts/") and rel_path.endswith(".prompt.md"):
        required = ("name", "description", "campaign", "phase")
        for key in required:
            if key not in frontmatter:
                failures.append(f"{rel_path}: missing frontmatter key '{key}'")

    if rel_path.startswith(".github/instructions/") and rel_path.endswith(".instructions.md"):
        required = ("name", "description", "applyTo", "version")
        for key in required:
            if key not in frontmatter:
                failures.append(f"{rel_path}: missing frontmatter key '{key}'")

    if rel_path.startswith(".github/skills/") and rel_path.endswith(".skill.md"):
        required = ("name", "description", "inputs", "outputs", "trigger-patterns", "version")
        for key in required:
            if key not in frontmatter:
                failures.append(f"{rel_path}: missing frontmatter key '{key}'")

    return failures


def _validate_asset_naming(rel_path: str) -> list[str]:
    failures: list[str] = []

    if rel_path.startswith(".github/agents/") and rel_path.endswith(".agent.md"):
        stem = Path(rel_path).name[: -len(".agent.md")]
        if not AGENT_STEM_RE.fullmatch(stem):
            failures.append(f"{rel_path}: agent stem must be lowercase kebab-case")

    if rel_path.startswith(".github/prompts/") and rel_path.endswith(".prompt.md"):
        stem = Path(rel_path).name[: -len(".prompt.md")]
        if not PROMPT_STEM_RE.fullmatch(stem):
            failures.append(f"{rel_path}: prompt stem must be lowercase kebab-case")

    if rel_path.startswith(".github/instructions/") and rel_path.endswith(".instructions.md"):
        stem = Path(rel_path).name[: -len(".instructions.md")]
        if not INSTRUCTION_STEM_RE.fullmatch(stem):
            failures.append(f"{rel_path}: instruction stem must be lowercase kebab-case")

    if rel_path.startswith(".github/skills/") and rel_path.endswith(".skill.md"):
        stem = Path(rel_path).name[: -len(".skill.md")]
        if not SKILL_STEM_RE.fullmatch(stem):
            failures.append(f"{rel_path}: skill stem must be lowercase kebab-case")

    return failures


def _load_active_agent_names(repo_root: Path) -> set[str]:
    names: set[str] = set()
    for path in sorted((repo_root / ".github" / "agents").glob("*.agent.md")):
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        frontmatter, parse_error = _parse_frontmatter(text)
        if parse_error:
            continue
        if frontmatter.get("status", "").lower() == "archived":
            continue
        name = frontmatter.get("name", "").strip().strip('"')
        if name:
            names.add(name)
    return names


def _validate_prompt_linkage(
    rel_path: str,
    frontmatter: dict[str, str],
    active_agent_names: set[str],
) -> list[str]:
    failures: list[str] = []

    prompt_agent = frontmatter.get("agent", "").strip().strip('"')
    if prompt_agent and prompt_agent not in active_agent_names:
        failures.append(f"{rel_path}: prompt agent '{prompt_agent}' does not match an active agent name")

    if rel_path.startswith(".github/prompts/") and rel_path.endswith(".prompt.md"):
        path_parts = Path(rel_path).parts
        if len(path_parts) < 5:
            failures.append(
                f"{rel_path}: prompt path must follow .github/prompts/<usage>/<campaign>/<file>.prompt.md"
            )
        else:
            usage_folder = path_parts[2]
            campaign_folder = path_parts[3]
            if usage_folder not in {"agents", "manual"}:
                failures.append(
                    f"{rel_path}: prompt usage folder '{usage_folder}' must be 'agents' or 'manual'"
                )
            campaign_value = frontmatter.get("campaign", "").strip().strip('"')
            if campaign_value and campaign_value != campaign_folder:
                failures.append(
                    f"{rel_path}: campaign '{campaign_value}' must match folder '{campaign_folder}'"
                )

    return failures


def _load_index_text(repo_root: Path, rel_path: str) -> str:
    path = repo_root / rel_path
    if not path.exists():
        return ""
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""


def _validate_registry_presence(repo_root: Path, rel_path: str, frontmatter: dict[str, str]) -> list[str]:
    failures: list[str] = []
    status = frontmatter.get("status", "").lower()
    if status == "archived":
        return failures

    top_index = _load_index_text(repo_root, ".github/agentic-assets-registry.md")
    if rel_path.startswith(".github/") and rel_path.endswith(".md"):
        if rel_path not in top_index:
            failures.append(f"{rel_path}: missing from .github/agentic-assets-registry.md")

    if rel_path.startswith(".github/agents/") and rel_path.endswith(".agent.md"):
        index_text = _load_index_text(repo_root, ".github/registry/agent-registry.md")
        if rel_path not in index_text:
            failures.append(f"{rel_path}: missing from .github/registry/agent-registry.md")

    if rel_path.startswith(".github/prompts/") and rel_path.endswith(".prompt.md"):
        index_text = _load_index_text(repo_root, ".github/prompts/prompt-registry.md")
        if rel_path not in index_text:
            failures.append(f"{rel_path}: missing from .github/prompts/prompt-registry.md")

    if rel_path.startswith(".github/instructions/") and rel_path.endswith(".instructions.md"):
        index_text = _load_index_text(repo_root, ".github/instructions/instruction-registry.md")
        if rel_path not in index_text:
            failures.append(f"{rel_path}: missing from .github/instructions/instruction-registry.md")

    if rel_path.startswith(".github/skills/") and rel_path.endswith(".skill.md"):
        index_text = _load_index_text(repo_root, ".github/skills/skill-registry.md")
        if rel_path not in index_text:
            failures.append(f"{rel_path}: missing from .github/skills/skill-registry.md")

    return failures


def _extract_links(markdown_text: str) -> list[str]:
    return re.findall(r"\[[^\]]+\]\(([^)]+)\)", markdown_text)


def _validate_relative_links(repo_root: Path, rel_path: str, text: str) -> list[str]:
    failures: list[str] = []
    base = (repo_root / rel_path).parent
    for raw in _extract_links(text):
        target = raw.strip()
        if not target:
            continue
        if target.startswith("http://") or target.startswith("https://"):
            continue
        if target.startswith("mailto:"):
            continue
        if target.startswith("#"):
            continue

        clean = target.split("#", 1)[0]
        if not clean:
            continue

        if clean.startswith("/"):
            resolved = repo_root / clean.lstrip("/")
        else:
            resolved = (base / clean).resolve()

        if not resolved.exists():
            rel_target = str(Path(clean)).replace("\\", "/")
            failures.append(f"{rel_path}: broken markdown link target '{rel_target}'")

    return failures


def _should_validate(rel_path: str) -> bool:
    return (
        rel_path.startswith(".github/")
        or rel_path.startswith("docs/reference/")
        or rel_path.startswith("docs/simulator-usage/")
    )


def _collect_failures_for_file(
    repo_root: Path,
    rel_path: str,
    active_agent_names: set[str],
) -> list[str]:
    failures: list[str] = []
    path = repo_root / rel_path
    if not path.exists():
        return failures
    if not _should_validate(rel_path):
        return failures

    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        return [f"{rel_path}: cannot read file ({exc})"]

    if rel_path in FRONTMATTER_EXEMPT:
        failures.extend(_validate_registry_presence(repo_root, rel_path, {}))
        failures.extend(_validate_relative_links(repo_root, rel_path, text))
        return failures

    frontmatter, parse_error = _parse_frontmatter(text)
    if parse_error:
        return [f"{rel_path}: {parse_error}"]

    failures.extend(_validate_basic_frontmatter(rel_path, frontmatter))
    failures.extend(_validate_specific_frontmatter(rel_path, frontmatter))
    failures.extend(_validate_asset_naming(rel_path))
    failures.extend(_validate_prompt_linkage(rel_path, frontmatter, active_agent_names))
    failures.extend(_validate_registry_presence(repo_root, rel_path, frontmatter))
    failures.extend(_validate_relative_links(repo_root, rel_path, text))
    return failures


def main() -> int:
    """Run markdown governance and registry checks for changed markdown files."""
    payload = _read_hook_payload()
    if not payload:
        return 0

    if not _is_edit_event(payload):
        return 0

    repo_root = _repo_root()
    changed_files = _extract_markdown_files_from_payload(payload, repo_root)
    if not changed_files:
        return 0

    markdown_files = [path for path in changed_files if path.endswith(".md")]
    if not markdown_files:
        return 0

    active_agent_names = _load_active_agent_names(repo_root)

    failures: list[str] = []
    for rel_path in markdown_files:
        failures.extend(_collect_failures_for_file(repo_root, rel_path, active_agent_names))

    if failures:
        print("Markdown governance violations detected:")
        for failure in failures:
            print(f"- {failure}")
        return 2

    print("Markdown governance gate passed.")
    return 0


def _run_with_fail_open() -> int:
    """Execute the hook and fail open on unexpected internal exceptions."""
    try:
        return main()
    except Exception as exc:  # pragma: no cover - defensive runtime guard
        print(f"Markdown governance gate internal error (fail-open): {exc}", file=sys.stderr)
        return 0


if __name__ == "__main__":
    raise SystemExit(_run_with_fail_open())
