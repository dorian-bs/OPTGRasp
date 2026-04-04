---
type: reference
status: active
updated: 2026-04-04
tags: [prompts, campaigns, governance]
---

# Prompt Surface

Prompts are organized by campaign under `.github/prompts/<campaign>/`.

## Active Campaigns

- `python-documentation`
- `control-runtime-safety`
- `sensor-realism`
- `ui-shared-state`
- `optimization-validation`
- `agentic-governance`
- `periodic-reviews`

## Archived Or Draft Campaigns

- `sensor-controller-overhaul`

## Rules

1. Use one prompt file per execution phase.
2. Keep prompt names short and kebab-case.
3. Keep prompt `agent` values aligned with active agent names.
4. Keep prompt `campaign` values aligned with campaign folder names.
5. Add new prompts to `.github/prompts/prompt-registry.md` and `.github/agentic-assets-registry.md`.
