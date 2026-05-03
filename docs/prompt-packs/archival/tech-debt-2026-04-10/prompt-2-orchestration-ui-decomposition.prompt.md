---
type: prompt
status: active
updated: 2026-05-03
tags: [tech-debt, orchestration, ui, decomposition, duplication]
depends-on: [prompt-1-shared-state-decomposition]
---

# Prompt 2 -- Orchestration and UI File Decomposition

> **Read first**: `shared-context.md` (this pack), then
> `src/robot_grasp/ui/dashboard/analysis/orchestration.py` (full file -- 2988 lines),
> `src/robot_grasp/ui/dashboard/interaction/layout.py` (full file -- 1793 lines),
> `src/robot_grasp/ui/dashboard/interaction/controls.py` (full file -- 1898 lines).

## Objective

Bring `orchestration.py` (2988), `layout.py` (1793), and `controls.py` (1898)
under the 1000-line governance limit by decomposing responsibilities into
focused sub-modules and eliminating pervasive code duplication.

## Background

These three files collectively contain 6679 lines — 3.7x the governance budget.
`_run_optimization_worker` alone is 1193 lines with 12 responsibilities.
`_build_dashboard_window` is a 1501-line single method. There is triple-duplicated
scored-result processing, 6x duplicated MPC/PID filter switching, mirrored
30-field baseline capture/restore, and 15+ copy-pasted range-input UI patterns.

## What to Implement

### 1. Decompose `orchestration.py` into sub-modules

Create `src/robot_grasp/ui/dashboard/analysis/`:

**`optimization_worker.py`** (~600 lines):
Extract the core optimization loop from `_run_optimization_worker`. This module
gets the baseline capture/restore, generation loop, and result persistence logic.
Create explicit helper functions:

```python
def capture_optimization_baseline(state: SharedState) -> dict:
    """Snapshot 40+ state fields before optimization starts."""

def restore_optimization_baseline(state: SharedState, baseline: dict) -> None:
    """Restore state fields from baseline snapshot."""

def process_scored_result(
    row: dict,
    global_scored_heap: list,
    evolution_recorder: Callable,
    generation: int,
) -> None:
    """Process a single scored evaluation result. Eliminates triple duplication."""
```

**`candidate_evaluation.py`** (~300 lines):
Extract `_evaluate_candidate_polling` and `_evaluate_candidate_event_driven`.
Factor shared logic (warmup computation, stop checking, metric aggregation,
fitness computation) into a common base:

```python
def compute_candidate_fitness(
    metrics: dict,
    fitness_weights: dict,
    division_guard: float = 1e-9,
) -> float:
    """Compute fitness score from accumulated metrics. Shared across eval paths."""
```

**`optimization_baseline.py`** (~150 lines):
Move baseline capture/restore and `_reset_optimization_profile_defaults` here.
Use a declarative field list instead of 80 individual assignments:

```python
_BASELINE_FIELDS: list[tuple[str, str, Any]] = [
    ("pid_kp", "pid.kp", None),  # (SharedState path, sub-object path, sentinel)
    ...
]
```

### 2. Decompose `layout.py` into tab builders

Create `src/robot_grasp/ui/dashboard/interaction/tabs/`:

```
tabs/
  __init__.py
  global_tab.py        # _build_global_tab()
  plot_tab.py          # _build_plot_tab()
  manual_tab.py        # _build_manual_tab()
  optimization_tab.py  # _build_optimization_tab()
  advanced_tab.py      # _build_advanced_tab()
```

Each tab builder is a standalone function that takes the parent DPG container and
the state reference. The remaining code in `layout.py` handles window creation,
panel layout, and delegates to tab builders.

**Extract UI widget helpers** to reduce duplication:

```python
def build_noise_component(
    parent: int,
    label: str,
    enabled_attr: str,
    scale_attr: str,
    tooltip: str,
    callback: Callable,
) -> None:
    """Build checkbox + tooltip + slider for a noise component. Replaces 4 copies."""

def build_range_pair(
    parent: int,
    label: str,
    min_tag: str,
    max_tag: str,
    format_str: str = "%.4f",
    width: int = 150,
) -> None:
    """Build separator + label + horizontal min/max float inputs. Replaces 15 copies."""
```

