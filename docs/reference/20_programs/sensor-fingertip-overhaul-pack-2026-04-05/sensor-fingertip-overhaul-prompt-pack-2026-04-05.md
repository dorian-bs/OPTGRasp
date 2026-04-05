---
type: prompt-pack
status: active
updated: 2026-04-05
tags: [llm, workflow, sensor, fingertip, sensing, prompts]
---

# Sensor & Fingertip System Overhaul Prompt Pack (2026-04-05)

This pack stores standalone prompts for fixing bugs, eliminating technical debt, and preparing the sensor/fingertip system for next-generation sensor family onboarding.

Based on the deep audit performed on 2026-04-05 covering sensing models, factory routing, tip XML rendering, sensor config normalization, runtime observation pipeline, contact context extraction, and optimization sensor wiring.

## Primary Goals

1. Fix correctness bugs: surrogate inverse model, negative force aggregation, quadratic solver edge case.
2. Eliminate code duplication: tip geometry extraction, config normalization.
3. Add safety guardrails: XML template validation, legacy config detection, unbounded voltage.
4. Differentiate PassiveMechanicalSensor from IdealSensor with physical compliance model.
5. Create formal sensor interface contract and family registry pattern.
6. Clean observation schema: separate sensor data from diagnostic metadata.
7. Prepare extensibility surface for next-generation multi-channel sensor families.
8. Validate all changes with focused tests, including coverage gaps identified in audit.

## How To Use

1. Open a separate context window for each prompt.
2. Read shared context first: [shared-context.md](./shared-context.md)
3. Read the audit memory: /memories/repo/sensor_fingertip_deep_audit_2026_04_05.md
4. Copy one prompt file from this pack.
5. Execute only that prompt objective.
6. Run the validation in that prompt before closing the batch.

## Suggested Execution Order

1. [prompt-1a-surrogate-inverse-and-model-correctness.prompt.md](./prompt-1a-surrogate-inverse-and-model-correctness.prompt.md) — P0 correctness (SurrogateSensor.infer_force, quadratic solver, force aggregation)
2. [prompt-2a-passive-sensor-compliance-model.prompt.md](./prompt-2a-passive-sensor-compliance-model.prompt.md) — P0 realism (P1 family physical differentiation)
3. [prompt-3a-tip-xml-safety-and-validation.prompt.md](./prompt-3a-tip-xml-safety-and-validation.prompt.md) — P1 safety (template validation, legacy config gap, asset typo)
4. [prompt-4a-sensor-interface-and-registry.prompt.md](./prompt-4a-sensor-interface-and-registry.prompt.md) — P1 architecture (formal protocol, family registry, stub cleanup)
5. [prompt-5a-config-normalization-and-geometry-dedup.prompt.md](./prompt-5a-config-normalization-and-geometry-dedup.prompt.md) — P1 maintenance (config unification, tip geometry dedup, obs schema)
6. [prompt-6a-next-gen-extensibility-and-validation.prompt.md](./prompt-6a-next-gen-extensibility-and-validation.prompt.md) — P2 extensibility (multi-channel support, new family onboarding surface, full test coverage)

## Shared Context

Read [shared-context.md](./shared-context.md) before any batch.

## Audit Findings Reference

Full audit findings with severity ratings, exact line references, and reproduction details:

- /memories/repo/sensor_fingertip_deep_audit_2026_04_05.md
