---
type: report
status: active
updated: 2026-04-07
tags: [audit, architecture, report]
---

# Architecture Audit — src/ Structure, Organisation & Separation

**Date:** 2026-04-07
**Scope:** All Python files under `src/robot_grasp/` and `src/tests/`
**Method:** Full-file reads of every module, import tracing, dependency graph construction, responsibility mapping

---

## 1. Codebase Census

| Package | Files | Lines | Largest file |
|---------|------:|------:|--------------|
| `config/` | 12 | 1,533 | `scenarios/catalog.py` (300) |
| `robotics/` | 19 | 4,683 | `sensing/tip_xml_library.py` (679) |
| `simulator/` | 2 | 1,080 | `pinch_task.py` (1,070) |
| `optimization/` | 7 | 928 | `core/evolution.py` (315) |
| `ui/` | 34 | 19,754 | `dashboard/analysis/optimization.py` (4,598) |
| `tests/` | 42 | ~7,000 | `test_optimization_runtime_speed_scale.py` (~220) |
| **Total** | **116** | **~35,000** | |

**Observation:** The `ui/` package alone holds 56% of all production code. Eight files exceed 1,000 lines.

---

## 2. Dependency Graph — Intended vs. Actual Layering

### Intended layer stack (bottom to top)

```
config  ->  robotics  ->  simulator  ->  optimization  ->  ui
```

### Actual violations

| Violation | Dependency | Type |
|-----------|-----------|------|
| **V1** | `config.scenarios.runtime` -> `robotics.robots.profiles` | Upward (config depends on robotics) |
| **V2** | `config.scenarios.__init__` re-exports `robotics.robots.profiles.*` | Upward re-export |
| **V3** | `config.xml.tip_injection` -> `robotics.sensing.defaults` + `robotics.sensing.tip_xml_library` | Upward (config depends on sensing) |
| **V4** | `config.xml.controls` imports `mujoco` (runtime physics dep in config) | Layer mismatch |
| **V5** | `optimization.headless_runner` -> `ui.dashboard.*` (UIOptimizationMixin, UIControlsMixin) | Inverted (optimization depends on UI) |
| **V6** | `optimization.core.evolution` -> `ui.runtime.shared.defaults` (lazy) | Inverted (optimization depends on UI) |
| **V7** | `optimization.variables.registry` -> `ui.runtime.shared.defaults` (lazy) | Inverted (optimization depends on UI) |

**V1-V3** form a bidirectional cycle: `config <-> robotics`. Python resolves it because the cycles cross submodule boundaries, but architecturally `config` is not a clean foundation layer.

**V5-V7** invert the expected optimization-below-UI layering. The optimization package cannot function without loading UI code.

---

## 3. God Objects

### 3.1 `PinchTaskEnv` (simulator/pinch_task.py — 930 lines, 25+ instance attributes)

Combines four distinct responsibilities:
1. **MuJoCo model loading & caching** — MD5-keyed LRU cache, path/string loading
2. **Sensor metadata extraction** — family classification, tip geometry parsing, descendant tree
3. **Contact physics analysis** — ~500 lines of contact routing, force aggregation, surface projection
4. **Observation pipeline** — reset/step lifecycle, fast + full observation extraction

### 3.2 `SharedState` (ui/runtime/shared/state.py — 1,810 lines, ~200 instance attributes)

Combines:
1. Thread-safe state container (lock-protected fields)
2. Persistence engine (JSON save/load for 7+ data categories)
3. Eval lifecycle coordinator (start_eval / check_eval_target / clear_eval)
4. `PhysicsStateSnapshot` dataclass (~70 fields)

### 3.3 `UIOptimizationMixin` (ui/dashboard/analysis/optimization.py — 4,598 lines)

The single largest file in the project. Combines:
1. DearPyGui optimization panel construction
2. CMA-ES/GA algorithm orchestration
3. Subprocess/worker thread management
4. Fitness evaluation
5. Result visualization (star plots, evolution plots)
6. Progress I/O

