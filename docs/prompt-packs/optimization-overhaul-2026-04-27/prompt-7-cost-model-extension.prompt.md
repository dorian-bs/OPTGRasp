---
type: prompt
status: active
updated: 2026-04-27
tags: [optimization, cost, manufacturing, bom]
depends-on: []
---

# Prompt 7 -- Cost Model Extension + BOM Exporter

> **Read first:** `shared-context.md`, audit section 2.5,
> `src/robot_grasp/robotics/sensing/costs.py`,
> `src/robot_grasp/optimization/core/fitness.py` (`compute_fitness_score`,
> `candidate_manufacturing_cost`).

## Objective

Expand the cost model beyond sensor + noise to cover actuator class and
controller-compute cost, and add a Bill-of-Materials exporter that turns a
selected candidate into a structured parts list.

## Spec

1. **Actuator cost.** Add `ACTUATOR_CLASS_COST_USD` table in
   `robotics/sensing/costs.py` (or a sibling `actuators/costs.py`).
   Classes: `low_torque_dc` (40), `mid_torque_bldc` (180),
   `precision_bldc` (450), `harmonic_drive` (1200). Wire into
   `manufacturing_cost(...)` as a third additive term keyed off a new
   candidate field `actuator_class`. Default `mid_torque_bldc`.
2. **Controller-compute cost.** A separate weighted term, NOT folded into
   manufacturing_cost: `controller_hardware_cost_usd` is a function of
   `mean_controller_compute_ms`. Step function:
   - <0.5ms -> $25 (Cortex-M)
   - 0.5-2.0ms -> $80 (Cortex-A)
   - 2.0-10ms -> $250 (small SoM)
   - >10ms -> $600 (industrial PC)
   Add a corresponding fitness weight
   `optimization_fitness_controller_hardware_cost_weight` (default 0.0).
3. **BOM exporter.** New module `optimization/exporters/bom.py`:
   - `candidate_to_bom(candidate, metrics)` returns a structured dict
     with sections: `sensor`, `actuator`, `noise_quality`, `controller`,
     each with `name`, `cost_usd`, and `notes`.
   - Add a JSON export button in the optimisation tab that calls it for
     the currently selected result.
4. **Persistence.** Save the BOM into the result payload alongside the
   metrics, so re-loading a result shows the parts list.

## Files

- `src/robot_grasp/robotics/sensing/costs.py` (or split actuator costs to
  a sibling) -- add tables.
- `src/robot_grasp/optimization/core/fitness.py` -- new weight + cost
  term wiring.
- `src/robot_grasp/optimization/exporters/bom.py` (new).
- `src/robot_grasp/optimization/core/defaults.py` -- new weight constants.
- `src/robot_grasp/ui/runtime/shared/state.py` + `defaults.py` --
  weight + actuator_class fields.
- `src/robot_grasp/ui/dashboard/analysis/optimization.py` -- export
  button handler.
- `src/robot_grasp/ui/dashboard/interaction/layout.py` -- weight slider +
  actuator class dropdown + export button.

## Tests

- `src/tests/test_actuator_cost_lookup.py`.
- `src/tests/test_controller_hardware_cost_step.py`.
- `src/tests/test_bom_exporter_roundtrip.py`.

## Verification

```bash
PYTHONPATH=src python -m pytest src/tests/test_actuator_cost_lookup.py \
    src/tests/test_controller_hardware_cost_step.py \
    src/tests/test_bom_exporter_roundtrip.py -q
PYTHONPATH=src python -m pytest src/tests -k "optim or cost or fitness or persistence" -q
```

## Out of scope

- A live cost dashboard.
- Sourcing real-supplier price feeds.
