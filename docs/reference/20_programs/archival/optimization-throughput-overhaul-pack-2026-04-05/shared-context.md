---
type: reference
status: active
updated: 2026-04-05
tags: [llm, workflow, optimization, throughput, performance, context]
---

# Shared Context For Optimization Throughput Overhaul Batches

Use this context block in every standalone batch window.

## Mandatory Reads Before Editing

1. AGENTS.md
2. .github/copilot-instructions.md
3. .github/instructions/python-documentation-convention.instructions.md
4. docs/reference/60_code-map/module-intent-registry.json
5. docs/reference/60_code-map/app-development-code-map.md
6. docs/simulator-usage/simulator-architecture.md
7. docs/simulator-usage/optimization-and-validation.md
8. docs/simulator-usage/control-modeling.md

## Mandatory Repo Memory Reads

Read these memory files before editing:

- /memories/repo/optimization_throughput_audit_2026_04_05.md (this program's audit findings)
- /memories/repo/parallel_optimization_audit_2026_04_05.md (prior parallel audit)
- /memories/repo/runtime_fidelity_profile_scheduler_2026_04_03.md (fidelity profiles)

## Primary Source Files

### Controller Hot Path
- `src/robot_grasp/robotics/control/mpc.py` — CasADi/IPOPT MPC solver (target for QP replacement)
- `src/robot_grasp/robotics/control/pid.py` — PID controller (lightweight, not a bottleneck)
- `src/robot_grasp/robotics/control/force_intent.py` — Phase detection and intent policy
- `src/robot_grasp/robotics/control/defaults.py` — Controller default constants

### Physics Runtime Hot Path
- `src/robot_grasp/ui/runtime/physics/thread.py` — PhysicsThread main loop and timing
- `src/robot_grasp/ui/runtime/physics/mixins/loop.py` — Rendering, perf recording, sleep/pacing
- `src/robot_grasp/ui/runtime/physics/mixins/bootstrap.py` — Environment init/reset
- `src/robot_grasp/ui/runtime/physics/mixins/env.py` — XML build, sensor setup, reset helpers
- `src/robot_grasp/ui/runtime/physics/mixins/sensor.py` — Force observation, noise, aggregation
- `src/robot_grasp/ui/runtime/physics/mixins/control_lifecycle.py` — Controller sync/init
- `src/robot_grasp/ui/runtime/physics/mixins/actuation.py` — Action build, gripper commands
- `src/robot_grasp/ui/runtime/physics/sensor_config.py` — Active sensor config assembly

### Simulator
- `src/robot_grasp/simulator/pinch_task.py` — PinchTaskEnv: step, reset, observations, contact scan

### Optimization Orchestration
- `src/robot_grasp/ui/dashboard/analysis/optimization.py` — UIOptimizationMixin (~4800 lines)
- `src/robot_grasp/optimization/headless_runner.py` — Headless CLI harness
- `src/robot_grasp/optimization/core/evolution.py` — Evolution spec, gene helpers

### XML / Config
- `src/robot_grasp/config/xml/builder.py` — build_active_xml (XML filter + inject)
- `src/robot_grasp/config/xml/tip_injection.py` — Tip block injection
- `src/robot_grasp/robotics/sensing/factory.py` — build_sensor_processor
- `src/robot_grasp/ui/runtime/shared/state.py` — SharedState with lock
- `src/robot_grasp/ui/runtime/shared/defaults.py` — All default constants

## Architecture Summary

### Physics Thread Loop (Hot Path Per Tick)

```
1. _loop_state_snapshot()              ← lock
2. _apply_pending_reset()
3. _maybe_refresh_controller()
4. _sync_scenario_runtime_state()      ← lock
5. _refresh_control_batch_steps()
6. For batch_idx in sim_batches:
   a. _sync_target_force_from_scenario() ← lock
   b. _next_control_batch_timing()
   c. _collect_force_observation_bundle() ← lock + O(ncon) contact scan
   d. _advance_controller_with_sim_time() ← lock + IPOPT solve
   e. _build_action_and_offsets()
   f. _step_env_action(action, nstep)     ← mj_step (CPU bound)
   g. _append_plot_and_debug() [throttled] ← lock
7. capture_frame() [throttled to FPS cap]
8. idle sleep + optimization pacing sleep
```

### MPC Solver Structure
- CasADi `Opti` symbolic graph built in `RobustGraspMPC.__init__`
- Problem: min Q*(F_pred - f_ref)² + R*(dU - d_u_s)² subject to linear dynamics,
  box constraints on dU and U, minimum force constraints
- Solver: IPOPT interior-point (`max_iter=100, tol=1e-3, acceptable_tol=1e-2`)
- Called via `self.opti.solve()` every controller update tick
- Fallback: proportional error feedback when solver fails

### Candidate Evaluation
- Evaluation thread sets candidate params on SharedState
- Physics thread detects reset_flag, rebuilds XML/env/sensors/controllers
- Evaluation thread polls SharedState for simulation progress (sleep-based loop)
- Metrics collected: force_errors, ideal_input_gaps, overshoots, command_efforts
- Fitness: weighted sum of mean errors, converted to negative for maximization

### Key Constants
- Default controller rate: 50 Hz
- Default sim_dt: 0.002s (model.opt.timestep)
- Default control_steps: round(controller_period / sim_dt) = 10
- Default post_reset_warmup_s: 0.08s
- Default speed scale range: [0.25, 15.0]
- Default optimization fidelity profiles: faithful, balanced, throughput

## Performance Baseline (From 2026-04-03 Profiling)

Post-MPC-stride-refactor at x15 speed scale:
- `controller_advance`: 36.1% of loop
- `env_step`: 5.7% of loop
- `observe`: 3.7% of loop
- `telemetry_publish`: 4.2% of loop
- `sleep+pacing`: ~45% of loop
- Effective throughput: 18.04 sim_s/wall_s at x15

## Global Guardrails

1. Preserve physical plausibility — same controller outputs for same inputs.
2. Keep force-control outputs bounded with explicit fallback semantics.
3. Preserve deterministic behavior under fixed seed and fixed scenario.
4. Preserve lock-safe SharedState access (even if reducing lock frequency).
5. Use structured runtime logging for diagnostic events.
6. Do not reduce sensor model fidelity unless it is behind an explicit opt-in profile.
7. Do not break the existing control lifecycle (init → sync → advance → reset).

## Intentional Behavior Change Policy

Intentional behavior changes are allowed when all conditions hold:
1. Change is explicitly labeled as intentional.
2. Rationale aligns with throughput or efficiency without reducing realism.
3. Impact and risk are documented.
4. Focused tests for touched behavior are run and reported.

## Validation Command Sets

Controller/physics safety:
```bash
python -m pytest \
  src/tests/test_mpc_controller.py \
  src/tests/test_pid_controller.py \
  src/tests/test_controller_lifecycle_mpc_horizon_refresh.py \
  src/tests/test_runtime_sample_queue.py -q
```

Optimization correctness:
```bash
python -m pytest \
  src/tests/test_optimization_runtime_speed_scale.py \
  src/tests/test_optimization_fitness_components.py \
  src/tests/test_optimization_evolution_moving_average.py \
  src/tests/test_optimization_evolution_plot_data.py \
  src/tests/test_optimization_parallel_worker_runtime.py \
  src/tests/test_optimization_family_selector.py \
  src/tests/test_optimization_scenario_sampling.py -q
```

UI/shared-state:
```bash
python -m pytest \
  src/tests/test_shared_state_controller_io.py \
  src/tests/test_dashboard_helpers.py \
  src/tests/test_dashboard_mixin_characterization.py -q
```

Runtime profiling:
```bash
python run/architecture/profile_runtime_pipeline.py \
  --controller-type MPC \
  --controller-rate-hz 50 \
  --fidelity-profile faithful \
  --scales 1,2,4,8,12,15 \
  --warmup-wall-s 0.8 \
  --sample-wall-s 2.2 \
  --poll-s 0.05
```

## Batch Execution Rules

1. Execute one prompt file per batch.
2. Read shared context first.
3. Read the audit memory and any prompt-specific memory references.
4. Implement smallest coherent change set.
5. Run the validation commands listed in the prompt's exit criteria.
6. Report: what changed, why it is safe, tests run, residual risks.
