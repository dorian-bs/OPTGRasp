---
type: doc
status: active
updated: 2026-04-07
tags: [llm, workflow, agents]
---

# LLM Development Workflow

Guide for using LLM agents to explore, modify, and validate OPT.

## Entry Point

Read `CLAUDE.md` first — it contains the project contract, architecture, invariants, and test commands.

## Agent Stack

| Agent | Scope | When to use |
|-------|-------|-------------|
| AOPT | Orchestrator | Default for cross-cutting or unclear ownership |
| Control | PID/MPC, force-intent, output bounds | Control module changes |
| Runtime | Physics loop, reset lifecycle, stepping | Runtime/simulator changes |
| Sensor | Sensor realism, calibration, fallback | Sensor family changes |
| UI | Dashboard, SharedState, persistence | UI/state changes |
| Optimization | Headless optimization, sampling | Optimization changes |

Agent definitions: `.github/agents/*.agent.md`

## Skills

| Skill | Purpose |
|-------|---------|
| intent-guardrail-resolver | Maps files to intent contracts and risk tiers |
| focused-validation-router | Returns minimal test commands for touched subsystem |
| runtime-log-contract-check | Audits logging compliance |
| sim-realism-risk-triage | Flags sim-to-real regressions |

Skill definitions: `.github/skills/*.skill.md`

## Prompts

Two prompts in `.github/prompts/`:
- `dispatch.prompt.md` — route tasks to the best specialist agent with test commands
- `review.prompt.md` — generate domain-specific architecture/quality reviews

## Safe Modification Loop

1. Read `CLAUDE.md` for invariants.
2. Understand touched modules before editing.
3. Make the smallest coherent change preserving realism and determinism.
4. Run focused tests (see `CLAUDE.md` for commands).
5. Update docs when behavior contracts change.

## Runtime Logging

Use `robot_grasp.config.runtime_logging`:
```bash
export OPT_LOG_LEVEL=INFO
export OPT_LOG_FORMAT=json
```

## Quality Gates

A single PostToolUse hook (`.github/hooks/scripts/post_tool_gate.py`) enforces:
- Markdown frontmatter and governance on `.github/` and `docs/` files
- Agentic asset integrity (prompt-agent linkage, skill resolution)
- Python docstring conventions on changed `.py` files
- Focused pytest routing by domain

## Conventions

- **Naming**: kebab-case file stems with explicit suffixes (`.agent.md`, `.prompt.md`, `.skill.md`, `.instructions.md`)
- **Frontmatter**: all `.github/` markdown requires `type`, `status`, `updated`, `tags`
- **Registry**: active assets listed in `.github/agentic-assets-registry.md`
