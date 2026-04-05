---
type: prompt
status: active
updated: 2026-04-05
tags: [prompt, optimization, parallel, validation, finalization]
decision: 6A
---

# Prompt 6A - Validation, Profiling, And Finalization

## Prompt Text

You are executing OPT parallel optimization overhaul batch 6A.

Objective:
- Run full validation suite for all changes from Prompts 1A through 5A.
- Profile parallel optimization to verify throughput improvement from the overhaul.
- Produce a finalization report mapping each audit finding to its resolution status.
- Update docs and code-map if architecture-level contracts changed.
- This is the closing batch — no new behavior changes.

Mandatory context:
- Read docs/reference/20_programs/parallel-optimization-overhaul-pack-2026-04-05/shared-context.md first.
- Read /memories/repo/parallel_optimization_audit_2026_04_05.md for the audit findings.
- If reports exist from Prompts 1A-5A, read them for change summaries.

Primary scope (read-only audit):
- src/robot_grasp/ui/dashboard/analysis/optimization.py
- src/robot_grasp/optimization/headless_runner.py
- src/robot_grasp/optimization/core/evolution.py
- src/tests/test_optimization_parallel_worker_runtime.py
- src/tests/test_optimization_fitness_components.py
- run/architecture/profile_parallel_optimization.py

Rules:
1. Do NOT introduce new behavior changes in this batch.
2. If tests fail, fix only test-level issues (missing mocks, stale assertions).
3. If a prompt's change was not executed, mark it "deferred" in the finding-status matrix.
4. If architecture-level module boundaries changed, regenerate code-map artifacts.
5. Keep the finalization report concise and contract-focused.

Implementation checklist:

### 1. Full Validation Suite
Run all relevant test suites:
```bash
# Optimization-specific tests
python -m pytest src/tests/test_optimization_parallel_worker_runtime.py src/tests/test_optimization_fitness_components.py src/tests/test_optimization_evolution_moving_average.py src/tests/test_optimization_evolution_plot_data.py src/tests/test_optimization_family_selector.py src/tests/test_optimization_scenario_sampling.py src/tests/test_optimization_scale_normalization.py src/tests/test_optimization_runtime_speed_scale.py -q

# Shared state / UI interaction tests
python -m pytest src/tests/test_shared_state_controller_io.py src/tests/test_dashboard_helpers.py src/tests/test_dashboard_mixin_characterization.py -q

# Controller safety tests (verify no regressions)
python -m pytest src/tests/test_mpc_controller.py src/tests/test_pid_controller.py src/tests/test_controller_lifecycle_mpc_horizon_refresh.py src/tests/test_runtime_sample_queue.py -q
```

### 2. Profiling (optional but recommended)
If `run/architecture/profile_parallel_optimization.py` is available:
```bash
python run/architecture/profile_parallel_optimization.py \
  --workers 1,2,4 \
  --population-size 8 \
  --generations 2 \
  --speed-scale 4.0 \
  --fidelity-profile throughput
```
Compare wall time, speedup ratio, and worker error count against the baseline probe from /memories/repo/parallel_optimization_runtime_metrics_2026_04_04.md.

### 3. Audit Finding-Status Matrix
Produce a table mapping each finding from the audit to its status:

| # | Finding | Severity | Prompt | Status |
|---|---------|----------|--------|--------|
| 1 | `future.result()` no timeout | CRITICAL | 2A | resolved/deferred |
| 2 | Worker cleanup leaks resources | CRITICAL | 4A | resolved/deferred |
| 3 | Worker context never refreshed | HIGH | 4A | mitigated/deferred |
| 4 | Preview serializes critical path | HIGH | 3A | resolved/deferred |
| 5 | Factor-only worker restriction | HIGH | 1A | resolved/deferred |
| 6 | Partial batch drop | HIGH (was masked) | 1A | resolved/deferred |
| 7 | Unseeded RNG | MEDIUM | 5A | resolved/deferred |
| 8 | Batch-sequential barriers | MEDIUM | deferred | deferred |
| 9 | `global_scored` unbounded | MEDIUM | 5A | resolved/deferred |
| 10 | No stop propagation to workers | LOW | 4A (partial) | deferred |
| 11 | No GPU acceleration (MJX) | LOW | — | deferred (architectural) |
| 12 | Redundant dict copies | LOW | 5A (optional) | resolved/deferred |

### 4. Documentation Updates
If behavior contracts changed:
- Update `docs/simulator-usage/optimization-and-validation.md` with:
  - New worker count policy (any count, not just factors)
  - Seed-based reproducibility option
  - Preview throttling policy
- If architecture-level module boundaries changed, regenerate code-map:
  ```bash
  bash src/scripts/generate_obsidian_map.sh
  ```

### 5. Memory Update
Update /memories/repo/parallel_optimization_audit_2026_04_05.md with:
- Status of each finding (resolved, mitigated, deferred)
- Test results summary
- Profiling results if available
- Any deferred items with rationale and suggested follow-up

Validation commands (full suite):
```bash
python -m pytest src/tests/ -q
```

Exit criteria:
1. All focused test suites pass (report exact pass/fail counts).
2. Audit finding-status matrix is complete with no finding unaccounted.
3. Any deferred finding includes rationale and owner.
4. Finalization report exists as a batch report.
5. Memory file updated with resolution status.
6. Code-map regenerated if module boundaries changed.
