---
type: program-pack
status: active
created: 2026-04-06
updated: 2026-04-06
tags: [performance, render, telemetry, ui, runtime, optimization]
scope: runtime-pipeline
evidence: data/plots/performance_profile/run_20260406_230602_full_audit/
review: docs/reference/30_reviews/runtime-execution-performance/runtime-execution-performance-review-2026-04-06.md
---

# Runtime Render & Telemetry Optimization — Prompt Pack 2026-04-06

## Origin

Empirical profiling via unified profiler (`run/architecture/profile_unified.py`)
running PID on `pincer/two_finger/pincer_hanging.xml`, with full-suite analysis
including DearPyGUI live-window profiling.

This pack targets **render-path and telemetry overhead** revealed as the
dominant remaining hotspots after the prior hot-loop caching pack was applied.
The hot-loop pack addressed per-call Python overhead (sensor caches, actuator
name maps). This pack addresses the next layer: frame capture, debug dict
construction, and pacing precision.

## Measured Baseline (2026-04-06)

| Metric | Value |
|--------|-------|
| Loop rate (1×) | 96 Hz |
| Compute utilization (1×) | 26.1% |
| Sleep + pacing share | 73.8% |
| Render stage share | 15.4% (1.607 ms) |
| Observe stage share | 4.6% (0.484 ms) |
| Telemetry publish share | 1.6% (0.168 ms) |
| Speed efficiency (15×) | 0.998 |
| DearPyGUI overhead | <1% additional compute util |

### cProfile highlights (10 s session, own-time)

| Function | Own time (s) | Calls | Per-call (ms) |
|----------|-------------|-------|---------------|
| `mjr_readPixels` | 0.745 | 500 | 1.49 |
| `mjr_render` | 0.650 | 500 | 1.30 |
| `mj_step` | 0.455 | 2496 | 0.18 |
| `capture_frame` | 0.431 | 500 | 0.86 |
| `_compute_force_observation` | 0.103 | 2496 | 0.04 |

## Execution Order

Prompts are ordered by **impact ÷ risk**. Each is independent.

| # | File | Priority | Target | Mechanism | Risk |
|---|------|----------|--------|-----------|------|
| 1 | [prompt-1-render-cadence-decouple.md](prompt-1-render-cadence-decouple.md) | P0 | Render 15.4% | Render every N loops | Low |
| 2 | [prompt-2-debug-dict-lazy-build.md](prompt-2-debug-dict-lazy-build.md) | P1 | Telemetry 1.6% | Diff-based dict update | Low |
| 3 | [prompt-3-pacing-adaptive-sleep.md](prompt-3-pacing-adaptive-sleep.md) | P1 | Pacing 15.2% | Adaptive sleep quantum | Low |
| 4 | [prompt-4-sensor-observation-vectorize.md](prompt-4-sensor-observation-vectorize.md) | P2 | Observe 4.6% | Reduce per-channel dict overhead | Medium |
| 5 | [prompt-5-validation-and-reprofile.md](prompt-5-validation-and-reprofile.md) | — | End-to-end | Unified profiler re-run | — |

## How To Use

1. Open a **new context window** for each prompt.
2. Paste the prompt content (each file is self-contained).
3. The prompt will instruct the agent to read the shared context.
4. Execute only that prompt's objective.
5. Run the validation commands listed in the prompt before closing.
6. After all prompts: run prompt 5 for end-to-end validation and re-profiling.

## Shared Context

See [shared-context.md](shared-context.md) for the common profiling data,
module map, and invariants referenced by all prompts.
