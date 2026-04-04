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
- Implement explicit behavior change: any strictly positive target force must remain contact-seeking in pre-contact phase.
- Remove or reshape thresholds that effectively require larger targets (for example around 0.5N) to establish contact.
- Improve robustness to pre-contact noise while preserving stability.

Mandatory context:
- Read docs/reference/20_programs/controller-overhaul-pack-2026-04-04/shared-context.md first.

Primary scope:
- src/robot_grasp/robotics/control/force_intent.py
- src/robot_grasp/robotics/control/pid.py
- src/robot_grasp/robotics/control/mpc.py
- src/tests/test_pid_controller.py
- src/tests/test_mpc_controller.py

Behavior contract:
1. target_force > 0.0: controller remains contact-seeking before contact is established.
2. target_force ~= 0.0: release/near-open semantics stay intact.
3. target_force < 0.0: release/open behavior remains explicit and bounded.

Rules:
1. Keep bounded output and max slew-rate guarantees.
2. Do not introduce non-deterministic noise handling.
3. Avoid command discontinuities where higher positive targets can generate weaker closure than lower targets.
4. Keep release-side noise debouncing behavior stable unless explicitly improved with tests.

Implementation checklist:
1. Inspect pre-contact shaping and threshold interpolation logic.
2. Remove discontinuities in low-force command shaping.
3. Add tests that prove positive low-force targets remain contact-seeking.
4. Add tests with pre-contact noise traces to guard against false non-contact behavior.
5. Verify both PID and MPC satisfy the same behavior contract.

Validation commands:
- python -m pytest src/tests/test_pid_controller.py src/tests/test_mpc_controller.py -q
- python -m pytest src/tests/test_controller_lifecycle_mpc_horizon_refresh.py src/tests/test_runtime_sample_queue.py -q

Exit criteria:
1. Positive target contact-seeking contract is tested and passing.
2. No low-force pre-contact shaping discontinuity remains.
3. Release semantics still pass existing tests.
