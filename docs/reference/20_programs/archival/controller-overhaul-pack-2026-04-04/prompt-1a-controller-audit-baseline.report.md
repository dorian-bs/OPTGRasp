---
type: report
status: active
updated: 2026-04-04
tags: [report, audit, controller, baseline]
decision: 1A
---

# Prompt 1A - Controller Audit Baseline Report

## Objective

Read-first audit of the current controller pipeline to establish a risk-ranked baseline before refactor batches.

Behavior change status in this batch:
- No runtime behavior changes.
- Audit-only output plus focused validation.

## Scope Audited

Primary modules and tests:
- src/robot_grasp/robotics/control/defaults.py
- src/robot_grasp/robotics/control/force_intent.py
- src/robot_grasp/robotics/control/pid.py
- src/robot_grasp/robotics/control/mpc.py
- src/robot_grasp/ui/runtime/physics/mixins/control_lifecycle.py
- src/robot_grasp/ui/runtime/physics/mixins/actuation.py
- src/robot_grasp/ui/dashboard/interaction/controls.py
- src/tests/test_pid_controller.py
- src/tests/test_mpc_controller.py
- src/tests/test_controller_lifecycle_mpc_horizon_refresh.py
- src/tests/test_runtime_sample_queue.py

Additional call-path collaborators read for complete routing:
- src/robot_grasp/ui/runtime/physics/thread.py
- src/robot_grasp/ui/runtime/physics/mixins/loop.py
- src/robot_grasp/ui/runtime/physics/mixins/sensor.py
- src/robot_grasp/ui/dashboard/interaction/layout.py
- src/robot_grasp/ui/dashboard/interaction/runtime.py
- src/robot_grasp/ui/runtime/shared/defaults.py

## 1) End-to-End Call-Path Map

### UI input to SharedState

1. UI widgets are registered with callback `self._set_var` in layout.
   - src/robot_grasp/ui/dashboard/interaction/layout.py:614
   - src/robot_grasp/ui/dashboard/interaction/layout.py:616
   - src/robot_grasp/ui/dashboard/interaction/layout.py:623
   - src/robot_grasp/ui/dashboard/interaction/layout.py:701
2. Callback normalizes/clamps values in `_normalize_callback_value`.
   - src/robot_grasp/ui/dashboard/interaction/controls.py:125
3. Callback writes field to shared state under lock via `setattr(self.state, field, value)`.
   - src/robot_grasp/ui/dashboard/interaction/controls.py:1319

### SharedState to runtime control snapshot

1. Physics thread loop runs in `PhysicsThread.run`.
   - src/robot_grasp/ui/runtime/physics/thread.py:811
2. Per cycle, scenario can overwrite target force.
   - src/robot_grasp/ui/runtime/physics/thread.py:896
   - src/robot_grasp/ui/runtime/physics/mixins/loop.py:312
3. Control cadence is quantized using `_next_control_batch_timing`.
   - src/robot_grasp/ui/runtime/physics/thread.py:898
   - src/robot_grasp/ui/runtime/physics/thread.py:599
4. Controller snapshot is pulled from state using `sync_controller_params`.
   - src/robot_grasp/ui/runtime/physics/thread.py:713
   - src/robot_grasp/ui/runtime/physics/mixins/control_lifecycle.py:107

### Observation and controller update

1. Force bundle is assembled in `_collect_force_observation_bundle`.
   - src/robot_grasp/ui/runtime/physics/thread.py:921
   - src/robot_grasp/ui/runtime/physics/thread.py:325
2. Smart-force filtering and ABG/robust LPF shaping happen in sensor mixin.
   - src/robot_grasp/ui/runtime/physics/mixins/sensor.py:412
   - src/robot_grasp/ui/runtime/physics/mixins/sensor.py:439
   - src/robot_grasp/ui/runtime/physics/mixins/sensor.py:528
3. Controller step uses simulation-time dt in `_advance_controller_with_sim_time`.
   - src/robot_grasp/ui/runtime/physics/thread.py:929
   - src/robot_grasp/ui/runtime/physics/thread.py:700
4. Controller command generation is delegated to `_compute_gripper_commands`.
   - src/robot_grasp/ui/runtime/physics/thread.py:745
   - src/robot_grasp/ui/runtime/physics/mixins/actuation.py:578

### Phase selection and command shaping (canonical)

1. Phase selection (release/precontact/track): `ForceIntentPolicy.select_phase`.
   - src/robot_grasp/robotics/control/force_intent.py:121
