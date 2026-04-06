---
type: program-pack
status: active
created: 2026-04-06
updated: 2026-04-06
tags: [performance, cprofile, hot-loop, caching, runtime, optimization]
scope: runtime-pipeline
evidence: data/plots/performance_profile/
---

# Runtime Hot-Loop Optimization — Prompt Pack 2026-04-06

## Origin

Empirical cProfile + pyinstrument profiling of the physics hot loop running PID
on `pincer/two_finger/pincer_hanging.xml` at ~4.4 kHz. Full profiling artifacts
and flame graph are in `data/plots/performance_profile/`.

This pack targets **per-call Python-side overhead** that dominates at high loop
rates. It complements the prior optimization-throughput pack (2026-04-05) which
addressed macro-level bottlenecks (MPC solver, lock consolidation, event-driven
evaluation, XML/sensor caching, fidelity profiles).

## Measured Baseline

| Metric | Value |
|--------|-------|
| Loop rate | 4,430 Hz |
| Total function calls | 52M in 15s |
| observe stage share | 58.7% |
| Top cumtime hotspot | `mj_id2name` via `_named_joint_offsets` — 15.19s |
| Second hotspot | `Path().stem` via `sensor_model_stem` — 5.44s |
| Python-side overhead | ~13s of 15s is avoidable caching/dispatch cost |

## Execution Order

Prompts are ordered by **impact ÷ risk**. Each is independent — no sequential
dependency — but the suggested order maximizes early wins for benchmarking.

| # | File | Priority | Target | Est. Savings | Risk |
|---|------|----------|--------|-------------|------|
| 1 | [prompt-1-actuator-name-cache.md](prompt-1-actuator-name-cache.md) | P0 | H1: `mj_id2name` loop | ~15s (100%) | None |
| 2 | [prompt-2-sensor-family-cache.md](prompt-2-sensor-family-cache.md) | P0 | H2+H3: pathlib + family chain | ~6s (80%) | None |
| 3 | [prompt-3-channel-classification-cache.md](prompt-3-channel-classification-cache.md) | P0 | H4: per-channel dispatch | ~1s (85%) | None |
| 4 | [prompt-4-config-sync-dirty-flag.md](prompt-4-config-sync-dirty-flag.md) | P1 | H6: `sync_config_from` | ~0.5s (75%) | Low |
| 5 | [prompt-5-numpy-scalar-deoverhead.md](prompt-5-numpy-scalar-deoverhead.md) | P2 | H7+H8: numpy + getattr | ~0.5s | None |
| 6 | [prompt-6-telemetry-thinning.md](prompt-6-telemetry-thinning.md) | P1 | H5: `_append_plot_and_debug` | ~0.5s (50%) | Low |
| 7 | [prompt-7-validation-and-reprofile.md](prompt-7-validation-and-reprofile.md) | — | End-to-end validation | — | — |

## How To Use

1. Open a **new context window** for each prompt.
2. Paste the prompt content (each file is self-contained).
3. The prompt will instruct the agent to read the shared context and memory.
4. Execute only that prompt's objective.
5. Run the validation commands listed in the prompt before closing.
6. After all prompts: run prompt 7 for end-to-end validation and re-profiling.

## Shared Context

Every prompt references [shared-context.md](shared-context.md) which contains:
- Mandatory pre-reads (AGENTS.md, code-map, module intents)
- All source files involved with line ranges
- Architecture summary of the hot loop
- Profiling data summary
- Guardrails for behavior-preserving optimization

## Repo Memory

The audit findings with exact hotspot data live at:
- `/memories/repo/runtime_hotloop_cprofile_audit_2026_04_06.md`

## Behavior Change Policy

All prompts in this pack are **behavior-preserving by design** — they cache
values that are already immutable within a scenario lifetime. Two prompts
(4 and 6) modify call frequency of existing functions; both preserve
correctness through dirty-flag and stride-gating patterns.

If an agent determines a behavioral change is needed to achieve the optimization,
it must:
1. Document the change explicitly in a code comment.
2. Note the rationale in the prompt completion summary.
3. Add a focused test proving the new behavior is correct.

## Validation Strategy

Each prompt includes inline `pytest` commands. Prompt 7 runs:
1. Full test suite regression check.
2. Re-profile with `profile_unified.py --suite headless` to measure improvement.
3. Comparison table of before/after hotspot timings.
4. Fitness ranking equivalence check (if optimization-mode changes).
