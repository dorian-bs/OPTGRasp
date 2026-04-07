---
type: prompt
status: active
updated: 2026-04-07
tags: [prompt, testing, validation, cleanup]
decision: 3A
---

# Prompt 3A — Final Validation and Cleanup

## Prompt Text

You are executing test suite refactor batch 3A.

**Dependency note**: **Requires ALL previous prompts (1A, 1B, 1C, 2A, 2B) to be completed first.**

**Objective:**
- Run the full test suite and verify pass count meets or exceeds 420
- Compare runtime against baseline (26.74s full, 1.37s fast path)
- Verify no new import errors
- Verify the 4 known failures in `test_optimization_fitness_components.py` are unchanged
- Generate a final summary with metrics

**Mandatory context** — read these before starting:
1. `shared-context.md` (this pack's shared reference)
2. `TEST_SUITE_REFACTOR_REPORT.md` (baseline metrics from infrastructure phase)

**Primary scope:** Read-only verification pass. No files should be modified unless a regression is discovered.

## Validation Steps

### Step 1: Full test suite

```bash
python -m pytest src/tests/ -q --tb=short --durations=30
```

**Expected**: 420+ passed, exactly 4 failed (known pre-existing).

### Step 2: Fast path

```bash
python -m pytest src/tests/ -q -m "not slow" --tb=short --durations=10
```

**Expected**: <2s runtime, 416+ passed.

### Step 3: Fastest path

```bash
python -m pytest src/tests/ -q -m "not slow and not subprocess" --tb=short
```

**Expected**: <1s runtime, 400+ passed.

### Step 4: Import smoke test

```bash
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

**Expected**: No FAIL output.

### Step 5: Verify known failures are unchanged

The 4 known failures should be exactly:
- `test_candidate_metrics_expose_wall_time_signals`
- `test_controller_compute_weight_penalizes_expensive_settings`
- `test_ideal_input_similarity_penalizes_gap`
- `test_overshoot_penalizes_excess_force`

All in `test_optimization_fitness_components.py`, all with the same assertion errors as baseline.

### Step 6: Check for unintended marker warnings

```bash
python -m pytest src/tests/ --co -q 2>&1 | grep -i "warning"
```

Should show no unknown marker warnings.

## Regression Handling

If regressions are found:
1. Identify which prompt introduced the regression
2. Fix the regression in the affected file
3. Re-run the full suite to confirm
4. Document the fix in the checkpoint summary

## Deliverables

1. No file modifications (unless fixing a regression)
2. Final validation metrics in checkpoint summary

## Checkpoint Summary Format

Report the following metrics:

```
## Final Validation Results

### Test Counts
- Full suite: {passed} passed, {failed} failed, {total} total
- Fast path (-m "not slow"): {passed} passed, {deselected} deselected
- Fastest path (-m "not slow and not subprocess"): {passed} passed, {deselected} deselected

### Runtime
- Full suite: {time}s (baseline: 26.74s, delta: {delta}s)
- Fast path: {time}s (baseline: 1.37s, delta: {delta}s)
- Fastest path: {time}s (baseline: 0.75s, delta: {delta}s)

### Known Failures
- [ ] 4 pre-existing failures unchanged
- [ ] No new failures introduced

### Import Smoke Test
- [ ] All modules import successfully

### Line Count Summary
| File | Before | After | Delta |
|------|--------|-------|-------|
| ... | ... | ... | ... |

### Total Lines Changed
- Lines added: {n}
- Lines removed: {n}
- Net change: {n}
```
