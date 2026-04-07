# LLM Agentic Development Debt -- Full Codebase Audit Report

**Date:** 2026-04-07
**Scope:** All 85 project Python files, 40 test files, 60 governance files
**Branch:** `alphaVersion`

---

## Executive Summary

This codebase shows 7 systemic patterns of LLM agentic development debt, totaling **~180 individual findings** across all modules. The debt falls into three tiers:

| Tier | Pattern | Est. Files Affected | Impact |
|------|---------|-------------------|--------|
| **Critical** | Dead `__init__.py` re-export facades | 15 init files | Import-time cost, false API surface, prevents module cleanup |
| **Critical** | Dual-representation defaults (dict + constants) | 2 large defaults files | Every new param requires 4+ edits |
| **Critical** | Copy-paste code across controllers & tests | ~20 files | Blocks any refactoring of controller/test interfaces |
| **High** | Defensive coding that masks bugs | ~30 files | Silent failures, impossible-to-trigger fallbacks |
| **High** | Test suite blocks code evolution | ~40 test files | Tests enforce old interfaces, not behavior |
| **Medium** | Over-engineered governance (60 files for 75 src files) | `.github/` | Maintenance overhead exceeds code overhead |
| **Low** | LLM boilerplate docstrings | All files | `"""Execute foo."""` everywhere |

---

## I. DEAD RE-EXPORT FACADES (15 `__init__.py` files)

Every package has an `__init__.py` that re-exports symbols, but **zero consumers** use the package-level import. All callers import directly from submodules.

| Package `__init__.py` | Symbols Re-exported | Actual Consumers via Facade |
|----------------------|--------------------|-----------------------------|
| `robot_grasp/config/` | 7 path constants | 0 |
| `robot_grasp/config/xml/` | 6 functions | 0 |
| `robot_grasp/optimization/` | 5 (incl. lazy wrappers) | 0 |
| `robot_grasp/optimization/core/` | 10 | 0 |
| `robot_grasp/optimization/variables/` | 8 | 0 |
| `robot_grasp/robotics/control/` | 13 | 0 |
| `robot_grasp/robotics/control/inference/` | 7 | 0 |
| `robot_grasp/robotics/robots/` | 14 | 0 |
| `robot_grasp/robotics/sensing/` | 21 (lazy `__getattr__`) | 0 |
| `robot_grasp/simulator/` | 1 (`PinchTaskEnv`) | 0 |
| `robot_grasp/ui/` | 1 (`UIManager`) | 0 |
| `robot_grasp/ui/dashboard/analysis/` | 2 mixins | 0 |
| `robot_grasp/ui/dashboard/interaction/` | 4 mixins | 0 |
| `robot_grasp/ui/runtime/physics/mixins/` | 6 mixins | 0 |

**Exception:** `robot_grasp/ui/runtime/shared/__init__.py` IS used by 7 callers for `SharedState`.
**Exception:** `robot_grasp/config/scenarios/__init__.py` IS partially used.

**Fix:** Strip all dead facades to bare namespace markers (`"""Package docstring."""` only).

---

## II. DUAL-REPRESENTATION DEFAULTS

### `control/defaults.py` (~290 lines)
Every value exists twice: once in a section dict (`FORCE_INTENT_DEFAULTS["pre_contact_force_threshold"]`) and once as a module constant (`FORCE_INTENT_PRE_CONTACT_FORCE_THRESHOLD`). ~50 constants are derived from ~5 dicts.

### `sensing/defaults.py` (~340 lines)
Same pattern: `SENSOR_MODEL_DEFAULTS`, `TIP_BACKEND_DEFAULTS`, etc. + matching module constants.

### PID/MPC Controller `__init__` (~30 duplicated lines each)
Both `PIDController.__init__` and `RobustGraspMPC.__init__` copy every `FORCE_INTENT_*` constant into instance attributes verbatim. Any new field requires edits in 4 places: dict, constant, PID init, MPC init.

**Fix:** Pick ONE representation. Use dicts as canonical source, derive constants programmatically, or eliminate dicts. Have controllers use `ForceIntentPolicyConfig` directly instead of copying fields.

