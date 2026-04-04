---
type: skill
status: active
updated: 2026-04-04
version: 1.0
tags: [skill, governance, registry, docs]
name: "Agentic Registry Sync"
description: "Keep `.github` asset indexes and mirrored workflow docs synchronized after agentic toolkit changes."
inputs: [changed_agentic_assets]
outputs: [registry_update_checklist, mirror_update_checklist]
trigger-patterns: ["agentic", "index", "registry", "workflow docs", "hooks"]
---

Prevent agentic drift across source and mirror registries.

## Required Sync Surfaces

1. `.github/INDEX.md`
2. `.github/agents/INDEX.md`
3. `.github/prompts/INDEX.md`
4. `.github/instructions/INDEX.md`
5. `.github/skills/INDEX.md`
6. `docs/reference/40_llm-workflow/INDEX.md`
7. `docs/reference/40_llm-workflow/agentic-assets-registry.md`
8. `.github/CHANGELOG.md`

## Completion Rule

A toolkit change is incomplete until all required registries and mirrors reference the same active assets.
