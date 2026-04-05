---
type: reference
domain: runtime
status: active
updated: 2026-04-05
tags: [runtime, shared-state, persistence, ui, threads]
---

# Shared State and Persistence

## Related

- [Domain References](../domains-index.md)
- [Simulator Architecture](../../../simulator-usage/simulator-architecture.md)
- [Physics Loop Determinism](./physics-loop-determinism.md)
- [Defaults Surface](../platform/defaults-surface.md)

## Why This Note Exists

`SharedState` is the single mutable cross-thread surface between the UI loop and the physics loop. It is also the persistence owner for runtime preferences, controller profiles, setup recipes, and optimization results.

This makes it one of the easiest places to accidentally introduce race conditions, schema drift, or silent compatibility behavior.

## Primary Modules

- `robot_grasp.ui.runtime.shared.state`
- `robot_grasp.ui.runtime.shared.defaults`
- `robot_grasp.ui.dashboard.manager`
- `robot_grasp.ui.dashboard.interaction.*`
- `robot_grasp.ui.dashboard.analysis.*`

## Core Flow

### UI-side write domains

The UI writes user-controlled runtime inputs such as:

- execution mode, XML selection, scenario selection, reset flags
- controller type, force command mode, targets, gains, and bounds
- sensor model overrides and input filter settings
- topology weights and XML control values
- optimization settings and objective preferences

### Physics-side write domains

The physics thread writes runtime outputs such as:

- frame buffers and frame-ready flags
- tactile, torque, and force histories
- runtime debug metadata
- optimization progress, best-fitness history, and telemetry queues

### Persistence responsibilities

`SharedState` owns schema-versioned persistence for:

- controller profiles
- setup recipes
- plot preferences
- sensor preferences
- optimization preferences
- optimization results
- last-used XML/profile/recipe pointers

The corresponding schema version constants are part of the contract and should change deliberately when payload semantics change.

### Queue and buffer role

`SharedState` also holds the bounded runtime sample queue used as the seam between physics-side telemetry production and UI-side plot materialization.

That queue is part of the thread-boundary contract, not just a convenient buffer.

## Usage and Extension Guidance

### Add a new runtime field

Do all of the following in the same change:

1. add the default in `ui.runtime.shared.defaults`
2. initialize the field in `SharedState`
3. wire the UI and/or physics owner explicitly
4. update persistence save/load logic if the field is durable
5. bump schema versions when serialized meaning changes

### Decide whether data belongs here

Put data in `SharedState` only if it is genuinely cross-thread or genuinely persisted.

Do not use it as a generic dumping ground for helper-local state that can live inside the UI manager or physics thread.

### UI thread rule

DearPyGui item APIs belong on the UI side. The physics thread should publish state, not reach across and manipulate widget state directly.

## Guardrails

- Hold `state.lock` whenever mutating or reading shared mutable state across thread boundaries.
- Keep persistence schema changes explicit and versioned.
- Use canonicalization helpers from `ui.runtime.shared.defaults` for user-facing values.
- Keep runtime sample queues bounded and reset-aware.
- Do not bypass the shared-state contract with direct UI-to-physics object mutation.

## Primary Tests

- `src/tests/test_shared_state_controller_io.py`
- `src/tests/test_dashboard_helpers.py`
- `src/tests/test_dashboard_mixin_characterization.py`
- `src/tests/test_dashboard_debug_panel.py`
- `src/tests/test_runtime_sample_queue.py`