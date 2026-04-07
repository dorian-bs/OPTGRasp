#!/usr/bin/env python3
"""Consolidated post-tool quality gate: markdown governance, agentic asset integrity, Python docs."""

from __future__ import annotations

import ast
import json
import re
import subprocess
import sys
from pathlib import Path

EDIT_TOOL_NAMES: set[str] = {
    "apply_patch", "create_file", "create_new_jupyter_notebook", "edit",
    "edit_notebook_file", "insert", "multi_edit", "rename",
    "vscode_renamesymbol", "write",
}

KEBAB_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

FRONTMATTER_EXEMPT: set[str] = {".github/copilot-instructions.md"}

REQUIRED_BASIC_FM = ("type", "status", "updated", "tags")
TYPE_SPECIFIC_FM: dict[str, tuple[str, ...]] = {
    ".agent.md": ("name", "description", "tools", "user-invocable", "version"),
    ".prompt.md": ("name", "description"),
    ".instructions.md": ("name", "description", "applyTo", "version"),
    ".skill.md": ("name", "description", "inputs", "outputs", "trigger-patterns", "version"),
}

REQUIRED_MODULE_DOC_SECTIONS = (
    "Role in runtime architecture:",
    "Key collaborators:",
    "Invariants and safety constraints:",
)

# Banned docstring patterns — auto-generated placeholders that provide zero value.
BANNED_DOCSTRING_RE = re.compile(
    r"^(Execute\s+\w|Implement\s+\w+.*\bbehavior\b)",
    re.IGNORECASE,
)

# Legacy type annotation pattern — Optional[X] should be X | None.
OPTIONAL_IMPORT_RE = re.compile(r"\bOptional\[")
UNION_IMPORT_RE = re.compile(r"\bUnion\[")

_T = "src/tests/"
_S = "src/robot_grasp/"

TEST_SUITES: list[tuple[tuple[str, ...], tuple[str, ...]]] = [
    (  # control
        (f"{_S}robotics/control/", f"{_S}simulator/", f"{_S}ui/runtime/physics/",
         f"{_S}config/scenarios/", f"{_S}config/xml/"),
        (f"{_T}test_mpc_controller.py", f"{_T}test_pid_controller.py",
         f"{_T}test_controller_lifecycle_mpc_horizon_refresh.py",
         f"{_T}test_runtime_sample_queue.py"),
    ),
    (  # ui
        (f"{_S}ui/dashboard/", f"{_S}ui/runtime/shared/", "run/testing_ui/"),
        (f"{_T}test_shared_state_controller_io.py", f"{_T}test_dashboard_helpers.py",
         f"{_T}test_dashboard_mixin_characterization.py"),
    ),
    (  # sensor
        (f"{_S}robotics/sensing/", f"{_S}simulator/", f"{_S}config/xml/"),
        (f"{_T}test_sensor_presets.py", f"{_T}test_sensor_physics_models.py",
         f"{_T}test_sensor_channel_bounds.py", f"{_T}test_sensor_sign_inference.py",
         f"{_T}test_pinch_task_xml_paths.py"),
    ),
    (  # optimization
        (f"{_S}optimization/", "run/optimization/", "run/model_validation/"),
        (f"{_T}test_optimization_runtime_speed_scale.py",
         f"{_T}test_optimization_scale_normalization.py",
         f"{_T}test_optimization_fitness_components.py",
         f"{_T}test_optimization_scenario_sampling.py",
         f"{_T}test_optimization_evolution_plot_data.py"),
    ),
    (  # agentic
        (".github/hooks/", ".github/agents/", ".github/prompts/",
         ".github/skills/", ".github/instructions/",
         ".github/agentic-assets-registry.md"),
        (f"{_T}test_agentic_markdown_governance_contract.py",
         f"{_T}test_hook_markdown_and_agentic_integrity_gates.py"),
    ),
]

PATH_LIKE_KEYS: set[str] = {
    "file", "filepath", "file_path", "path", "target", "targetfile", "target_file", "uri",
}


def _repo_root() -> Path:
    proc = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        cwd=Path.cwd(), capture_output=True, text=True,
    )
    return Path(proc.stdout.strip()) if proc.returncode == 0 else Path.cwd()


def _read_hook_payload() -> dict:
    raw = sys.stdin.read().strip()
    if not raw:
        return {}
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, dict) else {}


def _is_edit_event(payload: dict) -> bool:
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


