---
type: prompt
status: active
updated: 2026-04-07
version: 1.0
tags: [prompt, refactor, architecture, batch]
name: "Architecture Refactor Prompt Pack"
description: "12 focused refactoring prompts to resolve the architectural debt identified in the 2026-04-07 architecture audit. Execute in order — each prompt is self-contained with prerequisite checks, affected files, validation commands, and rollback guidance."
---

# Architecture Refactor Prompt Pack

Reference: `docs/reviews/architecture-audit-2026-04-07.md`

Execute prompts in order. Each is designed as a single coherent batch. Run the validation command after each batch before proceeding.

---

## Prompt 1 — Break Config-Robotics Dependency Cycle (C3)

**Goal:** Make `config/` a strict foundation layer with zero imports from `robotics/`.

**Affected files:**
- `src/robot_grasp/config/xml/tip_injection.py` → move to `src/robot_grasp/robotics/sensing/xml_injection.py`
- `src/robot_grasp/config/xml/controls.py` → move to `src/robot_grasp/robotics/control/inference/actuator_controls.py`
- `src/robot_grasp/config/scenarios/runtime.py` → move `infer_gripper_force_sign` and `infer_sensor_force_signs` to `src/robot_grasp/robotics/sensing/sign_inference.py`
- `src/robot_grasp/config/scenarios/__init__.py` → remove re-exports of `default_camera_for_xml`, `default_scenario_for_xml`

**Execution:**

1. Read all affected files and their imports fully.
2. Create new target files at the new paths, preserving all logic and docstrings.
3. Update all imports across the codebase that reference the old paths (use `grep -r` for the old module paths).
4. In `config/xml/builder.py`, update the import of `inject_modeled_tip_blocks` to point to `robotics.sensing.xml_injection`.
5. Verify no file in `config/` imports from `robotics/` (search: `from robot_grasp.robotics` in `config/**/*.py`).
6. Delete the moved files from their old locations.
7. Update `config/xml/__init__.py` docstring if it references removed modules.

**Validation:**
```bash
python -m pytest src/tests/test_xml_builder.py src/tests/test_sensor_sign_inference.py src/tests/test_sensor_presets.py src/tests/test_scenario_registry.py -q
python -c "import robot_grasp.config; import robot_grasp.robotics"
```

**Invariant check:** After this change, `grep -r "from robot_grasp.robotics" src/robot_grasp/config/` must return zero results.

---

## Prompt 2 — Extract Optimization Engine from UIOptimizationMixin (C1, C2)

**Goal:** Extract CMA-ES/GA engine logic from the 4,598-line `UIOptimizationMixin` into the `optimization/` package, breaking the optimization → UI inverted dependency.

**Affected files:**
- `src/robot_grasp/ui/dashboard/analysis/optimization.py` (source — read fully first)
- `src/robot_grasp/optimization/core/engine.py` (new — optimization engine)
- `src/robot_grasp/optimization/core/fitness.py` (new — candidate evaluation)
- `src/robot_grasp/optimization/headless_runner.py` (update — use engine.py)

**Execution:**

1. Read `ui/dashboard/analysis/optimization.py` completely.
2. Identify all methods that perform optimization logic without any DearPyGui API calls. These typically include:
   - `_run_optimization_worker` and its inner loops
   - Candidate evaluation functions (`_evaluate_candidate_*`)
   - CMA-ES vector/candidate conversion calls
   - Fitness aggregation and scoring
   - Worker process management (`_ParallelBatchWorkerSession`)
3. Extract these into `optimization/core/engine.py` as a standalone `OptimizationEngine` class that takes a config dict and callback hooks (for progress reporting) — no DearPyGui, no SharedState writes.
4. Extract candidate evaluation into `optimization/core/fitness.py`.
5. Update `UIOptimizationMixin` to be a thin DearPyGui wrapper that instantiates `OptimizationEngine` and wires callbacks to UI updates.
6. Update `headless_runner.py` to use `OptimizationEngine` directly, removing the inheritance from `UIOptimizationMixin` and `UIControlsMixin`.
7. Move bounds ownership: `optimization/variables/registry.py` should define its own search bounds as constants, not proxy them from `ui.runtime.shared.defaults`. Copy the needed default values into the optimization package.

