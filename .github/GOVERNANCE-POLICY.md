---
type: policy
status: active
updated: 2026-04-04
tags: [agentic, policy, lifecycle, conventions]
---

# Agentic Governance Policy

## Lifecycle States

- `active`: maintained and used.
- `draft`: incomplete or planning-only.
- `archived`: retained only for historical context.

## Naming Rules

1. Use lowercase kebab-case for file stems.
2. Use explicit suffixes: `.agent.md`, `.prompt.md`, `.instructions.md`.
3. Group prompts by campaign under `.github/prompts/<campaign>/`.

## Frontmatter Rules

All `.github` markdown assets must include:

- `type`
- `status`
- `updated`
- `tags`

Additional required keys:

- `.agent.md`: `name`, `description`, `tools`, `user-invocable`, `argument-hint`, `version`
- `.prompt.md`: `name`, `description`, `campaign`, `phase`
- `.instructions.md`: `name`, `description`, `applyTo`, `version`

## Registry Rules

1. Every active asset must appear in `.github/INDEX.md`.
2. Every active agent must appear in `.github/agents/INDEX.md`.
3. Every active prompt must appear in `.github/prompts/INDEX.md`.
4. Every active instruction must appear in `.github/instructions/INDEX.md`.

## Change Tracking

Structural changes under `.github/` must be logged in `.github/CHANGELOG.md`.