def _normalize_path(repo_root: Path, candidate: str, suffix: str | None = None) -> str | None:
    text = candidate.strip().replace("\\", "/")
    if suffix and not text.endswith(suffix):
        return None
    p = Path(text)
    if not p.is_absolute():
        return text[2:] if text.startswith("./") else text
    try:
        return str(p.resolve().relative_to(repo_root.resolve())).replace("\\", "/")
    except (ValueError, OSError):
        return None


def _extract_files(payload: dict, repo_root: Path, suffix: str | None = None) -> list[str]:
    found: set[str] = set()

    def walk(obj: object) -> None:
        if isinstance(obj, dict):
            for key, value in obj.items():
                if isinstance(value, str):
                    kl = key.lower()
                    if kl in PATH_LIKE_KEYS or "file" in kl or "path" in kl:
                        n = _normalize_path(repo_root, value, suffix)
                        if n:
                            found.add(n)
                    if "***" in value and "File:" in value:
                        for m in re.findall(r"\*\*\*\s+(?:Add|Update|Delete)\s+File:\s+(.+)", value):
                            n = _normalize_path(repo_root, m, suffix)
                            if n:
                                found.add(n)
                else:
                    walk(value)
        elif isinstance(obj, list):
            for item in obj:
                walk(item)

    walk(payload)
    return sorted(found)


def _parse_frontmatter(text: str) -> tuple[dict[str, str], str | None]:
    if not text.startswith("---\n"):
        return {}, "missing YAML frontmatter opener"
    end = text.find("\n---\n", 4)
    if end == -1:
        return {}, "missing YAML frontmatter closer"
    parsed: dict[str, str] = {}
    for line in text[4:end].splitlines():
        if not line or line.lstrip().startswith("#") or ":" not in line:
            continue
        k, v = line.split(":", 1)
        parsed[k.strip()] = v.strip()
    return parsed, None


def _parse_list_literal(raw: str) -> list[str]:
    t = raw.strip()
    if not (t.startswith("[") and t.endswith("]")):
        return []
    return [p.strip().strip("\"'") for p in t[1:-1].split(",") if p.strip().strip("\"'")]


def _validate_basic_frontmatter(rel: str, fm: dict[str, str]) -> list[str]:
    fails: list[str] = []
    for k in REQUIRED_BASIC_FM:
        if k not in fm:
            fails.append(f"{rel}: missing frontmatter key '{k}'")
    updated = fm.get("updated", "")
    if updated and not DATE_RE.fullmatch(updated):
        fails.append(f"{rel}: frontmatter 'updated' must be YYYY-MM-DD")
    tags = fm.get("tags", "")
    if tags and not (tags.startswith("[") and tags.endswith("]")):
        fails.append(f"{rel}: frontmatter 'tags' must be a list literal")
    return fails


def _validate_type_frontmatter(rel: str, fm: dict[str, str]) -> list[str]:
    fails: list[str] = []
    for suffix, keys in TYPE_SPECIFIC_FM.items():
        if rel.endswith(suffix):
            for k in keys:
                if k not in fm:
                    fails.append(f"{rel}: missing frontmatter key '{k}'")
    return fails


def _validate_naming(rel: str) -> list[str]:
    for suffix in TYPE_SPECIFIC_FM:
        if rel.endswith(suffix):
            stem = Path(rel).name.removesuffix(suffix)
            if not KEBAB_RE.fullmatch(stem):
                return [f"{rel}: asset stem must be lowercase kebab-case"]
    return []


def _load_active_agent_names(repo_root: Path) -> set[str]:
    names: set[str] = set()
    agents_dir = repo_root / ".github" / "agents"
    if not agents_dir.is_dir():
        return names
    for p in sorted(agents_dir.glob("*.agent.md")):
        try:
            text = p.read_text(encoding="utf-8")
        except OSError:
            continue
        fm, err = _parse_frontmatter(text)
        if err or fm.get("status", "").lower() == "archived":
            continue
        name = fm.get("name", "").strip().strip('"')
        if name:
            names.add(name)
    return names


def _validate_prompt_linkage(
    rel: str, fm: dict[str, str], active_agents: set[str],
) -> list[str]:
    fails: list[str] = []
    agent = fm.get("agent", "").strip().strip('"')
    if agent and agent not in active_agents:
        fails.append(f"{rel}: prompt agent '{agent}' does not match an active agent name")
    return fails