2. Release target rule: `target < release_target_threshold` OR `target <= zero_target_touch_threshold`.
   - src/robot_grasp/robotics/control/force_intent.py:113
3. Precontact shaping and low-force floor ramp: `precontact_command`.
   - src/robot_grasp/robotics/control/force_intent.py:130
4. Release shaping and contact-aware velocity reduction: `release_open_ratio` + `release_command`.
   - src/robot_grasp/robotics/control/force_intent.py:160
   - src/robot_grasp/robotics/control/force_intent.py:174
5. Post-tracking non-release nonnegative output clamp: `enforce_tracking_output_bounds`.
   - src/robot_grasp/robotics/control/force_intent.py:152

### Command to actuator and telemetry back to UI

1. Controller output is mapped to topology/actuators.
   - src/robot_grasp/ui/runtime/physics/mixins/actuation.py:680
2. Runtime sample payload is pushed to bounded queue.
   - src/robot_grasp/ui/runtime/physics/mixins/loop.py:704
3. UI drains queue and materializes plot buffers.
   - src/robot_grasp/ui/dashboard/interaction/runtime.py:270

## 2) Threshold and Clamp Inventory

### Intentional control thresholds (explicit policy knobs)

Source defaults:
- `pre_contact_force_threshold = 0.05`
- `zero_target_touch_threshold = 0.01`
- `release_target_threshold = -1e-6`
- `release_contact_threshold = 0.10`
- `release_contact_hysteresis = 0.02`
- `release_contact_confirm_steps = 3`
- `release_noise_force_floor = 0.04`
- `low_force_target_threshold = 0.10`
- `low_force_precontact_output_ratio = 0.3`
- `open_loop_force_tolerance = 0.05`

References:
- src/robot_grasp/robotics/control/defaults.py:89
- src/robot_grasp/robotics/control/defaults.py:92
- src/robot_grasp/robotics/control/defaults.py:94
- src/robot_grasp/robotics/control/defaults.py:95
- src/robot_grasp/robotics/control/defaults.py:96
- src/robot_grasp/robotics/control/defaults.py:97
- src/robot_grasp/robotics/control/defaults.py:98
- src/robot_grasp/robotics/control/defaults.py:106
- src/robot_grasp/robotics/control/defaults.py:107
- src/robot_grasp/robotics/control/defaults.py:111

Applied in policy/controller flow:
- Phase gate and release classification: src/robot_grasp/robotics/control/force_intent.py:113
- Precontact close-floor ramp: src/robot_grasp/robotics/control/force_intent.py:138
- Release contact threshold use: src/robot_grasp/robotics/control/force_intent.py:190
- PID release debounce and threshold logic: src/robot_grasp/robotics/control/pid.py:120
- MPC release debounce and threshold logic: src/robot_grasp/robotics/control/mpc.py:271

### Intentional runtime safety clamps (explicitly bounded)

- UI control bounds/canonicalization and type-safe fallback:
  - src/robot_grasp/ui/dashboard/interaction/controls.py:147
  - src/robot_grasp/ui/dashboard/interaction/controls.py:180
- Sampling/filter gain clamping before runtime use:
  - src/robot_grasp/ui/runtime/physics/mixins/control_lifecycle.py:45
  - src/robot_grasp/ui/runtime/physics/mixins/control_lifecycle.py:56
  - src/robot_grasp/ui/runtime/physics/mixins/control_lifecycle.py:61
  - src/robot_grasp/ui/runtime/physics/mixins/control_lifecycle.py:66
- MPC horizon clamping and lifecycle refresh:
  - src/robot_grasp/ui/runtime/physics/mixins/control_lifecycle.py:256

### Implicit or non-obvious thresholds (candidate cleanup/risk)

- Controller-specific release scaling mismatch:
  - Force-intent default: `release_full_scale_force = 2.0`
    - src/robot_grasp/robotics/control/defaults.py:102
  - MPC constructor uses fallback scalar `0.5` instead of force-intent default.
    - src/robot_grasp/robotics/control/defaults.py:84
    - src/robot_grasp/robotics/control/defaults.py:238
    - src/robot_grasp/robotics/control/mpc.py:105
  - PID uses force-intent default value path.
    - src/robot_grasp/robotics/control/pid.py:86

- Scenario target sync force-clamps target nonnegative.
  - src/robot_grasp/ui/runtime/physics/mixins/loop.py:338

