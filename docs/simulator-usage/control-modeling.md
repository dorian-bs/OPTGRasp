---
type: guide
status: active
updated: 2026-04-05
tags: [usage, control, modeling]
---

# Control Modeling

Goal: keep force control robust across contact regimes while preserving a compact, testable implementation.

**Navigation:** [Home](../../README.md) · [Usage Index](./simulator-usage-docs.md) · [LLM Tools + Agents](./llm-tools-and-agents.md) · [Architecture](./simulator-architecture.md) · [Control + Onboarding](./control-and-robot-onboarding.md) · [Sensor Modeling](./sensor-modeling.md) · [Test Coverage Map](./test-coverage-map.md)

## Current Runtime Behavior

Implemented controller paths:

- PID controller for lightweight and stable baseline control.
- MPC controller for mode-aware force control with observer terms.
- centralized force intent policy shared across paths.
- zero-target barely-open behavior: when force target is 0 N, release phase applies a very small open command (near-neutral) instead of contact-seeking closure.
- release contact gating includes filtered, hysteresis-aware debounce to remain robust to fingertip sensor noise while no-contact open behavior is active.
- low positive target pre-contact floor: for small positive targets just above the zero-touch band, pre-contact applies a minimum close output so first-contact onset does not drift to unrealistically high force requests.
- one-sided non-release tracking outputs: for non-release targets, controller output remains nonnegative to avoid reverse-opening chatter in low-force regimes.

MPC contact-mode adaptation currently uses:

- `NO_CONTACT`
- `RIGID`
- `SOFT_ELASTIC`

Mode switching is driven by measured force-rise behavior (hysteresis-aware), not by command-only proxies.

## Controller Input Filtering (Smart Force)

The controller does not consume raw tactile aggregate directly. Runtime computes:

1. per-channel tactile force estimate (after noise model)
2. aggregate smart-force signal (mean over active tactile channels)
3. filtered smart-force fed to PID/MPC closed-loop updates

This filter sits exactly on the controller feedback path, so unstable settings can
create artificial overshoot/chatter even when core PID/MPC math is correct.

### Filter methods

- `lpf`: single-state exponential smoothing using `alpha`.
- `abg`: alpha-beta-gamma state estimator (force + slope + curvature).
- `robust_lpf`: bounded-innovation and slew-limited low-pass variant designed for robust optimization search.

### ABG guardrails

ABG now includes runtime safety constraints to avoid controller-input spikes:

- physically anchored force envelope (from target/scenario/current state)
- bounded innovation with smooth saturation (`tanh`) instead of unbounded residual injection
- adaptive beta/gamma damping when innovation is large
- per-step filtered-force movement cap
- aggressive momentum drain around near-zero contact to avoid rebound bursts

These safeguards preserve ABG tracking behavior while preventing pathological
state growth from adversarial alpha/beta/gamma combinations.

### CMA-ES recommendation

For broad parameter search (especially `cmaes_cov`), include `robust_lpf` in the
input-filter method set. It is intentionally shaped to remain stable under noisy
outliers and extreme candidates while still exposing useful alpha/beta/gamma
trade-offs for evolution.

## Control Scope

In scope now:

- robust force tracking in the current MuJoCo loop
- stable low-force open/close phase transitions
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
  src/tests/test_physics_thread_gripper_mapping.py \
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
