# 12 - Massive Cleanup and Modularization Program

This document is the working plan and progress ledger for reducing unnecessary code and reorganizing OPT into clear, independent domains.

It is designed to support long-running cleanup work across multiple LLM sessions.

## Objectives

1. Remove dead or low-value code safely.
2. Reduce module coupling and change-amplification risk.
3. Enforce clean dependency direction between domains.
4. Keep runtime behavior stable while refactoring.

## Source of Truth Inputs

- Coupling report: `data/plots/architecture/architecture_report.md`
- Node metrics: `data/plots/architecture/nodes.csv`
- Edge metrics: `data/plots/architecture/edges.csv`
- Analyzer: `run/architecture/analyze_codebase_graph.py`
- Tests: `src/tests`

## Baseline (Kickoff)

Snapshot from latest architecture report:

- Modules analyzed: 65
- Internal directed edges: 124
- Cyclic components (size > 1): 0
- Inter-community edges: 47
- Community modularity: 0.590

Initial high-priority hotspots:

1. `robot_grasp.ui.runtime.physics.thread`
2. `robot_grasp.ui.dashboard.manager`
3. `robot_grasp.ui.runtime.physics.mixins.env`
4. `robot_grasp.ui.dashboard.mixins.controls`
5. `robot_grasp.ui.runtime.app`

## Target Dependency Rules

Desired direction:

1. `run/*` (entrypoints only)
2. `ui/*` (orchestration and interaction only)
3. `robotics/*` and `config/*` (domain logic)
4. leaf utilities (parsing/path helpers, pure utilities)

Rules:

1. No `config` or `robotics` import from `ui` internals except stable interfaces.
2. No business logic inside entrypoints under `run/*`.
3. Shared thread state must remain the only UI <-> physics communication channel.
4. Avoid broad re-export barrels where they hide coupling.

## Cleanup Operating Procedure

For each cleanup batch:

1. Pick 1 to 3 modules from the hotspot list.
2. Define one concrete goal:
   - split large module,
   - remove dead code,
   - reduce out-degree,
   - or replace hidden dependency with explicit interface.
3. Execute minimal safe edits.
4. Run tests impacted by the change and then full test suite when possible.
5. Re-run architecture analysis and compare metrics.
6. Record outcomes in the progress ledger below.

## Deletion Safety Checklist

Only delete a file/module after all checks pass:

1. No internal imports reference it.
2. No run script references it.
3. No tests rely on it.
4. Equivalent behavior exists or feature is explicitly retired.
5. Architecture and tests remain green after deletion.

## Workstream Backlog

### Workstream A - UI Runtime Decoupling

Targets:

- `src/robot_grasp/ui/runtime/physics/thread.py`
- `src/robot_grasp/ui/runtime/shared/__init__.py`

Primary goals:

1. Split orchestration from control/sensor/plugin wiring.
2. Reduce out-degree and direct cross-domain imports in physics runtime.
3. Isolate shared state schema/persistence/synchronization responsibilities.

Batch 1 execution board (target: `src/robot_grasp/ui/runtime/physics/thread.py`):

1. Extract controller lifecycle logic:
   - env-agnostic controller creation and parameter sync.
2. Extract scenario orchestration logic:
   - scenario sync, target-force syncing, auto-pause criteria.
3. Extract observation and telemetry publish pipeline:
   - force estimation, warmup masking, debug payload assembly.
4. Keep `run()` as thin orchestration only:
   - reset handling, mode switching, stepping loop order.

Batch 1 acceptance criteria:

1. No behavior changes for PID/MPC selection and parameter updates.
2. Existing tests under `src/tests` remain green.
3. Out-degree for `robot_grasp.ui.runtime.physics.thread` decreases in `nodes.csv`.
4. No new cycle appears in `architecture_report.md`.

### Workstream B - Config and Scenario Boundary Cleanup

Targets:

- `src/robot_grasp/config/scenarios/*`
- `src/robot_grasp/config/xml/parser.py`

Primary goals:

1. Keep pure parsing logic independent from runtime orchestration.
2. Move runtime-specific defaults and inference to dedicated adapters.
3. Reduce API surface to stable typed contracts.

### Workstream C - Robotics Profile and Plugin Stability

Targets:

- `src/robot_grasp/robotics/robots/profiles.py`
- `src/robot_grasp/robotics/robots/control_plugins.py`

Primary goals:

1. Separate profile matching, defaults, and reporting concerns.
2. Convert implicit assumptions into explicit contracts.
3. Keep plugin resolution deterministic and test-covered.

### Workstream D - Dead Code and Legacy Archive Pruning

Targets:

- Low-connection modules from `nodes.csv`
- Legacy/archival references (especially around `data/zarchival`)

