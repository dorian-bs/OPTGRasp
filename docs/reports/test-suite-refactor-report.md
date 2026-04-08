---
type: report
status: active
created: 2026-04-07
updated: 2026-04-07
tags: [testing, refactor, performance, maintainability]
---

# Test Suite Refactor Report — 2026-04-07

## Executive Summary

| Metric | Before | After | Delta |
|--------|--------|-------|-------|
| Test files | 42 | 41 | -1 (dead file removed) |
| Total lines | 8,979 | ~9,020 | +41 (conftest.py, markers, guards) |
| Passing tests | 420 | 420 | 0 (no regressions) |
| Known failures | 4 | 4 | 0 (unchanged) |
| Full suite runtime | 26.79s | 26.74s | -0.05s |
| Fast path (`-m "not slow"`) | N/A | **1.37s** | **95% reduction** |
| Fastest path (`-m "not slow and not subprocess"`) | N/A | **0.75s** | **97% reduction** |

## Changes Applied (Phase 1 — Infrastructure)

### 1. Created `src/tests/conftest.py` (new file, 37 lines)
- Shared `dummy_state` pytest fixture wrapping `_test_helpers.DummyState`
- Autouse `_cleanup_parallel_worker_context` fixture — resets the module-level
  `_PARALLEL_BATCH_WORKER_CONTEXT` global after every test, preventing state leakage
- Proper module docstring with role/collaborators/invariants per project conventions

### 2. Updated `pyproject.toml` — pytest marker registration
- Registered 4 custom markers: `slow`, `integration`, `subprocess`, `casadi`
- Enables marker-based test filtering for fast iteration workflows

### 3. Deleted `src/tests/test_hook_python_doc_gate.py`
- Contained 0 test functions — only a redirect docstring
- No imports from any other file — safe to remove
- Eliminated noise from test discovery

### 4. Added `@pytest.mark.slow` markers (2 files, 7 tests)
- `test_optimization_fitness_components.py` — entire `TestOptimizationFitnessComponents` class (5 tests, ~18s total timeout)
- `test_optimization_scenario_sampling.py` — `test_evaluate_candidate_consumes_each_selected_scenario_once` (7.28s) and `test_polling_eval_anchors_timing_after_reset_debug_seq` (real `time.sleep`)

### 5. Added `@pytest.mark.subprocess` markers (1 file, 4 classes, 14 tests)
- `test_hook_markdown_and_agentic_integrity_gates.py` — all 4 test classes
- Each test spawns `subprocess.run()` with `git init` + Python interpreter invocation
- ~0.56s total for the 14 tests

### 6. Added `try/finally` guards (1 file, 2 tests)
- `test_optimization_parallel_worker_runtime.py`:
  - `test_worker_shutdown_clears_context` — now wraps assertions in try/finally
  - `test_worker_shutdown_sets_stop_event` — now wraps assertions in try/finally
- Prevents `_PARALLEL_BATCH_WORKER_CONTEXT` leakage on assertion failure
- Complemented by the autouse cleanup fixture in conftest.py for defense-in-depth

---

## Fast Iteration Commands

```bash
# Full suite (unchanged baseline)
python -m pytest src/tests -q --tb=short

# Skip slow tests (95% faster) — recommended for development
python -m pytest src/tests -q -m "not slow"

# Skip slow + subprocess tests (97% faster) — unit tests only
python -m pytest src/tests -q -m "not slow and not subprocess"

# Run only slow tests (regression check)
python -m pytest src/tests -q -m "slow"

# Run only subprocess/integration tests
python -m pytest src/tests -q -m "subprocess"
```

---

## Remaining Technical Debt — Prompt Pack Targets

The following issues were identified but deferred to the prompt pack for parallel agent execution:

### HIGH PRIORITY

#### H1. XML Fixture Duplication (`test_pinch_task_xml_paths.py`)
- **15 inline XML strings**, 6 near-identical minimal body structures
- ~200 lines of duplication reducible to 2 module-level constants + factory
- **File**: `test_pinch_task_xml_paths.py` (582 lines)

#### H2. `_TrackingController` Duplication (`test_physics_thread_gripper_mapping.py`)
- 3 near-identical inner classes at lines 289, 334, 380
- Differ only in which attribute they record (`seen_limit` vs `seen_dt`)
- Consolidatable into 1 class at module scope

#### H3. DummyOptimization Proliferation (5+ files)
- 8+ `_Dummy*Optimization(UIOptimizationMixin)` classes across:
  - `test_optimization_scenario_sampling.py` (2 classes)
  - `test_optimization_fitness_components.py` (1 class)
  - `test_optimization_family_selector.py` (1 class)
  - `test_optimization_evolution_plot_data.py` (1 class)
  - `test_optimization_scale_normalization.py` (2 classes)
  - `test_optimization_runtime_speed_scale.py` (5 inline classes)