**Validation:**
```bash
python -m pytest src/tests/test_optimization_runtime_speed_scale.py src/tests/test_optimization_scale_normalization.py src/tests/test_optimization_fitness_components.py src/tests/test_optimization_scenario_sampling.py src/tests/test_optimization_evolution_plot_data.py src/tests/test_optimization_parallel_worker_runtime.py -q
```

**Invariant check:** After this change, `grep -r "from robot_grasp.ui" src/robot_grasp/optimization/` must return zero results (no lazy imports either).

---

## Prompt 3 — Extract ContactAnalyzer from PinchTaskEnv (H1)

**Goal:** Reduce `PinchTaskEnv` from 930 to ~400 lines by extracting contact analysis and sensor geometry.

**Affected files:**
- `src/robot_grasp/simulator/pinch_task.py` (refactor)
- `src/robot_grasp/simulator/contact_analysis.py` (new)
- `src/robot_grasp/robotics/sensing/geometry.py` (new)

**Execution:**

1. Read `pinch_task.py` completely.
2. Create `simulator/contact_analysis.py` containing:
   - `ContactAnalyzer` class with methods: `build_descendant_sets`, `body_is_descendant`, `contact_touches_site_branch`, `get_step_contact_index`, `scan_contact_metrics_for_site`, `build_contact_context`
   - The class takes `model` and `data` references plus sensor metadata dicts in its constructor.
3. Create `robotics/sensing/geometry.py` containing:
   - `surface_projection_xy(...)` — cylindrical+hemispherical unwrap
   - `is_right_tip_sensor(sensor_name)` — side detection
   - `sensor_tip_radius_m(config)`, `sensor_tip_length_m(config)`, `sensor_surface_half_length_m(...)` — geometry extraction
4. Move `_prepare_xml_string_for_loading` and `_detect_soft_touch_sensor_names` to `config/xml/parser.py` as public functions.
5. Update `PinchTaskEnv` to compose `ContactAnalyzer` and call the extracted geometry functions.
6. Update test imports.

**Validation:**
```bash
python -m pytest src/tests/test_pinch_task_xml_paths.py src/tests/test_contact_prefilter_fast_obs.py src/tests/test_sensor_physics_models.py -q
```

---

## Prompt 4 — Extract Persistence from SharedState (C4)

**Goal:** Reduce SharedState to a pure thread-safe state container by extracting all JSON I/O into a dedicated `PersistenceService`.

**Affected files:**
- `src/robot_grasp/ui/runtime/shared/state.py` (refactor)
- `src/robot_grasp/ui/runtime/shared/persistence.py` (new)

**Execution:**

1. Read `state.py` completely.
2. Identify all methods that perform file I/O (JSON read/write, file discovery). These include methods with names like `save_*`, `load_*`, `get_saved_*`, `delete_*`, `_normalize_*` (for loaded data).
3. Create `persistence.py` with a `PersistenceService` class that:
   - Takes `persistence_dir` and `optimization_results_dir` in its constructor
   - Contains all extracted save/load/normalize/delete methods
   - Returns pure data (dicts, lists) — does NOT write to SharedState
4. Update SharedState to hold a `self.persistence = PersistenceService(...)` and delegate all I/O calls.
5. Update all callers (in UI mixins) to use `state.persistence.*` for I/O.
6. Ensure locking discipline: SharedState fields are only written under `state.lock`, persistence operations are file-level and do not hold the lock during I/O.

**Validation:**
```bash
python -m pytest src/tests/test_shared_state_controller_io.py -q
```

---

## Prompt 5 — Introduce Controller Base Class (M1, M3, H5)

**Goal:** Eliminate duplicated controller boilerplate and dynamic attribute injection by introducing a `ControllerBase` ABC.

