---
type: prompt-pack
status: active
updated: 2026-04-09
tags: [gpu, mjx, jax, optimization, parity]
---

# GPU–CPU Parity Prompt Pack (2026-04-09)

## Goal

Close every behavioral gap between the GPU (MJX/JAX) and CPU optimization
paths so that identical candidates produce equivalent fitness on either backend.

## Context File

- [shared-context.md](shared-context.md) — Complete gap inventory, file map,
  dependency order, reference files

## Prompts (Execution Order)

| # | File | Gap | Priority | Dependencies |
|---|------|-----|----------|-------------|
| 1 | [prompt-1-force-intent-policy.prompt.md](prompt-1-force-intent-policy.prompt.md) | Force intent 3-phase state machine | CRITICAL | None |
| 2 | [prompt-2-scenario-replay.prompt.md](prompt-2-scenario-replay.prompt.md) | Time-varying scenario trajectories | CRITICAL | None |
| 3 | [prompt-3-fitness-metrics.prompt.md](prompt-3-fitness-metrics.prompt.md) | 4 missing fitness metrics | HIGH | Prompt 2 |
| 4 | [prompt-4-mpc-constraints.prompt.md](prompt-4-mpc-constraints.prompt.md) | MPC anti-slip, output bounds, DT-scaled observer | HIGH | None |
| 5 | [prompt-5-candidate-params.prompt.md](prompt-5-candidate-params.prompt.md) | Input filter, sampling rate, PID alphas | HIGH | Prompts 1, 2, 4 |
| 6 | [prompt-6-validation-tests.prompt.md](prompt-6-validation-tests.prompt.md) | End-to-end equivalence tests | REQUIRED | All above |

## Recommended Execution

```
Phase 1 (parallel):  Prompts 1, 2, 4
Phase 2:             Prompt 3
Phase 3:             Prompt 5
Phase 4:             Prompt 6
```

## Estimated Scope

- ~990 new/modified lines of production code
- ~400 new lines of test code
- 4 new files, 5 modified files
- Final test count: ~890+ (from current 862)

## Success Criteria

1. All 862+ existing tests remain green
2. GPU evaluator returns identical fitness metric keys as CPU
3. Force intent phases match CPU within float32 tolerance (1e-4)
4. Scenario trajectories correctly interpolated
5. MPC observer gains DT-scaled
6. No source file exceeds 1,000 lines
