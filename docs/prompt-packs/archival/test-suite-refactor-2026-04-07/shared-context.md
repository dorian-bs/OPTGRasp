---
type: reference
status: active
updated: 2026-04-07
tags: [testing, refactor, context]
---

# Shared Context — Test Suite Refactor

## Mandatory Reads Before Editing

1. `CLAUDE.md` — project contract and invariants
2. `docs/testing.md` — test organization and domain grouping
3. `src/tests/conftest.py` — shared fixtures and autouse cleanup
4. `src/tests/_test_helpers.py` — existing `DummyState` class
5. `src/tests/_controller_shared_tests.py` — reference for shared test mixin pattern

## Current Test State

- **420 passed**, **4 failed** (pre-existing in `test_optimization_fitness_components.py`)
- 1 additional pre-existing governance failure in `test_agentic_markdown_governance_contract.py`
- Full suite: 26.74s
- Fast path (`-m "not slow"`): 1.37s
- Fastest path (`-m "not slow and not subprocess"`): 0.75s

## Infrastructure Already in Place

These changes were applied in the infrastructure phase — do NOT redo them:

- `conftest.py` created with `dummy_state` fixture and `_cleanup_parallel_worker_context` autouse fixture
- `pyproject.toml` updated with marker registration (`slow`, `integration`, `subprocess`, `casadi`)
- `test_hook_python_doc_gate.py` deleted (dead file)
- `@pytest.mark.slow` added to `test_optimization_fitness_components.py` and 2 tests in `test_optimization_scenario_sampling.py`
- `@pytest.mark.subprocess` added to all 4 classes in `test_hook_markdown_and_agentic_integrity_gates.py`
- `try/finally` guards added to `test_optimization_parallel_worker_runtime.py`

## Key Source Files

### Test Helpers
- `src/tests/_test_helpers.py` — `DummyState` class (accepts `**kwargs`, sets as attributes, provides `threading.Lock`)
- `src/tests/_controller_shared_tests.py` — `ControllerForceIntentTests` mixin (9 shared tests for PID+MPC)
- `src/tests/conftest.py` — `dummy_state` fixture, `_cleanup_parallel_worker_context` autouse fixture

### Optimization Test Files (DummyOptimization targets)
- `src/tests/test_optimization_fitness_components.py` — `_FitnessDummy(UIOptimizationMixin)` (lines 22-76)
- `src/tests/test_optimization_scenario_sampling.py` — `_EvalDummyOptimization`, `_StaleFirstSampleOptimization` (lines 86-213)
- `src/tests/test_optimization_runtime_speed_scale.py` — 5 inline `_Dummy(UIOptimizationMixin)` classes (lines 359-460)
- `src/tests/test_optimization_evolution_plot_data.py` — `_DummyOptimizationEvolution` (line ~22)
- `src/tests/test_optimization_family_selector.py` — `_DummyOptimization` (line ~17)
- `src/tests/test_optimization_scale_normalization.py` — `_DummyOptimizationBounds`, `_DummyOptimizationPreferences` (lines ~29, ~41)

### Physics/XML Test Files (fixture consolidation targets)
- `src/tests/test_pinch_task_xml_paths.py` — 15 inline XML strings, 582 lines
- `src/tests/test_physics_thread_gripper_mapping.py` — 3 `_TrackingController` inner classes, 506 lines

### Parametrize Candidates
- `src/tests/test_optimization_parallel_worker_runtime.py` — `test_batch_sizing_ceil_covers_all_candidates` (inline for-loop), `test_segment_wall_timeout_finite_positive` (edge_cases list)
- `src/tests/test_defaults_modules.py` — dictionary key assertions across controller types
- `src/tests/test_optimization_evolution_moving_average.py` — separate methods for `window=0` and `window=-5`
- `src/tests/test_sensor_presets.py` — `test_shared_model_name_helpers` with 10+ inline pairs

## Global Guardrails

1. **No test count reduction** — every existing test must still run and pass
2. **No runtime behavior changes** — only test infrastructure and organization
3. **No new external dependencies** — only stdlib and pytest
4. **Follow existing unittest.TestCase pattern** — do not convert to pytest-style function tests
5. **Markers go on the class or method** — not on standalone functions
6. **Preserve parametrize readability** — test IDs must be human-readable
7. **Minimize diff** — prefer surgical edits over full-file rewrites

## Validation Command Sets

```bash
# Full suite
python -m pytest src/tests -q --tb=short

# Fast path (skip slow tests)
python -m pytest src/tests -q -m "not slow" --tb=short

# Optimization domain
python -m pytest src/tests/test_optimization_*.py -q --tb=short

# Physics/XML domain
python -m pytest src/tests/test_pinch_task_xml_paths.py src/tests/test_physics_thread_gripper_mapping.py -q --tb=short

# Sensor domain
python -m pytest src/tests/test_sensor_*.py -q --tb=short

# Hook/governance domain
python -m pytest src/tests/test_hook_*.py src/tests/test_agentic_*.py -q --tb=short
```