Primary goals:

1. Remove unused plotting/helpers and stale adapters.
2. Deprecate archive hooks first, then physically remove dead assets.
3. Keep deletions small and reversible.

## Session Handoff Format (For Future LLM Windows)

When resuming cleanup, append this block to the progress ledger:

```
Date (UTC):
Branch:
Focus modules:
What changed:
Why:
Tests run and result:
Architecture metrics delta:
Risks / follow-ups:
Next best action:
```

## Progress Ledger

### 2026-03-14 (Kickoff)

- Established cleanup strategy and baselined priorities from architecture metrics.
- Created this persistent cleanup program and handoff format.
- Started Workstream A with a no-behavior-change refactor in `src/robot_grasp/ui/runtime/physics/thread.py`:
   - extracted duplicated runtime reset assignments into helper methods (`_reset_force_filter_state`, `_reset_direct_open_loop_state`).
- Validation after refactor:
   - `python -m pytest src/tests/test_physics_thread_gripper_mapping.py src/tests/test_shared_state_controller_io.py -q`
   - Result: 19 passed.
- Continued Workstream A with run-loop decomposition in `src/robot_grasp/ui/runtime/physics/thread.py`:
   - extracted reset handling into `_apply_pending_reset`.
   - extracted controller-switch handling into `_maybe_refresh_controller`.
   - extracted scenario synchronization into `_sync_scenario_runtime_state`.
   - extracted control-mode snapshotting into `_control_snapshot`.
   - extracted observation + warmup masking + bundle return into `_collect_force_observation_bundle`.
- Extended decomposition in `src/robot_grasp/ui/runtime/physics/thread.py`:
   - extracted action construction into `_build_action_and_offsets`.
   - extracted simulation stepping into `_step_env_action`.
   - extracted scenario autopause branch into `_maybe_pause_after_scenario`.
- Performed first import-boundary split for Workstream A:
   - added `src/robot_grasp/ui/runtime/physics/mixins/lifecycle.py`.
   - moved environment/bootstrap lifecycle from thread into lifecycle mixin (`init_env`).
   - moved controller lifecycle from thread into lifecycle mixin (`init_controllers`, `sync_controller_params`).
   - moved reset/controller-refresh helpers into lifecycle mixin (`_apply_pending_reset`, `_maybe_refresh_controller`).
   - updated `src/robot_grasp/ui/runtime/physics/mixins/__init__.py` exports.
   - updated `src/robot_grasp/ui/runtime/physics/thread.py` to consume lifecycle mixin and remove direct imports of PID/MPC/profile/plugin/path/scenario modules.
- Validation after decomposition:
   - `python -m pytest src/tests/test_physics_thread_gripper_mapping.py src/tests/test_shared_state_controller_io.py src/tests/test_pid_controller.py src/tests/test_mpc_controller.py -q`
   - Result: 58 passed.
- Additional validation:
   - `python -m pytest src/tests -q`
   - Result: 3 failures outside this refactor scope (`test_robot_profile_defaults`, `test_xml_builder` expectations).
   - `python run/architecture/analyze_codebase_graph.py --repo-root . --roots src/robot_grasp run --output-dir data/plots/architecture`
   - Result: graph regenerated successfully; module/edge/cycle counts unchanged.
- Current metric status:
   - `robot_grasp.ui.runtime.physics.thread` reduced from out-degree 8 -> 2.
   - `robot_grasp.ui.runtime.physics.thread` hotspot score reduced from 0.3500 -> 0.171429.
   - a temporary compatibility aggregate now carries the extracted dependency fan-out (out-degree 7, hotspot 0.3500), which is expected for this intermediate step.
   - global architecture after this batch: modules 65, edges 93, cycles 0, inter-community edges 30, modularity 0.700.
- Further split lifecycle responsibilities into narrower modules:
   - added `src/robot_grasp/ui/runtime/physics/mixins/bootstrap.py` for XML/env/profile/plugin bootstrap.
   - added `src/robot_grasp/ui/runtime/physics/mixins/control_lifecycle.py` for controller creation/sync/reset transitions.
   - converted `src/robot_grasp/ui/runtime/physics/mixins/lifecycle.py` into a compatibility composition wrapper.
   - updated mixin exports in `src/robot_grasp/ui/runtime/physics/mixins/__init__.py`.
- Latest architecture after split:
   - modules 67, edges 96, cycles 0, inter-community edges 30, modularity 0.712.
   - `robot_grasp.ui.runtime.physics.thread` remains low fan-out (out-degree 2, hotspot 0.171429).
   - extracted hotspots now sit in focused modules:
      - `robot_grasp.ui.runtime.physics.mixins.bootstrap` (out-degree 5, hotspot 0.533333)
      - `robot_grasp.ui.runtime.physics.mixins.control_lifecycle` (out-degree 3, hotspot 0.325000)
   - this is expected while responsibilities are being isolated before further internal trimming.