### 3.4 `defaults.py` trilogy

Three "defaults" modules act as gravity wells:

| Module | Lines | Consumers |
|--------|------:|-----------|
| `ui.runtime.shared.defaults` | 1,079 | 18+ files |
| `robotics.sensing.defaults` | 658 | 8+ files |
| `robotics.control.defaults` | 325 | 6+ files |

All three mix pure constants with domain conversion logic and canonicalization utilities.

---

## 4. Misplaced Code

### 4.1 Config package hosting robotics logic

| File | Functions | Better home | Reason |
|------|-----------|-------------|--------|
| `config/scenarios/runtime.py` | `infer_gripper_force_sign`, `infer_sensor_force_signs` | `robotics/sensing/` or `robotics/control/inference/` | Physics sign inference, not scenario config |
| `config/xml/controls.py` | `infer_model_actuator_controls` | `robotics/control/inference/` | Compiles MuJoCo models; only mujoco import in config |
| `config/xml/tip_injection.py` | entire module | `robotics/sensing/xml_injection.py` | Deep sensor-domain knowledge, imports from sensing |

### 4.2 UI package hosting optimization engine logic

| File | Functions | Better home | Reason |
|------|-----------|-------------|--------|
| `ui/dashboard/analysis/optimization.py` | `_run_optimization_worker`, `_evaluate_candidate_*`, fitness evaluation, CMA-ES loops | `optimization/` | Engine logic mixed with widget callbacks |
| `ui/runtime/shared/defaults.py` | `canonical_object_material_preset`, `object_material_*`, `mpc_r_to_log10`, `mpc_q_to_log10` | `robotics/control/defaults` or `config/material.py` | Domain conversion logic, not UI defaults |
| `ui/runtime/shared/state.py` | 1,300 lines of JSON persistence | A dedicated `persistence/` service | File I/O on a thread-safe state container |

### 4.3 Optimization package hosting UI shim

| File | Class | Better home | Reason |
|------|-------|-------------|--------|
| `optimization/headless_runner.py` | `HeadlessOptimizationSession(UIOptimizationMixin, UIControlsMixin)` | A dedicated `harness/` layer between optimization and UI | Inherits from UI mixins to fake a dashboard |

### 4.4 Simulator hosting config utility code

| File | Functions | Better home | Reason |
|------|-----------|-------------|--------|
| `simulator/pinch_task.py` | `_prepare_xml_string_for_loading`, `_detect_soft_touch_sensor_names` | `config/xml/` or `robotics/sensing/` | Pure XML parsing, no MuJoCo runtime state |
| `simulator/pinch_task.py` | `_sensor_tip_radius_m`, `_sensor_tip_length_m`, `_surface_projection_xy` | `robotics/sensing/geometry.py` | Pure geometry math |

---

## 5. Coupling Anti-Patterns

### 5.1 Implicit mixin coupling (13 mixins, zero interface contracts)

All 7 UI mixins and 6 physics mixins communicate via implicit `self.*` attribute access. No ABCs, no `Protocol` types, no declared required attributes. Testing a mixin in isolation requires constructing a fake object with dozens of undeclared attributes.

### 5.2 Dynamic attribute injection

`control.defaults._apply_force_intent_defaults(controller)` uses `setattr` to inject 22 attributes onto both PIDController and RobustGraspMPC. The `ForceIntentPolicy.sync_config_from(controller)` reads them back with `getattr`. Renaming any key silently breaks both controllers.

### 5.3 `globals().update()` metaprogramming

`control/defaults.py` dynamically generates ~50+ module-level constants via `globals().update(_GENERATED)`. These constants don't appear in source, breaking IDE navigation, static analysis, and `__all__` expectations.

### 5.4 Duplicated controller boilerplate

PIDController and RobustGraspMPC copy-paste three methods with near-identical logic:
- `_sync_intent_policy()`
- `_apply_open_loop_phase()`
- `_update_release_contact_state()`

### 5.5 Data-as-code

