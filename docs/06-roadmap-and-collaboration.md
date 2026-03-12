# Roadmap and Collaboration

**Navigation:** [Platform Guide](./01-platform-guide.md) · [Sensor Modelling Roadmap](./05-sensor-modelling-roadmap.md) · [Paper Summary](./04-paper-summary-hardman-2025.md)

This document combines roadmap, handoff, and contribution workflow into one practical reference.

## 1) Program Objective

Build a reproducible system that can:

- generate and evaluate morphology + sensing configurations,
- score them under multi-objective criteria,
- produce auditable experiment artifacts for comparison and reuse.

## 2) Current State (2026-03-12)

- Runtime/UI/control baseline is stable for day-to-day workflows.
- Sensor stack has phase-1 implemented families (P1, N1, A2) with XML tip injection and tests.
- Import-cycle and startup stability work has improved, but architecture boundaries must stay strict.
- Benchmark and optimizer layers exist conceptually but need stronger contracts and automation.

## 3) Global Workstreams

### Workstream A - Runtime and Interfaces

Goal: keep simulation runtime deterministic, debuggable, and composable.

- Harden module boundaries to avoid circular imports.
- Standardize runtime context propagation for sensor models.
- Keep XML load behavior deterministic for string and file-path entry modes.
- Expand contract tests for startup and scenario initialization.

### Workstream B - Sensor Modelling

Goal: move from phase-1 plumbing to paper-grounded calibrated models.

- Close calibration loops for P1/N1.
- Replace A2 fallback output with trained artifact workflow.
- Extend family coverage in staged waves (G1, B1/Z1, then H1/P2/T1/T2, then A1/F1/F2/R1).
- Keep model parameterization explicit in editable tip XML templates.

### Workstream C - Benchmarks and Validation

Goal: make model comparison reproducible and decision-ready.

- Freeze benchmark tasks, seeds, and replay protocol.
- Version validation datasets and calibration artifacts.
- Produce force/displacement and sensing-fit comparison plots automatically.
- Track confidence intervals and run-to-run variance.

### Workstream D - Fitness and Optimization

Goal: operationalize morphology-sensor search with clear objective decomposition.

- Define objective terms and normalization (task performance, robustness, sensing utility, complexity/cost).
- Add optimizer adapters (random, evolutionary, Bayesian).
- Add budget-aware early stopping and checkpoint resume.
- Enforce reproducible ranking summaries under fixed seeds.

### Workstream E - Registry, Reporting, and Docs

Goal: every result is reproducible, comparable, and easy to audit.

- Promote experiment registry and metadata schema to first-class workflows.
- Auto-generate report bundles (plots, manifest, configs, seed, software versions).
- Keep docs synchronized with interface/contract changes.
- Add review gates for release-quality documentation updates.

## 4) Milestones

### Milestone M1 - Phase-1 Consolidation

Target: baseline release candidate with calibrated phase-1 sensors.

- P1 and N1 calibrated against paper trend lines.
- A2 artifact training pipeline defined and first artifact integrated.
- Reproducible validation outputs for P1/N1/A2 in report bundles.

### Milestone M2 - Expanded Sensor Coverage

Target: broaden sensor family coverage with repeatable validation.

- Add G1 surrogate on same contract as A2.
- Add B1 and Z1 analytical models.
- Add passive variants P2/T1/T2 with documented tuning parameters.

### Milestone M3 - Search-Ready Platform

Target: full optimization loop over morphology + sensor configuration.

- Fitness decomposition locked and validated.
- Multiple optimizers benchmarked against frozen baselines.
- Experiment registry and replay bundles support comparative studies.

## 5) Immediate Next Steps

### Next 30 Days

1. Freeze benchmark seeds and sensor calibration acceptance thresholds.
2. Add calibration scripts + artifact versioning conventions.
3. Integrate first trained A2 artifact and publish validation plots.
4. Expand startup/regression tests for runtime import and XML injection paths.

### Next 60-90 Days

1. Implement G1, then B1/Z1 using shared processor contracts.
2. Add first optimizer adapter with checkpointed runs.
3. Ship experiment report bundles with confidence intervals and metadata.
4. Run first reproducible morphology-sensor comparison campaign.

## 6) Quality Gates

- Reproducibility: same seed gives stable score distributions.
- Traceability: each score links to manifest, controller, scenario set, sensor configuration, and seed.
- Comparability: new models/optimizers are evaluated against frozen baselines.
- Scientific grounding: calibration choices are traceable to paper observations or explicit assumptions.
- Documentation fidelity: architecture and reference docs are updated in the same change set as contract updates.

## 7) Change Checklist (Before Merge)

1. Update impacted documentation in this docs set.
2. Run sanity checks and focused tests for touched areas.
3. Confirm no stale paths or naming drift.
4. Ensure runtime fallback behavior is explicit when data/artifacts are unavailable.
5. Include a concise handoff block in PR description or task summary.

## 8) Standard Handoff Block

Use this template when handing work to another contributor or AI session:

```text
Summary:
- What changed
- Why it changed

Code Changes:
- Files touched
- Symbols/behaviors added, changed, removed

Behavior Impact:
- Runtime/UI/config/model effects
- Compatibility notes

Validation:
- Commands run
- Test outcomes

Next Steps:
- Remaining tasks
- Risks and assumptions
```

## 9) Validation Matrix

```bash
# Baseline safety
bash src/scripts/check_sanity.sh
python -m pytest src/tests -q

# Runtime/UI-sensitive changes
python -m pytest src/tests/test_physics_thread_gripper_mapping.py src/tests/test_shared_state_controller_io.py -q

# Control/config-sensitive changes
python -m pytest src/tests/test_robot_profile_defaults.py src/tests/test_shared_state_controller_io.py -q
```