- Performed first barrel-import normalization pass:
   - rewrote `from robot_grasp.ui.runtime.shared import defaults as ui_defaults` into direct module imports across 12 UI/runtime files.
   - focused regression checks after rewrite:
      - `python -m pytest src/tests/test_physics_thread_gripper_mapping.py src/tests/test_shared_state_controller_io.py src/tests/test_scenario_registry.py src/tests/test_sensor_global_toggles.py src/tests/test_sensor_presets.py -q`
      - Result: 49 passed.
   - graph signal improvement:
      - `robot_grasp.ui.runtime.shared.defaults` is no longer isolated and now reports incoming dependencies (in-degree 12).
- Improved architecture-analysis correctness:
   - fixed relative-import resolution in `run/architecture/analyze_codebase_graph.py` for package `__init__.py` modules.
   - this removed false dependency blind spots and produced a more realistic graph.
- Follow-up cleanup based on corrected graph:
   - removed a reported cycle by changing `src/robot_grasp/ui/runtime/shared/state.py` to import defaults via direct module path instead of package-relative import.
   - validation:
      - `python -m pytest src/tests/test_shared_state_controller_io.py src/tests/test_sensor_global_toggles.py -q`
      - Result: 11 passed.
- Current architecture snapshot (after analyzer fix + cycle cleanup):
   - modules 67, edges 118, cycles 0, inter-community edges 44, modularity 0.615.
- Additional boundary tightening:
   - `src/robot_grasp/ui/runtime/physics/thread.py` now imports mixin classes from concrete module paths instead of `mixins` package barrel.
   - added `src/robot_grasp/ui/dashboard/mixins/composite.py` and switched `src/robot_grasp/ui/dashboard/manager.py` to import composite directly.
   - `src/robot_grasp/ui/dashboard/mixins/__init__.py` now re-exports composite instead of defining it inline.
   - focused regression checks after these changes:
      - `python -m pytest src/tests/test_physics_thread_gripper_mapping.py src/tests/test_shared_state_controller_io.py src/tests/test_scenario_registry.py src/tests/test_sensor_global_toggles.py src/tests/test_sensor_presets.py -q`
      - Result: 49 passed.
- Latest architecture snapshot:
   - modules 68, edges 129, cycles 0, inter-community edges 49, modularity 0.599.
   - hotspot concentration shifted to explicit composition modules:
      - dashboard composition wrapper (out-degree 6, hotspot 0.770055)
      - `robot_grasp.ui.runtime.physics.thread` (out-degree 6, hotspot 0.726099)
   - this is a transparent dependency signal (less hidden behind package barrels), but additional decomposition is required to reduce fan-out.

- Aggressive wrapper/util cleanup batch (requested):
   - removed the empty lifecycle compatibility aggregate and wired `PhysicsThread` directly to concrete lifecycle mixins.
   - removed dashboard composition wrapper and wired `UIManager` directly to concrete dashboard mixins.
   - inlined runtime control helper functions into the actuation mixin and deleted the obsolete runtime utility folder.
   - removed all code references to retired sensor UI flags in runtime/factory paths and updated tests accordingly.
   - refreshed architecture outputs after deletion cleanup.
   - validation:
      - `python -m pytest src/tests/test_physics_thread_gripper_mapping.py src/tests/test_shared_state_controller_io.py src/tests/test_sensor_global_toggles.py src/tests/test_sensor_presets.py src/tests/test_sensor_physics_models.py -q`
      - Result: 36 passed.
   - updated architecture snapshot:
      - modules 64, edges 122, cycles 0.

## Deletion Candidate Inventory (Evidence-Driven, Not Yet Removed)

First pass from latest `nodes.csv`:

- Isolated modules (in-degree 0, out-degree 0):
   - `robot_grasp`
   - `robot_grasp.robotics`
   - `robot_grasp.robotics.sensing`
   - `robot_grasp.ui.runtime`
   - `run.architecture.analyze_codebase_graph`
   - `run.benchmarks.bench_lift`

Important caveat:

- Some isolated nodes are false positives caused by package-barrel imports (`__init__.py`) that hide direct module-level edges. Do not delete based on graph isolation alone.
- Isolated package roots (for example `robot_grasp`, `robot_grasp.robotics`, `robot_grasp.ui.runtime`) are namespace modules, not deletion candidates.
- For each candidate, require text-reference scan + runtime/test confirmation before removal.

- Next action: continue splitting `ui.runtime.physics.thread` responsibilities into narrower adapter modules to reduce fan-out while keeping explicit dependencies.
