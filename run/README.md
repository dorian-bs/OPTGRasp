---
type: doc
status: active
updated: 2026-05-03
tags: [run, entry-points, navigation]
---

# `run/` — Executable Entry Points

This directory contains all executable scripts. The library lives under
`src/robot_grasp/`; nothing in `run/` is imported by the package.

## Primary entry points

| Script | Purpose |
|---|---|
| `testing_ui/run_ui.py` | Launch the interactive DearPyGui dashboard. |
| `optimization/run_headless_optimization.py` | Headless CMA-ES optimization batch runner. |

## Model validation

| Script | Purpose |
|---|---|
| `model_validation/compare_force_response.py` | Compare simulated vs experimental sensor force response. |
| `model_validation/indentation_sim.py` | Drive the indentation MuJoCo scene for sensor characterisation. |
| `model_validation/train_a2_surrogate.py` | Train the A2 MLP surrogate from indentation data. |
| `model_validation/experimental_data.py` | Helpers for loading experimental rigs' CSV data. |

> **Known duplication**: `model_validation/` contains both top-level scripts and a
> nested `model_validation/force_response/` package with identical filenames
> (`compare_force_response.py`, `experimental_data.py`, `indentation_sim.py`).
> Prefer the top-level `run/model_validation/*.py` commands for repo-root usage
> and user-facing documentation. The nested `force_response/` copies are older
> standalone surfaces with their own import bootstrapping and are not the
> primary entry points referenced by the README or docs.

## Architecture / profiling (developer tooling)

These scripts are ad-hoc developer tools; not part of CI. Run them when
investigating performance regressions or producing architectural reports.

| Script | Purpose |
|---|---|
| `architecture/profilers/profile_unified.py` | Unified end-to-end profiling sweep. |
| `architecture/profilers/profile_max_timescale.py` | Find the maximum sustainable physics timescale. |
| `architecture/profilers/profile_mpc_rate_horizon_speed.py` | MPC rate × horizon × speed sweep. |
| `architecture/profilers/profile_batch_cpu_report.py` | CPU batch-evaluation profiling. |
| `architecture/profilers/profile_parallel_optimization.py` | Parallel-pool optimisation profiling. |
| `architecture/profilers/micro_profile_mpc.py` | Micro-benchmark of the MPC inner loop. |
| `architecture/profilers/micro_profile_observe.py` | Micro-benchmark of the observer step. |
| `architecture/codebase_analysis/analyze_codebase_graph.py` | Build module dependency graph. |
| `architecture/codebase_analysis/export_obsidian_module_map.py` | Export module map for Obsidian. |
| `architecture/_internal/*` | Helpers consumed by the profilers above; not run directly. |

## Conventions

- Scripts use `python -m run.<package>.<module>` invocation when they need to
  import from `robot_grasp`. Activate `.venv/` first.
- Scripts must use `log_event()` from `robot_grasp.config.runtime_logging` —
  no `print()`.
- Scripts under `architecture/` and `model_validation/` are **not** part of
  the test suite and may grow stale; check with the team before relying on
  their output for production decisions.
- See `docs/index.md` and `docs/guides/force-response-validation.md` for the
  canonical documentation routes into these scripts.
