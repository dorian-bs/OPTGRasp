---
type: prompt
status: active
updated: 2026-04-07
tags: [prompt, refactor, sensors, dead-code]
decision: 1B
---

# Prompt 1B — Merge Identical Sensor Classes + Remove Dead Functions

## Prompt Text

You are executing LLM debt refactor batch 1B.

Objective:
- Merge `PassiveMechanicalSensor` into `IdealSensor` (they are byte-for-byte
  identical implementations).
- Remove three confirmed-dead functions with zero callers.
- Update all references.

Mandatory context:
- Read `docs/reference/20_programs/llm-debt-manual-refactor-pack-2026-04-07/shared-context.md` first.
- Read `src/robot_grasp/robotics/sensing/models.py` fully.
- Read `src/robot_grasp/robotics/sensing/factory.py` fully.
- Read `src/robot_grasp/robotics/control/force_intent.py` lines 300-325.
- Read `src/robot_grasp/simulator/pinch_task.py` lines 920-945.

Primary scope:
- `src/robot_grasp/robotics/sensing/models.py` (MODIFY)
- `src/robot_grasp/robotics/sensing/factory.py` (MODIFY)
- `src/robot_grasp/robotics/control/force_intent.py` (MODIFY)
- `src/robot_grasp/simulator/pinch_task.py` (MODIFY)
- `src/tests/test_sensor_physics_models.py` (MODIFY if needed)

## Problem Analysis

### Identical sensor classes

`IdealSensor` (line 44) and `PassiveMechanicalSensor` (line 85) in `models.py`
are functionally identical. Same `__init__`, `_clip_force`, `read`, `infer_force`.
The only difference is the class name and docstring.

The factory routes `P1` models to `PassiveMechanicalSensor`. After merging, it
should route to `IdealSensor` instead, or use an alias:

```python
PassiveMechanicalSensor = IdealSensor  # backward-compat alias
```

### Dead functions (zero callers confirmed via grep)

| Function | File | Line |
|---|---|---|
| `low_force_velocity_limit` | `control/force_intent.py` | 308 |
| `should_damp_observer` | `control/force_intent.py` | 315 |
| `set_sensor_context` | `simulator/pinch_task.py` | 926 |

## Implementation Plan

### Step 1: Merge sensor classes

In `models.py`:
1. Keep `IdealSensor` as the single implementation.
2. Update its docstring to cover both use cases:
   ```python
   """Passthrough force sensor (ideal baseline and passive P1 family).
   Reading and inference are identity operations in force units,
   optionally clipped to [min_force_n, max_force_n] when saturate_limits is True.
   """
   ```
3. Delete the `PassiveMechanicalSensor` class body (lines 85-126).
4. Add an alias for backward compatibility in imports:
   ```python
   PassiveMechanicalSensor = IdealSensor
   ```

### Step 2: Update factory routing

In `factory.py`, find where `PassiveMechanicalSensor` is instantiated for P1
models and change it to `IdealSensor`. The import of `PassiveMechanicalSensor`
from `models` can be removed.

### Step 3: Update test imports

In `test_sensor_physics_models.py`, the test `test_factory_routes_passive_p1`
asserts `assertIsInstance(sensor, PassiveMechanicalSensor)`. Since
`PassiveMechanicalSensor = IdealSensor`, this assertion will still pass.
No test change needed unless the import was of the class directly.

### Step 4: Delete dead functions

1. In `force_intent.py`, delete `low_force_velocity_limit` (lines 308-313)
   and `should_damp_observer` (lines 315-321).
2. In `pinch_task.py`, delete `set_sensor_context` (lines 926-940+).

### Step 5: Verify no callers

Run a grep for each function name to confirm no remaining references outside
this file and the audit report.

## Validation

```bash
python -m pytest \
  src/tests/test_sensor_physics_models.py \
  src/tests/test_ui_sensor_override_updates.py \
  src/tests/test_mpc_controller.py \
  src/tests/test_pid_controller.py -q
```

Import smoke:
```bash
python -c "from robot_grasp.robotics.sensing.models import IdealSensor, PassiveMechanicalSensor; assert PassiveMechanicalSensor is IdealSensor"
```

## Deliverables

1. `src/robot_grasp/robotics/sensing/models.py` — merged class + alias
2. `src/robot_grasp/robotics/sensing/factory.py` — updated routing
3. `src/robot_grasp/robotics/control/force_intent.py` — 2 dead functions removed
4. `src/robot_grasp/simulator/pinch_task.py` — 1 dead function removed

## Checkpoint Summary Format

Report:
- Files modified with line counts (before/after).
- Test results (pass/fail counts).
- Confirm zero remaining references to deleted functions.