### 3. Decompose `controls.py`

**Extract field validation registry** to replace `_normalize_callback_value`
(143-line if-elif chain):

```python
# In a new controls_validation.py or inline registry
_FIELD_NORMALIZERS: dict[str, Callable] = {
    "controller_type": _normalize_controller_type,
    "controller_input_filter_method": _normalize_filter_method,
    "scenario_id": _normalize_scenario_id,
    # ... one entry per field type
}

def normalize_callback_value(var_name: str, raw_value: Any, state: SharedState) -> Any:
    normalizer = _FIELD_NORMALIZERS.get(var_name)
    if normalizer is not None:
        return normalizer(raw_value, state)
    return raw_value  # passthrough for simple scalar fields
```

**Extract sensor config builder**: Move `_sync_sensor_config_controls` (196
lines) and `_update_tip_sensor_overrides` (151 lines) into a dedicated
`sensor_controls.py`.

### 4. Eliminate MPC/PID filter parameter switching duplication

After prompt-1 introduces `_sync_active_filter_from_type()` on SharedState,
replace all 6 remaining duplication sites in `controls.py` and
`orchestration.py` with calls to `state._sync_active_filter_from_type()`.

### 5. Replace magic numbers with named constants

Create constants at the top of each new module. Key ones:

```python
# optimization_worker.py
OPTIMIZATION_NO_DATA_FITNESS_PENALTY = -1e6
OPTIMIZATION_RESET_TIMEOUT_S = 12.0
OPTIMIZATION_BUDGET_GUARD_MULTIPLIER = 256
OPTIMIZATION_MIN_WORKER_TIMEOUT_S = 30.0
OPTIMIZATION_WARMUP_FRACTION = 0.15

# layout tab builders
DEFAULT_LEFT_PANEL_WIDTH = 420
DEFAULT_CAMERA_PANEL_HEIGHT = 500
TOOLTIP_WRAP_WIDTH = 300
```

### 6. Add missing async error handling

In `optimization_worker.py`, add:
- Catch `concurrent.futures.TimeoutError` alongside `RuntimeError`/`ValueError`
  in the `ProcessPoolExecutor` `as_completed` loop.
- Add try/finally around the generation loop so partial results are preserved if
  the thread is interrupted.

## Tests

Existing test suites must pass unchanged:
```bash
python -m pytest src/tests/test_dashboard_helpers.py src/tests/test_dashboard_mixin_characterization.py -q
```

No new test file needed — the existing characterization tests cover the UI
integration. However, if `test_dashboard_mixin_characterization.py` uses
`mock.patch()` targeting `orchestration.py`, update the patch targets to point
to the new module where the code lives.

## Verification

```bash
python -m pytest src/tests/test_dashboard_helpers.py src/tests/test_dashboard_mixin_characterization.py src/tests/test_layer_constraints.py -q
```

After completion, verify file sizes:
```bash
wc -l src/robot_grasp/ui/dashboard/analysis/orchestration.py
wc -l src/robot_grasp/ui/dashboard/interaction/layout.py
wc -l src/robot_grasp/ui/dashboard/interaction/controls.py
```

All three must be under 1000 lines.

## Checkpoint Summary

- [ ] `orchestration.py` under 1000 lines
- [ ] `layout.py` under 1000 lines
- [ ] `controls.py` under 1000 lines
- [ ] `optimization_worker.py` created with generation loop + baseline helpers
- [ ] `candidate_evaluation.py` created with shared fitness computation
- [ ] Tab builder modules created under `tabs/`
- [ ] Triple-duplicated scored-result processing consolidated
- [ ] 6x MPC/PID filter switch duplication eliminated
- [ ] `_normalize_callback_value` replaced with registry
- [ ] Magic numbers replaced with named constants
- [ ] `TimeoutError` handling added to ProcessPoolExecutor path
- [ ] All existing tests pass (with updated mock.patch targets if needed)
