# Sensor Modeling

Goal: keep sensor behavior scientifically grounded while staying practical inside the current MuJoCo runtime and UI loops.

**Navigation:** [Home](../README.md) · [Getting Started](./getting-started.md) · [Architecture](./simulator-architecture.md) · [Control + Onboarding](./control-and-robot-onboarding.md) · [Sensor Modeling](./sensor-modeling.md) · [Control Modeling](./control-modeling.md) · [Collaboration](./collaboration-playbook.md) · [Paper Summary](./paper-summary-hardman-2025.md) · [Graph Analysis](./reference/codebase-graph-analysis.md) · [Modularization](./reference/modularization-program.md) · [N1 Equations](./reference/n1-equation-sheet.md)

## Current implementation state

Implemented families in runtime routing:

- P1 (passive)
- N1 (analytical pneumatic)
- A2 (surrogate path with artifact loading + deterministic fallback)

Current behavior highlights:

- strict family routing in sensor factory
- unknown models fall back to ideal to keep runtime stable
- tip injection uses editable XML templates with explicit family parameters
- supported tip families in injection path: IDEAL, P1, N1, A2
- tactile channel backend is modular per channel: `flexcomp` or `basic_soft`

## Paper alignment status by family group

Baseline benchmark geometry target:

- cylinder diameter: 25 mm
- tip cap radius: 12.5 mm

Family coverage:

- data-rich EIT: A2 partial, G1 pending
- sim2sim EIT twins: A1/F1/F2/R1 pending
- analytical low-dimensional: N1 implemented, B1/Z1/H1 pending
- passive mechanics: P1 implemented, P2/T1/T2 pending
- Q1: intentionally not prioritized due to reliability limitations noted in paper

## Architecture layers

Runtime layer (implemented):

- family processor routing
- contact-derived context (contact xy, force, compression depth)
- normalized per-sensor configuration before processor build

Morphology/XML layer (implemented):

- explicit family templates in tip XML library
- per-sensor parameter injection
- model fields surfaced into template formatting context

Data/calibration layer (major remaining gap):

- reproducible calibration datasets/artifacts still need formalized packaging
- A2 still needs fully paper-grounded trained artifacts as default path

## Family plans

### P1 (passive)

- keep output simple (empty/pass-through proxy)
- calibrate contact/material parameters to normal/inward/outward curves
- promote tuned defaults into tip XML and profile presets

### N1 (analytical)

- keep polynomial voltage-depth core
- improve calibration with measured curve fitting
- add bounded hysteresis option after fit pass is stable

Equation details are in [N1 Equation Sheet](./reference/n1-equation-sheet.md).

### A2 (surrogate)

- keep existing artifact contract
- train and export paper-grounded artifact (PCA + MLP style pipeline)
- validate against localization and response quality targets from benchmark data

### Remaining families

Priority queue:

1. G1, B1, Z1
2. H1, P2, T1, T2
3. A1, F1, F2, R1 once supporting data-generation tooling is ready

## Multimodal overlays

Introduce overlays after baseline force/mechanics fidelity is stable:

- human-touch overlay for conductive AC families (`is_human` context tag)
- temperature overlay with calibrated baseline shift where relevant

## Reporting pack for each family update

Ship all of these together:

- calibration dataset/version
- coefficients or artifact hash/version
- fixed-seed reproducibility runs
- comparative plots vs previous baseline
- pass/fail against explicit thresholds

Minimum metrics:

- curve-fit error for normal/inward/outward
- run-to-run variance under fixed seeds
- fallback activation rate
- runtime latency impact

## Definition of done for sensor modeling v1.5

Sensor modeling is complete for this stage when:

- P1, N1, A2, and G1 are all runnable from presets and XML injection
- at least one calibrated artifact/config exists per implemented family
- validation outputs are reproducible with metadata (dataset, fit settings, seed)
- fallback behavior is explicit and documented
