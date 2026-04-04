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

1. `.github/agentic-assets-registry.md`
2. `.github/registry/agent-registry.md`
3. `.github/prompts/prompt-registry.md`
4. `.github/instructions/instruction-registry.md`
5. `.github/skills/skill-registry.md`
6. `docs/reference/40_llm-workflow/llm-workflow-index.md`
7. `docs/reference/40_llm-workflow/agentic-assets-registry.md`
8. `.github/CHANGELOG.md`

## Prompt Structure Check

- Ensure prompt references reflect `.github/prompts/agents/<campaign>/` for agent-specific prompts.
- Ensure prompt references reflect `.github/prompts/manual/<campaign>/` for manual workflows.

## Completion Rule

A toolkit change is incomplete until all required registries and mirrors reference the same active assets.
