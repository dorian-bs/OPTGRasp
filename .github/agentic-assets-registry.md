---
type: registry
status: active
updated: 2026-04-07
tags: [agentic, registry]
---

# Agentic Assets Registry

Single index of all active agentic assets.

## Core

- `CLAUDE.md` — project contract (primary entry point for all LLM agents)

- `.github/copilot-instructions.md` — GitHub Copilot instructions
- `.github/agentic-assets-registry.md` — this file

## Agents

- `.github/agents/opt.agent.md` — AOPT orchestrator
- `.github/agents/control.agent.md` — Control specialist
- `.github/agents/runtime.agent.md` — Runtime specialist
- `.github/agents/sensor.agent.md` — Sensor specialist
- `.github/agents/ui.agent.md` — UI specialist
- `.github/agents/optimization.agent.md` — Optimization specialist

## Prompts

- `.github/prompts/dispatch.prompt.md` — task routing to specialist agents
- `.github/prompts/review.prompt.md` — parameterized domain review generator
- `docs/prompt-packs/archival/architecture-refactor.prompt.md` — architecture refactoring prompt pack (archival)

## Instructions

- `.github/instructions/agentic-toolkit-governance.instructions.md` — `.github/` editing conventions
- `.github/instructions/python-documentation-convention.instructions.md` — Python docstring conventions

## Skills

- `.github/skills/intent-guardrail-resolver.skill.md` — file → intent/risk mapping
- `.github/skills/focused-validation-router.skill.md` — minimal test command selection
- `.github/skills/runtime-log-contract-check.skill.md` — logging compliance audit
- `.github/skills/sim-realism-risk-triage.skill.md` — sim-to-real regression classifier
- `.github/skills/verification-gate.skill.md` — completion evidence gate
- `.github/skills/systematic-debugging.skill.md` — 4-phase root-cause methodology

## Hooks

- `.github/hooks/python-documentation-quality.json` — hook pipeline config (PreToolUse + PostToolUse)
- `.github/hooks/scripts/post_tool_gate.py` — unified quality gate
- `.github/hooks/scripts/pre_tool_safety_gate.py` — destructive operation blocker
- `.github/hooks/scripts/post_architecture_gate.py` — layer constraint and thread safety gate

## Project Config

- `.claude/settings.json` — project permission allow/deny lists
- `.claude/commands/validate.md` — validation slash command (domain-focused test runner)
- `.claude/commands/dispatch.md` — dispatch slash command (task routing to specialist agents)

## Workflows

- `.github/workflows/sanity.yml` — CI: compile check + pytest

## Documentation

- `docs/llm/agent-workflow.md` — human-facing LLM workflow guide
- `docs/design/ui-subsystem.md` — UI subsystem architecture (dashboard, SharedState, physics thread)

## Infrastructure Tests

- `src/tests/test_agentic_context_budget.py` — context budget compliance
- `src/tests/test_agentic_cross_surface_consistency.py` — cross-surface consistency
