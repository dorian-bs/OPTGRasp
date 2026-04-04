---
type: report
status: active
updated: 2026-04-04
tags: [report, controller, force-intent, refactor]
decision: 2A
---

# Prompt 2A - Force Intent Policy Unification Report

## Objective

Unify phase and release shaping ownership under force intent policy and remove duplicated controller-local release-contact debounce logic.

Behavior change status in this batch:
- Intentional behavior change applied.
- MPC release scaling is now aligned to the canonical force-intent release scale used by PID.

## Intentional Behavior Change

1. Canonical release full-scale force alignment
- Previous divergence:
  - PID used force-intent canonical release scale.
  - MPC used constructor fallback release scale (`0.5`).
- New behavior:
  - PID and MPC both source release scaling from force-intent canonical value (`2.0`).
- Impact:
  - Release opening intensity for negative targets is now consistent across controller type selection.
  - Cross-controller switching no longer changes release shaping due only to controller-specific scalar defaults.

## Implementation Summary

1. Shared force-intent helpers added
- Introduced release-contact state dataclass and centralized release-contact debounce helper in force-intent policy.
- Added shared open-loop phase bookkeeping helper.
- Added canonical policy sync entrypoint with explicit bool/int/float coercion semantics.

2. PID and MPC duplication removed
- PID and MPC now delegate release-contact state filtering/debounce to shared force-intent helper.
- PID and MPC now delegate open-loop phase bookkeeping to shared force-intent helper.
- Existing external controller fields remain available to preserve public/testing compatibility.

3. Release scaling divergence removed
- MPC release full-scale force now uses canonical force-intent source.
- Constructor fallback scalar updated to match canonical release scaling to avoid latent mismatch.

4. Parity and sync tests added
- Added PID/MPC matched release-sequence parity test.
- Added explicit canonical release-scale parity test.
- Added type-canonicalization test for shared force-intent sync (bool/int/float).

## Files Changed

- src/robot_grasp/robotics/control/force_intent.py
- src/robot_grasp/robotics/control/pid.py
- src/robot_grasp/robotics/control/mpc.py
- src/robot_grasp/robotics/control/defaults.py
- src/tests/test_pid_controller.py
- src/tests/test_mpc_controller.py

## Validation

Executed:
- python -m pytest src/tests/test_pid_controller.py src/tests/test_mpc_controller.py -q
- python -m pytest src/tests/test_controller_lifecycle_mpc_horizon_refresh.py -q

Results:
- `src/tests/test_pid_controller.py` + `src/tests/test_mpc_controller.py`: 54 passed, 0 failed.
- `src/tests/test_controller_lifecycle_mpc_horizon_refresh.py`: 3 passed, 0 failed.
- Aggregate Prompt 2A validation set: 57 passed, 0 failed.

## Risks and Follow-Up

- Risk: release-contact debounce is now centralized and shared; future policy changes affect both controllers by design.
- Follow-up recommendation: continue with Prompt 3A to harden low-positive/noise transition behavior and add stronger anti-chatter assertions for soft-contact mode switching.
