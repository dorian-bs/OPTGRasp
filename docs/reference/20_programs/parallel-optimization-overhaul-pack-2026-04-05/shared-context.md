---
type: reference
status: active
updated: 2026-04-05
tags: [llm, workflow, optimization, parallel, context]
---

# Shared Context For Parallel Optimization Overhaul Batches

Use this context block in every standalone batch window.

## Mandatory Reads Before Editing

1. AGENTS.md
2. .github/copilot-instructions.md
3. .github/instructions/python-documentation-convention.instructions.md
4. docs/reference/60_code-map/module-intent-registry.json
5. docs/reference/60_code-map/app-development-code-map.md
6. docs/simulator-usage/simulator-architecture.md
7. docs/simulator-usage/optimization-and-validation.md
8. docs/simulator-usage/test-coverage-map.md

## Mandatory Repo Memory Reads

Read this memory file before editing — it contains the full audit findings with exact line references:

- /memories/repo/parallel_optimization_audit_2026_04_05.md

## Primary Source Files

- src/robot_grasp/ui/dashboard/analysis/optimization.py (4147 lines — main mixin with all parallel logic)
- src/robot_grasp/optimization/headless_runner.py (248 lines — headless CLI harness)
- src/robot_grasp/optimization/core/evolution.py (313 lines — evolution spec and gene helpers)
- src/robot_grasp/ui/runtime/physics/thread.py (PhysicsThread — physics loop, speed/fidelity)
- src/robot_grasp/ui/runtime/physics/mixins/loop.py (debug payload publication)
- src/robot_grasp/ui/runtime/physics/mixins/bootstrap.py (renderer init gating)
- src/robot_grasp/ui/runtime/shared/state.py (SharedState with threading.Event and lock)

## Architecture Summary

### Process-Pool Parallelism

- Coordinator thread (main process) creates `ProcessPoolExecutor` with N workers.
- Each worker process runs `_parallel_batch_worker_init()` once at pool creation.
- Each worker initializer creates: `SharedState` + `PhysicsThread` (daemon) + `_ParallelBatchWorkerSession`.
- Workers persist across all generations (long-lived context in `_PARALLEL_BATCH_WORKER_CONTEXT` global).
- Candidates are dispatched as batches of size `parallel_workers` per generation.
- Worker results are collected with `future.result()` (currently no timeout).
- In non-headless mode, a "preview" evaluation runs on the main thread after each batch submit.

### GPU / CPU Usage

- Workers set `headless_no_render=True` — no GPU context or `mujoco.Renderer` is created.
- All physics (`mj_step`) is CPU-only across all workers.
- No GPU contention exists. All bottleneck is CPU physics computation.
- Preview evaluation in non-headless mode shares CPU with workers.

### Key Line References (optimization.py)

- L499-522: Factor-only worker restriction (`_optimization_parallel_worker_factors`)
- L503-522: Worker normalization (`_normalize_optimization_parallel_workers`)
- L2153-2400: `_run_optimization_worker` start — baseline snapshot and setup
- L2492-2500: Worker pool creation and init
- L2546-2560: Batch sizing and dispatch loop
- L2575-2605: Future submission and preview evaluation
- L2610-2660: Future collection (no timeout)
- L2819-2830: Global scored sort and top-K
- L3015-3020: Finally block — worker_pool.shutdown(wait=False)
- L3887: `_PARALLEL_BATCH_WORKER_CONTEXT` global declaration
- L3890-3930: `_ParallelBatchWorkerSession` class
- L3932-4110: `_parallel_batch_worker_init` function
- L4121-4147: `_parallel_batch_worker_evaluate` function
- L1523-1700: `_evaluate_candidate` — per-candidate sim loop with debug polling
- L1425-1454: `_scenario_eval_budget_s` — per-scenario evaluation budget
- L1455-1466: `_optimization_eval_poll_sleep_s` and `_optimization_segment_wall_timeout_s`
- L1469-1486: `_parallel_preview_enabled` and `_parallel_preview_should_run`
- L2171: `rng = random.Random()` — unseeded RNG

## Global Optimization Guardrails

1. Preserve physical plausibility — do not reduce simulation fidelity for throughput.
2. Keep candidate evaluation deterministic for fixed inputs and fixed scenario state.
3. Preserve lock-safe SharedState access and UI/physics thread boundaries.
4. Avoid silent behavior changes; mark all intentional behavior changes explicitly.
5. Use structured runtime logging for orchestration diagnostics.
6. Keep worker process isolation clean — no shared GPU or memory between workers.
7. Never discard candidate evaluations silently — treat worker errors as observable events.

## Intentional Behavior Change Policy

Intentional behavior change is allowed only when all are true:

1. The change is explicitly labeled as intentional.
2. The rationale aligns with correctness, determinism, or throughput goals.
3. Impact and risks are documented.
4. Focused tests for touched behavior are run and reported.

## Batch Execution Rules

1. Execute one prompt file per batch.
2. Keep each batch small and coherent; avoid mixed objectives.
3. Treat failing focused tests as blockers unless the prompt explicitly allows staged fixes.
4. Keep branch diff focused to the batch objective and avoid unrelated cleanup.

## Required Validation Baseline

For optimization behavior changes, always run:

```bash
python -m pytest src/tests/test_optimization_parallel_worker_runtime.py src/tests/test_optimization_fitness_components.py src/tests/test_optimization_evolution_moving_average.py src/tests/test_optimization_evolution_plot_data.py -q
```

For batches touching SharedState or UI interaction:

```bash
python -m pytest src/tests/test_shared_state_controller_io.py src/tests/test_dashboard_helpers.py src/tests/test_dashboard_mixin_characterization.py -q
```

For broad optimization + control interaction:

```bash
python -m pytest src/tests/test_optimization_parallel_worker_runtime.py src/tests/test_optimization_fitness_components.py src/tests/test_optimization_scale_normalization.py src/tests/test_optimization_family_selector.py src/tests/test_optimization_scenario_sampling.py -q
```

For validation of runtime speed/fidelity wiring:

```bash
python -m pytest src/tests/test_optimization_runtime_speed_scale.py -q
```

If architecture-level module boundaries change:

```bash
bash src/scripts/generate_obsidian_map.sh
```

## Required Batch Report

Every batch report must include:

1. Objective and whether behavior change is intentional or non-behavioral.
2. Files changed and why.
3. Tests run with results (pass count, fail count).
4. Risks and follow-up actions.
5. Audit finding status (resolved, partially resolved, or deferred).
