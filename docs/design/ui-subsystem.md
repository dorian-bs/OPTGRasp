---
type: doc
status: active
updated: 2026-04-09
tags: [ui, dashboard, shared-state, dpg]
---

> **Nav:** [Home](../index.md) / [Design](.)
>
> [Runtime](runtime-architecture.md) | [Module Map](module-map.md) | [Control](control-system.md) | [Sensors](sensor-modeling.md) | **UI** | [Optimization](optimization-engine.md)

# UI Subsystem

Guide for working on the dashboard, SharedState, and UI-runtime interaction.

## Architecture

The UI subsystem bridges the interactive dashboard and the physics simulation
through a lock-protected SharedState object.

```
UIManager (DearPyGui) <-> SharedState (lock-protected) <-> PhysicsThread (MuJoCo)
```

## Dashboard Manager

`src/robot_grasp/ui/dashboard/manager.py` composes 7 direct mixins:

| Mixin | Module | Responsibility |
|-------|--------|---------------|
| Layout | `interaction/layout.py` | Two-column build: camera + controls (left), plots (right) |
| Controls | `interaction/controls.py` | Settings tabs: Simulation, Plot, Manual, Optimization, Advanced |
| Runtime | `interaction/runtime.py` | Runtime control buttons, status indicators |
| Camera | `interaction/camera.py` | Camera rendering, drag interaction, mouse handlers |
| Plotting | `analysis/plotting.py` | Graph surfaces: force, ADC, torque, diagnostics, optimization |
| Persistence | `analysis/persistence.py` | Profile save/load, recipe management |
| Optimization | `analysis/optimization.py` | UI-coupled optimization controls and result display |
| Orchestration | `analysis/orchestration.py` | Pure-logic CMA-ES evolution and candidate evaluation (inherited via Optimization) |
| Headless | `analysis/headless.py` | Headless subprocess management (inherited via Optimization) |
| Workers | `analysis/workers.py` | Process-pool worker isolation for parallel evaluation (standalone) |

### Callback Pipeline

```
User input -> _set_var -> _normalize_callback_value -> lock(SharedState) -> write -> _apply_var_side_effects
```

Reset-sensitive changes trigger `_request_full_env_reset`, which sets the
SharedState reset intent for the physics thread to consume.

### DPG Item-Tag Contract

DearPyGui item tags are **API contracts**. Renaming a tag breaks:
- Persistence schemas (saved profiles reference tags by name)
- Cross-mixin references (plotting reads layout tags)
- Test assertions

Never rename tags without explicit migration.

## Physics Thread

`src/robot_grasp/ui/runtime/physics/thread.py` composes 6 step mixins:

| Mixin | Module | Responsibility |
|-------|--------|---------------|
| Loop | `mixins/loop.py` | Main stepping loop, cadence quantization |
| Env | `mixins/env.py` | MuJoCo environment bootstrap and rebuild |
| ControlLifecycle | `mixins/control_lifecycle.py` | Controller scheduling, parameter sync |
| Sensor | `mixins/sensor.py` | Sensor pipeline, dynamic effects |
| Actuation | `mixins/actuation.py` | Topology-mapped actuator routing |
| Bootstrap | `mixins/bootstrap.py` | Thread startup, signal handling |

## SharedState Thread Boundary

`src/robot_grasp/ui/runtime/shared/state.py` (~1800 lines) mediates all
UI-physics communication. Key contracts:

- **Lock all cross-thread mutations.** Physics thread reads/writes and UI
  reads/writes must both acquire the lock.
- **UI thread owns DPG calls.** Physics thread must never call DearPyGui APIs.
- **Queue-based sample transfer.** Physics thread publishes samples to a bounded
  queue; UI thread drains and plots.
- **Reset lifecycle.** UI sets reset intent -> physics thread consumes it atomically ->
  rebuilds env/controller -> emits reset-sync event.
- **Per-channel force-location buffers.** `plot_data_force_loc_channels: dict[channel,
  {x,y,force,ideal_force,depth: deque}]` is populated lazily by the UI drain from
  per-step `force_loc_samples` payloads. Channels with no contact in a step receive a
  NaN entry to break trail continuity. Plot axis bounds derive from the active fingertip
  geometry (radius, length) — no hardcoded ±0.02 m.

## Invariants

1. Never call DearPyGui item APIs from worker threads.
2. Lock all cross-thread SharedState mutations.
3. Preserve DPG item-tag stability (treat as API contracts).
4. Callback side-effects must be deterministic and bounded.
5. Reset-sensitive changes must trigger `_request_full_env_reset`.

> See [Test Commands](../testing/test-commands.md) for UI/SharedState validation commands.
> See [Runtime Architecture](runtime-architecture.md) for the dual-thread model.
> See [Troubleshooting](../reference/troubleshooting.md) for UI failure modes.
