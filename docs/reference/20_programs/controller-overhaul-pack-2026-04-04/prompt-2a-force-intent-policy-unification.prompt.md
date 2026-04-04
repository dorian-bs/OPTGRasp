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
- Make `force_intent` the single canonical owner of phase and release shaping behavior.
- Remove duplicated PID/MPC release-contact debounce and open-loop phase bookkeeping logic.
- Resolve the high-risk release scaling divergence identified in Prompt 1A (`release_full_scale_force` mismatch between PID and MPC).

Mandatory context:
- Read docs/reference/20_programs/controller-overhaul-pack-2026-04-04/shared-context.md first.
- Read docs/reference/20_programs/controller-overhaul-pack-2026-04-04/prompt-1a-controller-audit-baseline.report.md before editing.

Primary scope:
- src/robot_grasp/robotics/control/defaults.py
- src/robot_grasp/robotics/control/force_intent.py
- src/robot_grasp/robotics/control/pid.py
- src/robot_grasp/robotics/control/mpc.py
- src/tests/test_pid_controller.py
- src/tests/test_mpc_controller.py

Rules:
1. Keep output bounds and fallback behavior unchanged.
2. Keep zero-target and negative-target release semantics explicit and deterministic.
3. Treat any release scaling alignment as intentional behavior change and document impact.
4. Remove duplication by extracting shared policy helpers instead of copying logic between controllers.
5. Ensure config sync keeps bool, int, and float types canonical.

Implementation checklist:
1. Centralize release-contact debounce/state-update behavior behind shared force-intent helper(s).
2. Convert PID and MPC to call shared helpers for policy sync and release-contact state handling.
3. Remove controller-specific release scaling divergence and wire both controllers to one canonical source.
4. Keep existing API/public symbols stable.
5. Add parity tests that prove PID and MPC release shaping behave consistently for matched targets.

Validation commands:
- python -m pytest src/tests/test_pid_controller.py src/tests/test_mpc_controller.py -q
- python -m pytest src/tests/test_controller_lifecycle_mpc_horizon_refresh.py -q

Exit criteria:
1. Prompt 1A high finding on release scaling mismatch is resolved and documented.
2. Duplicated release-contact and force-intent sync logic is removed from PID and MPC.
3. Force-intent synchronization remains centralized and type-safe.
4. Focused controller tests pass with explicit parity coverage.
