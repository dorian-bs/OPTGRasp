---
type: skill
status: active
updated: 2026-04-25
version: 2.0
tags: [skill, testing]
name: "Focused Validation Router"
description: "Map touched paths to the minimal pytest command set."
inputs: [touched_paths]
outputs: [commands]
trigger-patterns: ["run tests", "validate", "regression"]
---

Pick commands by path prefix. Commands are defined in `CLAUDE.md > Test Commands`.

| Touched path | Command set |
|---|---|
| `robotics/control/`, `ui/runtime/physics/` | Control/runtime |
| `ui/dashboard/`, `ui/runtime/shared/` | UI/SharedState |
| `robotics/sensing/` | Sensor |
| `optimization/` | Optimization |
| `.github/`, `docs/`, agentic asset edits | Governance |
| Cross-cutting or unclear | Full suite |

If multiple prefixes match, run each set in order.
