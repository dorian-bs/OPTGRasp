---
type: shared-context
status: active
created: 2026-04-06
tags: [performance, cprofile, hot-loop, runtime, context]
---

# Shared Context — Runtime Hot-Loop Optimization Pack

Read this before executing any prompt in this pack.

## Mandatory Pre-Reads

1. `AGENTS.md` — repository execution contract
2. `.github/copilot-instructions.md` — editing rules
3. `.github/instructions/python-documentation-convention.instructions.md` — docstring style
4. `docs/reference/60_code-map/module-intent-registry.json` — touched module guardrails
5. `/memories/repo/runtime_hotloop_cprofile_audit_2026_04_06.md` — audit findings with line refs

## Profiling Evidence

All profiling artifacts are in `data/plots/performance_profile/`:
- `cprofile_stats.txt` — top 50 functions by cumulative time
- `stage_timings.json` — 119 per-stage snapshots with mean/std/share
- `flamegraph.svg` — interactive flame graph
- `flamegraph_folded.txt` — folded stacks for external tools
- `pyinstrument_calltree.html` — statistical call tree

## Source Files (Read Before Editing)

### Primary Targets (will be edited)

| File | Lines | Role | Hotspots |
|------|-------|------|----------|
| `src/robot_grasp/ui/runtime/physics/mixins/actuation.py` | 670-676 | Action build, gripper commands | H1: `_named_joint_offsets` |
| `src/robot_grasp/robotics/sensing/defaults.py` | 401-420 | Sensor family taxonomy | H2: `sensor_model_stem`, `infer_sensor_family` |
| `src/robot_grasp/simulator/pinch_task.py` | 254-276 | Sensor classification | H3: `_sensor_family`, `_is_*_sensor` |
| `src/robot_grasp/ui/runtime/physics/mixins/sensor.py` | 41-47, 298-320 | Per-channel dispatch | H4: `_channel_uses_surrogate_family`, `_is_complex_force_location_channel` |
| `src/robot_grasp/robotics/control/force_intent.py` | 82-128 | Force intent config sync | H6: `sync_config_from`, `_coerce_config_value` |
| `src/robot_grasp/ui/runtime/physics/mixins/loop.py` | 369-505 | Telemetry publishing | H5: `_append_plot_and_debug` |

### Context Files (read but do NOT edit unless necessary)

| File | Role |
|------|------|
| `src/robot_grasp/ui/runtime/physics/thread.py` | Main loop — callers of all hotspots |
| `src/robot_grasp/ui/runtime/physics/mixins/bootstrap.py` | Env init — where caches should be built |
| `src/robot_grasp/ui/runtime/physics/mixins/env.py` | Reset — where caches must be invalidated |
| `src/robot_grasp/ui/runtime/physics/mixins/control_lifecycle.py` | Controller sync — calls force_intent |
| `src/robot_grasp/ui/runtime/physics/sensor_config.py` | Active sensor config assembly |
| `src/robot_grasp/robotics/sensing/factory.py` | Sensor processor construction |

### Tests (run after each prompt)

| File | Covers |
|------|--------|
| `src/tests/test_mpc_controller.py` | Controller math |
| `src/tests/test_pid_controller.py` | PID behavior |
| `src/tests/test_controller_lifecycle_mpc_horizon_refresh.py` | Controller lifecycle |
| `src/tests/test_runtime_sample_queue.py` | Runtime queue |
| `src/tests/test_shared_state_controller_io.py` | SharedState |
| `src/tests/test_force_intent_policy.py` | Force intent sync |
| `src/tests/test_contact_prefilter_fast_obs.py` | Fast observation path |
| `src/tests/test_defaults_modules.py` | Sensor defaults |
| `src/tests/test_optimization_family_selector.py` | Sensor family selection |

## Hot Loop Architecture (Annotated with Hotspots)

```
PhysicsThread.run()  [thread.py:816]
│
├─ _loop_state_snapshot()                          ← lock
├─ _apply_pending_reset()
├─ _maybe_refresh_controller()
├─ _sync_scenario_runtime_state()
├─ _refresh_control_batch_steps()
│
├─ FOR batch_idx in sim_batches:
│   ├─ _sync_target_force_from_scenario()
│   ├─ _next_control_batch_timing()
│   ├─ _collect_force_observation_bundle()
│   │   ├─ env.step() → _get_observations()
│   │   │   ├─ _build_contact_context()            ← H3: _sensor_family chain
│   │   │   └─ sensor_processors[name].read()
│   │   └─ _compute_force_observation()            ← H4: channel dispatch
│   │       ├─ _apply_sensor_measurement_noise()
│   │       ├─ _channel_uses_surrogate_family()    ← H4: infer_sensor_family
│   │       ├─ _is_complex_force_location_channel() ← H4: infer_sensor_family
│   │       └─ _stabilize_smart_force()
│   ├─ _advance_controller_with_sim_time()
│   │   └─ force_intent.sync_config_from()         ← H6: per-step sync
│   ├─ _build_action_and_offsets()
│   │   └─ _named_joint_offsets()                  ← H1: mj_id2name loop
│   ├─ _step_env_action()                          ← mj_step (physics)
│   └─ _append_plot_and_debug() [throttled]        ← H5: telemetry overhead
│
├─ capture_frame() [throttled]
└─ idle sleep + optimization pacing
```

## cProfile Top 10 (15.06s total)

| # | Function | Calls | Cumtime | Root Cause |
|---|----------|-------|---------|-----------|
| 1 | `actuation._named_joint_offsets` | 23,716 | 15.19s | mj_id2name per step |
| 2 | `mujoco.mj_id2name` | 94,874 | 15.15s | C API string lookup |
| 3 | `thread._collect_force_observation_bundle` | 23,716 | 9.02s | Aggregator |
| 4 | `thread._step_env_action` | 23,715 | 5.02s | Physics (irreducible) |
| 5 | `sensor._compute_force_observation` | 23,716 | 5.00s | Per-channel processing |
| 6 | `pinch_task._get_observations` | 23,717 | 3.71s | Contact + sensor reads |
| 7 | `defaults.infer_sensor_family` | 521,788 | 2.87s | Path().stem per call |
| 8 | `defaults.sensor_model_stem` | 521,828 | 2.56s | Path object creation |
| 9 | `pinch_task._sensor_family` | 379,471 | 2.29s | Chains to #7 |
| 10 | `pinch_task._build_contact_context` | 118,585 | 1.90s | Contact scan |

## Guardrails

1. **No behavioral change** to force output, sensor readings, or control commands.
   All changes are pure caching/dispatch optimizations on immutable-within-scenario data.
2. **Cache invalidation on reset**: Any cache built at init must be cleared/rebuilt
   when `_apply_pending_reset()` or `_post_env_reset_updates()` runs.
3. **Thread safety**: Caches are physics-thread-only. No lock needed for thread-local state.
4. **Determinism**: Caching immutable lookups cannot affect determinism.
5. **Module intent guardrails**: See module-intent-registry.json entries for
   `physics.*`, `sensing.*`, `control.*`, and `simulator.pinch_task`.
