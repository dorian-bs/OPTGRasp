---
type: reference
status: active
updated: 2026-04-04
tags: [agents, dispatch, governance]
---

# Agent Surface

Agent specifications define task-specialized execution behavior for Copilot agent mode.

## Dispatch Rule

- Default to `AOPT`.
- Switch to specialist agents for concentrated control, runtime, sensing, UI/shared-state, or optimization work.

## Specialist Coverage

- `Control`
- `Runtime`
- `Sensor`
- `UI`
- `Optimization`

## Governance

- Keep one canonical agent file per durable role.
- Keep shared execution logic in `.github/skills/*.skill.md` to avoid duplicated agent prose.
- Add every new active agent to `.github/registry/agent-registry.md` and `.github/agentic-assets-registry.md`.
- Record structural changes in `.github/CHANGELOG.md`.
