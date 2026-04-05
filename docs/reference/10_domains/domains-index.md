---
type: moc
scope: domains
status: active
updated: 2026-04-05
tags: [domains, index, contracts, architecture]
---

# Domain References

Stable technical reference notes for the major sections of the OPT codebase.

These notes sit between the high-level usage docs in `docs/simulator-usage` and the generated per-module notes in `docs/reference/60_code-map`.

## Related

- [Reference Home](../00_home/opt-local-brain-home.md)
- [App Development Code Map](../60_code-map/app-development-code-map.md)
- [Simulator Usage Docs](../../simulator-usage/simulator-usage-docs.md)

## Why This Layer Exists

- `docs/simulator-usage` explains how to run and use OPT.
- `docs/reference/60_code-map` explains individual module relationships.
- `docs/reference/10_domains` explains the stable subsystems developers actually reason about when they make changes.

Use these notes when you need to answer questions such as:

- Which files own this subsystem?
- What is the intended runtime/data flow?
- Where should a new feature or refactor land?
- Which invariants are unsafe to break?
- Which tests protect the behavior contract?

## Domain Note Convention

Future domain notes should keep the same baseline structure unless the topic is inherently mathematical or tabular.

Required frontmatter fields:

- `type`
- `status`
- `updated`
- `tags`
- `domain` or another narrow classifier such as `model_family` when that is more precise

Preferred section order:

1. `Related`
2. `Why This Note Exists`
3. `Primary Modules`
4. `Core Flow` or another topic-specific contract section such as `Symbols`
5. `Usage and Extension Guidance`
6. `Guardrails`
7. `Primary Tests`

Allowed variation:

- Narrow mathematical notes can replace `Core Flow` with `Symbols` and `Equations`.
- API catalog notes can replace `Core Flow` with `Surface` and `Usage Guidance`.
- A note should stay compact and link outward instead of duplicating long workflow prose.

## Domain Map

### Platform

- [Configuration and Scenario Setup](./platform/configuration-scenario-setup.md)
- [Defaults Surface](./platform/defaults-surface.md)
- [Robot Profiles and Actuator Mapping](./platform/robot-profiles-actuator-mapping.md)
- [Simulator Environment](./platform/simulator-environment.md)

### Sensing

- [Sensor Families and Calibration Pipeline](./sensing/sensor-families-calibration-pipeline.md)
- [N1 Equation Sheet](./sensing/n1-equation-sheet.md)

### Control

- [Control Architecture and Force Intent](./control/control-architecture-force-intent.md)

### Runtime

- [Optimization Orchestration](./runtime/optimization-orchestration.md)
- [Physics Loop Determinism](./runtime/physics-loop-determinism.md)
- [Shared State and Persistence](./runtime/shared-state-persistence.md)

## How To Use This Folder

- Start here when you need subsystem intent and boundaries.
- Drop down into `60_code-map/modules/` when you need file-level import and dependency detail.
- Drop back to `docs/simulator-usage` when you need operator workflow steps or CLI usage.