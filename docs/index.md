---
type: doc
status: active
updated: 2026-04-08
tags: [index, navigation]
---

# OPT Documentation

Navigation index for the OPT tactile grasp simulation documentation.

## Setup

| Doc | Content |
|-----|---------|
| [Installation](setup/installation.md) | Prerequisites, bootstrap, environment variables, data layout |
| [First Run](setup/first-run.md) | Launch the UI, common commands, troubleshooting quick fixes |

## System Design

| Doc | Content |
|-----|---------|
| [Runtime Architecture](design/runtime-architecture.md) | Dual-thread topology, step pipeline, telemetry, SharedState contract, boot sequence |
| [Module Map](design/module-map.md) | Package layout, defaults surface, extension points, dependency rules |
| [Control System](design/control-system.md) | Force-intent policy, PID/MPC controllers, input filtering, topology mapping |
| [Sensor Modeling](design/sensor-modeling.md) | Sensor families (ideal/P1/N1/A2), pipeline, sign conventions, tip materials |
| [UI Subsystem](design/ui-subsystem.md) | Dashboard mixins, SharedState thread boundary, DPG item-tag contract |
| [Optimization Engine](design/optimization-engine.md) | Headless CLI, CMA-ES, fitness components, convergence, cross-validation |

## Reference

| Doc | Content |
|-----|---------|
| [N1 Equation Sheet](reference/n1-equation-sheet.md) | Mathematical contract for N1 analytical pneumatic sensing |
| [Fingertip Sensors Deep Dive](reference/fingertip-sensors-deep-dive.md) | Full physics/math/implementation walkthrough of every sensor family + soft-contact stack |
| [Paper — Hardman 2025](reference/paper-hardman-2025.md) | Fingertip benchmarking paper reference (frozen) |
| [Parameter Ranges](reference/parameter-ranges.md) | Controller parameters, optimization config, profiling metrics |
| [Troubleshooting](reference/troubleshooting.md) | Failure modes and fixes across all domains |

## Guides

| Doc | Content |
|-----|---------|
| [Robot Onboarding](guides/robot-onboarding.md) | Adding new robot XMLs, profile inference, verification |
| [Tuning Controllers](guides/tuning-controllers.md) | Step-by-step tuning workflow for PID and MPC |
| [Adding Sensor Families](guides/adding-sensor-families.md) | How to implement a new sensor family end-to-end |
| [Force-Response Validation](guides/force-response-validation.md) | Comparing simulated sensor force response against experimental data |
| [Fingertip Characterization](guides/fingertip-characterization.md) | Open-loop position scenarios for isolated fingertip sensor characterization |

## Testing

| Doc | Content |
|-----|---------|
| [Test Organization](testing/test-organization.md) | Coverage map, pytest markers, merge checklist |
| [Test Commands](testing/test-commands.md) | All focused test commands by domain |

## LLM Development

| Doc | Content |
|-----|---------|
| [Agent Workflow](llm/agent-workflow.md) | Agent stack, skills, prompts, hooks, slash commands |

## Reports

| Doc | Content |
|-----|---------|
| [Architecture Audit](reports/architecture-audit-2026-04-07.md) | Full codebase audit — dependency violations, god objects, coupling |
| [Overhaul Plan](reports/overhaul-plan-2026-04-07.md) | 4-phase evolution plan with 28 prompt packs |
| [Test Suite Refactor](reports/test-suite-refactor-report.md) | Marker infrastructure, performance profile, remaining debt |
| [Optimisation Audit 2026-04-27](reports/optimization-audit-2026-04-27.md) | Optimisation subsystem audit, CMA-ES algorithm explanation, cost-aware fitness |

## Prompt Packs

Archived and active prompt packs live in [`prompt-packs/`](prompt-packs/).
