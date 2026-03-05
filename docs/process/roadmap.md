# OPT Roadmap (2026)

**Navigation:** [README](../../README.md) · [Architecture](../runtime/architecture.md) · [Code Reference](../reference/code_reference.md)

This roadmap tracks implementation priorities for morphology-sensor co-design in OPT.

## 1) Current Baseline

- Runtime architecture uses executable entrypoint scripts under `run` with reusable logic in `src/robot_grasp/*`.
- Core UI/control/sensor workflows are stable and covered by focused tests.
- Design-space contract primitives exist in `design_space/contracts.py`.

## 2) Primary Objective

Build an end-to-end reproducible pipeline that searches morphology + sensing configurations and ranks them under multi-objective criteria.

## 3) Execution Phases

### Phase A — Contract Hardening

- Expand manifest schema checks and compatibility validation.
- Add versioned manifest migration rules.

### Phase B — Benchmark Standardization

- Freeze deterministic task definitions and seed policy.
- Expose reproducible scenario replay bundles.

### Phase C — Fitness & Evaluation

- Formalize objective decomposition (task score, robustness, sensing utility, complexity/cost).
- Add calibrated confidence intervals to score reporting.

### Phase D — Optimizer Integration

- Add pluggable optimizer adapters.
- Implement Bayesian + baseline random/evolutionary search.
- Add budget-aware early stopping and checkpoint resume.

### Phase E — Experiment Registry & Reporting

- Promote experiment registry in `experiments/` to first-class workflow.
- Automate report bundles (plots + manifest + metadata + seed).

## 4) Quality Gates

- **Reproducibility:** same seed returns stable ranking distribution.
- **Traceability:** each score links to manifest, controller profile, scenario set, and seed.
- **Comparability:** new optimizer compared against frozen baseline methods.
- **Documentation:** relevant docs and code reference updated with each contract change.