- Each shares ~10 common `optimization_fitness_*` attribute defaults
- A shared `BaseDummyOptimization` in `_test_helpers.py` would reduce ~120 lines

### MEDIUM PRIORITY

#### M1. Zero `@pytest.mark.parametrize` Usage
- **0 parametrize decorators** across 420+ tests
- Clear candidates:
  - `test_optimization_parallel_worker_runtime.py` — 3 tests with inline `for` loops over test data
  - `test_defaults_modules.py` — multiple `assertEqual` calls on dictionary keys
  - `test_sensor_presets.py` — 10+ inline input/output pairs
  - `test_optimization_evolution_moving_average.py` — separate test methods for `window=0` and `window=-5`
- Estimated: 8-12 methods → 20-30 parametrized cases

#### M2. Vague Auto-Generated Docstrings
- 19 test classes have docstrings like `"Implement TestXxx behavior."`
- e.g., `test_optimization_scenario_sampling.py:21`: `"Implement TestOptimizationScenarioSampling behavior."`
- These are LLM artifacts that add no value; should describe what the class validates

#### M3. Subprocess Performance in Hook Gate Tests
- `test_hook_markdown_and_agentic_integrity_gates.py` — 14 tests each create a fresh temp git repo
- Each `_temporary_git_repo()` calls `git init` → ~0.04s overhead per test
- A shared session-scoped fixture could reuse one initialized repo

### LOW PRIORITY

#### L1. `_DummyState` in UI Sensor Tests
- `test_ui_sensor_override_updates.py` defines a 37-line `_DummyState` (lines 20-56)
- Substantially different from `_test_helpers.DummyState` (13+ attributes + method)
- Could extend `DummyState` with sensor-specific additions

#### L2. Inconsistent Assertion Tolerances
- `assertAlmostEqual` places vary: 6, 8, 9, 10 across different files
- No standard tolerance convention — cosmetic but indicates implicit precision expectations

#### L3. Pre-existing Governance Failure
- `test_agentic_markdown_governance_contract.py::test_active_assets_are_indexed`
- Fails because `.github/prompts/architecture-refactor.prompt.md` is not in the registry
- Unrelated to test infrastructure — needs registry update

---

## Duplication Heatmap

| File | Lines | Duplication Type | Est. Reducible Lines |
|------|------:|------------------|---------------------:|
| `test_pinch_task_xml_paths.py` | 582 | XML fixture strings | ~200 |
| `test_physics_thread_gripper_mapping.py` | 506 | _TrackingController classes | ~60 |
| `test_optimization_runtime_speed_scale.py` | 480 | 5 inline _Dummy classes | ~80 |
| `test_optimization_scenario_sampling.py` | 216 | 2 DummyOptimization + DummyState | ~40 |
| `test_optimization_fitness_components.py` | 199 | _FitnessDummy boilerplate | ~20 |
| **Total** | | | **~400 lines** |

---

## Performance Profile — Top 30 Slowest Tests

| Time | Test | Category |
|-----:|------|----------|
| 7.28s | `test_evaluate_candidate_consumes_each_selected_scenario_once` | slow (marked) |
| 4.10s | `test_peak_force_no_longer_affects_fitness` | slow (marked) |
| 4.03s | `test_overshoot_penalizes_excess_force` | slow (marked, FAIL) |
| 4.00s | `test_controller_compute_weight_penalizes_expensive_settings` | slow (marked, FAIL) |
| 4.00s | `test_ideal_input_similarity_penalizes_gap` | slow (marked, FAIL) |
| 2.00s | `test_candidate_metrics_expose_wall_time_signals` | slow (marked, FAIL) |
| 0.05s | Hook gate tests (14 total) | subprocess (marked) |
| 0.04s | MPC solver tests | casadi (candidate) |
| <0.01s | All remaining ~390 tests | fast |

**25.41s of 26.74s runtime (95%) is in 7 marked-slow tests.**

---

## Architectural Observations

1. **Framework**: The entire suite uses `unittest.TestCase` exclusively. This is consistent and well-established. Converting to pytest-style functions would be disruptive with no test coverage benefit. Recommendation: keep unittest, layer pytest features (markers, parametrize, conftest fixtures) on top.

2. **Shared Test Infrastructure**: The existing `_controller_shared_tests.py` mixin pattern is well-designed — 9 shared behavioral tests instantiated for both PID and MPC controllers. This pattern should be extended to optimization test doubles.

3. **Global State**: The `_PARALLEL_BATCH_WORKER_CONTEXT` module global is now protected by both try/finally guards in individual tests AND the autouse cleanup fixture. This defense-in-depth approach guards against both test failure leakage and developer oversight.

4. **Test Isolation**: With the conftest autouse fixture, all tests now have guaranteed cleanup of optimization worker state, resolving the most critical isolation risk in the suite.
