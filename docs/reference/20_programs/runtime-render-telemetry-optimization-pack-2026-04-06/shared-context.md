# Shared Context — Runtime Render & Telemetry Optimization Pack

## Profiling Evidence

Source: `data/plots/performance_profile/run_20260406_230602_full_audit/`
Review: `docs/reference/30_reviews/runtime-execution-performance/runtime-execution-performance-review-2026-04-06.md`

### Stage breakdown at 1× (PID, pincer_hanging.xml)

```
sleep                    6.113 ms  58.6%
render                   1.607 ms  15.4%
optimization_pace        1.591 ms  15.2%
observe                  0.484 ms   4.6%
telemetry_publish        0.168 ms   1.6%
env_step                 0.145 ms   1.4%
controller_advance       0.093 ms   0.9%
action_build             0.075 ms   0.7%
speed_scale              0.071 ms   0.7%
```

### DearPyGUI live comparison

```
Mode                  Loop Hz  Sim/Wall  Compute %
Headless                  96     1.00      26.1
UI Materialize            95    14.98       -
DearPyGUI Live            96     1.00      30.1
```

### Speed-scaling behavior

```
Scale  Loop Hz  Sim/Wall  Efficiency  CPU/Wall
  1x      95     1.00      0.997      0.471
  4x      95     3.99      0.998      0.507
  8x      95     7.98      0.998      0.524
 15x      95    14.97      0.998      0.573
```

## Key Files

| File | Role |
|------|------|
| `src/robot_grasp/ui/runtime/physics/thread.py` | Main physics loop, render gate, pacing |
| `src/robot_grasp/ui/runtime/physics/mixins/loop.py` | `_append_plot_and_debug`, `_record_runtime_perf`, `capture_frame` |
| `src/robot_grasp/ui/runtime/physics/mixins/env.py` | Renderer init, sensor bootstrap |
| `src/robot_grasp/ui/runtime/physics/mixins/bootstrap.py` | `init_env`, environment setup |
| `src/robot_grasp/ui/runtime/shared/state.py` | SharedState fields |
| `src/robot_grasp/ui/runtime/shared/defaults.py` | Runtime constants, canonical helpers |
| `run/architecture/profile_unified.py` | Unified profiler for validation |

## Module Intent Constraints

From `docs/reference/60_code-map/module-intent-registry.json`:

- `robot_grasp.ui.runtime.*`: change_risk=high, sim_to_real_impact=high.
  Guardrails: keep behavior deterministic, keep SharedState lock-safe,
  preserve UI-thread/physics-thread boundary contracts.

## Non-Negotiable Invariants

1. Do not change physics stepping cadence or MuJoCo integration order.
2. Keep force-control outputs bounded and fallback semantics explicit.
3. Keep SharedState access lock-safe across threads.
4. Preserve deterministic reset lifecycle behavior.
5. Keep render output pixel-identical when render is enabled.

## Validation Commands

Minimum control/runtime safety checks:

```bash
python -m pytest src/tests/test_mpc_controller.py src/tests/test_pid_controller.py src/tests/test_controller_lifecycle_mpc_horizon_refresh.py src/tests/test_runtime_sample_queue.py -q
```

UI/shared-state safety checks:

```bash
python -m pytest src/tests/test_shared_state_controller_io.py src/tests/test_dashboard_helpers.py src/tests/test_dashboard_mixin_characterization.py -q
```

Re-profiling:

```bash
python run/architecture/profile_unified.py --suite quick --duration 8 --warmup 3
```

Full suite re-profiling:

```bash
python run/architecture/profile_unified.py --suite full --duration 8 --warmup 3 --scales 1,4,8,15
```
