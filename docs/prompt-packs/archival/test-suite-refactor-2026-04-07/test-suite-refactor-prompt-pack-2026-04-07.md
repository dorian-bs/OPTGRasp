---
type: program-pack
status: active
created: 2026-04-07
updated: 2026-04-07
tags: [testing, refactor, deduplication, parametrize, performance, maintainability]
scope: src/tests
---

# Test Suite Refactor — Prompt Pack 2026-04-07

## Goal

Eliminate structural debt in the OPT test suite identified in
`TEST_SUITE_REFACTOR_REPORT.md`. Consolidate duplicated fixtures, introduce
parametrization, cache subprocess overhead, and fix LLM-generated docstrings.

**Product intent**: Make the test suite fast, maintainable, and robust — enabling
confident refactoring of production code by both human and agentic developers.

## Problem Statement

### Current State (Post-Infrastructure Phase)

Infrastructure changes already applied: conftest.py with autouse cleanup,
marker registration, `@pytest.mark.slow`/`subprocess` markers, try/finally
guards, dead file removal. What remains is domain-specific refactoring:

| Category | Items | Est. Lines Changed |
|----------|-------|--------------------|
| XML fixture duplication | 15 inline XML strings in 1 file | ~200 |
| TrackingController duplication | 3 near-identical classes in 1 file | ~60 |
| DummyOptimization proliferation | 12+ classes across 6 files | ~120 |
| Zero parametrize usage | 8-12 test methods with inline loops | ~100 |
| Vague auto-generated docstrings | 19 test classes | ~38 |
| Sensor DummyState duplication | 1 file with 37-line custom double | ~20 |
| Subprocess overhead | 14 tests each creating fresh git repos | ~30 |
| **Total** | | **~568 lines** |

### Why This Matters

Every duplicated fixture is a synchronization burden. When a production
interface changes, developers must update 12+ nearly-identical test doubles.
The absence of parametrize means test data is hidden inside method bodies,
making it hard to add new edge cases. Vague docstrings slow down test
navigation and triage.

## Execution Order

**Prompts 1A through 1C are fully independent and should run as 3 parallel agents.**
Prompts 2A-2B depend on Group 1 completing. Prompt 3A runs last after all others.

```
        +-- 1A (XML + TrackingController)  ----+
        |                                       |
START --+-- 1B (DummyOptimization)         -----+-- 2A (sensor state + docstrings)  --+
        |                                       |                                      |
        +-- 1C (parametrize)               -----+-- 2B (subprocess caching)        ----+-- 3A (validate) -- DONE
```

| Order | Prompt | Parallel Group | Priority | Title | Key Deliverable |
|-------|--------|---------------|----------|-------|-----------------|
| 1 | [1A](prompt-1a-consolidate-xml-tracking-fixtures.prompt.md) | **Group 1** | P0 | Consolidate XML + TrackingController | ~260 lines removed |
| 1 | [1B](prompt-1b-consolidate-optimization-doubles.prompt.md) | **Group 1** | P0 | Consolidate DummyOptimization | Shared base class, ~120 lines removed |
| 1 | [1C](prompt-1c-parametrize-data-driven-tests.prompt.md) | **Group 1** | P1 | Parametrize Data-Driven Tests | 8-12 methods → 20-30 parametrized cases |
| 2 | [2A](prompt-2a-sensor-dummy-state-docstrings.prompt.md) | **Group 2** (after 1) | P1 | Sensor DummyState + Docstrings | Cleaner doubles, 19 docstrings fixed |
| 2 | [2B](prompt-2b-hook-subprocess-caching.prompt.md) | **Group 2** (after 1) | P1 | Hook Subprocess Caching | Faster subprocess tests |
| 3 | [3A](prompt-3a-final-validation-cleanup.prompt.md) | **Group 3** (after all) | P0 | Final Validation | All-green verification |

### Optimal Agent Execution Plan

```
Phase 1 — Launch 3 agents simultaneously:
  Agent A: prompt-1a (touches: test_pinch_task_xml_paths.py, test_physics_thread_gripper_mapping.py)
  Agent B: prompt-1b (touches: _test_helpers.py, test_optimization_scenario_sampling.py,
           test_optimization_fitness_components.py, test_optimization_runtime_speed_scale.py,
           test_optimization_evolution_plot_data.py, test_optimization_family_selector.py)
  Agent C: prompt-1c (touches: test_optimization_parallel_worker_runtime.py,
           test_defaults_modules.py, test_optimization_evolution_moving_average.py,
           test_sensor_presets.py)

Phase 2 — After all Phase 1 agents complete:
  Agent D: prompt-2a (touches: test_ui_sensor_override_updates.py + docstrings across 10 files)
  Agent E: prompt-2b (touches: test_hook_markdown_and_agentic_integrity_gates.py, conftest.py)

Phase 3 — After ALL agents complete:
  Agent F: prompt-3a (read-only validation pass)
```

**No file conflicts exist between Group 1 agents** — each touches a completely
disjoint set of files.

## Shared Context

All prompts must read [shared-context.md](shared-context.md) before starting.

## Key Modules Touched

- `src/tests/conftest.py` — may be extended with new fixtures
- `src/tests/_test_helpers.py` — shared base classes added
- `src/tests/test_pinch_task_xml_paths.py` — XML fixture consolidation
- `src/tests/test_physics_thread_gripper_mapping.py` — TrackingController merge
- `src/tests/test_optimization_*.py` — DummyOptimization consolidation + parametrize
- `src/tests/test_hook_markdown_and_agentic_integrity_gates.py` — subprocess caching
- `src/tests/test_ui_sensor_override_updates.py` — DummyState cleanup
- Various test files — docstring fixes

## Dependencies

No new external dependencies required.

## Intentional Behavior Changes

**None.** All changes preserve test behavior. Every existing assertion is
retained. Test count will increase slightly due to parametrize expansion.

## Validation Strategy

Each prompt includes focused validation commands. After all prompts complete:

```bash
# Full test suite — must match or exceed pre-refactor pass count (420+)
python -m pytest src/tests/ -q --tb=short

# Fast path — must complete in <2s
python -m pytest src/tests/ -q -m "not slow" --tb=short

# Import smoke test
python -c "
import importlib, pkgutil, robot_grasp
for importer, modname, ispkg in pkgutil.walk_packages(
    robot_grasp.__path__, prefix='robot_grasp.'
):
    try:
        importlib.import_module(modname)
    except Exception as e:
        print(f'FAIL: {modname}: {e}')
"
```

Pre-existing failures: 4 in `test_optimization_fitness_components.py` (known, unrelated).
Pre-existing governance failure: 1 in `test_agentic_markdown_governance_contract.py`
(missing registry entry for `architecture-refactor.prompt.md`).
