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

## Instructions

- `.github/instructions/agentic-toolkit-governance.instructions.md` — `.github/` editing conventions
- `.github/instructions/python-documentation-convention.instructions.md` — Python docstring conventions

## Skills

- `.github/skills/intent-guardrail-resolver.skill.md` — file → intent/risk mapping
- `.github/skills/focused-validation-router.skill.md` — minimal test command selection
- `.github/skills/runtime-log-contract-check.skill.md` — logging compliance audit
- `.github/skills/sim-realism-risk-triage.skill.md` — sim-to-real regression classifier

## Hooks

- `.github/hooks/python-documentation-quality.json` — PostToolUse hook config
- `.github/hooks/scripts/post_tool_gate.py` — unified quality gate

## Workflows

- `.github/workflows/sanity.yml` — CI: compile check + pytest

## Documentation

- `docs/llm-workflow.md` — human-facing LLM workflow guide
