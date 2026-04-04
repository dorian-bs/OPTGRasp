---
type: reference
status: active
updated: 2026-04-04
tags: [python, documentation, conventions, llm]
---

# Python Documentation Convention (Canonical)

Scope: all Python files in this repository (`**/*.py`)

## Purpose

This convention defines how Python code is documented for both human maintainers and LLM-assisted development.

Primary objectives:
- Preserve runtime realism and deterministic behavior contracts.
- Maximize local information density with minimal redundancy.
- Make cross-file navigation explicit through precise symbol references.

## Required Structure

### Module docstring

Every module docstring must include these sections in concise prose:
- Role in runtime architecture: why this module exists.
- Key collaborators: direct cross-file dependencies and call-path neighbors using fully qualified symbol names.
- Invariants and safety constraints: deterministic behavior, bounded outputs, lock/thread rules, and fallback semantics as applicable.

### Class docstring

Every public class docstring must include:
- Responsibility boundary.
- State model and lifecycle assumptions.
- External dependencies and side effects.

### Function and method docstring

Public functions and methods must include:
- One-line intent summary.
- Args, Returns, Raises sections only when they add signal.
- Units, bounds, fallback behavior, and side effects when the symbol touches control, sensing, or runtime orchestration.

### Inline comments

Inline comments are optional and must be high-signal:
- Explain non-obvious control flow, numerical rationale, or safety invariants.
- Prefer why over what.
- Avoid repeating what docstrings or symbol names already state.

## Redundancy Policy

Document each concept once in the narrowest canonical scope.
When another scope needs the concept, add a short pointer to the canonical description instead of repeating full prose.

## Cross-File Reference Policy

For behavior spanning files, mention exact collaborator symbols in module/class/function docstrings.
Examples:
- `robot_grasp.config.runtime_logging.configure_runtime_logging`
- `robot_grasp.ui.runtime.shared.state.SharedState`
- `robot_grasp.simulator.pinch_task.PinchTaskEnv`

## Runtime-Critical Guardrails

Documentation updates must not hide behavior changes.
If behavior changes are made for clarity or architecture quality, include:
- Explicit rationale.
- Risk assessment.
- Targeted validation results.

For control, sensing, simulator, and shared-state code:
- Keep bounded outputs explicit.
- Keep fallback semantics explicit.
- Keep lock-safe shared-state access patterns explicit.
- Preserve deterministic reset and scenario synchronization semantics.

## Enforcement

Convention compliance is enforced through:
- Documentation gate script: `.github/hooks/scripts/post_tool_python_doc_gate.py`.
- Pytest contract checks: `src/tests/test_python_documentation_convention_contract.py`.

Batch-level validation expectation:
1. Run documentation convention checks for touched files.
2. Run targeted runtime tests for touched invariants.
3. Record outcomes in a compact continuation checkpoint.
