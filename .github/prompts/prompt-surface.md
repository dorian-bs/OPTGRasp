---
type: reference
status: active
updated: 2026-04-04
tags: [prompts, campaigns, governance]
---

# Prompt Surface

Prompts are organized by usage class and campaign under `.github/prompts/<usage>/<campaign>/`.

Usage classes:

- `agents`: prompts meant to drive specific agents.
- `manual`: prompts meant for operator-led workflows and planning.

## Active Campaigns

- `agents/control`
- `agents/runtime`
- `agents/sensor`
- `agents/ui`
- `agents/optimization`
- `manual/governance`
- `manual/periodic-reviews`
- `manual/python-documentation`

## Archived Or Draft Campaigns

- `manual/sensor-controller-overhaul`

## Rules

1. Use one prompt file per execution phase.
2. Keep prompt names short and kebab-case.
3. Keep prompt `agent` values aligned with active agent names.
4. Keep prompt `campaign` values aligned with campaign folder names.
5. Keep prompt usage folder aligned with intent (`agents` for agent-targeted execution, `manual` for operator workflows).
6. Add new prompts to `.github/prompts/prompt-registry.md` and `.github/agentic-assets-registry.md`.
