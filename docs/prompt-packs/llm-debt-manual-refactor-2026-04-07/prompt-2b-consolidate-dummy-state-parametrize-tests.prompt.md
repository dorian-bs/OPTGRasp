---
type: prompt
status: active
updated: 2026-04-07
tags: [prompt, refactor, tests, deduplication, parametrize]
decision: 2B
---

# Prompt 2B — Consolidate `_DummyState` + Parametrize Duplicate Controller Tests

## Prompt Text

You are executing LLM debt refactor batch 2B.

**Dependency: Requires prompt 2A to be completed first** (controller interface
changes must be settled before test restructuring).

Objective:
- Consolidate the 8 separate `_DummyState` class definitions across 4 test files
  into a single shared test fixture.
- Parametrize the 9+ near-identical test methods between `test_mpc_controller.py`
  and `test_pid_controller.py` so they share a single test implementation.

Mandatory context:
- Read `docs/prompt-packs/llm-debt-manual-refactor-2026-04-07/shared-context.md` first.
- Read `src/tests/test_optimization_runtime_speed_scale.py` lines 350-470 (5 inline `_DummyState`).
- Read `src/tests/test_mpc_controller.py` fully.
- Read `src/tests/test_pid_controller.py` fully.
- Read `src/tests/test_controller_lifecycle_mpc_horizon_refresh.py` top 30 lines.
- Read `src/tests/test_optimization_fitness_components.py` top 30 lines.
- Read `src/tests/test_ui_sensor_override_updates.py` top 30 lines.

Primary scope:
- `src/tests/conftest.py` or `src/tests/_test_helpers.py` (NEW — shared fixtures)
- `src/tests/test_mpc_controller.py` (MODIFY)
- `src/tests/test_pid_controller.py` (MODIFY)
- `src/tests/test_optimization_runtime_speed_scale.py` (MODIFY)
- `src/tests/test_controller_lifecycle_mpc_horizon_refresh.py` (MODIFY)
- `src/tests/test_optimization_fitness_components.py` (MODIFY)
- `src/tests/test_ui_sensor_override_updates.py` (MODIFY)

## Problem Analysis

### `_DummyState` proliferation

8 separate `_DummyState` definitions across 4 files. They share the same core
pattern (a `threading.Lock`, attribute dict) but each adds test-specific fields.
The 5 inline definitions in `test_optimization_runtime_speed_scale.py` are
particularly wasteful — 3 of them are nearly identical.

### Duplicate controller tests

9 test methods appear in both `test_mpc_controller.py` and `test_pid_controller.py`
with identical logic, differing only in:
1. **Construction**: MPC uses `self._make_mpc(...)`, PID uses `PIDController(kp=..., ...)`
2. **Update call**: MPC `mpc.update(current_force=..., dt=..., target_force=...)`,
   PID `pid.update(measurement, dt=..., target_force=...)`
3. **Assertions are identical.**

These 9 shared test methods are:
- `test_zero_target_holds_barely_open_release_command`
- `test_zero_target_release_ignores_intermittent_sensor_noise`
- `test_low_positive_target_precontact_applies_minimum_close_floor`
- `test_mid_positive_target_keeps_contact_seeking_floor`
- `test_mid_positive_target_remains_contact_seeking_under_noise`
- `test_low_positive_target_stays_contact_seeking_under_noisy_near_contact_trace`
- `test_tiny_positive_target_does_not_slam_precontact_floor`
- `test_nonrelease_tracking_does_not_reverse_output` / `..._command_reverse_opening`
- `test_release_phase_respects_contact_slew_limit`

## Implementation Plan

### Step 1: Create shared `_DummyState` fixture

Create `src/tests/_test_helpers.py`:

```python
"""Shared test fixtures for OPT test suite."""

import collections
import threading

class DummyState:
    """Configurable mock SharedState for tests.

    Accepts any keyword arguments and sets them as attributes.
    Always provides a threading.Lock at self.lock.
    """
    def __init__(self, **kwargs):
        self.lock = threading.Lock()
        for key, value in kwargs.items():
            setattr(self, key, value)
```

