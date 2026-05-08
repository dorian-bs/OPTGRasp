---
type: prompt
status: active
updated: 2026-04-07
tags: [prompt, performance, validation, baseline, profiling]
decision: 3a
---

# Prompt 3A — Validation and Regression Baseline

## Prompt Text

You are executing runtime performance validation batch 3A.

Objective:
- Re-run the full profiler to confirm improvements from prompts 1A, 1B, 2A.
- Compare against the pre-optimization baseline.
- Establish a performance regression baseline for future CI integration.

Mandatory context:
- Read `prompt-packs/runtime-performance-2026-04-07/shared-context.md` first.
- Read the pre-optimization report at `data/plots/performance_profile/latest/performance_report.md`.

Primary scope:
- `run/architecture/profilers/profile_unified.py` (RUN, read-only)
- `data/plots/performance_profile/` (output directory)

## Problem Analysis

After applying render optimization (1A), headless telemetry fix (1B), and MPC solver
improvements (2A), we need to confirm the changes actually improved performance and
did not introduce regressions.

### Pre-Optimization Baseline

| Metric | Baseline Value |
|--------|---------------|
| Render stage share | 10.4% |
| MPC advance (ms) | 6.506 |
| MPC loop rate (Hz) | 50 |
| PID loop rate (Hz) | 75 |
| Headless variant sim/wall | 0.00 (broken) |
| Headless queue drops | 12,214 |
| Memory delta (MB) | +0.7 |

## Implementation Plan

### Step 1: Run full test suite

```bash
python -m pytest src/tests/ -q --tb=short
```

All 430+ tests must pass (4 pre-existing failures in fitness components are known).

### Step 2: Run full profiling suite

```bash
python run/architecture/profilers/profile_unified.py \
  --suite full --skip-dearpygui \
  --duration 8 --warmup 3 \
  --tag post-optimization
```

### Step 3: Generate comparison report

Read both the pre- and post-optimization JSON results and compare:

| Metric | Before | After | Change |
|--------|--------|-------|--------|
| Render stage share | 10.4% | ? | ? |
| MPC advance (ms) | 6.506 | ? | ? |
| MPC loop rate (Hz) | 50 | ? | ? |
| Headless sim/wall | 0.00 | ? | ? |
| Headless drops | 12,214 | ? | ? |

### Step 4: Save regression baseline

Copy the post-optimization JSON as the official baseline:

```bash
cp data/plots/performance_profile/latest/unified_profile_results.json \
   data/plots/performance_profile/regression_baseline.json
```

## Validation

### Success Criteria

1. **Render stage**: Share < 2% (was 10.4%)
2. **MPC advance**: < 3 ms (was 6.5 ms)
3. **MPC loop rate**: > 60 Hz (was 50 Hz)
4. **Headless telemetry**: sim/wall > 0, queue drops = 0
5. **Memory**: delta < 5 MB (was +0.7 MB)
6. **Test suite**: 430+ passes, 0 new failures

### Failure Handling

- If render share is still > 5%: Prompt 1A did not take effect. Check `_should_capture_frame`.
- If MPC advance is still > 4 ms: Prompt 2A needs further investigation. Check warm-start.
- If headless drops > 0: Prompt 1B did not take effect. Check fast-path debug_info.
- If new test failures: Investigate, do not proceed.

## Deliverables

1. Post-optimization profiling results in `data/plots/performance_profile/`
2. Before/after comparison table
3. `regression_baseline.json` for future CI integration
4. Summary of achieved improvements

## Checkpoint Summary Format

Report:
- Full before/after comparison table.
- Test results: total passed, failed.
- Whether all success criteria were met.
