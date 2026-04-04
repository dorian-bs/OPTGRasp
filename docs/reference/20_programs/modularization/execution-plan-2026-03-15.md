---
type: plan
domain: modularization
status: historical-active
updated: 2026-04-02
tags: [execution-plan, architecture, refactor]
---

# Modularization Execution Plan (2026-03-15)

This plan turns the long-lived modularization program into a concrete delivery sequence with measurable outcomes.

Related:

- [[../../00_home/INDEX|Reference Home]]
- [Modularization Program](./program.md)
- [Codebase Graph Analysis](../../30_reviews/architecture/codebase-graph-analysis.md)

Snapshot refresh source:

- data/plots/architecture/architecture_report.md
- generated at 2026-03-15T12:14:48Z

## 1) Baseline (Refreshed)

- Modules analyzed: 62
- Internal directed edges: 140
- Cyclic components (>1): 1
- Modules in cycles: 6
- Inter-community edges: 71
- Community modularity: 0.535

Tier-1 hotspots (execution-critical):

1. robot_grasp.ui.runtime.physics.thread (0.7473)
2. robot_grasp.ui.dashboard.manager (0.7305)
3. robot_grasp.robotics.control (0.7040)
4. robot_grasp.ui.dashboard.interaction.controls (0.7024)
5. robot_grasp.ui.runtime.physics.mixins.env (0.5391)

Tier-2 hotspots (next wave):

6. robot_grasp.robotics.control.inference.actuator_limits (0.5203)
7. robot_grasp.ui.runtime.app (0.4754)
8. robot_grasp.ui.runtime.shared.defaults (0.4677)
9. robot_grasp.config.scenarios (0.4498)
10. robot_grasp.ui.runtime.physics.mixins.bootstrap (0.4134)

Primary cycle to break first:

- robot_grasp.robotics.control
- robot_grasp.robotics.control.force_intent
- robot_grasp.robotics.control.inference
- robot_grasp.robotics.control.inference.actuator_limits
- robot_grasp.robotics.control.mpc
- robot_grasp.robotics.control.pid

Delta note:

- No quantitative architecture drift vs previous baseline in this plan (same 62/140/1-cycle profile).
- Therefore this refresh is execution-oriented: tighter scope ordering and explicit score targets.

## 2) Outcomes and KPIs

By the end of this plan:

- Cyclic components (>1) reduced from 1 to 0.
- Tier-1 hotspot scores reduced by at least 20 percent.
- Tier-2 hotspot scores reduced by at least 15 percent.
- No behavior regressions in runtime control/sensing/UI tests.
- Fallback behavior remains explicit and test-covered.

Score targets from refreshed baseline:

- physics.thread: <= 0.598
- dashboard.manager: <= 0.584
- robotics.control: <= 0.564
- dashboard.mixins.controls: <= 0.562
- physics.mixins.env: <= 0.431

Acceptance metrics:

- Test gate: python -m pytest src/tests -q is green.
- Architecture gate: rerun analyzer and compare report deltas.
- Batch gate: each batch touches 1-3 hotspot modules max.

## 3) Phase Plan (Updated Priority Order)

### Phase A (Week 1): Control Cycle Elimination

Objective:

- Remove the current 6-module control import cycle while preserving behavior.

Changes:

- Shrink re-export fanout in robot_grasp.robotics.control.__init__.
- Keep force_intent, pid, mpc, and inference imports local where used.
- Remove package-level imports that trigger cross-imports during module init.

Target files:

- src/robot_grasp/robotics/control/__init__.py
- src/robot_grasp/robotics/control/inference/__init__.py
- src/robot_grasp/robotics/control/inference/actuator_limits.py
- direct import call sites under src/robot_grasp/ui/runtime/physics and src/robot_grasp/ui/dashboard

Validation:

- python -m pytest src/tests/test_pid_controller.py src/tests/test_mpc_controller.py -q
- python -m pytest src/tests/test_controller_lifecycle_mpc_horizon_refresh.py -q
- rerun architecture analyzer and verify cycle count becomes 0

