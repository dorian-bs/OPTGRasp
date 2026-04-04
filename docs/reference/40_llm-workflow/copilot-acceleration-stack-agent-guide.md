---
type: workflow
status: active
updated: 2026-04-04
tags: [llm, agents, vscode, ruff, error-lens, todo-tree, obsidian]
---

# Copilot Acceleration Stack Agent Guide

This guide defines how LLM agents should use the acceleration stack in OPT.

## Scope

Use this workflow for Python, runtime, optimization, and documentation changes in this repository.

## Agent Preflight

1. Read `AGENTS.md` and `.github/copilot-instructions.md`.
2. Resolve touched modules in `docs/reference/60_code-map/module-intent-registry.json`.
3. Check generated module notes in `docs/reference/60_code-map/modules` for guardrails.
4. Confirm workspace settings from `.vscode/settings.json` are active.

## Tool Usage By Component

1. Ruff
   - Primary role: fast local lint and format feedback for touched Python files.
   - Agent pattern:
     - Keep edits small.
     - Run focused tests for touched behavior.
     - If CLI Ruff is installed, prefer targeted checks:

```bash
ruff check src/robot_grasp/<module>.py run/<entry>.py --fix
ruff format src/robot_grasp/<module>.py run/<entry>.py
```

2. Error Lens
   - Primary role: inline visibility of diagnostics during edit loops.
   - Agent pattern:
     - Treat visible warnings/errors as immediate fix candidates if they are in touched files.
     - Re-check diagnostics after each edit batch.

3. Todo Tree
   - Primary role: persistent execution queue for deferred actions.
   - OPT tags:
     - `REALISM`: empirical or physics-plausibility follow-up.
     - `DETERMINISM`: reproducibility or scheduling guard.
     - `CONTRACT`: API/invariant or behavior-contract follow-up.
     - `TEST`: missing targeted regression coverage.
   - Comment style:

```python
# REALISM: calibrate this saturation curve against measured tip data.
# CONTRACT: keep fallback behavior explicit when surrogate artifacts are missing.
```

4. Obsidian plugins in reference vault
   - Primary role: durable architecture memory and task tracking.
   - Agent pattern after architecture-impacting changes:

```bash
bash src/scripts/generate_obsidian_map.sh
```

   - Keep generated code-map notes and Dataview surfaces consistent.

## Minimal Agent Execution Loop

1. Read intent and guardrails before editing.
2. Implement smallest coherent change.
3. Resolve diagnostics in touched files.
4. Run focused tests tied to touched contracts.
5. Update docs when behavior contracts changed.
6. Regenerate code-map notes for architecture-level changes.

## Handoff Requirements

Every agent handoff should include:

1. What changed and why.
2. Behavior impact (runtime, sensing, control, optimization, docs).
3. Validation commands and results.
4. Residual risks or deferred tasks with Todo Tree tags.
