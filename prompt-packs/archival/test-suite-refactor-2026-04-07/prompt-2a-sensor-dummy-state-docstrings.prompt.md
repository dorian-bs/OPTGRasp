---
type: prompt
status: active
updated: 2026-04-07
tags: [prompt, testing, refactor, docstrings, sensor, dummy-state]
decision: 2A
---

# Prompt 2A — Sensor DummyState + Docstring Fixes

## Prompt Text

You are executing test suite refactor batch 2A.

**Dependency note**: **Requires all Group 1 prompts (1A, 1B, 1C) to be completed first.**

**Objective:**
- Refactor `_DummyState` in `test_ui_sensor_override_updates.py` to extend `_test_helpers.DummyState`
- Fix 19 vague auto-generated docstrings on test classes across the suite

**Mandatory context** — read these before editing:
1. `shared-context.md` (this pack's shared reference)
2. `src/tests/_test_helpers.py` (current state — may have been modified by 1B)
3. `src/tests/test_ui_sensor_override_updates.py` (full file, focus lines 20-56)
4. Scan all test files for docstrings matching pattern `"Implement Test* behavior."`

**Primary scope:**
- `src/tests/test_ui_sensor_override_updates.py` (MODIFY)
- Multiple test files (MODIFY — docstring fixes only)

## Problem Analysis

### DummyState in Sensor Tests

`test_ui_sensor_override_updates.py` lines 20-56 define a 37-line `_DummyState` with:
- 13+ attributes (sensor model names, noise settings, lock, save flags)
- `_primary_sensor_noise_component()` method
- `save_sensor_preferences()` stub

This is domain-specific and cannot be replaced by the generic `DummyState(**kwargs)`, but can extend it:

```python
class _SensorDummyState(DummyState):
    def __init__(self):
        super().__init__(
            sensor_model_left="sensor_N1.mat",
            sensor_model_right="sensor_N1.mat",
            # ... other attributes ...
        )

    def _primary_sensor_noise_component(self):
        # ... existing body ...

    def save_sensor_preferences(self):
        pass
```

### Vague Docstrings

19 test classes have docstrings following the auto-generated pattern:
```python
"""Implement TestXxx behavior."""
```

These should be replaced with descriptive docstrings that explain what the test class validates. Pattern:
```python
"""Validate {domain concern} contracts for {module under test}."""
```

## Implementation Plan

### Step 1: Refactor `_DummyState` in sensor test

Replace the standalone `_DummyState` class with `_SensorDummyState(DummyState)`:
- Import `DummyState` from `_test_helpers`
- Move base attributes to `super().__init__(**kwargs)`
- Keep the method and stub as overrides
- Update all references from `_DummyState()` to `_SensorDummyState()`

### Step 2: Fix vague docstrings

For each test class with a `"Implement Test* behavior."` docstring:

1. Read the test methods in the class
2. Determine what domain concern and module the class tests
3. Write a concise docstring: `"Validate {what} for {module}."`

Examples:
- `TestOptimizationScenarioSampling`: `"Validate scenario pool consumption and stale-sample rejection during evaluation."`
- `TestPhysicsThreadGripperMapping`: `"Validate actuator topology mapping and gripper control signal routing."`
- `TestSharedStateControllerIO`: `"Validate cross-thread state read/write contracts for controller parameters."`

**Search pattern**: `grep -rn 'Implement Test.*behavior' src/tests/`

Do NOT modify docstrings that are already descriptive. Only fix the "Implement" pattern.

## Validation

```bash
# Sensor tests
python -m pytest src/tests/test_ui_sensor_override_updates.py -v --tb=short

# Full suite (verify no regressions from docstring edits)
python -m pytest src/tests -q -m "not slow" --tb=short

# Verify no "Implement Test" docstrings remain
grep -rn "Implement Test.*behavior" src/tests/
```

The last grep should return zero results.

## Deliverables

1. `src/tests/test_ui_sensor_override_updates.py` — `_SensorDummyState` extending `DummyState`
2. ~10 test files — docstring fixes (list each file and old → new docstring)

## Checkpoint Summary Format

Report:
- Files modified with line count changes
- Number of docstrings fixed
- Before/after docstring text for each
- Test results: passed/failed count
- `grep` output confirming no "Implement Test" docstrings remain
