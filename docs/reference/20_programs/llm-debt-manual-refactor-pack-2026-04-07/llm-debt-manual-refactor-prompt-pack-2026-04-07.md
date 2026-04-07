---
type: program-pack
status: active
created: 2026-04-07
updated: 2026-04-07
tags: [refactor, llm-debt, deduplication, dead-code, test-consolidation, parallel-execution]
scope: full-codebase
---

# LLM Agentic Development Debt — Manual Refactor Prompt Pack 2026-04-07

## Goal

Eliminate all manual-fix items identified in the LLM Agentic Development Debt
audit (`LLM_DEBT_AUDIT_REPORT.md`). These are changes that could not be applied
by the automated `fix_llm_debt.py` program (which already applied 69 changes)
and require targeted, domain-aware refactoring.

**Product intent**: Make the codebase maintainable for both human and agentic
development. Remove every instance where an LLM agent chose backward
compatibility or duplication over clean architecture.

## Problem Statement

### Current State (Post-Automated Fix)

The automated pass stripped dead `__init__.py` facades, removed defensive coding
guards, and deleted dead stubs. What remains is structural debt that requires
understanding of module contracts:

| Category | Items | Est. Lines Changed |
|----------|-------|--------------------|
| Dual-representation defaults | 2 files, ~160 duplicated constants | ~200 |
| Identical sensor classes | 2 classes, ~80 lines each | ~80 |
| Dead functions | 3 functions, zero callers | ~30 |
| Unwired shared utilities | 4 profile + 3 hook scripts | ~600 |
| Legacy controller cache | 2 controllers + test assertions | ~80 |
| Duplicate test code | 9 test methods × 2 files + 8 DummyState classes | ~300 |
| Unused function parameters | ~5 functions | ~15 |
| Doc convention queue gap | 1 test failure | ~5 |
| **Total** | | **~1310 lines** |

### Why This Matters

Every duplicated line is a synchronization burden on future agents. The
dual-representation defaults alone require 4+ edits for every new parameter.
The test duplication blocks any controller interface refactoring — changing one
test method requires changing the same method in the other file.

## Execution Order

**Prompts 1A through 1D are fully independent and should run as 4 parallel agents.**
Prompts 2A-2B are sequential (2A before 2B), and both depend on 1A completing.
Prompt 3A runs last after all others complete.

```
        ┌── 1A (defaults) ──┐
        │                    │
        ├── 1B (sensors)     ├── 2A (controller cache) ── 2B (test consolidation) ──┐
START ──┤                    │                                                       ├── 3A (cleanup) ── DONE
        ├── 1C (profilers)   │                                                       │
        │                    │                                                       │
        └── 1D (hooks) ──────┘───────────────────────────────────────────────────────┘
```

| Order | Prompt | Parallel Group | Priority | Title | Key Deliverable |
|-------|--------|---------------|----------|-------|-----------------|
| 1 | [1A](prompt-1a-consolidate-control-defaults.prompt.md) | **Group 1** | P0 | Consolidate Control Defaults | Auto-generated constants, simplified controller init |
| 1 | [1B](prompt-1b-merge-sensors-remove-dead-functions.prompt.md) | **Group 1** | P0 | Merge Sensors + Remove Dead Functions | Single sensor class, 3 dead functions deleted |
| 1 | [1C](prompt-1c-wire-profiler-utils.prompt.md) | **Group 1** | P1 | Wire Profile Scripts to Shared Utils | ~600 lines of duplication removed |
| 1 | [1D](prompt-1d-wire-hook-common.prompt.md) | **Group 1** | P1 | Wire Hook Scripts to Shared Utils | ~300 lines of duplication removed |
| 2 | [2A](prompt-2a-remove-sync-release-contact-cache.prompt.md) | **Group 2** (after 1A) | P0 | Remove Legacy Controller Cache | `_sync_release_contact_cache` eliminated |
| 3 | [2B](prompt-2b-consolidate-dummy-state-parametrize-tests.prompt.md) | **Group 3** (after 2A) | P1 | Consolidate Tests + Parametrize | Shared fixtures, 9 duplicate tests collapsed |
| 4 | [3A](prompt-3a-remove-unused-params-fix-doc-convention.prompt.md) | **Group 4** (after all) | P1 | Final Cleanup + Doc Convention Fix | All tests green |

### Optimal Agent Execution Plan

For maximum parallelism in Claude Code with the Agent tool:

```
Phase 1 — Launch 4 agents simultaneously:
  Agent A: prompt-1a (touches: control/defaults.py, pid.py, mpc.py)
  Agent B: prompt-1b (touches: sensing/models.py, factory.py, force_intent.py, pinch_task.py)
  Agent C: prompt-1c (touches: run/architecture/*.py)
  Agent D: prompt-1d (touches: .github/hooks/scripts/*.py)

Phase 2 — After Agent A completes:
  Agent E: prompt-2a (touches: pid.py, mpc.py, test_mpc_controller.py, test_pid_controller.py)
  Agents B, C, D can still be running — no conflict

Phase 3 — After Agent E completes:
  Agent F: prompt-2b (touches: test files only — no production code conflict)

Phase 4 — After ALL agents complete:
  Agent G: prompt-3a (touches: sensing/factory.py, utils.py, doc queue)
```

**No file conflicts exist between Group 1 agents** — each touches a completely
disjoint set of files.

## Shared Context

All prompts must read [shared-context.md](shared-context.md) before starting.

## Key Modules Touched

- `src/robot_grasp/robotics/control/defaults.py` — consolidate dual-representation
- `src/robot_grasp/robotics/control/pid.py` — simplified init, cache removed
- `src/robot_grasp/robotics/control/mpc.py` — simplified init, cache removed
- `src/robot_grasp/robotics/control/force_intent.py` — dead functions removed
- `src/robot_grasp/robotics/sensing/models.py` — classes merged
- `src/robot_grasp/robotics/sensing/factory.py` — routing updated, unused params removed
- `src/robot_grasp/simulator/pinch_task.py` — dead function removed
- `run/architecture/*.py` — wired to shared utils
- `.github/hooks/scripts/*.py` — wired to shared utils
- `src/tests/*.py` — consolidated fixtures, parametrized tests

## Dependencies

No new external dependencies required.

## Intentional Behavior Changes

**None.** All changes preserve runtime behavior. Sensor routing produces the
same sensor instances. Controller `update()` produces identical outputs.
Profile and hook scripts perform the same operations. Only the internal code
organization changes.

## Validation Strategy

Each prompt includes focused validation commands. After all prompts complete:

```bash
# Full test suite — must match or exceed pre-refactor pass count (425+)
python -m pytest src/tests/ -q --tb=short

# Import smoke test — all packages must resolve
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

Pre-existing failures (4 in `test_optimization_fitness_components.py`) are
known and unrelated to this refactor.