---

## III. COPY-PASTE CODE

### 3.1 Controller Tests (PID vs MPC)
9 behavioral test methods are nearly identical between `test_mpc_controller.py` and `test_pid_controller.py`, differing only in constructor calls.

### 3.2 Profile Scripts (4 files)
`_safe_mean`, `_aggregate_dict_means`, `_wait_for_runtime`, `_request_reset_and_wait`, `discover_xmls`, `_parse_csv_floats/ints` -- each defined 2-5 times across `profile_unified.py`, `profile_mpc_rate_horizon_speed.py`, `profile_max_timescale.py`, `profile_parallel_optimization.py`.

### 3.3 Hook Scripts (3 files)
~300 lines of identical utility code (`EDIT_TOOL_NAMES`, payload reading, tool detection, path normalization) duplicated across all 3 hook scripts.

### 3.4 `_DummyState` Inner Classes (5x in one file)
`test_optimization_runtime_speed_scale.py` defines 5 separate `_DummyState` inner classes inside test methods.

### 3.5 Identical Sensor Classes
`IdealSensor` and `PassiveMechanicalSensor` are 100% functionally identical (~80 lines each).

### 3.6 `_sync_release_contact_cache` Duplicated
Identically defined in both `pid.py` and `mpc.py` to mirror canonical state into "legacy attributes."

**Fix:** Extract shared helpers, parametrize tests, collapse identical classes, create `_profiler_utils.py` and `_hook_common.py`.

---

## IV. DEFENSIVE CODING THAT MASKS BUGS

### 4.1 Overly Broad Exception Handling (~40 instances)
```python
try:
    parent = int(self.model.body_parentid[current])
except (TypeError, ValueError, IndexError, AttributeError):  # 3 of 4 are impossible
    return False
```
MuJoCo model arrays never raise `TypeError`, `ValueError`, or `AttributeError` on indexed access. The 4-exception catch repeats 12+ times in `pinch_task.py` alone, plus throughout `controls.py`, `mpc.py`, and `defaults.py`.

### 4.2 `getattr` with Fallbacks for Always-Present Attributes
```python
float(getattr(self, "nominal_pre_contact_velocity_scale", control_defaults.FORCE_INTENT_...))
```
The attribute is set 20 lines above in the same `__init__`. ~50 instances across config, optimization, and UI modules.

### 4.3 Redundant Type Coercions
```python
xml_index = int(len(results))    # len() returns int
result_prefix=str(args.result_prefix or "")  # already str
float(float(lo))                 # double float()
```
~100 instances across all modules.

### 4.4 Redundant `isinstance` After Early Return
```python
if not isinstance(cfg, dict):
    return default
tip_xml = cfg.get("tip_xml", {}) if isinstance(cfg, dict) else {}  # Already guaranteed dict
```
~10 instances in `pinch_task.py`.

### 4.5 `try/except Exception: pass` (Silent Swallowing)
- `headless_runner.py:117`: Progress file write
- `headless_runner.py:137`: Controller profile load
- `profile_unified.py:723`: Preference loading
- `mpc.py:216`: Solver selection fallback

**Fix:** Narrow exceptions to what can actually occur. Remove redundant coercions. Remove `getattr` where attribute is guaranteed. Log on catch instead of `pass`.

---

## V. TEST SUITE BLOCKS CODE EVOLUTION

### 5.1 Tests Enforce Private APIs
Tests extensively call `mpc._release_in_contact`, `mpc._sync_intent_policy()`, `worker._map_gripper_command_to_ctrl()`, `env._sensor_body_descendants`, etc. Any internal refactor breaks tests even if behavior is preserved.

### 5.2 Tests That Test Python Stdlib
- `test_rng_seeded_produces_deterministic_sequence`: Verifies `random.Random(42)` determinism
- `test_global_scored_heap_bounded`: Verifies `heapq` behavior
- `test_as_completed_imported`: Verifies `concurrent.futures.as_completed` is callable

