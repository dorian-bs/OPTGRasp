---
type: reference
status: active
updated: 2026-04-04
tags: [skills, governance, toolkit]
---

# Skill Surface

Skill specifications capture reusable, high-signal execution recipes used by specialized agents.

## Design Goal

Keep agent files concise by moving repeatable decision logic into composable skills.

## Governance

1. Every active skill file must appear in `.github/skills/INDEX.md` and `.github/INDEX.md`.
2. Skill files use lowercase kebab-case with `.skill.md` suffix.
3. Skills document deterministic input, output, and trigger contracts.
