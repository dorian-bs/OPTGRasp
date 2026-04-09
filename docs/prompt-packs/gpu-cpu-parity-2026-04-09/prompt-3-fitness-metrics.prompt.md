---
type: prompt
status: active
updated: 2026-04-09
tags: [gpu, fitness, metrics, jax]
depends-on: [prompt-2]
---

# Prompt 3 — Complete Fitness Metrics

> **Read first**: `shared-context.md`, then
> `src/robot_grasp/optimization/core/fitness.py` (full file).

## Objective

Update the GPU evaluator to compute all 7 fitness metrics that the CPU
path computes, and return a metrics dict identical to the CPU contract.

## Current State

GPU computes only 3 metrics in the scan loop:
- `force_errors`: `|target - measured|` ✅
- `overshoots`: `max(|measured| - |target|, 0)` ✅
- `command_efforts`: `|ctrl_out|` ✅

## Missing Metrics

### 1. `ideal_input_gap` — Sensor fidelity gap

`abs(ideal_force - sensed_force)` per step.

**What it measures**: How much the sensor model distorts the force reading
relative to the true MuJoCo sensordata. Penalizes sensor configs that
produce large deviations from ideal.

**Implementation**: In `scan_body`, after sensor step:
```python
ideal_input_gap = jnp.abs(ideal_measured - measured)  # ideal vs sensor output
```
Add `ideal_input_gaps_buf` accumulator of shape `(batch, eval_steps)`.

### 2. `std_abs_error` — Force error stability

Standard deviation of `force_errors` across the evaluation window.

**Implementation**: Compute post-hoc on CPU from the `force_errors` buffer:
```python
std_abs_error = np.std(force_errors_array, axis=1)  # (batch,)
```

### 3. `mean_abs_consecutive_diff` — Noise quality

`mean(abs(diff(force_errors)))` — measures smoothness of the error signal.

**Implementation**: Compute post-hoc on CPU:
```python
diffs = np.abs(np.diff(force_errors_array, axis=1))  # (batch, eval_steps-1)
noise_quality = np.mean(diffs, axis=1)  # (batch,)
```

### 4. `controller_compute_ms` — Controller compute time

On CPU, this is wall time per controller step. On GPU, the controller
runs in a JIT-compiled batch, so per-step timing is meaningless.

**Implementation**: Set to `0.0` for all GPU-evaluated candidates.
The `controller_compute_weight` default is `0.0`, so this doesn't affect
fitness unless explicitly configured.

## Updated Fitness Computation

After `_run_batched_simulation` returns, update `evaluate_batch` to
compute per-candidate fitness using **all 7 metrics**:

```python
from robot_grasp.optimization.core.fitness import compute_fitness_score

force_errors_list = list(results["force_errors"][i])
ideal_gaps_list = list(results["ideal_input_gaps"][i])
overshoots_list = list(results["overshoots"][i])
efforts_list = list(results["command_efforts"][i])
compute_ms_list = [0.0] * len(force_errors_list)

fitness, metrics = compute_fitness_score(
    force_errors_list,
    ideal_gaps_list,
    overshoots_list,
    efforts_list,
    compute_ms_list,
    self._fitness_weights,
)
```

This ensures the exact same `compute_fitness_score` function is used
for both CPU and GPU paths.

## Updated Result Dict

Ensure the per-candidate result dict includes all expected keys:

```python
{
    "candidate": {...},
    "fitness": float,
    "metrics": {
        "mean_abs_error": float,
        "mean_abs_ideal_input_gap": float,
        "mean_overshoot": float,
        "std_abs_error": float,
        "mean_abs_command": float,
        "mean_controller_compute_ms": 0.0,
        "mean_abs_consecutive_diff": float,
        "eval_scenario_id": str,
        "eval_scenario_ids": list[str],
        "eval_wall_s": float,
        "eval_wall_per_sim_s": float,
        "eval_sample_count": int,
        "gpu_batch_size": int,
        "evaluation_backend": "gpu_mjx",
    }
}
```

## Tests

Add to `test_gpu_batch_evaluator.py`:

1. **Metric completeness**: Mock evaluation, verify all 7 metrics present
2. **ideal_input_gap correctness**: Known ideal vs sensed force → verify gap
3. **noise_quality computation**: Known error sequence → verify diff mean
4. **std_abs_error**: Known error sequence → verify std

## Verification

```bash
python -m pytest src/tests/test_gpu_batch_evaluator.py -q
python -m pytest src/tests -q
```
