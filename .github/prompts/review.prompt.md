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
| `architecture` | `docs/design/runtime-architecture.md` | `src/robot_grasp/ui/runtime/shared/state.py`, `src/robot_grasp/ui/runtime/physics/thread.py`, `src/robot_grasp/ui/dashboard/manager.py`, `src/robot_grasp/simulator/contact_analysis.py` | Full suite from `CLAUDE.md > Test Commands` |
| `codebase-quality` | `docs/design/runtime-architecture.md`, `docs/testing/test-organization.md` | All `src/robot_grasp/` modules | Full suite from `CLAUDE.md > Test Commands` |
| `control-runtime-safety` | `docs/design/control-system.md`, `docs/design/runtime-architecture.md` | `src/robot_grasp/robotics/control/mpc.py`, `src/robot_grasp/robotics/control/pid.py`, `src/robot_grasp/robotics/control/force_intent.py`, `src/robot_grasp/ui/runtime/physics/thread.py` | Control/runtime from `CLAUDE.md > Test Commands` |
| `sensor-realism` | `docs/design/sensor-modeling.md`, `docs/reference/n1-equation-sheet.md` | `src/robot_grasp/robotics/sensing/models.py`, `src/robot_grasp/robotics/sensing/factory.py`, `src/robot_grasp/robotics/sensing/presets.py`, `src/robot_grasp/robotics/sensing/sign_inference.py`, `src/robot_grasp/robotics/sensing/xml_injection.py` | Sensor from `CLAUDE.md > Test Commands` |
| `ui-shared-state` | `docs/design/runtime-architecture.md` | `src/robot_grasp/ui/runtime/shared/state.py`, `src/robot_grasp/ui/dashboard/manager.py`, `src/robot_grasp/ui/dashboard/interaction/controls.py` | UI/SharedState from `CLAUDE.md > Test Commands` |
| `optimization-validation` | `docs/design/optimization-engine.md` | `src/robot_grasp/optimization/core/evolution.py`, `src/robot_grasp/optimization/core/engine.py`, `src/robot_grasp/optimization/core/fitness.py`, `src/robot_grasp/optimization/headless_runner.py` | Optimization from `CLAUDE.md > Test Commands` |
| `runtime-performance` | `docs/design/runtime-architecture.md`, `docs/design/optimization-engine.md` | `src/robot_grasp/ui/runtime/physics/thread.py`, `run/architecture/profilers/profile_parallel_optimization.py` | Control/runtime from `CLAUDE.md > Test Commands` |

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
5. **Include profiling artifacts** when relevant (e.g., `run/architecture/profilers/profile_parallel_optimization.py` output for optimization or runtime-performance domains).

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
