---
type: prompt
status: active
updated: 2026-04-07
tags: [prompt, testing, refactor, deduplication, optimization, fixtures]
decision: 1B
---

# Prompt 1B — Consolidate DummyOptimization Patterns

## Prompt Text

You are executing test suite refactor batch 1B.

**Objective:**
- Create a shared `BaseDummyOptimization(UIOptimizationMixin)` base class in `_test_helpers.py`
- Refactor existing DummyOptimization classes across 5+ files to extend the shared base
- Eliminate ~120 lines of duplicated `optimization_fitness_*` attribute initialization

**Mandatory context** — read these before editing:
1. `shared-context.md` (this pack's shared reference)
2. `src/tests/_test_helpers.py` (current shared helpers)
3. `src/tests/test_optimization_fitness_components.py` — `_FitnessDummy` (lines 22-76)
4. `src/tests/test_optimization_scenario_sampling.py` — `_EvalDummyOptimization`, `_StaleFirstSampleOptimization` (lines 86-213)
5. `src/tests/test_optimization_runtime_speed_scale.py` — 5 inline `_Dummy` classes (lines 359-460)
6. `src/tests/test_optimization_evolution_plot_data.py` — `_DummyOptimizationEvolution` (read full file)
7. `src/tests/test_optimization_family_selector.py` — `_DummyOptimization` (read full file)
8. `src/tests/test_optimization_scale_normalization.py` — `_DummyOptimizationBounds`, `_DummyOptimizationPreferences` (read full file)

**Primary scope:**
- `src/tests/_test_helpers.py` (MODIFY — add base class)
- `src/tests/test_optimization_fitness_components.py` (MODIFY)
- `src/tests/test_optimization_scenario_sampling.py` (MODIFY)
- `src/tests/test_optimization_runtime_speed_scale.py` (MODIFY)
- `src/tests/test_optimization_evolution_plot_data.py` (MODIFY)

**Do NOT modify** (sufficiently different, small):
- `src/tests/test_optimization_family_selector.py`
- `src/tests/test_optimization_scale_normalization.py`

## Problem Analysis

### Common Attribute Pattern

Every DummyOptimization class sets these ~10 attributes with identical default values:

```python
self.optimization_use_noisy_measurement = True
self.optimization_runtime_speed_scale = 10.0
self.optimization_fitness_error_weight = 1.0
self.optimization_fitness_ideal_input_similarity_weight = 0.0
self.optimization_fitness_overshoot_weight = 0.0
self.optimization_fitness_stability_weight = 0.0
self.optimization_fitness_command_effort_weight = 0.0
self.optimization_fitness_controller_compute_weight = 0.0
self.optimization_fitness_noise_quality_weight = 0.0
self.optimization_fitness_warmup_skip_s = 0.0
```

This block is repeated in 12+ classes across 6 files.

### Class-Specific Differences

- `_FitnessDummy`: custom `_apply_candidate_to_runtime` that writes `_debug_payload` to state
- `_EvalDummyOptimization`: tracks `applied_scenarios` list
- `_StaleFirstSampleOptimization`: complex threading with `time.sleep` and `Event` signaling
- `_Dummy` in speed-scale tests: thin wrappers with one custom method each

## Implementation Plan

### Step 1: Add `BaseDummyOptimization` to `_test_helpers.py`

```python
import threading
from robot_grasp.ui.dashboard.analysis.optimization import UIOptimizationMixin


class BaseDummyOptimization(UIOptimizationMixin):
    """Base test double for UIOptimizationMixin with default fitness weights.

    Subclasses must implement:
    - ``_apply_candidate_to_runtime(candidate, baseline_overrides, *, use_ui_reset)``
    - ``_scenario_duration_s(scenario_id)`` (static)
    - ``_scenario_eval_budget_s(scenario_id)``
    """

    def __init__(self, state=None, **overrides):
        if state is None:
            state = DummyState(
                lock=threading.RLock(),
                optimization_stop_requested=False,
                debug_info={
                    "sim_time_s": 0.0,
                    "target_force": 1.0,
                    "smart_force": 1.0,
                    "ideal_force": 1.0,
                    "raw_force_peak": 0.0,
                    "grip_cmd": 0.0,
                    "runtime_perf": {"stage_avg_ms": {"controller_advance": 0.0}},
                },
            )
        self.state = state
        self.optimization_use_noisy_measurement = True
        self.optimization_runtime_speed_scale = 10.0
        self.optimization_fitness_error_weight = 1.0
        self.optimization_fitness_ideal_input_similarity_weight = 0.0
        self.optimization_fitness_overshoot_weight = 0.0
        self.optimization_fitness_stability_weight = 0.0
        self.optimization_fitness_command_effort_weight = 0.0
        self.optimization_fitness_controller_compute_weight = 0.0
        self.optimization_fitness_noise_quality_weight = 0.0
        self.optimization_fitness_warmup_skip_s = 0.0
        for key, value in overrides.items():
            setattr(self, key, value)

    def _apply_candidate_to_runtime(self, candidate, baseline_overrides, *, use_ui_reset):
        pass

    @staticmethod
    def _scenario_duration_s(scenario_id):
        _ = scenario_id
        return 1.0

    def _scenario_eval_budget_s(self, scenario_id):
        _ = scenario_id
        return 1.0
```

### Step 2: Refactor `_FitnessDummy` in `test_optimization_fitness_components.py`

```python
from _test_helpers import BaseDummyOptimization

class _FitnessDummy(BaseDummyOptimization):
    def __init__(self, debug_payload):
        super().__init__()
        self._debug_payload = dict(debug_payload)

    def _apply_candidate_to_runtime(self, candidate, baseline_overrides, *, use_ui_reset):
        with self.state.lock:
            self.state.debug_info = {
                "sim_time_s": 0.0,
                "target_force": float(self._debug_payload.get("target_force", 1.0)),
                # ... remaining keys unchanged ...
            }
```

### Step 3: Refactor `_EvalDummyOptimization` in `test_optimization_scenario_sampling.py`

```python
from _test_helpers import BaseDummyOptimization, DummyState

class _EvalDummyOptimization(BaseDummyOptimization):
    def __init__(self):
        state = DummyState(lock=threading.RLock(), optimization_stop_requested=False,
                           debug_info={...})
        super().__init__(state=state)
        self.applied_scenarios = []

    def _apply_candidate_to_runtime(self, candidate, baseline_overrides, *, use_ui_reset):
        # ... existing logic ...

    @staticmethod
    def _scenario_duration_s(scenario_id):
        _ = scenario_id
        return 0.4

    def _scenario_eval_budget_s(self, scenario_id):
        _ = scenario_id
        return 1.2
```

Delete `_EvalDummyState` class — use `DummyState(**kwargs)` instead.

### Step 4: Refactor `_StaleFirstSampleOptimization`

Similar pattern — extend `BaseDummyOptimization` with custom state. Delete `_StaleFirstSampleState` class.

### Step 5: Refactor inline `_Dummy` classes in `test_optimization_runtime_speed_scale.py`

Convert each to extend `BaseDummyOptimization` with only the custom method override.

### Step 6: Refactor `_DummyOptimizationEvolution` in `test_optimization_evolution_plot_data.py`

If it follows the common pattern, extend `BaseDummyOptimization`.

## Validation

```bash
python -m pytest src/tests/test_optimization_fitness_components.py \
  src/tests/test_optimization_scenario_sampling.py \
  src/tests/test_optimization_runtime_speed_scale.py \
  src/tests/test_optimization_evolution_plot_data.py -v --tb=short
```

## Deliverables

1. `src/tests/_test_helpers.py` — `BaseDummyOptimization` added (~40 lines)
2. `src/tests/test_optimization_fitness_components.py` — `_FitnessDummy` simplified
3. `src/tests/test_optimization_scenario_sampling.py` — `_EvalDummyOptimization` and `_StaleFirstSampleOptimization` simplified, inline state classes deleted
4. `src/tests/test_optimization_runtime_speed_scale.py` — 5 inline classes simplified
5. `src/tests/test_optimization_evolution_plot_data.py` — `_DummyOptimizationEvolution` simplified

## Checkpoint Summary Format

Report:
- Files modified with line count changes (before → after)
- Number of DummyOptimization classes consolidated
- Test results: passed/failed count
- Any classes left unconsolidated and why
