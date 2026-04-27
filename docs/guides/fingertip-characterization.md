---
type: guide
status: active
updated: 2026-04-27
tags: [scenarios, sensor, characterization, position-control, open-loop]
---

# Fingertip Characterization with Open-Loop Position Scenarios

The `position_triangular` and `position_smoothstep` scenarios drive the finger
joints through a fixed, repeatable trajectory **without** the
`ForceIntentPolicy` → PID/MPC → topology mapping chain. They exist so a single
fingertip sensor model (`ideal`, `P1`, `N1`, `A2`) can be characterised in
isolation: the same joint motion is reproduced run-to-run, and any difference
in the recorded force comes from the sensor model alone.

## When to use

- Comparing fingertip sensor families on identical inputs.
- Tuning sensor presets in `data/control_profiles/sensor_presets/` against a
  known indentation profile.
- Reproducing a published indentation curve (linear ramp or smoothstep) without
  controller-induced overshoot or chatter.

## What the bypass does

When the active scenario has `kind == "position_trajectory"`, the physics
thread forces:

- `control_mode = "Position"` (UI consistency)
- `controller_override_active = False` (skips Position-mode XML overrides,
  gripper topology mapping, force-target sync, and the PID/MPC compute step)

The scenario player writes joint commands directly into `data.ctrl`. No force
target is generated; the controller does not touch the action vector.

## Trajectory shapes

Both scenarios apply the same waveform symmetrically to `left_j1`, `left_j2`
and (negated) `right_j1`, `right_j2`. The lift joint stays at 0 rad. JSON
keyframes encode shape only — values in `[-1, 1]`, times in `[0, 1]`. At
runtime the player rescales them by:

- `max_displacement_deg * π / 180` (peak amplitude in radians)
- `duration_s` (full cycle wall time)

| Scenario | Profile | Peak time |
|---|---|---|
| `position_triangular` | linear ramp 0 → max → 0 | `duration / 2` |
| `position_smoothstep` | cubic ease-in/out, `s = 3τ² − 2τ³` | `duration / 2` |

## UI controls

Selecting a position scenario in the dashboard exposes a "max displacement
(deg)" input alongside the existing duration ("end time") field. Force-target
scenarios continue to expose the "max force (N)" field.

Default ranges (see `src/robot_grasp/ui/runtime/shared/constants.py`):

- `max_displacement_deg`: 0 – 90°, default 30°
- `duration_s`: same range as other scenarios

## Optimization

Position scenarios are excluded from the optimization scenario pool —
`OptimizationOrchestrationMixin._selected_scenario_ids` filters out
`kind == "position_trajectory"` and the optimisation panel hides their
checkboxes. Fitness terms assume a force target is present, which these
scenarios deliberately do not provide.

## Reference

- Scenario JSON: `data/scenarios/position_triangular.json`,
  `data/scenarios/position_smoothstep.json`
- Player: `src/robot_grasp/config/scenarios/runtime.py`
- Bypass: `src/robot_grasp/ui/runtime/physics/thread.py::_control_snapshot`
- Pool filter: `src/robot_grasp/ui/dashboard/analysis/orchestration.py::_selected_scenario_ids`