**Affected files:**
- `src/robot_grasp/robotics/control/base.py` (new)
- `src/robot_grasp/robotics/control/pid.py` (refactor)
- `src/robot_grasp/robotics/control/mpc.py` (refactor)
- `src/robot_grasp/robotics/control/defaults.py` (simplify)

**Execution:**

1. Read `pid.py`, `mpc.py`, `force_intent.py`, and `defaults.py` completely.
2. Create `base.py` with a `ControllerBase` ABC that:
   - Declares the 22 force-intent attributes as explicit class attributes (not injected via setattr)
   - Implements `_sync_intent_policy()`, `_apply_open_loop_phase()`, `_update_release_contact_state()` as concrete methods
   - Declares `update()` as an abstract method
   - Initializes `ForceIntentPolicy` and `ReleaseContactState` in `__init__`
3. Update `PIDController` and `RobustGraspMPC` to inherit from `ControllerBase`.
4. Remove `_apply_force_intent_defaults()` from `defaults.py`.
5. Replace `globals().update(_GENERATED)` in `defaults.py` with explicit constant assignments. Use a code generator if needed, but the constants must appear literally in source.
6. Run type checker to verify no attribute access regressions.

**Validation:**
```bash
python -m pytest src/tests/test_pid_controller.py src/tests/test_mpc_controller.py src/tests/test_force_intent_policy.py src/tests/test_controller_lifecycle_mpc_horizon_refresh.py -q
```

---

## Prompt 6 — Split defaults.py Gravity Wells (H2)

**Goal:** Split the three oversized defaults modules into focused units.

**Affected files:**
- `src/robot_grasp/robotics/sensing/defaults.py` → split
- `src/robot_grasp/ui/runtime/shared/defaults.py` → split

**Execution for `sensing/defaults.py`:**

1. Read the file completely.
2. Create `robotics/sensing/constants.py` — pure constants (family sets, default values, model options, tip geometry, material profile catalogs). No functions.
3. Create `robotics/sensing/calibration.py` — `solref_solimp_from_material`, `_piecewise_linear`, `_calibration_curve_points`, contact impedance logic.
4. Keep `robotics/sensing/defaults.py` as a thin re-export facade for backward compatibility (import * from both new files, define `__all__`, add deprecation comment).
5. Update direct imports in other files to point at the specific new module.

**Execution for `ui/runtime/shared/defaults.py`:**

1. Read the file completely.
2. Create `ui/runtime/shared/constants.py` — all `DEFAULT_*`, `*_MIN`, `*_MAX`, `*_BOUNDS` constants. No functions.
3. Move domain conversion functions (`canonical_*`, `mpc_*_to_log10`, `object_material_*`) to either `robotics/control/defaults.py` (for control params) or a new `config/material.py` (for material params).
4. Keep `ui/runtime/shared/defaults.py` as a thin re-export facade.

**Validation:**
```bash
python -m pytest src/tests/ -q
```

---

## Prompt 7 — Add Mixin Interface Contracts (H3)

**Goal:** Define `Protocol` types for the 13 mixin classes, making the implicit `self.*` contracts explicit.

**Affected files:**
- `src/robot_grasp/ui/dashboard/protocols.py` (new)
- `src/robot_grasp/ui/runtime/physics/protocols.py` (new)

**Execution:**

1. Read `ui/dashboard/manager.py` `__init__` to catalog all instance attributes.
2. Read each of the 7 UI mixins. For each, record every `self.xxx` attribute it reads or writes.
3. Create `ui/dashboard/protocols.py` with a `UIManagerProtocol(Protocol)` that declares all shared attributes with types.
4. Add `self: UIManagerProtocol` type annotation to every mixin method signature (PEP 673 Self type or explicit Protocol).
5. Repeat for the 6 physics mixins:
   - Read `ui/runtime/physics/thread.py` `__init__`.
   - Read each mixin.
   - Create `ui/runtime/physics/protocols.py` with `PhysicsThreadProtocol(Protocol)`.
   - Annotate mixin methods.
