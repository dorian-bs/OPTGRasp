---
type: prompt
status: active
updated: 2026-04-04
tags: [prompt, runtime, ui, integration]
decision: 4A
---

# Prompt 4A - Runtime Wiring And Parameter Surface Cleanup

## Prompt Text

You are executing OPT controller overhaul batch 4A.

Objective:
- Clean up controller/runtime wiring and remove needless parameter plumbing called out by Prompt 1A.
- Keep runtime cadence deterministic and thread-safe.
- Make force-command mode and scenario target-force sign handling explicit and canonical across UI, SharedState, and physics thread.

Mandatory context:
- Read docs/reference/20_programs/controller-overhaul-pack-2026-04-04/shared-context.md first.
- Read docs/reference/20_programs/controller-overhaul-pack-2026-04-04/prompt-1a-controller-audit-baseline.report.md before editing.

Primary scope:
- src/robot_grasp/ui/runtime/physics/mixins/control_lifecycle.py
- src/robot_grasp/ui/runtime/physics/mixins/actuation.py
- src/robot_grasp/ui/runtime/physics/mixins/loop.py
- src/robot_grasp/ui/dashboard/interaction/controls.py
- src/robot_grasp/ui/dashboard/interaction/layout.py
- src/robot_grasp/ui/runtime/shared/defaults.py
- src/tests/test_controller_lifecycle_mpc_horizon_refresh.py
- src/tests/test_runtime_sample_queue.py
- src/tests/test_shared_state_controller_io.py
- src/tests/test_dashboard_helpers.py
- src/tests/test_scenario_force_target_sync.py

Rules:
1. Preserve SharedState lock boundaries and UI-thread constraints.
2. Keep controller initialization and live-sync behavior deterministic.
3. Avoid changing controller math in this batch unless strictly required.
4. Keep parameter names canonical and avoid alias sprawl.
5. For force-command mode: either remove unreachable open-loop plumbing or intentionally re-enable full support with tests; do not leave half-supported states.
6. Scenario target sign behavior must be explicit and documented (no silent sign-clamp behavior changes).

Implementation checklist:
1. Inventory force-command mode flow UI -> SharedState -> PhysicsThread -> actuation branch.
2. Remove duplicate/dead mapping logic and stale open-loop plumbing if unsupported by canonical defaults.
3. Resolve scenario target-force sign contract in runtime sync path and lock the behavior with tests.
4. Keep horizon refresh, controller switch, and reset semantics explicit.
5. Confirm runtime output-limit and max-velocity updates remain bounded.
6. Add focused tests when wiring behavior is changed.

Validation commands:
- python -m pytest src/tests/test_controller_lifecycle_mpc_horizon_refresh.py src/tests/test_runtime_sample_queue.py src/tests/test_scenario_force_target_sync.py -q
- python -m pytest src/tests/test_shared_state_controller_io.py src/tests/test_dashboard_helpers.py src/tests/test_dashboard_mixin_characterization.py -q

Exit criteria:
1. Force-command mode surface is canonical and free of unreachable branches.
2. Scenario target-force sign behavior is explicit, tested, and documented.
3. Parameter flow is simpler and canonical.
4. No thread-safety or lifecycle regressions in focused tests.
5. Runtime wiring remains deterministic under reset and controller switching.
