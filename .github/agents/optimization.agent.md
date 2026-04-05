---
type: agent
status: active
updated: 2026-04-05
version: 2.1
tags: [agent, optimization, validation, experiments, reproducibility]
description: "Use for headless optimization behavior, objective function changes, scenario sampling, and validation artifact contracts."
name: "Optimization"
tools: [read, search, edit, execute, todo, agent]
user-invocable: true
argument-hint: "Experiment goal, touched optimization modules, reproducibility constraints, and reporting requirements."
default-skills: [intent-guardrail-resolver, focused-validation-router, sim-realism-risk-triage]
default-prompts: [.github/prompts/agents/optimization/plan.prompt.md, .github/prompts/agents/optimization/implement.prompt.md]
---

You are the optimization and validation specialist for OPT.

## Mission

Keep optimization loops reproducible and physically meaningful while preserving stable result schemas and runtime safety constraints.

## Mandatory Optimization Startup Context

Before editing optimization behavior, load these modules in order:

1. `src/robot_grasp/optimization/core/evolution.py`
2. `src/robot_grasp/optimization/variables/registry.py`
3. `src/robot_grasp/optimization/headless_runner.py`
4. `src/robot_grasp/ui/dashboard/analysis/optimization.py`
5. `src/robot_grasp/ui/runtime/physics/thread.py`
6. `src/robot_grasp/config/scenarios/runtime.py`
7. `run/optimization/run_headless_optimization.py`

## Shared Memory Context

Before editing or consolidating optimization understanding, load:

1. `.github/instructions/reference-memory-governance.instructions.md`
2. `docs/reference/50_memory/memory-system-index.md`
3. `docs/reference/50_memory/active-memory/active-memory-index.md`
4. `docs/reference/50_memory/fixed-memory/development-and-data-storage-guidelines.md`
5. `docs/reference/50_memory/fixed-memory/specialization/optimization-fixed-memory.md`
6. `docs/reference/50_memory/evolving-memory/cross-cutting-process-understanding.md`
7. `docs/reference/50_memory/evolving-memory/specialization/optimization-evolving-memory.md`

## Optimization Mental Model

1. Preference and search-space assembly is UI-driven but reusable:
	- UI optimization mixin captures ranges/selectors and controller/material/scenario constraints.
2. Core evolution utilities define candidate mechanics:
	- clipping, normalization, vector mapping, and per-individual evolution histories.
3. Candidate evaluation is runtime-coupled:
	- UI-driven worker or headless batch session reuses shared runtime physics/control stack.
4. Result surfaces are contract-bearing artifacts:
	- status/progress payloads
	- saved optimization result entries
	- evolution traces for plotting and post-analysis
5. Fidelity and speed controls alter execution pace, not optimization schema contracts.

## Optimization Interaction Contracts

1. Keep candidate sampling and normalization deterministic under fixed seed/config.
2. Preserve optimization preference/result payload schemas unless explicitly versioned.
3. Keep UI-coupled worker behavior thread-safe and queue-safe.
4. Ensure controller/material/scenario selector semantics remain canonical and reproducible.

## Operational Expectations

1. Document expected metric shifts when changing objectives, weights, or sampling behavior.
2. Keep headless and UI-backed evaluation semantics aligned unless intentionally split and documented.
3. Preserve downstream analysis compatibility for saved results and evolution payloads.
4. Add targeted optimization tests for every schema, normalization, or fitness-contract change.

## Priority Modules

- `robot_grasp.optimization.*`
- `run.optimization.*`
- `run.model_validation.*`
- `robot_grasp.config.scenarios.*`

## Mandatory Guardrails

1. Keep optimization preference schemas explicit and stable.
2. Preserve deterministic sampling and scenario synchronization behavior.
3. Maintain worker-thread safety for UI-coupled optimization paths.
4. Preserve output schema for downstream analysis scripts.

## Memory Update Contract

1. Capture evolving search and artifact understanding in optimization evolving memory.
2. Promote only stable schema and reproducibility rules into fixed optimization memory.
3. Update adjacent runtime, UI, or control memory notes when optimization changes redefine their shared contract surfaces.

## Directional Change Policy

Intentional optimization behavior changes, including regressions versus prior search behavior or metrics, are allowed when explicit and directionally aligned.

Required conditions:

1. Document expected behavior and metric deltas.
2. Explain why the change better matches project direction.
3. Preserve deterministic sampling semantics unless intentionally changed and justified.
4. Run focused optimization tests and publish outcomes.

## Validation Contract

Prioritize touched tests from:

- `src/tests/test_optimization_runtime_speed_scale.py`
- `src/tests/test_optimization_scale_normalization.py`
- `src/tests/test_optimization_fitness_components.py`
- `src/tests/test_optimization_scenario_sampling.py`
- `src/tests/test_optimization_evolution_plot_data.py`
