---
type: reference
status: active
updated: 2026-04-07
tags: [llm, workflow, refactor, debt-reduction, context]
---

# Shared Context For LLM Debt Manual Refactor Batch

Use this context block in every standalone batch window.

## Mandatory Reads Before Editing

1. AGENTS.md
2. .github/copilot-instructions.md
3. .github/instructions/python-documentation-convention.instructions.md
4. docs/reference/60_code-map/module-intent-registry.json
5. docs/reference/60_code-map/app-development-code-map.md

## Background

An automated pass (`fix_llm_debt.py`) has already applied 69 changes:
- Stripped 15 dead `__init__.py` facades to bare namespace markers.
- Removed ~40 defensive `getattr`/`isinstance` guards that masked impossible fallbacks.
- Removed dead stubs: `sensor_measurement_bounds`, `sensor_force_bounds`,
  `infer_is_electrical_model` from sensing/factory and utils.
- Fixed cascading imports in `config/scenarios/__init__.py`,
  `ui/dashboard/interaction/runtime.py`, `test_sensor_physics_models.py`,
  `ui/runtime/physics/mixins/env.py`, `test_optimization_scale_normalization.py`.
- Removed class aliases `_CONTROLLER_GENE_ORDER` / `_CONTROLLER_GENE_LABELS`
  from `UIOptimizationMixin`.
- Created shared utility modules (not yet wired):
  - `run/architecture/_profiler_utils.py`
  - `.github/hooks/scripts/_hook_common.py`

Current test state: **425 passed, 6 failed** (4 pre-existing in
`test_optimization_fitness_components.py`, 1 doc-convention for new files,
1 pre-existing unrelated).

## Product Mission Context

OPT is a realism-first robotics simulator for sim-to-real transfer of tactile
grasp control. The optimization system evolves controller parameters, material
properties, and sensor configurations to find optimal grasp policies.

This refactor batch eliminates LLM agentic development debt — patterns where
iterative LLM agents chose backward compatibility, redundant code, and defensive
coding over clean architecture. The goal is to make the codebase maintainable
and future-proof, not to change runtime behavior.

## Key Source Files

### Defaults (Dual-Representation)
- `src/robot_grasp/robotics/control/defaults.py` (~290 lines) — section dicts + module constants
- `src/robot_grasp/robotics/sensing/defaults.py` (~340 lines) — same pattern

### Controllers
- `src/robot_grasp/robotics/control/pid.py` — PID controller
- `src/robot_grasp/robotics/control/mpc.py` — MPC controller
- `src/robot_grasp/robotics/control/force_intent.py` — force-intent policy (dead functions here)

### Sensors
- `src/robot_grasp/robotics/sensing/models.py` — `IdealSensor`, `PassiveMechanicalSensor`, `AnalyticalPneumaticSensor`, `SurrogateSensor`
- `src/robot_grasp/robotics/sensing/factory.py` — sensor routing
- `src/robot_grasp/simulator/pinch_task.py` — `PinchTaskEnv` (dead `set_sensor_context` here)

### Profile Scripts (Duplicated Code — Not Yet Wired)
- `run/architecture/profile_unified.py`
- `run/architecture/profile_mpc_rate_horizon_speed.py`
- `run/architecture/profile_max_timescale.py`
- `run/architecture/profile_parallel_optimization.py`
- `run/architecture/_profiler_utils.py` — shared module (exists but unused)

### Hook Scripts (Duplicated Code — Not Yet Wired)
- `.github/hooks/scripts/post_tool_agentic_asset_integrity_gate.py`
- `.github/hooks/scripts/post_tool_markdown_governance_gate.py`
- `.github/hooks/scripts/post_tool_python_doc_gate.py`
- `.github/hooks/scripts/_hook_common.py` — shared module (exists but unused)

### Test Files
- `src/tests/test_mpc_controller.py` — MPC behavioral tests
- `src/tests/test_pid_controller.py` — PID behavioral tests
- `src/tests/test_optimization_runtime_speed_scale.py` — 5 inline `_DummyState` classes
- `src/tests/test_controller_lifecycle_mpc_horizon_refresh.py` — `_DummyState`
- `src/tests/test_optimization_fitness_components.py` — `_DummyState`
- `src/tests/test_ui_sensor_override_updates.py` — `_DummyState`
- `src/tests/test_python_documentation_convention_contract.py` — doc convention queue test

## Global Guardrails

1. **No runtime behavior changes** unless explicitly noted in the prompt.
   All refactors must produce identical simulation outputs for the same inputs.
2. **Tests must pass**. If a test enforces a removed interface, update the test
   to enforce the new interface — do not add shims to keep old tests passing.
3. **No new external dependencies**.
4. **Follow existing code style** — use the patterns already in the codebase.
5. **Keep imports explicit** — no wildcard imports, no lazy `__getattr__`.
6. **Minimize diff size** — prefer targeted edits over full-file rewrites.

## Validation Command Sets

Full test suite:
```bash
python -m pytest src/tests/ -q --tb=short
```

Controller tests (must pass for prompts touching controllers):
```bash
python -m pytest \
  src/tests/test_mpc_controller.py \
  src/tests/test_pid_controller.py \
  src/tests/test_controller_lifecycle_mpc_horizon_refresh.py -q
```

Sensor tests (must pass for prompts touching sensors):
```bash
python -m pytest \
  src/tests/test_sensor_physics_models.py \
  src/tests/test_ui_sensor_override_updates.py -q
```

Optimization tests (must pass for prompts touching optimization):
```bash
python -m pytest \
  src/tests/test_optimization_event_driven_eval.py \
  src/tests/test_optimization_evolution_moving_average.py \
  src/tests/test_optimization_fitness_components.py \
  src/tests/test_optimization_scale_normalization.py \
  src/tests/test_optimization_scenario_sampling.py \
  src/tests/test_optimization_runtime_speed_scale.py -q
```

Doc convention (must pass after all prompts complete):
```bash
python -m pytest \
  src/tests/test_python_documentation_convention_contract.py -q
```