This replaces all 8 inline definitions. Tests pass specific attributes:

```python
state = DummyState(
    reset_flag=True,
    optimization_stop_requested=False,
    optimization_runtime_reset_event=threading.Event(),
)
```

### Step 2: Replace inline `_DummyState` in each test file

For each of the 4 test files:
1. Add `from _test_helpers import DummyState` (or from `tests._test_helpers`).
2. Replace each `_DummyState()` construction with `DummyState(field=value, ...)`.
3. Delete the local `_DummyState` class definition(s).

### Step 3: Parametrize controller tests

Create a shared test mixin or use `unittest.TestCase.subTest` to avoid
duplicating the 9 shared test methods.

Option A — **Parametrized base class**:

```python
# src/tests/_controller_shared_tests.py
class ControllerForceIntentTests:
    """Shared behavioral tests for PID and MPC controllers.

    Subclasses must implement:
        _make_controller(**kwargs) -> controller
        _update(controller, current_force, dt, target_force) -> output
    """
    def test_zero_target_holds_barely_open_release_command(self):
        ctrl = self._make_controller(output_limit=0.8, max_velocity=2.5)
        ctrl.zero_target_touch_threshold = 0.01
        ctrl.zero_target_release_open_ratio = 0.02
        out = 0.0
        for _ in range(8):
            out = self._update(ctrl, current_force=0.0, dt=0.02, target_force=0.0)
        self.assertLess(out, -0.005)
        self.assertGreater(out, -0.06)

    # ... 8 more shared tests
```

Then in each test file:

```python
class TestMPCForceIntent(ControllerForceIntentTests, unittest.TestCase):
    def _make_controller(self, **kwargs):
        return self._make_mpc(**kwargs)

    def _update(self, ctrl, current_force, dt, target_force):
        return ctrl.update(current_force=current_force, dt=dt, target_force=target_force)
```

```python
class TestPIDForceIntent(ControllerForceIntentTests, unittest.TestCase):
    def _make_controller(self, **kwargs):
        return PIDController(kp=1.0, ki=0.0, kd=0.0, setpoint=0.0, **kwargs)

    def _update(self, ctrl, current_force, dt, target_force):
        ctrl.setpoint = target_force
        return ctrl.update(current_force, dt=dt, target_force=target_force)
```

### Step 4: Delete duplicated test methods

Remove the 9 duplicated methods from both `test_mpc_controller.py` and
`test_pid_controller.py`. Keep controller-specific tests (e.g., MPC observer
tests, PID integral tests) in their respective files.

## Validation

```bash
python -m pytest \
  src/tests/test_mpc_controller.py \
  src/tests/test_pid_controller.py \
  src/tests/test_controller_lifecycle_mpc_horizon_refresh.py \
  src/tests/test_optimization_runtime_speed_scale.py \
  src/tests/test_optimization_fitness_components.py \
  src/tests/test_ui_sensor_override_updates.py -v
```

Verify test count is preserved (same number of test methods, just sourced from
shared class instead of duplicated).

## Deliverables

1. `src/tests/_test_helpers.py` (NEW) — `DummyState`
2. `src/tests/_controller_shared_tests.py` (NEW) — shared controller test methods
3. `src/tests/test_mpc_controller.py` — imports shared tests, duplicates removed
4. `src/tests/test_pid_controller.py` — same
5. `src/tests/test_optimization_runtime_speed_scale.py` — uses shared `DummyState`
6. `src/tests/test_controller_lifecycle_mpc_horizon_refresh.py` — same
7. `src/tests/test_optimization_fitness_components.py` — same
8. `src/tests/test_ui_sensor_override_updates.py` — same

## Checkpoint Summary Format

Report:
- `_DummyState` definitions removed (count per file).
- Duplicate test methods removed (count per file).
- Total test count before/after (must be equal).
- Test results (pass/fail counts).