`config/scenarios/catalog.py` embeds ~170 lines of numeric keyframe arrays as Python literals. This is data that should live in a data file (JSON/YAML/NPZ).

---

## 6. Test Organisation Assessment

### 6.1 Structure

- **42 files**, flat directory (no subdirectories)
- **unittest exclusively** — no pytest fixtures, no conftest.py
- **2 shared helpers** (`_test_helpers.py`, `_controller_shared_tests.py`)
- **~430 test functions** across ~65 test classes

### 6.2 Major gaps

~15 source modules have zero dedicated test coverage:

| Category | Untested modules |
|----------|-----------------|
| Config | `paths`, `runtime_logging`, `xml/controls`, `scenarios/runtime` |
| Robotics | `inference/actuator_limits`, `inference/topology`, `sensing/tip_xml_library` |
| UI Runtime | All 6 physics thread mixins (`bootstrap`, `control_lifecycle`, `actuation`, `env`, `sensor`, `loop`) |
| UI Dashboard | `manager`, `camera`, `layout`, `layout_geometry` |
| Optimization | `headless_runner`, `variables/registry` |

### 6.3 Issues

- **Duplicate `_DummyState`**: 5+ files define their own inline dummy instead of reusing `_test_helpers.DummyState`
- **Multi-module tests**: 4 test files cover 3+ modules each, making failures hard to localize
- **Dead file**: `test_hook_python_doc_gate.py` is an empty redirect stub
- **4 pre-existing failures** in `test_optimization_fitness_components.py`

---

## 7. Severity-Ranked Findings

### Critical (architectural debt that blocks clean evolution)

| ID | Finding | Impact |
|----|---------|--------|
| C1 | `UIOptimizationMixin` at 4,598 lines mixes engine + UI | Cannot optimize without loading DearPyGui; untestable engine |
| C2 | Optimization -> UI inverted dependency (V5-V7) | Optimization package is not standalone |
| C3 | Config <-> Robotics bidirectional cycle (V1-V3) | Config is not a clean foundation layer |
| C4 | SharedState at 1,810 lines with ~200 attributes | Undeclared cross-thread contract; impossible to audit thread safety |

### High (significant maintainability debt)

| ID | Finding | Impact |
|----|---------|--------|
| H1 | PinchTaskEnv god object (930 lines, 4 responsibilities) | Contact analysis untestable in isolation |
| H2 | `ui.runtime.shared.defaults` as 1,079-line gravity well | Every change risks ripple effects across 18+ files |
| H3 | 13 mixins with zero interface contracts | Implicit coupling, impossible to refactor safely |
| H4 | No test coverage for physics thread mixins | Core simulation loop untested |
| H5 | Dynamic `globals().update()` in control defaults | Opaque API surface, breaks tooling |

### Medium (code quality and organisation)

| ID | Finding | Impact |
|----|---------|--------|
| M1 | Duplicated controller boilerplate (PID/MPC) | Change in one risks divergence from other |
| M2 | ~170 lines of inline keyframe data in catalog.py | Data-as-code; harder to maintain scenarios |
| M3 | `_apply_force_intent_defaults` attribute injection | Silent breakage on rename |
| M4 | Import-time side effects in `paths.py` (mkdir) | Directory creation on any import |
| M5 | 5+ duplicate `_DummyState` definitions in tests | Maintenance overhead, inconsistent mocking |
| M6 | Dead parameter: `scenarios` in `build_optimization_evolution_spec` | Dead code |
| M7 | `PassiveMechanicalSensor` = `IdealSensor` alias | Confusing; if P1 ≠ Ideal, this is wrong; if P1 = Ideal, remove the alias |

### Low (style and cleanup)

| ID | Finding | Impact |
|----|---------|--------|
| L1 | Missing `__all__` in 8+ modules | Unclear public API boundaries |
| L2 | Unused `typing.Optional` vs `X \| None` mix | Style inconsistency |
| L3 | `_TextFormatter` in runtime_logging is a no-op class | Dead code |
| L4 | `__init__.py` facades in optimization claim re-exports but don't | Misleading docstrings |
| L5 | `test_hook_python_doc_gate.py` is an empty stub | Dead file |

