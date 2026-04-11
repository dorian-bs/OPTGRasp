---
type: prompt-pack
status: active
updated: 2026-04-10
tags: [tech-debt, refactor, governance, thread-safety, decomposition]
---

# Tech Debt Prompt Pack (2026-04-10)

## Goal

Systematically eliminate the most severe technical debt across the project's
core modules — SharedState, orchestration/UI, physics thread, optimization
engine, sensor models, and MPC control — bringing all files under governance
limits and fixing critical correctness bugs.

## Motivation

A senior-dev audit identified **62 concrete issues** across 7 major areas:

1. **SharedState** is a 1943-line god object with ~120 attributes spanning 8
   unrelated domains, thread-safety races, and 18+ copy-pasted validation blocks.
2. **Orchestration/UI files** collectively exceed governance limits by 3.7x
   (6679 lines in 3 files); `_run_optimization_worker` alone is 1193 lines.
3. **Physics thread** has no top-level exception handler (silent crash), lockless
   reads in hot path, and a 501-line monolith method.
4. **Optimization engine** has silent NaN propagation from empty fitness arrays,
   26 redundant config checks, and no input validation on gene vectors.
5. **Sensor models** duplicate clipping logic 4x and the factory is a 246-line
   if-elif chain.
6. **MPC controller** has a stale compiled QP cache (missing k0/k1 in key), bare
   `Exception` catches, and a 185-line update method.
7. Cross-cutting: 5 files exceed the 1000-line governance limit, 7 bare
   `Exception` catches, and missing type annotations throughout SharedState.

> **Note**: GPU/JAX parity issues (pid_jax.py, mpc_jax.py, evaluator.py) are
> known but **excluded from this pack** — they will be addressed in a dedicated
> pass when the user explicitly requests it. Do not modify `optimization/gpu/`.

## Context File

[shared-context.md](shared-context.md) — all prompts must read this first.

## Prompts (Execution Order)

| # | File | Description | Priority | Dependencies |
|---|------|-------------|----------|-------------|
| 1 | [prompt-1-shared-state-decomposition.prompt.md](prompt-1-shared-state-decomposition.prompt.md) | Decompose SharedState into typed sub-objects; fix thread races; extract validation helper | P0 | None |
| 2 | [prompt-2-orchestration-ui-decomposition.prompt.md](prompt-2-orchestration-ui-decomposition.prompt.md) | Break orchestration.py, layout.py, controls.py under 1000 lines; eliminate duplication | P0 | prompt-1 |
| 3 | [prompt-3-physics-thread-hardening.prompt.md](prompt-3-physics-thread-hardening.prompt.md) | Add crash handler, fix lock races, introduce ForceObservation dataclass, decompose telemetry | P0 | prompt-1 |
| 4 | [prompt-4-optimization-engine-cleanup.prompt.md](prompt-4-optimization-engine-cleanup.prompt.md) | Fix NaN fitness, validate gene vectors, decompose CMA-ES, pre-resolve config flags | P1 | prompt-1 |
| 5 | [prompt-5-sensor-model-factory-refactor.prompt.md](prompt-5-sensor-model-factory-refactor.prompt.md) | Unify sensor clipping, convert factory to registry, fix cache key | P1 | prompt-1 |
| 6 | [prompt-6-mpc-control-cleanup.prompt.md](prompt-6-mpc-control-cleanup.prompt.md) | Fix stale QP cache, narrow exceptions, decompose MPC.update(), start PinchTaskEnv extraction | P1 | prompt-1 |
| 7 | [prompt-7-validation-gate.prompt.md](prompt-7-validation-gate.prompt.md) | Cross-cutting validation: full test suite, governance checks, dead code sweep | P2 | All |

## Recommended Execution

```
Phase 1 (serial):   prompt-1   (SharedState — foundational, everything depends on it)
Phase 2 (parallel): prompt-2 | prompt-3 | prompt-4 | prompt-5 | prompt-6
Phase 3 (serial):   prompt-7   (validation gate — needs all prior prompts)
```

## Dependency Graph

```
  ┌─────────┐
  │ prompt-1 │  SharedState decomposition
  └─────┬───┘
        │
   ┌────┴────┬─────────┬──────────┬──────────┐
   ▼         ▼         ▼          ▼          ▼
┌──────┐ ┌──────┐ ┌──────┐ ┌──────┐ ┌──────┐
│  P-2 │ │  P-3 │ │  P-4 │ │  P-5 │ │  P-6 │
│ Orch │ │ Phys │ │ Opt  │ │ Sens │ │ MPC  │
└──────┘ └──────┘ └──────┘ └──────┘ └──────┘
   │         │         │       │        │
   └─────────┴─────────┴───────┴────────┘
                       │
                       ▼
                   ┌──────┐
                   │  P-7 │  Validation gate
                   └──────┘
```

## Estimated Scope

- **Files created**: ~12 new modules + 1 new test file
- **Files modified**: ~19 existing files
- **Lines removed (net)**: ~2500 (decomposition eliminates duplication)
- **Lines added (net)**: ~800 (new sub-objects, tests, dataclasses)
- **Governance violations fixed**: 5 files brought under 1000-line limit
- **Bare `Exception` catches fixed**: 7
- **Thread-safety races fixed**: 5

## Success Criteria

1. No source file exceeds 1000 lines
2. `python -m pytest src/tests -q` passes with 0 failures
3. All bare `Exception` catches replaced with specific types
4. SharedState is under 600 lines with typed sub-objects
5. `orchestration.py` is under 1000 lines
6. `layout.py` is under 1000 lines
7. `controls.py` is under 1000 lines
8. No method exceeds 200 lines
9. `test_layer_constraints.py` passes (import layering preserved)
10. `test_agentic_markdown_governance_contract.py` passes
11. No files under `optimization/gpu/` were modified