6. Run mypy/pyright on the mixin files to verify protocol satisfaction.

**Validation:**
```bash
python -m pytest src/tests/ -q
```

---

## Prompt 8 — Externalize Scenario Keyframe Data (M2)

**Goal:** Move inline numeric arrays from `catalog.py` to data files.

**Affected files:**
- `src/robot_grasp/config/scenarios/catalog.py` (refactor)
- `data/scenarios/*.json` (new data files)

**Execution:**

1. Read `catalog.py` completely.
2. For each scenario, extract the keyframe and force-target arrays into `data/scenarios/{scenario_id}.json` with structure:
   ```json
   {
     "channels": ["j1_left", "j2_left", "j1_right", "j2_right", "lift"],
     "keyframes": [[0.0, 0.0, ...], ...],
     "force_targets": [[0.0, 0.5], ...]
   }
   ```
3. Update `catalog.py` to load from JSON at import time (lazy or eager — match current behavior).
4. Remove the inline numpy array literals.
5. Update `config/paths.py` to expose `SCENARIO_DATA_DIR = DATA_ROOT_DIR / "scenarios"`.

**Validation:**
```bash
python -m pytest src/tests/test_scenario_registry.py -q
```

---

## Prompt 9 — Consolidate Test Helpers and Fix Gaps (M5, H4)

**Goal:** Unify duplicate DummyState definitions and add tests for untested physics mixins.

**Affected files:**
- `src/tests/_test_helpers.py` (extend)
- `src/tests/test_physics_actuation.py` (new)
- `src/tests/test_physics_sensor_mixin.py` (new)
- Various test files using inline dummies (refactor)

**Execution:**

1. Read `_test_helpers.py` and the 5 files with inline `_DummyState` definitions.
2. Extend `DummyState` in `_test_helpers.py` to cover the superset of attributes needed by all test files. Use `**kwargs` for flexible attribute setting.
3. Update the 5 files to import from `_test_helpers` instead of defining inline dummies.
4. Create `test_physics_actuation.py`:
   - Test `normalize_pair()` and `distribute_side_command()` (module-level functions in `actuation.py`)
   - Test `_detect_actuator_layout()` with mock MuJoCo models
   - Test `_compute_gripper_commands()` for bilateral and single topologies
5. Create `test_physics_sensor_mixin.py`:
   - Test noise pipeline (`_apply_sensor_measurement_noise`) with fixed seeds
   - Test force filtering (`_apply_abg_force_filter`, `_apply_robust_lpf_force_filter`)
   - Test `_build_channel_classification_cache`
6. Delete `test_hook_python_doc_gate.py` (empty stub).

**Validation:**
```bash
python -m pytest src/tests/ -q
```

---

## Prompt 10 — Clean Up Dead Code and Missing `__all__` (L1-L5)

**Goal:** Remove dead code and add explicit API boundaries.

**Affected files:** Multiple (see checklist below).

**Execution checklist:**

1. **Remove `_TextFormatter`** from `config/runtime_logging.py` (no-op class).
2. **Remove `PassiveMechanicalSensor` alias** from `robotics/sensing/models.py`. Search for usages first; update any that exist to use `IdealSensor`.
3. **Remove dead parameter `scenarios`** from `build_optimization_evolution_spec` in `core/evolution.py`.
4. **Remove dead parameter `category_counts`** from `record_optimization_individual_evolution` in `core/evolution.py`.
5. **Fix optimization `__init__.py` facades**: Either add actual re-exports, or remove the misleading docstrings.
6. **Add `__all__`** to: `config/xml/builder.py`, `config/xml/controls.py` (or its new location), `config/xml/parser.py`, `robotics/control/pid.py`, `robotics/control/mpc.py`, `robotics/sensing/factory.py`, `robotics/sensing/utils.py`.
7. **Remove import-time `mkdir` side effects** from `config/paths.py` — replace with a `ensure_dirs()` function called explicitly by entry points.

**Validation:**
```bash
python -m pytest src/tests/ -q
```

---