- Smart-force filter envelope floors and caps not surfaced in controller tuning:
  - `target_force = max(0, target_force)` and `force_cap = max(2.0, 1.8*force_ref)`
  - src/robot_grasp/ui/runtime/physics/mixins/sensor.py:419
  - src/robot_grasp/ui/runtime/physics/mixins/sensor.py:428

- MPC dt normalization silently clamps dt to `[0.25*nominal, 4.0*nominal]`.
  - src/robot_grasp/robotics/control/mpc.py:233

## 3) Duplicated and Needless Logic

## Duplicated logic (high confidence)

1. Release-contact filter/hysteresis/debounce is duplicated almost verbatim in PID and MPC.
   - src/robot_grasp/robotics/control/pid.py:120
   - src/robot_grasp/robotics/control/mpc.py:271
2. Open-loop phase bookkeeping (`_apply_open_loop_phase`) duplicated with small semantic differences.
   - src/robot_grasp/robotics/control/pid.py:110
   - src/robot_grasp/robotics/control/mpc.py:248
3. Force-intent config field mirrors repeated in both controller constructors.
   - src/robot_grasp/robotics/control/pid.py:72
   - src/robot_grasp/robotics/control/mpc.py:86

## Needlessly retained behavior (candidate removal)

1. Open-loop branch exists in actuation but canonical allowed force-command mode is only `Closed-loop`.
   - mode catalog: src/robot_grasp/robotics/control/defaults.py:26
   - runtime branch: src/robot_grasp/ui/runtime/physics/mixins/actuation.py:603
   - strict fallback to canonical mode: src/robot_grasp/ui/runtime/physics/mixins/control_lifecycle.py:120
2. UI/controls still carry force-command mode state plumbing even though no additional mode is exposed by defaults.
   - src/robot_grasp/ui/dashboard/interaction/controls.py:147
   - src/robot_grasp/ui/dashboard/interaction/controls.py:1507

## 4) Fragility Under Noise and Near-Zero Targets

1. MPC soft-contact mode uses one-step rise-rate threshold without mode hysteresis/debounce.
   - src/robot_grasp/robotics/control/mpc.py:201
   - src/robot_grasp/robotics/control/mpc.py:204
2. Existing test labeled as hysteresis check does not assert anti-chatter behavior (only type check).
   - src/tests/test_mpc_controller.py:391
   - src/tests/test_mpc_controller.py:403
3. PID applies internal measurement LPF on top of runtime smart-force filter, increasing near-zero lag sensitivity.
   - src/robot_grasp/robotics/control/pid.py:69
   - src/robot_grasp/robotics/control/pid.py:195
4. Scenario sync always clamps to nonnegative target, suppressing release-phase target trajectories when scenario-driven.
   - src/robot_grasp/ui/runtime/physics/mixins/loop.py:338

## 5) Severity-Ranked Findings

### Deterministic-Risk Findings

1. High: Controller-dependent release behavior due mismatched `release_full_scale_force` source (PID uses 2.0, MPC uses 0.5 fallback path).
   - Evidence:
     - src/robot_grasp/robotics/control/defaults.py:102
     - src/robot_grasp/robotics/control/defaults.py:84
     - src/robot_grasp/robotics/control/mpc.py:105
     - src/robot_grasp/robotics/control/pid.py:86
   - Impact: switching PID <-> MPC changes release shaping semantics independent of target policy intent.

2. High: Scenario target synchronization hard-clamps force target to nonnegative.
   - Evidence: src/robot_grasp/ui/runtime/physics/mixins/loop.py:338
   - Impact: release commands cannot be scenario-authored; state behavior differs between manual and scenario-driven runs.

3. Medium: MPC soft-contact mode selection can chatter under force noise due threshold-only mode detection.
   - Evidence:
     - src/robot_grasp/robotics/control/mpc.py:201
     - src/robot_grasp/robotics/control/mpc.py:204
     - src/tests/test_mpc_controller.py:403
   - Impact: nondeterministic observer-gain switching near threshold depending on noise realization.

4. Medium: Open-loop force path is effectively dead under canonical mode constraints.
   - Evidence:
     - src/robot_grasp/robotics/control/defaults.py:26
     - src/robot_grasp/ui/runtime/physics/mixins/control_lifecycle.py:120
     - src/robot_grasp/ui/runtime/physics/mixins/actuation.py:603
   - Impact: stale branch risk and test blind spots.

### Realism-Risk Findings

