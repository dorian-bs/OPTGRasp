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
- Clean up controller/runtime wiring and remove needless parameter plumbing.
- Keep runtime cadence deterministic and thread-safe.
- Ensure controller parameter surfaces remain canonical between UI, SharedState, and physics thread.

Mandatory context:
- Read docs/reference/20_programs/controller-overhaul-pack-2026-04-04/shared-context.md first.

Primary scope:
- src/robot_grasp/ui/runtime/physics/mixins/control_lifecycle.py
- src/robot_grasp/ui/runtime/physics/mixins/actuation.py
- src/robot_grasp/ui/dashboard/interaction/controls.py
- src/robot_grasp/ui/runtime/shared/defaults.py
- src/tests/test_controller_lifecycle_mpc_horizon_refresh.py
- src/tests/test_runtime_sample_queue.py
- src/tests/test_shared_state_controller_io.py
- src/tests/test_dashboard_helpers.py

Rules:
1. Preserve SharedState lock boundaries and UI-thread constraints.
2. Keep controller initialization and live-sync behavior deterministic.
3. Avoid changing controller math in this batch unless strictly required.
4. Keep parameter names canonical and avoid alias sprawl.
5. Add structured logging events for any new runtime decision points.

Implementation checklist:
1. Inventory control parameter flow UI -> SharedState -> PhysicsThread -> controller instance.
2. Remove duplicate or dead parameter mapping logic.
3. Keep horizon refresh, controller switch, and reset semantics explicit.
4. Confirm runtime output-limit and max-velocity updates remain bounded.
5. Add focused tests when wiring behavior is changed.

Validation commands:
- python -m pytest src/tests/test_controller_lifecycle_mpc_horizon_refresh.py src/tests/test_runtime_sample_queue.py -q
- python -m pytest src/tests/test_shared_state_controller_io.py src/tests/test_dashboard_helpers.py src/tests/test_dashboard_mixin_characterization.py -q

Exit criteria:
1. Parameter flow is simpler and canonical.
2. No thread-safety or lifecycle regressions in focused tests.
3. Runtime wiring remains deterministic under reset and controller switching.
