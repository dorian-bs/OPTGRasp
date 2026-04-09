---
type: prompt
status: active
updated: 2026-04-09
tags: [gpu, scenario, jax, trajectory]
depends-on: []
---

# Prompt 2 — Scenario Trajectory Replay in JAX

> **Read first**: `shared-context.md`, then
> `src/robot_grasp/config/scenarios/loader.py` and
> `src/robot_grasp/ui/dashboard/analysis/orchestration.py:1124-1257`.

## Objective

Create `src/robot_grasp/optimization/gpu/scenario_jax.py` that pre-computes
target force timeseries from scenario definitions and enables time-varying
target force in the GPU simulation loop.

## What to Implement

### 1. Pre-Interpolation on CPU

```python
def precompute_target_force_trajectory(
    scenario_id: str,
    total_steps: int,
    sim_dt: float,
) -> np.ndarray:
    """Load scenario and interpolate target forces at each sim step.

    Args:
        scenario_id: Scenario ID to load from registry.
        total_steps: Number of simulation steps.
        sim_dt: Timestep in seconds.

    Returns:
        (total_steps,) float32 array of target forces per step.
    """
```

Logic:
1. Load `ScenarioDefinition` from scenario registry
2. Extract `target_force_times` and `target_force_values`
3. Generate time array: `times = np.arange(total_steps) * sim_dt`
4. Interpolate: `np.interp(times, target_force_times, target_force_values)`
5. Return as float32 array

If scenario has no force targets, return constant array of the evaluator's
default `target_force`.

### 2. Multi-Scenario Support

```python
def precompute_multi_scenario_trajectories(
    scenario_ids: list[str],
    total_steps: int,
    sim_dt: float,
    default_target_force: float,
) -> list[np.ndarray]:
    """Pre-compute trajectories for multiple scenarios."""
```

### 3. Evaluator Integration

Modify `GpuBatchEvaluator.__init__` to accept `scenario_pool: list[str]`
and pre-compute trajectories at init time (before JIT).

Modify `_run_batched_simulation` to:
- Accept a `target_force_trajectory: jnp.ndarray` of shape `(total_steps,)`
- In `scan_body`: index `target_forces_step = trajectory[step_idx]` instead of
  using a fixed `target_forces` array
- Broadcast per-step target to batch: `target_forces_batch = jnp.broadcast_to(target_forces_step, (batch_size,))`

### 4. Multi-Scenario Evaluation Loop

Modify `evaluate_batch` to:
1. Loop over scenario trajectories (on CPU, outside JIT)
2. For each scenario: run `_run_batched_simulation` with that trajectory
3. Concatenate metrics across scenarios
4. Compute aggregate fitness from combined metrics

This mirrors the CPU behavior where each candidate is evaluated across
all scenarios in the pool.

## Key Detail: Scenario Loading

The scenario registry is in `robot_grasp.config.scenarios`. Use:
```python
from robot_grasp.config.scenarios import get_scenario_definition
scenario = get_scenario_definition(scenario_id)
# scenario.target_force_times: np.ndarray | None
# scenario.target_force_values: np.ndarray | None
```

If `get_scenario_definition` is not available, fall back to loading from
JSON files in `data/scenarios/`.

## Tests

Create `src/tests/test_gpu_scenario_replay.py` with:

1. **Trajectory interpolation**: Load a known scenario, verify interpolated
   values match `np.interp` reference
2. **Constant fallback**: Scenario without force targets produces constant array
3. **Multi-scenario**: Verify aggregation across 2+ scenarios
4. **Step alignment**: Verify trajectory length matches total_steps exactly

## Verification

```bash
python -m pytest src/tests/test_gpu_scenario_replay.py -q
python -m pytest src/tests/test_gpu_batch_evaluator.py -q
python -m pytest src/tests -q
```
