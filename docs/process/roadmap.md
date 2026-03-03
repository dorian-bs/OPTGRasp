# OPT Implementation Roadmap (Morphology-Sensor Co-Design)

**Navigation:** [Project README](../../README.md) · [Quickstart](../getting-started/quickstart.md) · [Architecture](../runtime/architecture.md) · [Controllers](../control/controllers.md) · [Configuration](../configuration/configuration.md) · [New Robot Onboarding](../configuration/new_robot_onboarding.md) · [Docs Maintenance](docs_maintenance.md)

This roadmap defines the implementation path for morphology-sensor co-design in OPT.

## Objective

- Quantify and optimize co-dependency between robot morphology and sensing.
- Maximize task-relevant information gain while preserving manipulation performance.

## Core Deliverable

- Automated loop that generates topology + sensor configurations.
- Benchmark evaluation and reporting for each candidate.
- Pareto-optimal design outputs consumable by downstream robot design tooling.

## Success Criteria

- Reproducible benchmarks and deterministic experiment manifests.
- Explicit design-space contracts with strict validation.
- Convergence behavior on high-dimensional configuration spaces.
- Analysis package with ablations and confidence reporting.

## Phased Plan

### Phase 0 — Baseline Freeze (1 sprint)

- Lock runtime contracts and current benchmark references.
- Define manifest and metadata standards for seeded reproducibility.

### Phase 1 — Design-Space Formalization (1–2 sprints)

- Encode morphology parameters (topology family, actuator layout/bounds, coupling).
- Encode sensor parameters (modality, placement candidates, channel budget, noise model).
- Add global constraints and compatibility checks.

### Phase 2 — Sensor Modeling & Calibration (1–2 sprints)

- Standardize torque/tactile/touch channel abstractions.
- Calibrate against existing datasets and report uncertainty per channel.

### Phase 3 — Benchmark Task Suite (1 sprint)

- Formalize lift, squeeze/hold, and disturbance-robustness tasks.
- Expose unified deterministic scoring API and replay behavior.

### Phase 4 — Fitness Definition (1 sprint)

- Implement multi-objective scoring:
  - information gain,
  - task performance,
  - robustness,
  - hardware cost proxy.
- Support weighted and Pareto optimization modes.

### Phase 5 — Optimization Engine (2+ sprints)

- Add pluggable optimizer interface.
- Implement Bayesian optimization and baseline methods (evolutionary, random).
- Add checkpointing, early-stop criteria, and budget-aware scheduling.

### Phase 6 — Data & Analysis Pipeline (1–2 sprints)

- Add experiment registry and run tracking.
- Add plots/tables, ablation scripts, and statistical confidence reporting.

### Phase 7 — Integration & Paper Package (1 sprint)

- Export best configurations in machine-readable handoff format.
- Finalize methods/results artifact generation.

## Phase Quality Gates

- Reproducibility: identical seed yields stable ranking order within tolerance.
- Traceability: each score links to topology, sensor config, task, seed, and controller profile.
- Comparability: optimizer changes are benchmarked against fixed random/evolutionary baselines.
- Documentation hygiene: update architecture/configuration/controllers/quickstart when contracts change.
