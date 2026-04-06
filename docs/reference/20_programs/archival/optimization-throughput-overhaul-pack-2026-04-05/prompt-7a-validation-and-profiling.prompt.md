---
type: prompt
status: active
updated: 2026-04-05
tags: [prompt, optimization, throughput, validation, profiling, regression]
decision: 7A
---

# Prompt 7A — End-to-End Validation, Profiling, and Documentation

## Prompt Text

You are executing OPT optimization throughput overhaul batch 7A — the final
validation and documentation pass.

Objective:
- Run end-to-end profiling comparison (before vs after all prompts 1A-6A).
- Verify fitness ranking equivalence between original and optimized pipelines.
- Run full regression test suite.
- Update documentation, code-map notes, and memory files.
- Generate profiling artifacts for the review record.

Mandatory context:
- Read docs/reference/20_programs/optimization-throughput-overhaul-pack-2026-04-05/shared-context.md first.
- Read /memories/repo/optimization_throughput_audit_2026_04_05.md for audit findings.

Primary scope:
- All files touched in prompts 1A-6A (validation, not modification).
- `docs/reference/30_reviews/runtime-execution-performance/` (profiling results)
- `docs/reference/60_code-map/` (code map regeneration)
- `/memories/repo/` (completion memory)

## Validation Plan

### Phase 1: Unit test regression

Run the complete focused test suite from AGENTS.md:

```bash
# Control/runtime safety
python -m pytest \
  src/tests/test_mpc_controller.py \
  src/tests/test_pid_controller.py \
  src/tests/test_controller_lifecycle_mpc_horizon_refresh.py \
  src/tests/test_runtime_sample_queue.py -q

# UI/shared-state
python -m pytest \
  src/tests/test_shared_state_controller_io.py \
  src/tests/test_dashboard_helpers.py \
  src/tests/test_dashboard_mixin_characterization.py -q

# Optimization-specific
python -m pytest \
  src/tests/test_optimization_fitness_components.py \
  src/tests/test_optimization_evolution_moving_average.py \
  src/tests/test_optimization_evolution_plot_data.py \
  src/tests/test_optimization_parallel_worker_runtime.py \
  src/tests/test_optimization_runtime_speed_scale.py \
  src/tests/test_optimization_family_selector.py -q

# Force and sensor
python -m pytest \
  src/tests/test_force_intent_policy.py \
  src/tests/test_defaults_modules.py -q
```

All tests must pass. Failures must be diagnosed and either:
- Fixed if they represent a bug in the optimization work.
- Documented as intentional behavior changes if aligned with realism goals.

### Phase 2: Runtime profiling comparison

Run the pipeline profiler at multiple speed scales:

```bash
# Before baseline (should already exist from pre-overhaul measurement)
# After all optimizations:
python run/architecture/profile_unified.py \
  --suite scaling \
  --controller MPC \
  --scales 1,4,8,15,30 \
  --warmup 0.8 \
  --duration 3.0
```

Collect and compare:
- `sim_s_per_wall_s` at each scale
- `controller_advance` % of loop time
- `sensor_observation` % of loop time
- `mujoco_step` % of loop time
- Per-iteration cycle time (µs)

Target improvements:
| Metric | Before (baseline) | Target |
|--------|-------------------|--------|
| sim_s/wall_s at x15 | 18.04 | >30 |
| controller_advance % | 36.1% | <15% |
| per-candidate eval time | ~200ms | <120ms |
| per-generation overhead | ~12s | <5s |

### Phase 3: Fitness ranking equivalence

Run a controlled comparison:
1. Fix random seed.
2. Run 10-generation optimization with original pipeline (before changes).
3. Run 10-generation optimization with optimized pipeline (after changes).
4. Compare:
   - Top-5 candidate rankings at each generation.
   - Fitness values (must agree within ±5% for ranking equivalence).
   - Best-ever fitness at generation 10.

If rankings diverge significantly, identify which optimization introduced the
divergence and document whether it's an acceptable tradeoff.

### Phase 4: Code map regeneration

```bash
bash src/scripts/generate_obsidian_map.sh
```

Verify generated notes reflect new modules/methods:
- `PhysicsStateSnapshot` in shared/state.py
- `FitnessAccumulator` (if created in 3A)
- `SensorProcessorCache` (if created in 4A)
- Updated fidelity profiles
- QP solver configuration

### Phase 5: Documentation updates

Update these files to reflect the optimization overhaul:

1. `docs/simulator-usage/control-modeling.md` — MPC solver is now QP-based.
2. `docs/simulator-usage/optimization-and-validation.md` — new fidelity profile,
   fast-forward warmup, event-driven evaluation.
3. `docs/simulator-usage/simulator-architecture.md` — updated lock model description.
4. `docs/reference/60_code-map/module-intent-registry.json` — updated intents for
   modified modules.

### Phase 6: Memory and review artifacts

1. Update `/memories/repo/optimization_throughput_audit_2026_04_05.md` with:
   - Completion status of each prompt.
   - Measured improvements.
   - Any intentional behavior changes introduced.

2. Create profiling comparison artifact:
   `docs/reference/30_reviews/runtime-execution-performance/optimization-throughput-overhaul-profiling-2026-04-05.md`

## Implementation Checklist

1. [ ] Run full regression test suite (Phase 1). Report all results.
2. [ ] Run pipeline profiler at scales 1,4,8,15,30 (Phase 2). Capture output.
3. [ ] Run 10-generation fitness comparison (Phase 3). Report ranking equivalence.
4. [ ] Regenerate code map (Phase 4). Verify new symbols present.
5. [ ] Update control-modeling.md for QP solver (Phase 5).
6. [ ] Update optimization-and-validation.md for new features (Phase 5).
7. [ ] Update simulator-architecture.md for lock model (Phase 5).
8. [ ] Update module-intent-registry.json for modified modules (Phase 5).
9. [ ] Update repo memory with completion status (Phase 6).
10. [ ] Create profiling comparison artifact (Phase 6).

## Exit Criteria

1. All unit tests pass (zero failures).
2. Runtime profiling shows measurable improvement at x15 scale.
3. Fitness ranking equivalence confirmed (±5% tolerance).
4. Code map regenerated and reflects all new symbols.
5. Documentation updated for all behavior changes.
6. Memory files updated with completion status and measurements.
7. Profiling comparison artifact created in reviews directory.
8. No silent behavior changes — all intentional changes documented.
