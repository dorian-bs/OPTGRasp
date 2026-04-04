---
type: prompt
status: active
updated: 2026-04-04
tags: [prompt, behavior-change, control, low-force]
decision: 3A
---

# Prompt 3A - Low Positive Force Contact Robustness

## Prompt Text

You are executing OPT controller overhaul batch 3A.

Objective:
- Harden near-zero and low-positive force behavior under noisy contact sensing.
- Eliminate MPC contact-mode chatter risk by adding explicit mode hysteresis/debounce semantics.
- Preserve contact-seeking behavior for strictly positive targets while keeping bounded release behavior for near-zero and negative targets.

Mandatory context:
- Read docs/reference/20_programs/controller-overhaul-pack-2026-04-04/shared-context.md first.
- Read docs/reference/20_programs/controller-overhaul-pack-2026-04-04/prompt-1a-controller-audit-baseline.report.md before editing.

Primary scope:
- src/robot_grasp/robotics/control/force_intent.py
- src/robot_grasp/robotics/control/pid.py
- src/robot_grasp/robotics/control/mpc.py
- src/robot_grasp/ui/runtime/physics/mixins/sensor.py
- src/tests/test_pid_controller.py
- src/tests/test_mpc_controller.py

Behavior contract:
1. target_force > 0.0: controller remains contact-seeking before contact is established.
2. target_force ~= 0.0: release/near-open semantics stay intact.
3. target_force < 0.0: release/open behavior remains explicit and bounded.
4. MPC contact mode cannot flip on single noisy outliers; hysteresis/debounce must be explicit and tested.

Rules:
1. Keep bounded output and max slew-rate guarantees.
2. Do not introduce non-deterministic noise handling.
3. Avoid command discontinuities where higher positive targets can generate weaker closure than lower targets.
4. Preserve realism-first behavior when modifying filter/mode interactions; no hidden clamp broadening.
5. Keep release-side noise debouncing behavior stable unless explicitly improved with tests.

Implementation checklist:
1. Inspect and harden pre-contact shaping/threshold interpolation logic for low positive targets.
2. Add explicit hysteresis/debounce to MPC contact-mode transition logic.
3. Add tests that prove positive low-force targets remain contact-seeking under representative noise traces.
4. Replace type-only contact-mode test assertions with behavioral anti-chatter assertions.
5. Reassess double-filter behavior (runtime smart-force filter + PID internal filter) and document retained/changed rationale.

Validation commands:
- python -m pytest src/tests/test_pid_controller.py src/tests/test_mpc_controller.py -q
- python -m pytest src/tests/test_controller_lifecycle_mpc_horizon_refresh.py src/tests/test_runtime_sample_queue.py -q

Exit criteria:
1. Positive target contact-seeking contract is tested and passing.
2. MPC contact-mode chatter risk from Prompt 1A is mitigated with explicit tests.
3. No low-force pre-contact shaping discontinuity remains.
4. Release semantics still pass existing tests.
