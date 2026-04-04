"""Regression and edge-case coverage for specialized markdown/agentic hook gates.

Role in runtime architecture:
    Validates post-tool governance gates that keep agentic markdown assets
    deterministic, discoverable, and wiring-consistent.
Key collaborators:
    - `.github/hooks/scripts/post_tool_markdown_governance_gate.py`
    - `.github/hooks/scripts/post_tool_agentic_asset_integrity_gate.py`
Invariants and safety constraints:
    - Non-edit tool events must fail open.
    - Invalid governance metadata must fail fast with explicit diagnostics.
    - Prompt-agent, campaign, and default-link wiring must remain coherent.
"""

from __future__ import annotations

import importlib.util
import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator
from unittest.mock import patch


REPO_ROOT = Path(__file__).resolve().parents[2]
MARKDOWN_GATE_SCRIPT = REPO_ROOT / ".github" / "hooks" / "scripts" / "post_tool_markdown_governance_gate.py"
INTEGRITY_GATE_SCRIPT = (
    REPO_ROOT / ".github" / "hooks" / "scripts" / "post_tool_agentic_asset_integrity_gate.py"
)


def _run_command(command: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    """Run a subprocess command and return captured text output."""
    return subprocess.run(command, cwd=cwd, capture_output=True, text=True)


@contextmanager
def _temporary_git_repo() -> Iterator[Path]:
    """Yield an empty temporary git repository path for isolated gate tests."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        repo = Path(tmp_dir)
        init_proc = _run_command(["git", "init"], cwd=repo)
        if init_proc.returncode != 0:
            raise RuntimeError(f"git init failed: {init_proc.stderr.strip()}")
        yield repo


def _write_file(repo_root: Path, rel_path: str, content: str) -> Path:
    """Write a UTF-8 text file inside a temporary repository."""
    path = repo_root / rel_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def _run_hook(script_path: Path, repo_root: Path, payload: dict[str, object]) -> subprocess.CompletedProcess[str]:
    """Execute a hook script with a JSON payload in an isolated repository."""
    return subprocess.run(
        [sys.executable, str(script_path)],
        input=json.dumps(payload),
        text=True,
        capture_output=True,
        cwd=repo_root,
    )


def _load_hook_module(script_path: Path, module_name: str):
    """Load a hook script module for direct helper-function testing."""
    spec = importlib.util.spec_from_file_location(module_name, script_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load module from {script_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _write_minimal_agent_indexes(repo_root: Path, listed_paths: list[str]) -> None:
    """Create top-level/category indexes that include selected asset paths."""
    index_body = "\n".join(f"- {path}" for path in listed_paths) + "\n"
    _write_file(repo_root, ".github/agentic-assets-registry.md", index_body)

    grouped: dict[str, list[str]] = {
        "agents": [],
        "prompts": [],
        "instructions": [],
        "skills": [],
    }
    for rel_path in listed_paths:
        if rel_path.startswith(".github/agents/"):
            grouped["agents"].append(rel_path)
        if rel_path.startswith(".github/prompts/"):
            grouped["prompts"].append(rel_path)
        if rel_path.startswith(".github/instructions/"):
            grouped["instructions"].append(rel_path)
        if rel_path.startswith(".github/skills/"):
            grouped["skills"].append(rel_path)

    category_registry_files = {
        "agents": ".github/registry/agent-registry.md",
        "prompts": ".github/prompts/prompt-registry.md",
        "instructions": ".github/instructions/instruction-registry.md",
        "skills": ".github/skills/skill-registry.md",
    }

    for folder, entries in grouped.items():
        body = "\n".join(f"- {entry}" for entry in entries) + ("\n" if entries else "")
        _write_file(repo_root, category_registry_files[folder], body)


class TestPostToolMarkdownGovernanceGate(unittest.TestCase):
    """Validate markdown governance gate behavior across edit payload scenarios."""

    def test_gate_skips_non_edit_events(self) -> None:
        """Return success when payload does not represent an edit-like tool call."""
        with _temporary_git_repo() as repo:
            payload = {
                "tool_name": "read_file",
                "path": str(repo / ".github" / "agents" / "invalid.agent.md"),
            }
            proc = _run_hook(MARKDOWN_GATE_SCRIPT, repo, payload)
            self.assertEqual(proc.returncode, 0)

    def test_gate_reports_missing_frontmatter(self) -> None:
        """Fail fast when changed markdown assets are missing frontmatter openers."""
        with _temporary_git_repo() as repo:
            bad_path = _write_file(repo, ".github/agents/invalid.agent.md", "# Missing frontmatter\n")
            payload = {"tool_name": "apply_patch", "path": str(bad_path)}
            proc = _run_hook(MARKDOWN_GATE_SCRIPT, repo, payload)
            output = proc.stdout + proc.stderr
            self.assertEqual(proc.returncode, 2)
            self.assertIn("missing YAML frontmatter opener", output)

    def test_gate_reports_broken_relative_link(self) -> None:
        """Reject docs markdown files that reference missing local targets."""
        with _temporary_git_repo() as repo:
            doc_path = _write_file(
                repo,
                "docs/reference/10_domains/hook-note.md",
                """---
type: note
status: active
updated: 2026-04-04
tags: [hooks]
---

[Broken](missing-target.md)
""",
            )
            payload = {"tool_name": "apply_patch", "path": str(doc_path)}
            proc = _run_hook(MARKDOWN_GATE_SCRIPT, repo, payload)
            output = proc.stdout + proc.stderr
            self.assertEqual(proc.returncode, 2)
            self.assertIn("broken markdown link target 'missing-target.md'", output)

    def test_gate_flags_prompt_agent_and_campaign_mismatch(self) -> None:
        """Detect prompt-agent and campaign-folder linkage violations."""
        with _temporary_git_repo() as repo:
            agent_rel = ".github/agents/control.agent.md"
            prompt_rel = ".github/prompts/agents/sensor/bad.prompt.md"

            _write_file(
                repo,
                agent_rel,
                """---
type: agent
status: active
updated: 2026-04-04
tags: [agent]
name: "Control"
description: "Control loop specialist"
tools: [read_file]
user-invocable: true
argument-hint: "runtime constraints"
version: 1.0
---
""",
            )
            _write_file(
                repo,
                prompt_rel,
                """---
type: prompt
status: active
updated: 2026-04-04
tags: [prompt]
name: "Bad routing"
description: "Prompt with intentionally invalid wiring"
campaign: ui-shared-state
phase: implement
agent: "Unknown Agent"
---
""",
            )
            _write_minimal_agent_indexes(repo, [agent_rel, prompt_rel])

            payload = {"tool_name": "apply_patch", "path": str(repo / prompt_rel)}
            proc = _run_hook(MARKDOWN_GATE_SCRIPT, repo, payload)
            output = proc.stdout + proc.stderr

            self.assertEqual(proc.returncode, 2)
            self.assertIn("prompt agent 'Unknown Agent' does not match an active agent name", output)
            self.assertIn("campaign 'ui-shared-state' must match folder 'sensor'", output)

    def test_gate_passes_for_valid_agent_asset(self) -> None:
        """Pass when a changed agent asset satisfies governance/index contracts."""
        with _temporary_git_repo() as repo:
            agent_rel = ".github/agents/valid-agent.agent.md"
            _write_file(
                repo,
                agent_rel,
                """---
type: agent
status: active
updated: 2026-04-04
tags: [agent]
name: "Valid Agent"
description: "Deterministic agent"
tools: [read_file]
user-invocable: true
argument-hint: "valid args"
version: 1.0
---
""",
            )
            _write_minimal_agent_indexes(repo, [agent_rel])

            payload = {"tool_name": "apply_patch", "path": str(repo / agent_rel)}
            proc = _run_hook(MARKDOWN_GATE_SCRIPT, repo, payload)
            output = proc.stdout + proc.stderr

            self.assertEqual(proc.returncode, 0)
            self.assertIn("Markdown governance gate passed.", output)


class TestPostToolAgenticAssetIntegrityGate(unittest.TestCase):
    """Validate agentic linkage/integrity gate behavior across wiring scenarios."""

    def test_gate_skips_non_edit_events(self) -> None:
        """Return success when payload is not an edit-like event."""
        with _temporary_git_repo() as repo:
            payload = {
                "tool_name": "read_file",
                "path": str(repo / ".github" / "prompts" / "x" / "y.prompt.md"),
            }
            proc = _run_hook(INTEGRITY_GATE_SCRIPT, repo, payload)
            self.assertEqual(proc.returncode, 0)

    def test_gate_reports_duplicate_active_agent_names(self) -> None:
        """Reject active agent registries that contain duplicate agent names."""
        with _temporary_git_repo() as repo:
            _write_file(
                repo,
                ".github/agents/a.agent.md",
                """---
status: active
name: "Duplicate Agent"
---
""",
            )
            _write_file(
                repo,
                ".github/agents/b.agent.md",
                """---
status: active
name: "Duplicate Agent"
---
""",
            )
            prompt_path = _write_file(
                repo,
                ".github/prompts/agents/control/ok.prompt.md",
                """---
status: active
campaign: control
agent: "Duplicate Agent"
---
""",
            )

            payload = {"tool_name": "apply_patch", "path": str(prompt_path)}
            proc = _run_hook(INTEGRITY_GATE_SCRIPT, repo, payload)
            output = proc.stdout + proc.stderr

            self.assertEqual(proc.returncode, 2)
            self.assertIn("duplicate active agent name 'Duplicate Agent'", output)

    def test_gate_reports_missing_required_skill_frontmatter_keys(self) -> None:
        """Reject active skills that omit required frontmatter schema keys."""
        with _temporary_git_repo() as repo:
            skill_path = _write_file(
                repo,
                ".github/skills/incomplete.skill.md",
                """---
status: active
name: "Incomplete Skill"
description: "Missing schema keys"
inputs: [x]
trigger-patterns: [y]
version: 1.0
---
""",
            )

            payload = {"tool_name": "apply_patch", "path": str(skill_path)}
            proc = _run_hook(INTEGRITY_GATE_SCRIPT, repo, payload)
            output = proc.stdout + proc.stderr

            self.assertEqual(proc.returncode, 2)
            self.assertIn("missing frontmatter key 'outputs'", output)

    def test_gate_reports_missing_agent_default_links(self) -> None:
        """Reject agent default references that do not resolve to existing files."""
        with _temporary_git_repo() as repo:
            agent_path = _write_file(
                repo,
                ".github/agents/consumer.agent.md",
                """---
status: active
name: "Consumer Agent"
default-skills: [missing-skill]
default-prompts: [.github/prompts/agents/control/missing.prompt.md]
---
""",
            )

            payload = {"tool_name": "apply_patch", "path": str(agent_path)}
            proc = _run_hook(INTEGRITY_GATE_SCRIPT, repo, payload)
            output = proc.stdout + proc.stderr

            self.assertEqual(proc.returncode, 2)
            self.assertIn("default skill 'missing-skill' is missing", output)
            self.assertIn("default prompt reference '.github/prompts/agents/control/missing.prompt.md' does not exist", output)

    def test_gate_reports_prompt_agent_and_campaign_mismatch(self) -> None:
        """Reject prompt wiring when active agent names/campaign folders mismatch."""
        with _temporary_git_repo() as repo:
            _write_file(
                repo,
                ".github/agents/runtime.agent.md",
                """---
status: active
name: "Runtime Agent"
---
""",
            )
            prompt_path = _write_file(
                repo,
                ".github/prompts/agents/sensor/problem.prompt.md",
                """---
status: active
campaign: ui-shared-state
agent: "Unknown Agent"
---
""",
            )

            payload = {"tool_name": "apply_patch", "path": str(prompt_path)}
            proc = _run_hook(INTEGRITY_GATE_SCRIPT, repo, payload)
            output = proc.stdout + proc.stderr

            self.assertEqual(proc.returncode, 2)
            self.assertIn("prompt agent 'Unknown Agent' does not match an active agent name", output)
            self.assertIn("campaign 'ui-shared-state' must match folder 'sensor'", output)

    def test_gate_passes_for_consistent_agent_skill_prompt_graph(self) -> None:
        """Pass when active assets form a fully resolvable wiring graph."""
        with _temporary_git_repo() as repo:
            _write_file(
                repo,
                ".github/skills/runtime-log-contract-check.skill.md",
                """---
status: active
name: "Runtime Log Contract Check"
description: "Validate runtime log semantics"
inputs: [runtime-state]
outputs: [diagnostics]
trigger-patterns: [runtime]
version: 1.0
---
""",
            )
            _write_file(
                repo,
                ".github/agents/control.agent.md",
                """---
status: active
name: "Control"
default-skills: [runtime-log-contract-check]
default-prompts: [.github/prompts/agents/control/implement.prompt.md]
---
""",
            )
            prompt_path = _write_file(
                repo,
                ".github/prompts/agents/control/implement.prompt.md",
                """---
status: active
campaign: control
agent: "Control"
---
""",
            )

            payload = {"tool_name": "apply_patch", "path": str(prompt_path)}
            proc = _run_hook(INTEGRITY_GATE_SCRIPT, repo, payload)
            output = proc.stdout + proc.stderr

            self.assertEqual(proc.returncode, 0)
            self.assertIn("Agentic asset integrity gate passed.", output)


class TestPostToolHookFailOpenWrappers(unittest.TestCase):
    """Validate fail-open wrappers for unexpected internal hook exceptions."""

    def test_markdown_gate_fail_open_wrapper_handles_internal_exception(self) -> None:
        """Return success when markdown gate main raises unexpectedly."""
        module = _load_hook_module(MARKDOWN_GATE_SCRIPT, "markdown_gate_module")

        with patch.object(module, "main", side_effect=RuntimeError("boom")):
            stderr_stream = io.StringIO()
            with patch("sys.stderr", stderr_stream):
                return_code = module._run_with_fail_open()

        self.assertEqual(return_code, 0)
        self.assertIn("Markdown governance gate internal error (fail-open):", stderr_stream.getvalue())

    def test_agentic_gate_fail_open_wrapper_handles_internal_exception(self) -> None:
        """Return success when integrity gate main raises unexpectedly."""
        module = _load_hook_module(INTEGRITY_GATE_SCRIPT, "integrity_gate_module")

        with patch.object(module, "main", side_effect=RuntimeError("boom")):
            stderr_stream = io.StringIO()
            with patch("sys.stderr", stderr_stream):
                return_code = module._run_with_fail_open()

        self.assertEqual(return_code, 0)
        self.assertIn("Agentic asset integrity gate internal error (fail-open):", stderr_stream.getvalue())


if __name__ == "__main__":
    unittest.main()