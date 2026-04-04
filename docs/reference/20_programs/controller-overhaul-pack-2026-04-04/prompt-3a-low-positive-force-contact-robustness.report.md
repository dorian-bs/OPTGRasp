---
type: report
status: active
updated: 2026-04-04
tags: [report, controller, low-force, robustness, mpc]
decision: 3A
---

# Prompt 3A - Low Positive Force Contact Robustness Report

## Objective

Harden near-zero and low-positive target behavior under noisy contact sensing while eliminating MPC contact-mode chatter risk through explicit hysteresis/debounce semantics.

Behavior change status in this batch:
- Intentional behavior change applied.
- Positive low-force targets remain contact-seeking under noisy near-contact traces.
- MPC contact mode now uses explicit anti-chatter transition semantics.

## Intentional Behavior Change

1. Low-positive precontact shaping robustness
- Precontact low-force floor interpolation now handles degenerate threshold ordering deterministically.
- If low-force threshold is configured at or below zero-touch threshold, low-positive targets above zero-touch immediately receive full low-force close-floor support.
- Impact:
  - Preserves contact-seeking semantics for strictly positive targets.
  - Avoids accidental weakening of closure due to threshold misconfiguration.

2. MPC contact-mode anti-chatter hardening
- Added explicit rise-rate hysteresis and transition debounce counters for soft-contact mode selection.
- Added separate soft-entry and rigid-exit confirmation step counts.
- Impact:
  - Single high rise-rate outliers no longer flip SOFT_ELASTIC -> RIGID.
  - Mode transitions require sustained evidence and are deterministic under fixed traces.

3. Runtime filter interaction rationale clarified
- Kept runtime smart-force filter + PID local LPF two-stage pipeline.
- Added explicit documentation in PID and sensor runtime mixin describing complementary roles:
  - Runtime stage handles spike rejection and physically anchored bounding.
  - PID stage damps residual micro-jitter near contact onset.

## Implementation Summary

1. Force-intent precontact hardening
- Updated low-force precontact floor ramp logic in force-intent policy to avoid hidden discontinuity under threshold edge configurations.

2. MPC contact detection hysteresis/debounce
- Added fields:
  - `soft_contact_force_rise_hysteresis`
  - `soft_contact_confirm_steps`
  - `rigid_contact_confirm_steps`
  - per-mode candidate counters
- Reworked `_detect_contact_mode` to:
  - reset counters in NO_CONTACT and soft-disabled paths,
  - apply hysteresis-separated thresholds,
  - require confirmation windows before mode flips.

3. Test coverage expansion and anti-chatter assertion upgrade
- Added low-positive noisy near-contact trace tests to PID and MPC suites.
- Replaced previous type-only contact-mode chatter assertion with behavioral anti-chatter assertions that require sustained evidence for mode transitions.

## Files Changed

- src/robot_grasp/robotics/control/force_intent.py
- src/robot_grasp/robotics/control/mpc.py
- src/robot_grasp/robotics/control/pid.py
- src/robot_grasp/ui/runtime/physics/mixins/sensor.py
- src/tests/test_pid_controller.py
- src/tests/test_mpc_controller.py

## Validation

Executed:
- python -m pytest src/tests/test_pid_controller.py src/tests/test_mpc_controller.py -q
- python -m pytest src/tests/test_controller_lifecycle_mpc_horizon_refresh.py src/tests/test_runtime_sample_queue.py -q

Results:
- `src/tests/test_pid_controller.py` + `src/tests/test_mpc_controller.py`: 56 passed, 0 failed.
- `src/tests/test_controller_lifecycle_mpc_horizon_refresh.py` + `src/tests/test_runtime_sample_queue.py`: 7 passed, 0 failed.
- Aggregate Prompt 3A validation set: 63 passed, 0 failed.

## Risks and Follow-Up

- Risk: contact-mode debounce parameters are now explicit tuning surfaces; overly aggressive values could delay adaptation in very fast true regime transitions.
- Risk mitigation: defaults are conservative and validated against representative low-force/noisy traces.
- Follow-up recommendation: proceed with Prompt 4A for runtime wiring/parameter surface cleanup after these behavior contracts are locked.