---

## 8. Risk Matrix

| Dimension | Likelihood | Impact | Top contributors |
|-----------|-----------|--------|-----------------|
| **Realism regression** | Medium | Critical | H1 (contact analysis untested), H4 (physics mixins untested) |
| **Determinism breach** | Low | Critical | C4 (SharedState ~200 attrs, no contract) |
| **Maintainability decay** | High | High | C1 (4,598-line file), H2 (defaults gravity well), H3 (implicit mixin coupling) |
| **Thread safety gap** | Medium | Critical | C4, H3 (no mixin interface contracts) |
| **Refactoring breakage** | High | Medium | H5 (globals().update), M3 (setattr injection), H3 |

---

## 9. Recommended Module Map (Target State)

```
src/robot_grasp/
  config/                             # Foundation: paths, logging, scenarios, XML parsing
    paths.py                          # (unchanged)
    runtime_logging.py                # (unchanged)
    scenarios/
      models.py                       # (unchanged)
      catalog.py                      # Move keyframe data to data/scenarios/*.json
      runtime.py                      # Remove infer_*_force_sign -> robotics/
    xml/
      parser.py                       # (unchanged)
      builder.py                      # (unchanged)
      # REMOVE controls.py           -> robotics/control/inference/actuator_controls.py
      # REMOVE tip_injection.py      -> robotics/sensing/xml_injection.py

  robotics/
    control/
      base.py                         # NEW: ControllerBase ABC with shared intent methods
      pid.py                          # Inherits ControllerBase
      mpc.py                          # Inherits ControllerBase
      force_intent.py                 # (unchanged)
      defaults.py                     # Replace globals().update with explicit constants
      inference/
        actuator_limits.py            # (unchanged)
        actuator_controls.py          # NEW: from config/xml/controls.py
        topology.py                   # (unchanged)
    sensing/
      models.py                       # (unchanged, remove PassiveMechanical alias)
      factory.py                      # (unchanged)
      presets.py                      # (unchanged)
      defaults.py                     # Split: constants.py + calibration.py
      utils.py                        # (unchanged)
      geometry.py                     # NEW: surface_projection, tip geometry math
      xml_injection.py                # NEW: from config/xml/tip_injection.py
      tip_xml_library.py              # (unchanged)
    robots/
      profiles.py                     # (unchanged)
      control_plugins.py              # (unchanged)

  simulator/
    pinch_task.py                     # Extract ContactAnalyzer, slim to ~400 lines
    contact_analysis.py               # NEW: ~500 lines of contact routing/force aggregation

  optimization/
    core/
      evolution.py                    # Remove ui_defaults dependency
      engine.py                       # NEW: CMA-ES/GA orchestration from UIOptimizationMixin
      fitness.py                      # NEW: candidate evaluation from UIOptimizationMixin
    variables/
      registry.py                     # Own its bounds (no ui_defaults proxy)
    fitness_accumulator.py            # (unchanged)
    headless_runner.py                # Use engine.py instead of inheriting UI mixins

  ui/
    dashboard/
      manager.py                      # (unchanged)
      helpers/                        # (unchanged)
      interaction/
        camera.py                     # (unchanged)
        controls.py                   # (unchanged)
        layout.py                     # (unchanged)
        runtime.py                    # (unchanged)
      analysis/
        persistence.py                # (unchanged)
        plotting.py                   # (unchanged)
        optimization.py               # SLIM: thin wrapper calling optimization.core.engine
    runtime/
      app.py                          # (unchanged)
      shared/
        defaults.py                   # Split: pure constants + move domain logic out
        state.py                      # Extract PersistenceService, slim to ~600 lines
        persistence.py                # NEW: all JSON I/O from SharedState
        camera.py                     # (unchanged)
      physics/
        thread.py                     # (unchanged)
        sensor_config.py              # (unchanged)
        mixins/                       # (unchanged, add Protocol for mixin contracts)
```
