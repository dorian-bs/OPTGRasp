# Control Modeling

Goal: keep force control robust across contact regimes while preserving a compact, testable implementation.

**Navigation:** [Home](../../README.md) · [Usage Index](./INDEX.md) · [Architecture](./simulator-architecture.md) · [Control + Onboarding](./control-and-robot-onboarding.md) · [Sensor Modeling](./sensor-modeling.md) · [Test Coverage Map](./test-coverage-map.md)

## Current Runtime Behavior

Implemented controller paths:

- PID controller for lightweight and stable baseline control.
- MPC controller for mode-aware force control with observer terms.
- centralized force intent policy shared across paths.

MPC contact-mode adaptation currently uses:

- `NO_CONTACT`
- `RIGID`
- `SOFT_ELASTIC`

Mode switching is driven by measured force-rise behavior (hysteresis-aware), not by command-only proxies.

## Control Scope

In scope now:

- robust force tracking in the current MuJoCo loop
- stable first-contact behavior
- bounded fallback behavior when solver/path fails
- runtime tunability through shared state and UI

Out of scope for current core path:

- slip-specialized mode branches in default runtime
- plastic deformation branch logic in main controller loop
- full nonlinear soft-body prediction in online MPC model

## Design Principles

1. Keep one proven control path per feature.
2. Keep adaptation localized to MPC internals.
3. Keep fallback explicit and bounded.
4. Keep controller refresh deterministic on lifecycle changes.
5. Keep user-facing tuning parameters stable and documented.

## Quality Gates for Control Changes

Every control change should preserve:

- bounded output guarantees
- deterministic fallback semantics
- controller/UI synchronization

Minimum validation set:

```bash
python -m pytest \
  src/tests/test_mpc_controller.py \
  src/tests/test_pid_controller.py \
  src/tests/test_controller_lifecycle_mpc_horizon_refresh.py \
  src/tests/test_shared_state_controller_io.py -q
```

Recommended behavior metrics:

- force RMSE at low/medium targets
- overshoot percentage
- settling time
- mode-switch frequency (fixed seed)
- solver fallback activation rate

## Integration Direction

- keep controller presets compatible with sensor family presets
- keep scenario force-target synchronization deterministic
- keep optimization-controller coevolution bounded by explicit ranges

## Definition of Done for Control Updates

- controller tests pass
- no regression in force/position mode switch behavior
- mode detection remains reproducible (low chatter)
- docs and defaults remain synchronized
