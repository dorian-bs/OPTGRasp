---
type: doc
status: active
updated: 2026-05-24
tags: [reference, parameters, metrics, profiling, optimization]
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

## Optimization Runtime and Evolution

The headless runner consumes optimization-tab export fields, not a small custom
schema. The most important numeric defaults and bounds are:

| Parameter | Default | Typical Bound or Limit | Notes |
|-----------|---------|------------------------|-------|
| `optimization_pop_size` | `16` | `2` to `128` | Population size per generation |
| `optimization_parallel_workers` | `8` | `>= 1` | Worker count for parallel evaluation |
| `optimization_generations` | `40` | `1` to `200` | Total generation budget |
| `optimization_eval_duration_s` | `2.0` | `0.25` to `15.0` | Per-candidate rollout duration |
| `optimization_runtime_speed_scale` | `1.0` | `0.25` to `22.0` | Physics/runtime acceleration multiplier |
| `optimization_mutation_std_ratio` | `0.15` | `0.0` to `1.0` | Legacy GA mutation scale |
| `optimization_elite_count` | `2` | `>= 1` | Elite carry-over count |
| `optimization_seed` | `0` | integer | Deterministic seed for candidate generation |
| `optimization_cma_step_scale` | `1.0` | `0.05` to `3.0` | CMA-ES global step size |
| `optimization_cma_mean_lr` | `0.65` | `0.05` to `1.0` | CMA-ES mean learning rate |
| `optimization_cma_cov_lr` | `0.10` | `0.01` to `1.0` | CMA-ES covariance learning rate |
| `optimization_cma_elite_frac` | `0.45` | `0.05` to `0.9` | Fraction of elites used in CMA updates |
| `optimization_cma_cov_reg` | `1e-5` | `1e-8` to `1e-2` | Covariance regularization floor |
| `optimization_cma_category_mutation_prob` | `0.3` | `0.0` to `1.0` | Mutation probability for categorical genes |

### Optimization Export Field Groups

| Field Group | Representative Keys | Meaning |
|-------|------|-------------|
| Search targets | `optimization_sensor_groups_text`, `optimization_sensor_families_text`, `optimization_scenarios_text` | Which fingertips, sensor families, and scenarios are in scope |
| Controller search | `optimization_controller_genes_text`, `optimization_controller_types_text`, `optimization_input_filter_methods_text` | Which controller genes and filter methods can evolve |
| Material search | `optimization_coevolve_material`, `optimization_material_mode`, `optimization_material_range_scope`, `optimization_material_family_ranges_json`, `optimization_material_presets_text`, `optimization_material_fixed_*` | Whether material properties are evolved with shared or per-family tip-material ranges |
| Sensor noise and cost | `optimization_noise_quality_preset`, `optimization_noise_quality_presets_text`, `optimization_coevolve_noise_quality_preset` | Noise-quality search surface tied to the manufacturing-cost term |
| Runtime realism | `optimization_sensor_model_strict_mode`, `optimization_use_noisy_measurement` | Controls realism and fallback behavior during evaluation |
| Objective weights | `optimization_fitness_*`, `optimization_fitness_warmup_skip_s` | Scoring trade-offs used by `compute_fitness_score()` |

Headless optimization requires `optimization_sensor_model_strict_mode=true`.
The runner rejects configs that would silently fall back to idealized sensor
behavior.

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
> See [Manufacturing Cost Model](manufacturing-cost-model.md) for the cost-term inputs and preset values.
> See [Tuning Controllers](../guides/tuning-controllers.md) for step-by-step tuning workflow.
