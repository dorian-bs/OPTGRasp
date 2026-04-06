# Prompt 5 — Validation and Reprofile

## Priority: Gate | Risk: None | Target: Regression check

## Context

Read the shared context first:
- `docs/reference/20_programs/runtime-render-telemetry-optimization-pack-2026-04-06/shared-context.md`

This is the final prompt in the pack. Execute it after all optimization
prompts (1–4) have been implemented and individually validated.

## Objective

End-to-end validation and comparison against the pre-optimization baseline
to confirm net improvement and absence of regressions.

## Steps

### 1. Full Test Suite

```bash
python -m pytest src/tests/ -q --tb=short
```

All tests must pass. Zero tolerance for regressions.

### 2. Reprofile — Full Suite

```bash
python run/architecture/profile_unified.py \
    --suite full \
    --duration 15 \
    --warmup 5 \
    --scales 1 2 4 8 \
    --output-dir data/plots/performance_profile/run_post_optimization
```

### 3. Compare Against Baseline

Load the pre-optimization results from:
```
data/plots/performance_profile/run_20260406_230602_full_audit/unified_profile_results.json
```

Compare key metrics:

| Metric | Baseline | Post-Opt | Target |
|--------|----------|----------|--------|
| Headless Hz | 96 | ≥96 | No regression |
| sim/wall ratio | 1.00 | 1.00 ± 0.02 | Stable |
| Compute utilization | 26.1% | ≤26% | Slight improvement |
| render stage % | 15.4% | ≤8% | Prompt 1 |
| telemetry_publish % | 1.6% | ≤1% | Prompt 2 |
| observe stage % | 4.6% | ≤3% | Prompt 4 |
| DearPyGUI overhead | <1% | <1% | No regression |

### 4. DearPyGUI Live Reprofile

```bash
python run/architecture/profile_unified.py \
    --suite full \
    --duration 15 \
    --warmup 5 \
    --output-dir data/plots/performance_profile/run_post_optimization_dearpygui
```

Verify DearPyGUI overhead remains negligible.

### 5. Update Review Report

Append a "Post-Optimization" section to:
```
docs/reference/30_reviews/runtime-execution-performance/runtime-execution-performance-review-2026-04-06.md
```

Include the comparison table, test results, and any residual optimization
opportunities for the next pack.

## Definition of Done

- [ ] All tests pass (433+).
- [ ] No metric regressed beyond tolerance.
- [ ] At least one metric improved measurably.
- [ ] Review report updated with post-optimization comparison.
- [ ] Residual opportunities documented for next pack.
