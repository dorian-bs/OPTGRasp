---
type: doc
status: active
updated: 2026-04-09
tags: [reference, parameters, metrics, profiling]
---

> **Nav:** [Home](../index.md) / [Reference](.)
>
> **Parameter Ranges** | [Troubleshooting](troubleshooting.md) | [N1 Equations](n1-equation-sheet.md) | [Hardman 2025](paper-hardman-2025.md)

# Parameter Ranges

Consolidated reference for tunable parameters across control, optimization, and runtime profiling.

## Controller Parameters

### PID

| Parameter | Typical Range | Notes |
|-----------|--------------|-------|
| `pid_kp` | 0.1–10.0 | Proportional gain |
| `pid_ki` | 0.0–2.0 | Integral gain — high values risk windup |
| `pid_kd` | 0.0–1.0 | Derivative gain |

### MPC

| Parameter | Typical Range | Notes |
|-----------|--------------|-------|
| `mpc_q` | 0.1–100.0 | State tracking weight (log10 scale in UI) |
| `mpc_r` | 0.01–10.0 | Control effort weight (log10 scale in UI) |
| `mpc_lf` | — | Terminal state weight |
| `mpc_ld` | — | Disturbance weight |
| `mpc_horizon` | 5–50 | Prediction steps — higher = slower |

### Output Limits

| Parameter | Typical Range | Notes |
|-----------|--------------|-------|
| `out_limit` | 0.1–5.0 | Maximum scalar output magnitude |
| `max_vel` | 0.01–1.0 | Maximum output change per step |

### Topology

| Parameter | Description |
|-----------|-------------|
| `topology_prox_weight` | Proximal actuator weight |
| `topology_dist_weight` | Distal actuator weight |
| `topology_balance_gain` | Balance between proximal/distal |
| `topology_cross_coupling` | Cross-coupling between fingers |

## Optimization Config Schema

Optimization config JSON must include:

| Field | Type | Description |
|-------|------|-------------|
| `generations` | int | Total generation budget |
| `population_size` | int | Candidates per generation |
| `scenarios` | list[str] | Scenario IDs for evaluation |
| `fitness_weights` | dict | Component weight overrides |
| `controller_type` | str | `"pid"` or `"mpc"` |

### Convergence Detection Defaults

| Parameter | Default | Description |
|-----------|---------|-------------|
| `fitness_tolerance` | `1e-4` | Minimum absolute fitness delta to count as progress |
| `patience` | `5` | Consecutive stagnant generations required |
| `max_condition_number` | `1e6` | Covariance condition number ceiling |
| `min_generations` | `10` | Minimum generations before eligibility |

### Cross-Validation Defaults

| Parameter | Default | Description |
|-----------|---------|-------------|
| `val_ratio` | `0.2` | Fraction of scenarios reserved for validation |
| `gap_warning_threshold` | `0.2` | Generalization gap above which a warning is emitted |

## Profiling Metrics Glossary

### Controller/Stepping Diagnostics

| Metric | Meaning |
|--------|---------|
| `controller_update_stride` | MuJoCo steps between controller updates |
| `controller_effective_rate_hz` | Actual controller frequency |
| `controller_last_dt_s` | Wall time of last controller update |
| `mujoco_sim_dt_s` | MuJoCo timestep |
| `mujoco_control_steps_per_batch` | Steps per physics batch |
| `mujoco_batch_dt_s` | Sim time per batch |
| `mujoco_batches_per_wall_second_est` | Throughput estimate |

### Runtime Performance

| Metric | Meaning |
|--------|---------|
| `runtime_perf_compute_utilization_pct` | Fraction of loop spent computing |
| `runtime_perf_sleep_share_pct` | Fraction of loop sleeping |
| `runtime_perf_top_stage` | Hottest compute stage |
| `runtime_perf_top_stage_share_pct` | Hottest stage fraction |

## See Also

> See [Control System](../design/control-system.md) for controller design context.
> See [Optimization Engine](../design/optimization-engine.md) for optimization config details.
> See [Tuning Controllers](../guides/tuning-controllers.md) for step-by-step tuning workflow.
