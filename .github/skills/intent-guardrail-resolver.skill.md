---
type: skill
status: active
updated: 2026-04-07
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

1. Load `docs/design/runtime-architecture.md`.
2. Map touched paths to namespace intents or module overrides.
3. Read relevant domain docs under `docs/` for touched modules.
4. Return a compact map:
   - touched module
   - realism impact tier
   - change risk tier
   - mandatory guardrails
   - direct collaborators
5. Highlight modules that currently fall back to default intent.

## Example

Input:
- task_goal: "Add hysteresis to N1 sensor model"
- touched_paths: ["src/robot_grasp/robotics/sensing/models.py"]

Output:
- touched_module_map:
  - path: sensing/models.py
  - realism_impact: HIGH
  - change_risk: HIGH
  - guardrails: [saturation bounds, fallback-to-ideal, sign convention]
  - collaborators: [sensing/defaults.py, sensing/factory.py, ui/runtime/physics/mixins/sensor.py]

## Output Contract

Produce deterministic, path-anchored output that can be copied into a task plan without reformatting.