## Prompt 11 — Add SharedState Field Declaration (C4 continued)

**Goal:** Make the SharedState cross-thread contract explicit and auditable.

**Affected files:**
- `src/robot_grasp/ui/runtime/shared/state.py` (refactor)

**Execution:**

1. Read `state.py` `__init__` completely.
2. Catalog every attribute into one of four categories:
   - `UI_WRITABLE`: set by UI thread, read by physics thread
   - `PHYSICS_WRITABLE`: set by physics thread, read by UI thread
   - `BOTH_RW`: set by both (should be rare and justified)
   - `INTERNAL`: set and read only within SharedState methods
3. Create a `_FIELD_REGISTRY` dict at module level documenting each field's name, type, default, and ownership category.
4. Add a class-level docstring section to SharedState listing the ownership categories.
5. Add a test in `test_shared_state_controller_io.py` that verifies every attribute in `__init__` appears in `_FIELD_REGISTRY` (no undeclared fields).
6. Add a test that verifies `PhysicsStateSnapshot` fields are a subset of `_FIELD_REGISTRY`.

**Validation:**
```bash
python -m pytest src/tests/test_shared_state_controller_io.py -q
```

---

## Prompt 12 — Update Docs and Agent Definitions Post-Refactor

**Goal:** Align documentation and agentic assets with the new module structure.

**Affected files:**
- `docs/architecture.md` (update)
- `CLAUDE.md` (update project layout)
- `.github/prompts/dispatch.prompt.md` (update paths)
- `.github/prompts/review.prompt.md` (update module references)
- `.github/agents/*.md` (update if module paths changed)

**Execution:**

1. Update `docs/architecture.md`:
   - Module Map section to reflect new file locations
   - Add a "Dependency Rules" section codifying the layer constraints:
     - `config/` must NOT import from `robotics/`, `simulator/`, `optimization/`, `ui/`
     - `robotics/` must NOT import from `simulator/`, `optimization/`, `ui/`
     - `simulator/` must NOT import from `optimization/`, `ui/`
     - `optimization/` must NOT import from `ui/`
   - Update Extension Points table with new file paths
2. Update `CLAUDE.md` Project Layout to reflect moved files.
3. Update `dispatch.prompt.md` and `review.prompt.md` — the review prompt references old flat-file paths like `src/robot_grasp/ui/runtime/shared_state.py`. Update to new package paths.
4. Check each agent definition in `.github/agents/` for stale module path references.
5. Add a CI-enforceable dependency constraint test:
   ```python
   # test_layer_constraints.py
   # For each layer, assert no imports from higher layers exist
   ```

**Validation:**
```bash
python -m pytest src/tests/test_agentic_markdown_governance_contract.py -q
python -m pytest src/tests/ -q
```

---

## Execution Order and Dependencies

```
Prompt 1  (config/robotics cycle)     — foundation, no prerequisites
Prompt 5  (controller base class)     — independent
Prompt 8  (externalize keyframes)     — independent
Prompt 10 (dead code cleanup)         — independent
    ↓
Prompt 3  (extract ContactAnalyzer)   — after Prompt 1 (tip_injection moved)
Prompt 6  (split defaults)            — after Prompt 5 (control defaults simplified)
    ↓
Prompt 2  (extract optimization engine) — after Prompt 6 (defaults split)
Prompt 4  (extract persistence)        — independent
    ↓
Prompt 7  (mixin protocols)           — after Prompts 2, 3, 4 (stabilized interfaces)
Prompt 9  (test consolidation)        — after Prompts 2, 3 (new modules to test)
Prompt 11 (SharedState field registry) — after Prompt 4 (persistence extracted)
    ↓
Prompt 12 (docs update)              — last, after all structural changes
```

**Parallel execution groups:**
- **Group A** (independent): Prompts 1, 5, 8, 10
- **Group B** (after A): Prompts 3, 6
- **Group C** (after B): Prompts 2, 4
- **Group D** (after C): Prompts 7, 9, 11
- **Group E** (after D): Prompt 12