### 5.3 `inspect.signature` on Private Functions
```python
sig = inspect.signature(opt_mod._parallel_batch_worker_init)
self.assertIn("stop_event", params)
```
Tests the parameter list of a private function -- a breadcrumb from the LLM verifying its own refactoring.

### 5.4 Defensive `getattr` in Test Assertions
```python
int(getattr(ui_defaults, "DEFAULT_OPTIMIZATION_PARALLEL_WORKERS", 1))
```
The fallback makes the assertion pass regardless of whether the constant exists. ~20 instances across 4 test files.

### 5.5 Legacy Compatibility Tests as Permanent Contracts
Tests that verify old payload formats (`schema_version: 1`), legacy key names (`N1_bent`), and fallback behaviors are encoded as permanent assertions rather than migration tests.

### 5.6 "Legacy Attributes" Exist Only for Tests
`_sync_release_contact_cache` mirrors canonical state into legacy scalar attributes (`_release_force_filtered`, `_release_in_contact`, etc.) that are ONLY read by tests, not production code.

**Fix:** Test observable behavior, not implementation. Delete stdlib tests. Replace `getattr` with direct imports. Move legacy tests to `test_legacy_migration.py` with clear removal timeline. Remove legacy attributes and update tests.

---

## VI. DEAD CODE & UNUSED PARAMETERS

### Dead Stub Functions
| Function | File | Issue |
|----------|------|-------|
| `sensor_measurement_bounds()` | `sensing/utils.py:136` | Always returns `None` |
| `sensor_force_bounds()` | `sensing/utils.py:142` | Always returns `None` |
| `infer_is_electrical_model()` | `sensing/factory.py:53` | Always returns `False` |
| `low_force_velocity_limit()` | `force_intent.py:308` | Zero callers |
| `should_damp_observer()` | `force_intent.py:318` | Zero callers |
| `open_loop_direct_command()` | `force_intent.py:323` | Only called from tests |
| `set_sensor_context()` | `pinch_task.py:928` | Zero callers |
| `clear_sensor_context()` | `pinch_task.py:945` | Zero callers |
| `_candidate_category_value()` (static) | `optimization.py:1215` | Zero callers |
| `_selected_control_modes()` | `optimization.py:1175` | Zero callers |
| `default_controller_profile_for_xml()` | `profiles.py:317` | Always returns `None` |

### Unused Parameters (kept "for API stability")
| Function | File | Discarded Param |
|----------|------|----------------|
| `list_sensor_model_options()` | `utils.py:21` | `data_dir` |
| `recommended_model_for_sensor()` | `presets.py:100` | `xml_rel_path`, `fallback_index`, `total` |
| `infer_pid_gain_bounds()` | `actuator_limits.py:92` | `xml_rel_path` |
| `infer_binding_spec()` | `profiles.py:325` | `xml_rel_path` |
| `_parse_sensor_groups()` | `optimization.py:771` | `raw_text` |
| `normalize_sensor_overrides_for_recipe()` | `persistence_payloads.py:171` | `sensor_defaults_module` |
| `_tip_profile_field_for_body()` | `controls.py:688` | `tip_body_type` |

### Dead Constants/Aliases
| Constant | File | Issue |
|----------|------|-------|
| `CONFIG_DIR` | `paths.py:30` | Never imported |
| `CONTROLLER_CONFIG_DIR` | `paths.py:33` | Backward-compat alias for `RUNTIME_PERSISTENCE_DIR` |
| `PLOTS_DIR` | `paths.py` | Defined, directory created, never read |
| `default_controller_profile` | `profiles.py` | Always `None` on every `RobotProfile` |

### Dead Imports
| Import | File |
|--------|------|
| `import math` | `profile_max_timescale.py:26` |
| `import math` | `analyze_codebase_graph.py:22` |
| `import math` | `profile_unified.py:26` |
| `discover_optimizable_xmls` | `profile_max_timescale.py:43` |

**Fix:** Remove all dead functions, parameters, constants, and imports.

---

## VII. PASS-THROUGH WRAPPERS (Functions That Do Too Little)

