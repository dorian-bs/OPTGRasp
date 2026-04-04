#!/usr/bin/env python3
"""Post-tool quality gate for agentic asset linkage and integrity contracts.

Role in runtime architecture:
    Enforces cross-asset wiring integrity for `.github` agentic surfaces so
    specialist agents, prompts, and skills remain deterministic and discoverable.
Key collaborators:
    - `.github/GOVERNANCE-POLICY.md` for lifecycle and metadata policy.
    - `.github/agentic-assets-registry.md` and sub-indexes for canonical asset registration.
    - `.github/hooks/scripts/post_tool_markdown_governance_gate.py` for generic
      markdown metadata and link checks.
Invariants and safety constraints:
    - Prompt `agent` references must resolve to existing active agent names.
    - Prompt `campaign` must match its campaign folder for deterministic routing.
    - Agent `default-skills` and `default-prompts` references must resolve.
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

PROMPT_SUFFIX = ".prompt.md"
AGENT_SUFFIX = ".agent.md"
SKILL_SUFFIX = ".skill.md"

REQUIRED_SKILL_KEYS = ("name", "description", "inputs", "outputs", "trigger-patterns", "version")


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


def _parse_frontmatter(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        return {}

    end_idx = text.find("\n---\n", 4)
    if end_idx == -1:
        return {}

    parsed: dict[str, str] = {}
    for line in text[4:end_idx].splitlines():
        if not line or line.lstrip().startswith("#"):
            continue
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        parsed[key.strip()] = value.strip()
    return parsed


def _parse_list_literal(raw_value: str) -> list[str]:
    text = raw_value.strip()
    if not (text.startswith("[") and text.endswith("]")):
        return []

    body = text[1:-1].strip()
    if not body:
        return []

    out: list[str] = []
    for part in body.split(","):
        clean = part.strip().strip('"').strip("'")
        if clean:
            out.append(clean)
    return out


def _active_frontmatter_map(repo_root: Path, glob_pattern: str) -> dict[str, dict[str, str]]:
    out: dict[str, dict[str, str]] = {}
    for path in sorted(repo_root.glob(glob_pattern)):
        rel = path.relative_to(repo_root).as_posix()
        frontmatter = _parse_frontmatter(path)
        status = frontmatter.get("status", "").lower()
        if status == "archived":
            continue
        out[rel] = frontmatter
    return out


def _collect_agent_names(active_agents: dict[str, dict[str, str]]) -> tuple[set[str], list[str]]:
    names: set[str] = set()
    failures: list[str] = []
    for rel, frontmatter in active_agents.items():
        name = frontmatter.get("name", "").strip().strip('"')
        if not name:
            failures.append(f"{rel}: missing non-empty agent name")
            continue
        if name in names:
            failures.append(f"{rel}: duplicate active agent name '{name}'")
        names.add(name)
    return names, failures


def _collect_skill_names(active_skills: dict[str, dict[str, str]]) -> tuple[set[str], list[str]]:
    names: set[str] = set()
    failures: list[str] = []
    for rel, frontmatter in active_skills.items():
        for key in REQUIRED_SKILL_KEYS:
            if key not in frontmatter:
                failures.append(f"{rel}: missing frontmatter key '{key}'")
        name = frontmatter.get("name", "").strip().strip('"')
        if not name:
            failures.append(f"{rel}: missing non-empty skill name")
            continue
        if name in names:
            failures.append(f"{rel}: duplicate active skill name '{name}'")
        names.add(name)
    return names, failures


def _validate_prompt_links(
    repo_root: Path,
    rel_path: str,
    frontmatter: dict[str, str],
    active_agent_names: set[str],
) -> list[str]:
    failures: list[str] = []

    prompt_agent = frontmatter.get("agent", "").strip().strip('"')
    if prompt_agent and prompt_agent not in active_agent_names:
        failures.append(f"{rel_path}: prompt agent '{prompt_agent}' does not match an active agent name")

    if rel_path.startswith(".github/prompts/"):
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
            if campaign_value and campaign_folder != campaign_value:
                failures.append(
                    f"{rel_path}: campaign '{campaign_value}' must match folder '{campaign_folder}'"
                )

    return failures


def _validate_agent_default_links(
    repo_root: Path,
    rel_path: str,
    frontmatter: dict[str, str],
) -> list[str]:
    failures: list[str] = []

    default_skills = _parse_list_literal(frontmatter.get("default-skills", "[]"))
    for skill_stem in default_skills:
        skill_path = repo_root / ".github" / "skills" / f"{skill_stem}.skill.md"
        if not skill_path.exists():
            failures.append(f"{rel_path}: default skill '{skill_stem}' is missing at .github/skills/{skill_stem}.skill.md")

    default_prompts = _parse_list_literal(frontmatter.get("default-prompts", "[]"))
    for prompt_rel in default_prompts:
        prompt_path = repo_root / prompt_rel
        if not prompt_path.exists():
            failures.append(f"{rel_path}: default prompt reference '{prompt_rel}' does not exist")

    return failures


def main() -> int:
    """Run asset wiring checks for changed `.github` agentic markdown files."""
    payload = _read_hook_payload()
    if not payload:
        return 0

    if not _is_edit_event(payload):
        return 0

    repo_root = _repo_root()
    changed_files = _extract_markdown_files_from_payload(payload, repo_root)
    if not changed_files:
        return 0

    relevant = [
        rel
        for rel in changed_files
        if rel.startswith(".github/")
        and (rel.endswith(AGENT_SUFFIX) or rel.endswith(PROMPT_SUFFIX) or rel.endswith(SKILL_SUFFIX))
    ]
    if not relevant:
        return 0

    active_agents = _active_frontmatter_map(repo_root, ".github/agents/*.agent.md")
    active_skills = _active_frontmatter_map(repo_root, ".github/skills/*.skill.md")

    active_agent_names, agent_name_failures = _collect_agent_names(active_agents)
    _, skill_name_failures = _collect_skill_names(active_skills)

    failures: list[str] = []
    failures.extend(agent_name_failures)
    failures.extend(skill_name_failures)

    for rel in relevant:
        path = repo_root / rel
        if not path.exists():
            continue
        frontmatter = _parse_frontmatter(path)
        if frontmatter.get("status", "").lower() == "archived":
            continue

        if rel.endswith(PROMPT_SUFFIX):
            failures.extend(_validate_prompt_links(repo_root, rel, frontmatter, active_agent_names))
        if rel.endswith(AGENT_SUFFIX):
            failures.extend(_validate_agent_default_links(repo_root, rel, frontmatter))

    if failures:
        print("Agentic asset integrity violations detected:")
        for failure in failures:
            print(f"- {failure}")
        return 2

    print("Agentic asset integrity gate passed.")
    return 0


def _run_with_fail_open() -> int:
    """Execute the hook and fail open on unexpected internal exceptions."""
    try:
        return main()
    except Exception as exc:  # pragma: no cover - defensive runtime guard
        print(f"Agentic asset integrity gate internal error (fail-open): {exc}", file=sys.stderr)
        return 0


if __name__ == "__main__":
    raise SystemExit(_run_with_fail_open())
