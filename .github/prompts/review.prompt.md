---
type: prompt
status: active
updated: 2026-04-07
version: 1.0
tags: [prompt, review]
name: "Domain Review Generator"
description: "Generate a dated, severity-ranked review report for any OPT domain with a prioritized remediation roadmap."
---

Generate a periodic review for the OPT project in the **{{domain}}** domain.

Input:

{{input}}

## Domain reference

Load the documentation and source modules relevant to the requested domain:

| Domain | Docs to load | Key source modules | Validation commands |
|---|---|---|---|
| `architecture` | `docs/architecture.md` | `src/shared_state.py`, `src/physics_thread.py`, `src/ui_manager.py` | `python -m pytest src/tests/ -q` |
| `codebase-quality` | `docs/architecture.md`, `docs/testing.md` | All `src/` modules | `python -m pytest src/tests/ -q` |
| `control-runtime-safety` | `docs/control.md`, `docs/architecture.md` | `src/mpc_controller.py`, `src/pid_controller.py`, `src/force_intent_policy.py`, `src/physics_thread.py` | `python -m pytest src/tests/test_mpc_controller.py src/tests/test_pid_controller.py src/tests/test_controller_lifecycle_mpc_horizon_refresh.py -q` |
| `sensor-realism` | `docs/sensing.md`, `docs/n1-equations.md` | `src/sensor_*.py`, `src/tip_*.py` | `python -m pytest src/tests/test_sensor_presets.py src/tests/test_sensor_physics_models.py src/tests/test_sensor_channel_bounds.py src/tests/test_sensor_sign_inference.py -q` |
| `ui-shared-state` | `docs/architecture.md` | `src/shared_state.py`, `src/ui_manager.py`, `src/dashboard_*.py` | `python -m pytest src/tests/test_shared_state_controller_io.py src/tests/test_dashboard_helpers.py src/tests/test_dashboard_mixin_characterization.py -q` |
| `optimization-validation` | `docs/optimization.md` | `src/optimization_*.py`, `run/architecture/profile_parallel_optimization.py` | `python -m pytest src/tests/test_optimization_runtime_speed_scale.py src/tests/test_optimization_scale_normalization.py src/tests/test_optimization_fitness_components.py src/tests/test_optimization_scenario_sampling.py -q` |
| `runtime-performance` | `docs/architecture.md`, `docs/optimization.md` | `src/physics_thread.py`, `run/architecture/profile_parallel_optimization.py` | `python -m pytest src/tests/test_runtime_sample_queue.py src/tests/test_physics_thread_gripper_mapping.py -q` |

## Execution requirements

1. **Load context.** Read the docs and source modules listed for `{{domain}}` above.
2. **Run validation.** Execute the domain validation commands and record exact pass/fail outcomes.
3. **Audit domain invariants.** Apply domain-specific checks:
   - *architecture* -- dependency cycles, hotspot concentration, orchestration bottlenecks, boundary-leak risks.
   - *codebase-quality* -- regressions, dead code, naming consistency, test coverage gaps.
   - *control-runtime-safety* -- bounded-output guarantees, fallback semantics, controller cadence, reset determinism, scenario synchronization.
   - *sensor-realism* -- family routing correctness, calibration assumptions, saturation limits, fallback behavior.
   - *ui-shared-state* -- lock-safe SharedState access, UI/physics thread boundaries, persistence schema safety, race conditions.
   - *optimization-validation* -- preference schema use, scenario sampling determinism, objective decomposition, normalization risks, parallel runtime metrics (`worker_error_ratio`, `candidate_eval_wall_s_mean`).
   - *runtime-performance* -- throughput by stage, fidelity profile costs, parallel-orchestration overhead, bottleneck share analysis.
4. **Preserve safety contracts.** Do not recommend speed or convenience gains that weaken bounded outputs, fallback clarity, deterministic behavior, or thread safety.
5. **Include profiling artifacts** when relevant (e.g., `run/architecture/profile_parallel_optimization.py` output for optimization or runtime-performance domains).

## Output format

Produce a report file at `docs/reviews/{{domain}}-review-YYYY-MM-DD.md` with these sections:

1. **Scope and methodology** -- domain, date, artifact baseline, commands run.
2. **Findings by severity** -- Critical / High / Medium / Low, each with evidence and affected modules.
3. **Risk matrix** -- rows for realism, determinism, maintainability, safety; columns for likelihood and impact.
4. **Remediation roadmap**
   - P0 (block merge): issues that break invariants or safety contracts.
   - P1 (next sprint): regressions, coverage gaps, or moderate risks.
   - P2 (backlog): cleanup, naming, minor improvements.
5. **Validation outcomes** -- exact test command output and pass/fail summary.
6. **Follow-up actions** -- what to re-check after remediation.