| Wrapper | File | Delegates To |
|---------|------|-------------|
| `default_scenario_for_xml()` | `catalog.py:293` | `profile_default_scenario_for_xml()` |
| `default_camera_for_xml()` | `catalog.py:298` | `profile_default_camera_for_xml()` |
| `_read_xml_custom_numeric()` | `topology.py:51` | `read_custom_numeric()` |
| `infer_sensor_family()` | `factory.py:43` | `sensor_defaults.infer_sensor_family()` |
| 5 `@staticmethod` wrappers | `optimization.py:1203-1254` | Identical module functions |
| `_clamp_float()` | `controls.py:74` | `clamp_float()` |

**Fix:** Replace all call sites with direct calls to the target function. Remove wrappers.

---

## VIII. OVER-ENGINEERED GOVERNANCE

The `.github/` directory contains **60 managed files** for a **75 production-file** project:
- 6 agent specs with identical "Directional Change Policy" blocks
- 19 prompt files (many nearly identical)
- 5 registry files + 5 surface docs (quadruple-indexed)
- 3 hook scripts with ~300 lines of shared code duplicated

### Key Issues:
1. Hook chain is serial (`&&`) -- first failure hides subsequent issues
2. Prompt-agent linkage validated by 2 hooks independently
3. Every governance asset requires 5+ registry/surface entries
4. `__pycache__` for deleted scripts committed to repo

**Fix:** Merge 3 hooks into 1 modular script. Consolidate registries. Reference shared policy instead of duplicating in 6 agents. Clean up `__pycache__`.

---

## IX. STRUCTURAL ISSUES

### 9.1 Headless Runner Inherits from UI Mixins
`HeadlessOptimizationSession(UIOptimizationMixin, UIControlsMixin)` forces headless mode to maintain dummy UI state. The optimization logic should be extracted from the mixin.

### 9.2 UIManager 7-Mixin Hierarchy
All 7 mixins share `self` and call each other's methods. This is a monolith split across files, not genuine composition.

### 9.3 PhysicsThread 7-Mixin Hierarchy
Same pattern. `PhysicsThread` inherits from 6 mixins + `threading.Thread`.

### 9.4 SharedState Has ~200 Untyped Mutable Attributes
No dataclass, no schema, no type enforcement. Results in hundreds of lines of defensive `getattr`/`try`/`except` in load methods.

### 9.5 Identical `if/else` Branches
`tip_xml_library.py:_resolve_material_profile` -- both branches execute the same code.

### 9.6 Backward-Compat Key Aliases in XML
Multiple key names tried for same value: `gripper_force_sign` vs `force_control_sign` vs `force_sign`, etc.

---

## X. BOILERPLATE DOCSTRINGS

Every function/class in the codebase has a docstring generated by the LLM to pass the documentation hook:
```python
"""Execute clip range."""
"""Implement ControllerGeneSpec behavior."""
"""Execute setUp."""
"""Validate zero dt returns last output."""
```

These convey zero information beyond the function name and exist in all ~125 files.

**Fix:** Either write meaningful docstrings or exempt trivial functions / test methods from the hook requirement.

---

## Priority Matrix

| Priority | Category | Items | Effort |
|----------|----------|-------|--------|
| P0 | Dead `__init__.py` facades | 15 files | Low |
| P0 | Dead code (stubs, unused params) | ~30 items | Low |
| P0 | Dead imports | 4 items | Trivial |
| P1 | Dual defaults representation | 2 files + 2 controllers | Medium |
| P1 | Copy-paste code (tests, profiles, hooks) | ~15 files | Medium |
| P1 | Legacy compatibility shims | ~10 items | Medium |
| P1 | Tests blocking refactoring | ~15 test files | High |
| P2 | Defensive coding cleanup | ~100 instances | Medium |
| P2 | Pass-through wrappers | ~10 items | Low |
| P2 | Identical sensor classes | 1 file | Low |
| P3 | Governance consolidation | ~60 files | High |
| P3 | Boilerplate docstrings | All files | High (or hook change) |
| P3 | Structural refactoring (mixin -> composition) | 3 classes | Very High |
