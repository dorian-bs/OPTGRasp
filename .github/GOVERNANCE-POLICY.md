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
2. Use explicit suffixes: `.agent.md`, `.prompt.md`, `.instructions.md`, `.skill.md`.
3. Group prompts by usage class and campaign under `.github/prompts/<usage>/<campaign>/`.
4. Prompt usage classes are `agents` and `manual`.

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
- `.skill.md`: `name`, `description`, `inputs`, `outputs`, `trigger-patterns`, `version`

Linkage rules:

1. Prompt `agent` must match an active agent name.
2. Prompt `campaign` must match the campaign folder name.
3. Prompt paths must follow `.github/prompts/<usage>/<campaign>/<file>.prompt.md`.
4. Agent `default-skills` entries must resolve to `.github/skills/<stem>.skill.md`.
5. Agent `default-prompts` entries must resolve to existing prompt files.

Behavior-change rule:

1. Intentional behavior changes, including regressions, are allowed only when explicit, directionally aligned, and validated.
2. Change rationale and risk must be documented in implementation output.

## Registry Rules

1. Every active asset must appear in `.github/agentic-assets-registry.md`.
2. Every active agent must appear in `.github/registry/agent-registry.md`.
3. Every active prompt must appear in `.github/prompts/prompt-registry.md`.
4. Every active instruction must appear in `.github/instructions/instruction-registry.md`.
5. Every active skill must appear in `.github/skills/skill-registry.md`.

## Change Tracking

Structural changes under `.github/` must be logged in `.github/CHANGELOG.md`.