### Phase B (Week 2): UI Orchestration Split (Manager + Controls)

Objective:

- Reduce cross-domain fanout in dashboard orchestration.

Changes:

- Move non-UI business logic out of dashboard manager and controls mixin.
- Separate view wiring from state mutation and persistence triggers.
- Keep runtime-app bootstrap thin and deterministic.

Target files:

- src/robot_grasp/ui/dashboard/manager.py
- src/robot_grasp/ui/dashboard/interaction/controls.py
- src/robot_grasp/ui/runtime/app.py

Validation:

- python -m pytest src/tests/test_ui_sensor_override_updates.py src/tests/test_shared_state_controller_io.py -q
- python -m pytest src/tests/test_sensor_global_toggles.py src/tests/test_robot_profile_defaults.py -q

### Phase C (Week 3): Physics Runtime Core Decoupling

Objective:

- Reduce coordinator complexity in physics runtime path.

Changes:

- Keep PhysicsThread as coordinator only (snapshot -> delegate -> publish).
- Move environment bootstrap side effects and reset lifecycles into focused helpers.
- Isolate debug snapshot assembly and publish path.

Target files:

- src/robot_grasp/ui/runtime/physics/thread.py
- src/robot_grasp/ui/runtime/physics/mixins/env.py
- src/robot_grasp/ui/runtime/physics/mixins/bootstrap.py
- src/robot_grasp/ui/runtime/physics/mixins/loop.py

Validation:

- python -m pytest src/tests/test_physics_thread_gripper_mapping.py src/tests/test_shared_state_controller_io.py -q
- python -m pytest src/tests/test_pinch_task_xml_paths.py src/tests/test_xml_builder.py -q

### Phase D (Week 4): Defaults and Scenario Boundary Hardening

Objective:

- Reduce coupling around shared defaults and scenario runtime adapters.

Changes:

- Narrow re-export surface in ui.runtime.shared.defaults.
- Separate scenario interpolation from validation/constraint checks.
- Keep profile/scenario default mapping deterministic and explicit.

Target files:

- src/robot_grasp/ui/runtime/shared/defaults.py
- src/robot_grasp/config/scenarios/__init__.py
- src/robot_grasp/config/scenarios/runtime.py
- src/robot_grasp/config/scenarios/catalog.py

Validation:

- python -m pytest src/tests/test_scenario_registry.py src/tests/test_robot_profile_defaults.py -q
- python -m pytest src/tests/test_shared_state_controller_io.py src/tests/test_xml_builder.py -q

### Phase E (Week 5): SharedState and Persistence Tightening

Objective:

- Reduce mutation surface and schema drift risk in long-lived state.

Changes:

- Introduce typed payload helpers for controller profile, sensor preferences, and setup recipes.
- Centralize schema version checks and migration defaults.
- Keep lock discipline unchanged but narrow write paths.

Target files:

- src/robot_grasp/ui/runtime/shared/state.py
- src/robot_grasp/ui/dashboard/analysis/persistence.py
- src/robot_grasp/ui/dashboard/interaction/controls.py

Validation:

- python -m pytest src/tests/test_shared_state_controller_io.py src/tests/test_ui_sensor_override_updates.py -q
- python -m pytest src/tests/test_sensor_global_toggles.py src/tests/test_robot_profile_defaults.py -q

## 4) Batch Rules (Mandatory)

For every batch:

1. Limit scope to one objective and 1-3 hotspot modules.
2. Run focused tests first, then full suite.
3. Rerun architecture analysis and record hotspot/cycle deltas.
4. Update docs when interface contracts change.
5. Keep fallbacks explicit; never silently change behavior.

## 5) Reporting Template Per Batch

Use this block in PR/task notes:

Branch:
Focus modules:
Objective:
Behavioral changes:
Tests run and result:
Architecture delta (hotspot/cycle):
Risks:
Next action:

## 6) Immediate Next Action

Start Phase A with one small batch:

- Remove high-risk package-level re-exports in robotics.control surface.
- Preserve external symbols that runtime imports today.
- Verify cycle count is reduced before starting Phase B.
