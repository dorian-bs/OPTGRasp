---
type: guide
status: active
updated: 2026-04-05
tags: [usage, collaboration, workflow]
---

# Collaboration Playbook

This is the collaboration contract for runtime, sensing, optimization, and validation changes.

**Navigation:** [Home](../../README.md) · [Usage Index](./simulator-usage-docs.md) · [Getting Started](./getting-started.md) · [LLM Tools + Agents](./llm-tools-and-agents.md) · [Architecture](./simulator-architecture.md) · [Optimization + Validation](./optimization-and-validation.md) · [Test Coverage Map](./test-coverage-map.md)

## Program Objective

Build a reproducible platform that can:

- evaluate morphology + sensing + control configurations
- compare them under explicit multi-objective criteria
- produce auditable artifacts for reuse and review

## Collaboration Principles

1. Contracts before convenience.
2. Reproducibility before anecdotal wins.
3. Documentation updates in the same change set as behavior changes.
4. Explicit fallback behavior whenever data/artifacts are missing.

## LLM-Assisted Change Loop

Use [LLM Tools and Agents](./llm-tools-and-agents.md) as the operator entry point when you are modifying OPT with GitHub Copilot or another compatible LLM client.

1. Start with `AOPT` unless the task is clearly isolated to control, runtime, sensor, UI, or optimization.
2. Give the agent explicit file paths, intended behavior changes, and validation depth.
3. Ask for guardrail resolution and focused test routing before large edits.
4. Keep docs updates in the same change set when user-facing behavior, validation routes, or workflow expectations change.
5. If you edit `.github` agentic assets or the reference workflow indexes, sync registries and run governance tests.

## Workstreams

### Runtime and Interfaces

- preserve module boundaries and avoid circular imports
- preserve lock-safe `SharedState` usage
- preserve deterministic startup/reset flow

### Sensor Modeling

- keep implemented families calibrated and reproducible
- keep fallback semantics explicit
- keep XML template parameterization inspectable

### Optimization and Validation

- keep objective decomposition and normalization explicit
- keep scenario sampling and seeds reproducible
- keep progress/result artifacts machine-readable

### Docs and Reporting

- update docs with contract changes
- include concise validation evidence in handoff

## Merge Checklist

1. Update impacted docs.
2. Run sanity plus focused tests for touched behavior.
3. Check naming/path drift in scripts, defaults, and docs.
4. Confirm fallback behavior and error messaging are explicit.
5. Include a concise handoff block.
6. Run agentic governance tests when toolkit or workflow-index surfaces changed.

## Handoff Block Template

```text
Summary:
- What changed
- Why it changed

Behavior impact:
- Runtime/UI/control/sensor/optimization effects
- Compatibility notes

Validation:
- Commands run
- Results

Risks and next steps:
- Known risks
- Follow-up tasks
```

## Validation Matrix

```bash
# Full baseline
bash src/scripts/check_sanity.sh

# Full test suite
python -m pytest src/tests -q

# Runtime + state contract
python -m pytest \
	src/tests/test_shared_state_controller_io.py \
	src/tests/test_physics_thread_gripper_mapping.py \
	src/tests/test_pinch_task_xml_paths.py -q

# Control path contract
python -m pytest \
	src/tests/test_pid_controller.py \
	src/tests/test_mpc_controller.py \
	src/tests/test_controller_lifecycle_mpc_horizon_refresh.py -q

# Sensor path contract
python -m pytest \
	src/tests/test_sensor_presets.py \
	src/tests/test_sensor_physics_models.py \
	src/tests/test_sensor_channel_bounds.py \
	src/tests/test_ui_sensor_override_updates.py -q

# Optimization contract
python -m pytest \
	src/tests/test_optimization_family_selector.py \
	src/tests/test_optimization_scale_normalization.py \
	src/tests/test_optimization_scenario_sampling.py -q

# Agentic governance and workflow indexes
python -m pytest \
	src/tests/test_agentic_markdown_governance_contract.py \
	src/tests/test_hook_markdown_and_agentic_integrity_gates.py -q
```
