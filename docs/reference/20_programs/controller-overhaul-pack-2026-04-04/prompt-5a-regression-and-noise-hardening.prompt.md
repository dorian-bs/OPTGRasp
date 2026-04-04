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
- Expand regression coverage for low-force contact, noise robustness, and phase transitions.
- Ensure the overhaul is protected against reintroduction of brittle thresholds or oscillatory behavior.

Mandatory context:
- Read docs/reference/20_programs/controller-overhaul-pack-2026-04-04/shared-context.md first.

Primary scope:
- src/tests/test_pid_controller.py
- src/tests/test_mpc_controller.py
- src/tests/test_controller_lifecycle_mpc_horizon_refresh.py
- src/tests/test_runtime_sample_queue.py
- src/tests/test_shared_state_controller_io.py
- src/tests/test_dashboard_helpers.py

Rules:
1. Keep tests deterministic and independent of wall-clock timing.
2. Prefer behavior contracts over fragile implementation-detail assertions.
3. Cover both positive low-force and zero/negative release boundaries.
4. Include representative noise traces for pre-contact and release transitions.
5. Keep runtime-safe bounds as explicit assertions.

Implementation checklist:
1. Add tests for positive low-force contact-seeking behavior.
2. Add tests guarding against command discontinuities in pre-contact shaping.
3. Add tests for noise robustness around phase transitions.
4. Add checks for output bounds and slew-rate limits where missing.
5. Remove redundant/overlapping tests if they reduce clarity.

Validation commands:
- python -m pytest src/tests/test_pid_controller.py src/tests/test_mpc_controller.py -q
- python -m pytest src/tests/test_controller_lifecycle_mpc_horizon_refresh.py src/tests/test_runtime_sample_queue.py -q
- python -m pytest src/tests/test_shared_state_controller_io.py src/tests/test_dashboard_helpers.py src/tests/test_dashboard_mixin_characterization.py -q

Exit criteria:
1. New regression tests cover low-force contact and noise robustness.
2. Existing safety-critical controller and runtime tests remain green.
3. Test set is clearer, with reduced redundancy and strong contract coverage.
