---
type: prompt-pack
status: active
updated: 2026-04-10
tags: [realism, sim2real, domain-randomization, noise, fidelity, sensing, control]
---

# Realism Overhaul Prompt Pack (2026-04-10)

## Goal

Close every identified gap between the simulated tactile grasp pipeline and
real-world sensor/actuator behavior. Add systematic domain randomization,
observation latency, actuator noise, temperature-dependent dynamics,
structured object perturbation, and quantitative sim-to-real gap metrics so
that optimized configurations transfer to physical hardware with minimal
degradation.

## Motivation

The audit of the realism subsystem (2026-04-10) identified six absent
capabilities that limit sim-to-real transfer confidence:

1. **No domain randomization framework** — material/physics variation is
   limited to CMA-ES co-evolution and fixed presets; no per-episode
   randomization of mass, friction, stiffness, damping, or sensor parameters.
2. **No observation latency modeling** — real sensors have communication
   delays (0.5-10 ms); the pipeline applies sensor models instantaneously.
3. **No actuator noise** — the noise pipeline covers sensor measurements
   only; real actuators have position/velocity noise, backlash, and deadband.
4. **Temperature coupling is a stub** — P1 `_temperature_scale()` reads
   the field but applies identity; no thermal drift model exists.
5. **Object noise is a scalar stub** — `object_noise_scale` exists but
   is a single perturbation scalar, not a structured pose/geometry model.
6. **No sim-to-real gap quantification** — the project relies on model
   fidelity alone, with no runtime metric that measures or bounds the gap.

Additionally, the optimization fidelity system should be calibrated to
quantify the realism cost of each speed trade-off.

## Context File

- [shared-context.md](shared-context.md) — Complete gap inventory, file
  map, architecture constraints, reference files

## Prompts (Execution Order)

| # | File | Gap | Priority | Dependencies |
|---|------|-----|----------|-------------|
| 1 | [prompt-1-domain-randomization.prompt.md](prompt-1-domain-randomization.prompt.md) | Per-episode physics/sensor randomization | CRITICAL | None |
| 2 | [prompt-2-observation-latency.prompt.md](prompt-2-observation-latency.prompt.md) | Configurable sensor communication delay | HIGH | None |
| 3 | [prompt-3-actuator-noise.prompt.md](prompt-3-actuator-noise.prompt.md) | Motor/actuator noise injection | HIGH | None |
| 4 | [prompt-4-thermal-dynamics.prompt.md](prompt-4-thermal-dynamics.prompt.md) | Temperature-dependent sensor response | HIGH | Prompt 1 |
| 5 | [prompt-5-sim2real-metrics.prompt.md](prompt-5-sim2real-metrics.prompt.md) | Quantitative gap measurement framework | CRITICAL | Prompts 1, 2, 3 |
| 6 | [prompt-6-object-perturbation.prompt.md](prompt-6-object-perturbation.prompt.md) | Structured object pose/geometry noise | MEDIUM | Prompt 1 |
| 7 | [prompt-7-fidelity-calibration.prompt.md](prompt-7-fidelity-calibration.prompt.md) | Fidelity profile realism cost quantification | MEDIUM | Prompts 2, 3, 5 |
| 8 | [prompt-8-validation-regression.prompt.md](prompt-8-validation-regression.prompt.md) | End-to-end validation and regression suite | REQUIRED | All above |

## Recommended Execution

```
Phase 1 (parallel):  Prompts 1, 2, 3
Phase 2 (parallel):  Prompts 4, 6
Phase 3:             Prompt 5
Phase 4:             Prompt 7
Phase 5:             Prompt 8
```

## Dependency Graph

```
        Prompt 1 ────────────┬──► Prompt 4
        (Domain Rand)        ├──► Prompt 6
                             ├──► Prompt 5 ──► Prompt 7 ──► Prompt 8
        Prompt 2 ────────────┤                     ▲
        (Latency)            │                     │
                             │                     │
        Prompt 3 ────────────┘─────────────────────┘
        (Actuator Noise)
```

## Estimated Scope

- ~1,450 new/modified lines of production code
- ~900 new lines of test code
- 6 new files, 8 modified files
- Final test count: ~900+ (from current 862)

## Success Criteria

1. All 862+ existing tests remain green
2. Domain randomization toggleable per-episode with config-driven ranges
3. Observation latency ring buffer with 0-10 ms configurable delay
4. Actuator noise pipeline mirrors sensor noise architecture (4 components)
5. P1 temperature model produces measurable compliance shift at +/- 20C
6. Sim-to-real gap metric computable from replay logs
7. Object perturbation produces structured SE(3) noise, not just scalar
8. Fidelity profiles annotated with realism cost percentages
9. No source file exceeds 1,000 lines
10. No realism reduction for speed gains (CLAUDE.md invariant #1)
