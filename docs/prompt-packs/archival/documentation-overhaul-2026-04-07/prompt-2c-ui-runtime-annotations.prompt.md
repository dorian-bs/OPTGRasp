---
type: prompt
status: active
updated: 2026-04-07
tags: [prompt, documentation, ui-runtime, physics-thread, shared-state, mixins]
decision: 2C
---

# Prompt 2C — UI Runtime + Helpers + Manager Annotations

## Prompt Text

You are executing documentation overhaul batch 2C.

Prerequisite: Phase 1 must be complete.

Objective:
- Bring all UI runtime files (physics thread, mixins, SharedState) and dashboard helper/manager files to full compliance.
- Replace "Implement X behavior" mixin class docstrings.
- Add type annotations to physics mixin methods.

Mandatory context:
- Read `docs/prompt-packs/documentation-overhaul-2026-04-07/shared-context.md` first.
- Read `CLAUDE.md` fully.
- Read `docs/ui.md` for SharedState, physics thread, mixin architecture.

Primary scope (18 files):

**Physics thread + mixins:**
- `src/robot_grasp/ui/runtime/physics/thread.py` (MODIFY — improve method docstring coverage)
- `src/robot_grasp/ui/runtime/physics/sensor_config.py` (MINOR MODIFY — replace minimal docstrings)
- `src/robot_grasp/ui/runtime/physics/mixins/bootstrap.py` (MODIFY — replace class docstring)
- `src/robot_grasp/ui/runtime/physics/mixins/sensor.py` (MODIFY — add method docstrings)
- `src/robot_grasp/ui/runtime/physics/mixins/actuation.py` (MODIFY — replace 2 "Execute X" docstrings, add method docstrings)
- `src/robot_grasp/ui/runtime/physics/mixins/loop.py` (MINOR MODIFY — mostly compliant)
- `src/robot_grasp/ui/runtime/physics/mixins/control_lifecycle.py` (MODIFY — replace class docstring)
- `src/robot_grasp/ui/runtime/physics/mixins/env.py` (MINOR MODIFY)
- `src/robot_grasp/ui/runtime/physics/protocols.py` (VERIFY — already exemplary)

**Shared runtime:**
- `src/robot_grasp/ui/runtime/shared/state.py` (MODIFY — improve method docstring coverage in 1785 lines)
- `src/robot_grasp/ui/runtime/shared/persistence.py` (VERIFY — already good)
- `src/robot_grasp/ui/runtime/shared/defaults.py` (VERIFY — already good)
- `src/robot_grasp/ui/runtime/shared/constants.py` (VERIFY — already good)
- `src/robot_grasp/ui/runtime/shared/camera.py` (VERIFY — already compliant)

**Dashboard helpers + manager:**
- `src/robot_grasp/ui/dashboard/manager.py` (MODIFY — add `__init__` docstring)
- `src/robot_grasp/ui/dashboard/protocols.py` (VERIFY — already exemplary)
- `src/robot_grasp/ui/dashboard/helpers/*.py` (VERIFY — already good)

**App entry:**
- `src/robot_grasp/ui/runtime/app.py` (VERIFY)

## Detailed Task List

### Physics Mixin Class Docstrings
Replace all "Implement X behavior" patterns:

| File | Current | New |
|------|---------|-----|
| `bootstrap.py` | "Implement PhysicsThreadBootstrapMixin behavior." | "Initialize MuJoCo environment, controllers, and sensor processors for the physics thread." |
| `sensor.py` | Generic | "Process sensor readings and manage sensor model state within the physics loop." |
| `actuation.py` | Generic | "Compute actuator commands from controller outputs and distribute to MuJoCo ctrl array." |
| `control_lifecycle.py` | Generic | "Manage controller creation, parameter synchronization, and type switching." |

### Physics Mixin Method Docstrings
For each mixin file:
1. Add docstrings to all undocumented public and protected methods.
2. Add `-> None` return types to void methods.
3. Add parameter type annotations where non-obvious.

### actuation.py Module Functions
Replace "Execute X" docstrings on `normalize_pair` and `distribute_side_command`
with meaningful descriptions.

### state.py (SharedState)
At 1785 lines, this is a critical file. Focus on:
1. Ensure all public methods have docstrings.
2. Add return types to all methods.
3. The `_FIELD_REGISTRY` ownership annotations are valuable — preserve them.
4. Add docstrings to undocumented property accessors.

### manager.py
Add `__init__` docstring documenting the mixin initialization sequence and key
instance attributes.

## Validation

```bash
python -m pytest src/tests/test_shared_state_controller_io.py src/tests/test_dashboard_helpers.py src/tests/test_runtime_sample_queue.py -q
```

## Deliverables

1. 18 files verified or brought to compliance.
2. All physics mixin class docstrings replaced with meaningful descriptions.
3. SharedState methods fully documented.
4. Manager `__init__` documented.

## Checkpoint Summary Format

Report: files modified, placeholders replaced, type annotations added, module docstrings
refreshed, test results, bugs noticed (do not fix), deviations from plan.
