---
type: doc
status: active
updated: 2026-05-03
tags: [index, navigation, workflows]
---

# OPT Documentation

Central navigation hub for the OPT tactile grasp simulation project.
Use the task shortcuts first, then drop into subsystem design, workflow guides,
or deep reference material as needed.

## Start Here

| I need to... | Open |
|---|---|
| Install dependencies or repair an environment | [Installation](setup/installation.md) |
| Launch the UI or run a first experiment | [First Run](setup/first-run.md) |
| Find executable scripts, validation tools, or profilers | [run/README.md](../run/README.md) |
| Understand the runtime loop and shared-state boundaries | [Runtime Architecture](design/runtime-architecture.md) |
| Tune or debug controller behavior | [Control System](design/control-system.md), [Tuning Controllers](guides/tuning-controllers.md), [Parameter Ranges](reference/parameter-ranges.md) |
| Work on sensor families, calibration, or validation | [Sensor Modeling](design/sensor-modeling.md), [Adding Sensor Families](guides/adding-sensor-families.md), [Force-Response Validation](guides/force-response-validation.md), [Fingertip Characterization](guides/fingertip-characterization.md), [Manufacturing Cost Model](reference/manufacturing-cost-model.md) |
| Run or extend optimization workflows | [Optimization Engine](design/optimization-engine.md), [Micro-Profile & Iterative Optimization](guides/micro-profile-iterative-optimization.md), [GPU Acceleration](design/gpu-acceleration.md), [Parameter Ranges](reference/parameter-ranges.md) |
| Diagnose failures or find the right regression command | [Troubleshooting](reference/troubleshooting.md), [Test Commands](testing/test-commands.md), [Test Organization](testing/test-organization.md) |

## Repository Surfaces

| Surface | Use It For |
|---|---|
| [README.md](../README.md) | Project overview, primary workflows, and top-level navigation |
| [run/README.md](../run/README.md) | Executable entry points, validation scripts, and profiling tools |
| [CLAUDE.md](../CLAUDE.md) | Repository contract, invariants, canonical test commands, and key paths |
| [LLM Agent Workflow](llm/agent-workflow.md) | Agent stack, skills, prompt packs, and hook behavior |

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
| [GPU Acceleration](design/gpu-acceleration.md) | Optional JAX/MJX acceleration path, availability contract, parity guardrails |

## Reference

| Doc | Content |
|-----|---------|
| [Manufacturing Cost Model](reference/manufacturing-cost-model.md) | Sensor-family and noise-preset costs used by the optimization cost term |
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
| [Micro-Profile & Iterative Optimization](guides/micro-profile-iterative-optimization.md) | Agent-ready prompt and workflow for profiling and iterative performance work |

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

Reports are point-in-time analysis artifacts. Use them for rationale, audit
history, and performance investigations; do not treat them as the canonical
source of current runtime behavior.

| Doc | Content |
|-----|---------|
| [Architecture Audit](reports/architecture-audit-2026-04-07.md) | Full codebase audit — dependency violations, god objects, coupling |
| [Overhaul Plan](reports/overhaul-plan-2026-04-07.md) | 4-phase evolution plan with 28 prompt packs |
| [Test Suite Refactor](reports/test-suite-refactor-report.md) | Marker infrastructure, performance profile, remaining debt |
| [MPC Optimization Runtime Cost 2026-04-08](reports/mpc-optimization-runtime-cost-2026-04-08.md) | MPC solver performance analysis and fast-path motivation |
| [Optimisation Audit 2026-04-27](reports/optimization-audit-2026-04-27.md) | Optimisation subsystem audit, CMA-ES algorithm explanation, cost-aware fitness |

## Prompt Packs

Active and archival prompt packs live in [prompt-packs/](prompt-packs/).
Use them as implementation history and execution context, not as the primary
behavior reference.
