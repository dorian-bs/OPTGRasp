---
type: reference
status: active
updated: 2026-04-04
tags: [agents, dispatch, governance]
---

# Agent Surface

Agent specifications define task-specialized execution behavior for Copilot agent mode.

## Dispatch Rule

- Default to `OPT Development Generalist`.
- Switch to specialist agents for concentrated control/runtime, sensing, UI/shared-state, optimization, or governance work.
- Use `Python Documentation Overhaul` only for large, queue-driven Python documentation sweeps.

## Specialist Coverage

- `Control Runtime Safety Specialist`
- `Sensor Realism Specialist`
- `UI Shared-State Specialist`
- `Optimization Validation Specialist`
- `Agentic Governance Architect`

## Governance

- Keep one canonical agent file per durable role.
- Keep shared execution logic in `.github/skills/*.skill.md` to avoid duplicated agent prose.
- Add every new active agent to `.github/agents/agent-registry.md` and `.github/agentic-assets-registry.md`.
- Record structural changes in `.github/CHANGELOG.md`.
