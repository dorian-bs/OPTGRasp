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
- Use `Python Documentation Overhaul` only for large, queue-driven Python documentation sweeps.

## Governance

- Keep one canonical agent file per durable role.
- Add every new active agent to `.github/agents/INDEX.md` and `.github/INDEX.md`.
- Record structural changes in `.github/CHANGELOG.md`.