def _validate_agent_defaults(repo_root: Path, rel: str, fm: dict[str, str]) -> list[str]:
    fails: list[str] = []
    for skill_stem in _parse_list_literal(fm.get("default-skills", "[]")):
        if not (repo_root / ".github" / "skills" / f"{skill_stem}.skill.md").exists():
            fails.append(f"{rel}: default skill '{skill_stem}' missing at .github/skills/{skill_stem}.skill.md")
    for prompt_rel in _parse_list_literal(fm.get("default-prompts", "[]")):
        if not (repo_root / prompt_rel).exists():
            fails.append(f"{rel}: default prompt '{prompt_rel}' does not exist")
    return fails


def _validate_registry(repo_root: Path, rel: str, fm: dict[str, str]) -> list[str]:
    if fm.get("status", "").lower() == "archived":
        return []
    if not rel.startswith(".github/") or not rel.endswith(".md"):
        return []
    registry = repo_root / ".github" / "agentic-assets-registry.md"
    try:
        text = registry.read_text(encoding="utf-8") if registry.exists() else ""
    except OSError:
        text = ""
    if rel not in text:
        return [f"{rel}: missing from .github/agentic-assets-registry.md"]
    return []


def _validate_links(repo_root: Path, rel: str, text: str) -> list[str]:
    fails: list[str] = []
    base = (repo_root / rel).parent
    for raw in re.findall(r"\[[^\]]+\]\(([^)]+)\)", text):
        target = raw.strip()
        if not target or target.startswith(("http://", "https://", "mailto:", "#")):
            continue
        clean = target.split("#", 1)[0]
        if not clean:
            continue
        resolved = (repo_root / clean.lstrip("/")) if clean.startswith("/") else (base / clean).resolve()
        if not resolved.exists():
            fails.append(f"{rel}: broken markdown link target '{clean}'")
    return fails


def _check_markdown(repo_root: Path, md_files: list[str]) -> list[str]:
    active_agents = _load_active_agent_names(repo_root)
    fails: list[str] = []
    for rel in md_files:
        if not (rel.startswith(".github/") or rel.startswith("docs/")):
            continue
        path = repo_root / rel
        if not path.exists():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            fails.append(f"{rel}: cannot read file ({exc})")
            continue

        if rel in FRONTMATTER_EXEMPT:
            fails.extend(_validate_registry(repo_root, rel, {}))
            fails.extend(_validate_links(repo_root, rel, text))
            continue

        fm, err = _parse_frontmatter(text)
        if err:
            fails.append(f"{rel}: {err}")
            continue

        fails.extend(_validate_basic_frontmatter(rel, fm))
        fails.extend(_validate_type_frontmatter(rel, fm))
        fails.extend(_validate_naming(rel))
        fails.extend(_validate_prompt_linkage(rel, fm, active_agents))
        if rel.endswith(".agent.md"):
            fails.extend(_validate_agent_defaults(repo_root, rel, fm))
        fails.extend(_validate_registry(repo_root, rel, fm))
        fails.extend(_validate_links(repo_root, rel, text))
    return fails


