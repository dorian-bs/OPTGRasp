---
type: reference
domain: runtime
status: active
updated: 2026-04-05
tags: [runtime, physics, determinism, telemetry, cadence]
---

# Physics Loop Determinism

## Related

- [Domain References](../domains-index.md)
- [Simulator Architecture](../../../simulator-usage/simulator-architecture.md)
- [Control Architecture and Force Intent](../control/control-architecture-force-intent.md)
- [Shared State and Persistence](./shared-state-persistence.md)

## Why This Note Exists

`robot_grasp.ui.runtime.physics.thread` is the main runtime hotspot in the code map and the highest-risk orchestration surface in the repository. It owns the loop that ties sensing, control, stepping, reset behavior, telemetry, and render pacing together.

Any performance optimization or feature work here has to preserve control semantics before it improves throughput.

## Primary Modules

- `robot_grasp.ui.runtime.physics.thread`
- `robot_grasp.ui.runtime.physics.mixins.loop`
- `robot_grasp.ui.runtime.physics.mixins.control_lifecycle`
- `robot_grasp.ui.runtime.physics.mixins.env`
- `robot_grasp.ui.runtime.physics.mixins.sensor`
- `robot_grasp.ui.runtime.physics.mixins.actuation`
- `robot_grasp.simulator.pinch_task`

## Core Flow

Per active runtime tick, the physics worker executes this contract:

1. snapshot mode, reset flags, controller type, scenario, and XML selection
2. sync scenario target and live controller/runtime configuration
3. collect observations and assemble the force bundle
4. advance PID or MPC on the simulation-time schedule
5. build the actuator action from scenario plus controller output plus topology mapping
6. step MuJoCo through the fast physics path
7. publish telemetry and debug snapshots
8. render and sleep only after the compute path is complete

### Timing quantization

The loop intentionally aligns `control_steps` to the controller period:

$$
\text{control\_steps} \approx \operatorname{round}(\text{controller\_period} / \text{sim\_dt})
$$

This keeps the MuJoCo batch duration close to the controller cadence instead of relying on a legacy fixed batch size.

### Optimization-mode cadence

Optimization mode keeps the controller scheduled in simulation time. PID remains full-rate, while MPC can use a stride derived from speed scale. That trade-off exists to preserve meaningful control behavior while still allowing accelerated sweeps.

### Telemetry transport

Physics and UI do not both mutate the main plot buffers on every publish tick.

Instead:

- physics produces compact telemetry samples into `runtime_sample_queue`
- UI drains the queue and materializes plot buffers

This is both a lock-contention reduction and a process-boundary preparation step for future worker parallelism.

### Runtime diagnostics

The loop publishes stage-level runtime summaries and controller/MuJoCo cadence metadata through debug payloads. Profiling and optimization tools rely on these metrics staying stable.

## Usage and Extension Guidance

### Change loop behavior

Decide first which layer owns the change:

- environment/reset concerns: env mixin
- controller lifecycle or scheduling: control-lifecycle mixin
- sensor bundle assembly: sensor mixin
- scenario sync, telemetry, render pacing, or derived metrics: loop mixin

Keep `thread.py` itself focused on orchestrating those responsibilities.

### Change speed-scale behavior

Treat controller cadence and MuJoCo batch duration as the hard contract. A faster loop is not acceptable if it changes control timing, reset behavior, or the meaning of telemetry metrics.

### Change reset behavior

Reset logic must keep these actions aligned:

- environment reload
- controller refresh
- scenario rebind
- telemetry queue clearing
- post-reset warmup handling

## Guardrails

- Treat controller cadence, control-step quantization, and reset behavior as hard invariants.
- Avoid hidden sleeps that throttle compute-bound paths.
- Keep telemetry queues bounded and reset-aware.
- Preserve deterministic warmup and scenario-completion pause behavior.
- Keep runtime performance metrics stable enough for regression comparisons.

## Primary Tests

- `src/tests/test_controller_lifecycle_mpc_horizon_refresh.py`
- `src/tests/test_runtime_sample_queue.py`
- `src/tests/test_optimization_runtime_speed_scale.py`
- `src/tests/test_physics_thread_gripper_mapping.py`