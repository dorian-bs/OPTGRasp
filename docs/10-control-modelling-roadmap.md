# Control Modelling Roadmap (Compact)

**Navigation:** [Platform Guide](./01-platform-guide.md) · [Configuration, Control, and Onboarding](./03-configuration-control-and-onboarding.md) · [Sensor Modelling Roadmap](./05-sensor-modelling-roadmap.md) · [Roadmap and Collaboration](./06-roadmap-and-collaboration.md)

Goal: keep force control behavior physically grounded for soft contact while keeping controller code compact, testable, and maintainable.

## 1) Current Implementation Snapshot (As Of 2026-03-12)

Control stack is operational and integrated in UI/runtime loop.

- Implemented controllers: PID and MPC.
- Shared intent policy is centralized in force_intent.
- MPC supports phase-aware contact control (pre-contact, track, release).
- Soft-contact adaptation is implemented in MPC with 3 runtime modes:
  - NO_CONTACT
  - RIGID
  - SOFT_ELASTIC
- Mode detection now uses measured force-rise behavior with hysteresis.
- Nominal rigid observer gains are preserved as explicit controller state.

## 2) What Is Intentionally In Scope

- Robust force tracking in current MuJoCo loop.
- Stable transitions around first contact.
- Low-overhead adaptation for compliant fingertips.
- Runtime tuning through shared UI state.
- Backward-compatible behavior when soft adaptation is disabled.

## 3) What Is Explicitly Out Of Scope (For Now)

- Plastic deformation mode switching in control core.
- Slip-specific MPC mode in control core.
- Full nonlinear soft-contact model in the MPC prediction dynamics.

These are deferred to later phases to avoid complexity before calibration data is stable.

## 4) Compact Technical Direction

### 4.1 Phase A: Stabilize and Simplify (Done / Near-Term)

- Keep only runtime-proven contact modes in MPC.
- Use measured dF/dt for soft-vs-rigid detection, not command-derived proxy.
- Preserve UI-configured rigid observer gains as nominal values.
- Maintain strict bounded fallback behavior on solver failures.

### 4.2 Phase B: Data-Driven Soft Tuning (1-2 weeks)

- Add benchmark script for mode-detection telemetry:
  - mode timeline,
  - dF/dt distribution,
  - overshoot and settling metrics.
- Tune soft detection thresholds per fingertip family (N1/P1/A2/G1 presets).
- Publish acceptance thresholds for force tracking on soft fingertips.

### 4.3 Phase C: Minimal Model Upgrades (2-4 weeks)

- Add optional soft-mode smoothing term in MPC objective.
- Add optional horizon adaptation behind a feature flag.
- Keep rigid path default and unchanged unless flag is enabled.

### 4.4 Phase D: Co-Design Integration (4+ weeks)

- Couple controller preset selection with sensor family presets.
- Store validated control presets with versioned metadata.
- Integrate validation report generation in run/validation.

## 5) Quality Gates

Every control change should ship with:

- MPC unit tests passing.
- Controller/shared-state integration tests passing.
- Bounded-output guarantees maintained.
- A short report of behavior deltas (overshoot, settling, mode churn).

Recommended minimum metrics:

- force RMSE at low and medium target force,
- overshoot percentage,
- settling time,
- mode-switch frequency under fixed-seed runs,
- solver fallback activation rate.

## 6) Compactness Rules For Control Code

- Prefer one proven path over multiple speculative modes.
- Remove dead branches tied to unimplemented roadmap items.
- Keep adaptation logic local to MPC and deterministic.
- Keep UI/runtime synchronization explicit for tuned gains.
- Add tests for each behavior claim in docs.

## 7) Definition Of Done (Control V1.2)

Control modelling track is complete for this stage when:

- soft-contact adaptation is stable across benchmark scenarios,
- mode detection is reproducible and low-chatter,
- rigid-mode tuning remains user-configurable,
- docs and code behavior are aligned,
- no unnecessary control branches remain in core MPC path.