def _check_python_docs(repo_root: Path, py_files: list[str]) -> list[str]:
    fails: list[str] = []
    for rel in py_files:
        path = repo_root / rel
        if not path.exists():
            continue
        try:
            source = path.read_text(encoding="utf-8")
        except OSError as exc:
            fails.append(f"{rel}: cannot read file ({exc})")
            continue
        try:
            tree = ast.parse(source)
        except SyntaxError as exc:
            fails.append(f"{rel}:{exc.lineno}: syntax error ({exc.msg})")
            continue

        mod_doc = ast.get_docstring(tree, clean=False)
        is_test = rel.startswith("src/tests/")
        needs_sections = not is_test and not rel.endswith("/__init__.py")

        if not mod_doc:
            fails.append(f"{rel}: missing module docstring")
        elif needs_sections:
            for section in REQUIRED_MODULE_DOC_SECTIONS:
                if section not in mod_doc:
                    fails.append(f"{rel}: module docstring missing section '{section}'")

        # Check for banned Optional[X] / Union[X, Y] in source (not in test files)
        if not is_test:
            for line_no, line in enumerate(source.splitlines(), 1):
                stripped = line.strip()
                # Skip import lines and comments
                if stripped.startswith(("#", "from typing import", "import typing")):
                    continue
                if OPTIONAL_IMPORT_RE.search(line):
                    fails.append(f"{rel}:{line_no}: use 'X | None' instead of 'Optional[X]'")
                    break  # one warning per file
                if UNION_IMPORT_RE.search(line):
                    fails.append(f"{rel}:{line_no}: use 'X | Y' instead of 'Union[X, Y]'")
                    break  # one warning per file

        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if is_test and node.name.startswith("test_"):
                    continue
                if not node.name.startswith("_") and not ast.get_docstring(node, clean=False):
                    fails.append(f"{rel}:{node.lineno}: public function '{node.name}' missing docstring")
                # Check for banned placeholder docstrings on public functions
                if not node.name.startswith("_"):
                    doc = ast.get_docstring(node, clean=True)
                    if doc and BANNED_DOCSTRING_RE.match(doc.strip()):
                        fails.append(
                            f"{rel}:{node.lineno}: function '{node.name}' has banned placeholder docstring"
                        )
                # Check for missing return type annotation on public/protected functions
                if not is_test and not node.name.startswith("__"):
                    if node.returns is None:
                        fails.append(
                            f"{rel}:{node.lineno}: function '{node.name}' missing return type annotation"
                        )
            elif isinstance(node, ast.ClassDef):
                if not node.name.startswith("_") and not ast.get_docstring(node, clean=False):
                    fails.append(f"{rel}:{node.lineno}: public class '{node.name}' missing docstring")
                # Check for banned placeholder docstrings on classes
                if not node.name.startswith("_"):
                    doc = ast.get_docstring(node, clean=True)
                    if doc and BANNED_DOCSTRING_RE.match(doc.strip()):
                        fails.append(
                            f"{rel}:{node.lineno}: class '{node.name}' has banned placeholder docstring"
                        )
                for member in node.body:
                    if isinstance(member, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        name = member.name
                        if name.startswith("_") or (name.startswith("__") and name.endswith("__")):
                            continue
                        if not ast.get_docstring(member, clean=False):
                            fails.append(
                                f"{rel}:{member.lineno}: public method '{node.name}.{name}' missing docstring"
                            )
                        # Check banned placeholders on public methods
                        doc = ast.get_docstring(member, clean=True)
                        if doc and BANNED_DOCSTRING_RE.match(doc.strip()):
                            fails.append(
                                f"{rel}:{member.lineno}: method '{node.name}.{name}' has banned placeholder docstring"
                            )
                        # Check return type annotation on public methods
                        if not is_test and member.returns is None:
                            fails.append(
                                f"{rel}:{member.lineno}: method '{node.name}.{name}' missing return type annotation"
                            )
    return fails


def _select_pytest_targets(files: list[str]) -> list[str]:
    targets: list[str] = []
    for prefixes, tests in TEST_SUITES:
        if any(f.startswith(p) for f in files for p in prefixes):
            for t in tests:
                if t not in targets:
                    targets.append(t)
    return targets


def _run_pytests(repo_root: Path, targets: list[str]) -> tuple[bool, str]:
    if not targets:
        return True, ""
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", *targets, "-q"],
        cwd=repo_root, capture_output=True, text=True,
    )
    if proc.returncode == 0:
        return True, proc.stdout.strip()
    output = (proc.stdout + "\n" + proc.stderr).strip()
    return False, output[-12000:] if len(output) > 12000 else output


def main() -> int:
    payload = _read_hook_payload()
    if not payload or not _is_edit_event(payload):
        return 0

    repo_root = _repo_root()
    all_files = _extract_files(payload, repo_root)
    if not all_files:
        return 0

    md_files = [f for f in all_files if f.endswith(".md")]
    py_files = [f for f in all_files if f.endswith(".py")]
    failures: list[str] = []

    # Markdown governance + agentic asset integrity
    if md_files:
        failures.extend(_check_markdown(repo_root, md_files))

    # Python docstring validation
    if py_files:
        failures.extend(_check_python_docs(repo_root, py_files))

    if failures:
        print("Post-tool gate violations detected:")
        for f in failures:
            print(f"  - {f}")
        return 2

    # Focused pytest routing (only after docs pass)
    if py_files:
        targets = _select_pytest_targets(py_files)
        ok, output = _run_pytests(repo_root, targets)
        if not ok:
            print("Targeted pytest validation failed:")
            print(output)
            return 2
        if targets:
            print("Gate passed. Focused tests executed:")
            for t in targets:
                print(f"  - {t}")
            return 0

    print("Post-tool gate passed.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"Post-tool gate internal error (fail-open): {exc}", file=sys.stderr)
        raise SystemExit(0) from None
