---
type: prompt
status: active
created: 2026-04-06
tags: [validation, profiling, regression]
hotspot: all
estimated-savings: "n/a — validation only"
risk: none
behavior-change: false
---

# Prompt 7 — Validation and Re-Profile

## Context

Read [shared-context.md](shared-context.md) and all preceding prompts first.

This is the final prompt. Execute it after all optimization prompts (1-6) are completed.

## Objective

Validate that the optimizations introduced in prompts 1-6 are correct, safe, and
measurably effective. Produce a before/after comparison.

## Step 1: Run Full Test Suite

```bash
python -m pytest src/tests/ -q --tb=short 2>&1 | tail -20
```

All tests must pass. Any failure must be investigated and fixed before proceeding.
If a test fails because of an intentional behavior change (prompt 6 telemetry
thinning), document why the failure is expected and update the test.

## Step 2: Run Focused Control/Physics Tests

```bash
python -m pytest \
  src/tests/test_mpc_controller.py \
  src/tests/test_pid_controller.py \
  src/tests/test_controller_lifecycle_mpc_horizon_refresh.py \
  src/tests/test_runtime_sample_queue.py -q
```

## Step 3: Run Focused UI/Dashboard Tests

```bash
python -m pytest \
  src/tests/test_shared_state_controller_io.py \
  src/tests/test_dashboard_helpers.py \
  src/tests/test_dashboard_mixin_characterization.py -q
```

## Step 4: Run Focused Sensor/Defaults Tests

```bash
python -m pytest \
  src/tests/test_defaults_modules.py \
  src/tests/test_force_intent_policy.py \
  src/tests/test_contact_prefilter_fast_obs.py \
  src/tests/test_optimization_family_selector.py -q
```

## Step 5: Re-Profile

Run the profiler with the same parameters as the baseline:

```bash
python run/architecture/profile_unified.py --suite headless --duration 10 --warmup 3
```

This generates updated artifacts in `data/plots/performance_profile/`.

## Step 6: Before/After Comparison

Build a comparison table from the baseline `cprofile_stats.txt` (saved before
starting prompt 1) and the new profile. Compare these key metrics:

| Metric | Baseline | After | Δ |
|--------|----------|-------|---|
| Total function calls | 52,270,000 | ? | ? |
| Total time (s) | 15.06 | ? | ? |
| `mj_id2name` cumtime (s) | 15.19 | ? | ? |
| `infer_sensor_family` cumtime (s) | 2.87 | ? | ? |
| `sensor_model_stem` cumtime (s) | 2.56 | ? | ? |
| `_sensor_family` cumtime (s) | 2.29 | ? | ? |
| `np.clip` cumtime (s) | 1.59 | ? | ? |
| `_append_plot_and_debug` cumtime (s) | 1.12 | ? | ? |
| `_is_complex_force_location_channel` cumtime (s) | 0.81 | ? | ? |
| `sync_config_from` cumtime (s) | 0.50 | ? | ? |
| Stage: observe share (%) | 58.7 | ? | ? |
| Estimated loop rate (Hz) | 4,430 | ? | ? |

## Step 7: Save Baseline Before Starting

**Important**: Before executing prompts 1-6, copy the current profile data:

```bash
cp -r data/plots/performance_profile data/plots/performance_profile_baseline_2026_04_06
```

This ensures the baseline is preserved for accurate comparison.

## Step 8: Update Repo Memory

Update `/memories/repo/runtime_hotloop_cprofile_audit_2026_04_06.md` with:
- Actual savings measured
- Any prompts that were skipped or modified  
- Residual hotspots identified in the new profile
- Recommendations for a follow-up pack if significant hotspots remain

## Step 9: Fitness Ranking Equivalence (if prompt 6 was executed)

Since prompt 6 modifies the telemetry path in optimization mode, verify that
fitness evaluation is unaffected:

1. Run a short headless optimization (2-3 generations, small population).
2. Verify fitness values are numerically identical to a run without prompt 6 changes.
3. If fitness uses debug_info for any purpose, that path must be preserved.

## Done When

- [ ] Full test suite passes (or failures documented as intentional)
- [ ] Control/physics tests pass
- [ ] UI/dashboard tests pass
- [ ] Sensor/defaults tests pass
- [ ] New profile data generated
- [ ] Before/after comparison table completed
- [ ] Repo memory updated with actual results
- [ ] Fitness ranking equivalence verified (if prompt 6 executed)
- [ ] Baseline profile data preserved in `performance_profile_baseline_2026_04_06/`