1. High: Release scaling mismatch across PID/MPC yields different physical opening response for identical target and contact conditions.
   - Evidence:
     - src/robot_grasp/robotics/control/mpc.py:105
     - src/robot_grasp/robotics/control/pid.py:86

2. Medium: Smart-force filter context floors target to nonnegative and enforces minimum force-cap envelope (`>=2.0`), which can mute release-side sensitivity at low forces.
   - Evidence:
     - src/robot_grasp/ui/runtime/physics/mixins/sensor.py:419
     - src/robot_grasp/ui/runtime/physics/mixins/sensor.py:428

3. Medium: Double filtering (runtime filter + PID measurement LPF) can delay contact onset and release settling around zero target.
   - Evidence:
     - src/robot_grasp/ui/runtime/physics/mixins/sensor.py:439
     - src/robot_grasp/robotics/control/pid.py:69
     - src/robot_grasp/robotics/control/pid.py:195

## 6) Proposed Refactor Plan (2A through 6A)

## Batch 2A - Force-Intent Policy Unification

Goal:
- Make force-intent policy the single source of truth for phase thresholds and command shaping.

Work:
- Remove controller-specific release scaling divergence.
- Centralize release-contact debounce logic behind shared helper/policy primitive.
- Keep explicit constructor fallback semantics but prevent hidden behavior divergence.

Validation focus:
- src/tests/test_pid_controller.py
- src/tests/test_mpc_controller.py
- add policy parity tests for PID/MPC release path.

## Batch 3A - Low-Positive and Near-Zero Robustness

Goal:
- Harden near-zero and low-positive transitions under noisy tactile feedback.

Work:
- Introduce explicit soft-contact mode hysteresis/debounce in MPC mode switching.
- Re-evaluate double-filtering strategy and ensure phase-transition timing remains physically plausible.
- Add deterministic chatter regression checks for mode transitions.

Validation focus:
- existing PID/MPC tests plus new mode-chatter tests.

## Batch 4A - Runtime Wiring and Parameter Surface Cleanup

Goal:
- Eliminate unreachable paths and tighten UI/runtime control contracts.

Work:
- Decide whether open-loop force mode is supported or remove dead runtime branches.
- Align dashboard field surfaces with canonical mode catalog.
- Simplify force-command-mode plumbing if only closed-loop remains in scope.

Validation focus:
- src/tests/test_controller_lifecycle_mpc_horizon_refresh.py
- src/tests/test_runtime_sample_queue.py
- dashboard interaction tests touching control visibility/normalization.

## Batch 5A - Regression and Noise Hardening

Goal:
- Close test gaps around realism and deterministic behavior.

Work:
- Add direct unit tests for `ForceIntentPolicy` (currently no dedicated test file).
- Add cross-controller parity tests for phase selection and release shaping.
- Strengthen MPC contact-mode hysteresis test assertions (no type-only checks).

Validation focus:
- expanded control suite plus runtime queue stability tests.

## Batch 6A - Finalization, Docs, and Handoff

Goal:
- Freeze control contracts and documentation after refactor.

Work:
- Update control-modeling docs and module code-map notes if contracts changed.
- Ensure guardrail-aligned defaults and explicit fallback semantics are documented.
- Produce final risk delta from baseline.

Validation focus:
- full focused control/runtime pack, then broader regression sweep.

## 7) Baseline Test Status

Planned commands:
- /Users/dorianbesson/EDOC/OPT/.venv/bin/python -m pytest src/tests/test_pid_controller.py src/tests/test_mpc_controller.py -q
- /Users/dorianbesson/EDOC/OPT/.venv/bin/python -m pytest src/tests/test_controller_lifecycle_mpc_horizon_refresh.py src/tests/test_runtime_sample_queue.py -q

Result:
- `src/tests/test_pid_controller.py` + `src/tests/test_mpc_controller.py`: 51 passed.
- `src/tests/test_controller_lifecycle_mpc_horizon_refresh.py` + `src/tests/test_runtime_sample_queue.py`: 7 passed.
- Aggregate for required Prompt 1A baseline: 58 passed, 0 failed.

## 8) Exit Criteria Check

1. Audit report exists with severity-ranked findings.
- Satisfied.
2. Refactor candidates are grouped into discrete batches.
- Satisfied (2A through 6A).
3. Threshold inventory identifies contact gating points.
- Satisfied (intentional and implicit thresholds separated).
4. Baseline tests pass.
- Satisfied.
