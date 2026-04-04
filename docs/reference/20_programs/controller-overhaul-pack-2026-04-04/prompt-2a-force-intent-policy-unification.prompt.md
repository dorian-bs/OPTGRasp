---
type: prompt
status: active
updated: 2026-04-04
tags: [prompt, refactor, controller, force-intent]
decision: 2A
---

# Prompt 2A - Force Intent Policy Unification

## Prompt Text

You are executing OPT controller overhaul batch 2A.

Objective:
- Consolidate force-intent configuration synchronization into one canonical implementation.
- Remove duplicated sync logic between PID and MPC.
- Preserve deterministic behavior and existing release semantics.

Mandatory context:
- Read docs/reference/20_programs/controller-overhaul-pack-2026-04-04/shared-context.md first.

Primary scope:
- src/robot_grasp/robotics/control/force_intent.py
- src/robot_grasp/robotics/control/pid.py
- src/robot_grasp/robotics/control/mpc.py
- src/tests/test_pid_controller.py
- src/tests/test_mpc_controller.py

Rules:
1. Keep output bounds and fallback behavior unchanged.
2. Keep release/open semantics unchanged for zero and negative targets.
3. Remove duplicate field-sync lists from controller classes.
4. Ensure config sync keeps bool, int, and float types canonical.
5. Document any intentional behavior changes explicitly in code comments and report.

Implementation checklist:
1. Add shared sync helper on ForceIntentPolicy.
2. Convert PID and MPC to call the shared sync helper.
3. Ensure all relevant force-intent fields are initialized in both controllers.
4. Keep existing API/public symbols stable.
5. Add or adjust tests if sync behavior coverage is missing.

Validation commands:
- python -m pytest src/tests/test_pid_controller.py src/tests/test_mpc_controller.py -q
- python -m pytest src/tests/test_controller_lifecycle_mpc_horizon_refresh.py -q

Exit criteria:
1. Duplicated sync logic is removed from PID and MPC.
2. Force-intent sync is centralized and type-safe.
3. No regression in focused controller tests.
