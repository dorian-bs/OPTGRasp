---
type: skill
status: active
updated: 2026-04-04
version: 1.0
tags: [skill, intent, guardrails, discovery]
name: "Intent Guardrail Resolver"
description: "Resolve touched modules to intent contracts, guardrails, and module-note collaborators before edits."
inputs: [task_goal, touched_paths]
outputs: [touched_module_map, guardrail_summary, collaborator_paths]
trigger-patterns: ["feature work", "bug fix", "refactor", "review"]
---

Resolve the change scope before editing.

## Steps

1. Load `docs/reference/60_code-map/module-intent-registry.json`.
2. Map touched paths to namespace intents or module overrides.
3. Read generated module notes in `docs/reference/60_code-map/modules/` for touched modules.
4. Return a compact map:
   - touched module
   - realism impact tier
   - change risk tier
   - mandatory guardrails
   - direct collaborators
5. Highlight modules that currently fall back to default intent.

## Output Contract

Produce deterministic, path-anchored output that can be copied into a task plan without reformatting.
