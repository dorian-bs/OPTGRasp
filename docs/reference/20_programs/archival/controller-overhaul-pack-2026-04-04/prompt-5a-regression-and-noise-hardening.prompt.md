---
type: prompt
status: active
updated: 2026-04-04
tags: [prompt, tests, regression, robustness]
decision: 5A
---

# Prompt 5A - Regression And Noise Hardening

## Prompt Text

You are executing OPT controller overhaul batch 5A.

Objective:
- Expand regression coverage for low-force contact, noise robustness, and phase transitions using Prompt 1A findings as required contracts.
- Ensure the overhaul is protected against reintroduction of brittle thresholds, controller divergence, and mode chatter.

Mandatory context:
- Read docs/reference/20_programs/controller-overhaul-pack-2026-04-04/shared-context.md first.
- Read docs/reference/20_programs/controller-overhaul-pack-2026-04-04/prompt-1a-controller-audit-baseline.report.md before editing.

Primary scope:
- src/tests/test_force_intent_policy.py
- src/tests/test_pid_controller.py
- src/tests/test_mpc_controller.py
- src/tests/test_controller_lifecycle_mpc_horizon_refresh.py
- src/tests/test_runtime_sample_queue.py
- src/tests/test_shared_state_controller_io.py
- src/tests/test_dashboard_helpers.py
- src/tests/test_scenario_force_target_sync.py

Rules:
1. Keep tests deterministic and independent of wall-clock timing.
2. Prefer behavior contracts over fragile implementation-detail assertions.
3. Cover both positive low-force and zero/negative release boundaries.
4. Include representative noise traces for pre-contact and release transitions.
5. Keep runtime-safe bounds as explicit assertions.
6. Add cross-controller parity checks for shared force-intent behavior.

Implementation checklist:
1. Add direct `ForceIntentPolicy` tests for phase selection, release shaping, and pre-contact monotonicity.
2. Add cross-controller parity tests for shared release and low-force behavior (PID vs MPC).
3. Strengthen MPC anti-chatter coverage to replace weak type-only assertions.
4. Add tests guarding against command discontinuities in pre-contact shaping.
5. Add tests for scenario target-force sign behavior after runtime wiring cleanup.
6. Add checks for output bounds and slew-rate limits where missing.

Validation commands:
- python -m pytest src/tests/test_force_intent_policy.py src/tests/test_pid_controller.py src/tests/test_mpc_controller.py -q
- python -m pytest src/tests/test_controller_lifecycle_mpc_horizon_refresh.py src/tests/test_runtime_sample_queue.py src/tests/test_scenario_force_target_sync.py -q
- python -m pytest src/tests/test_shared_state_controller_io.py src/tests/test_dashboard_helpers.py src/tests/test_dashboard_mixin_characterization.py -q

Exit criteria:
1. New regression tests cover Prompt 1A risk areas: low-force contact, release parity, mode chatter, and scenario sign handling.
2. Existing safety-critical controller and runtime tests remain green.
3. Test set is clearer, with reduced redundancy and strong contract coverage.
