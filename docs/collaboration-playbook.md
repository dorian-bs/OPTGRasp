# Collaboration Playbook

This is the practical collaboration contract for runtime, sensor, benchmark, and optimization work.

**Navigation:** [Home](../README.md) · [Getting Started](./getting-started.md) · [Architecture](./simulator-architecture.md) · [Control + Onboarding](./control-and-robot-onboarding.md) · [Sensor Modeling](./sensor-modeling.md) · [Control Modeling](./control-modeling.md) · [Collaboration](./collaboration-playbook.md) · [Paper Summary](./paper-summary-hardman-2025.md) · [Graph Analysis](./reference/codebase-graph-analysis.md) · [Modularization](./reference/modularization-program.md) · [N1 Equations](./reference/n1-equation-sheet.md)

## Program objective

Build a reproducible system that can:

- generate and evaluate morphology + sensing configurations
- score them under multi-objective criteria
- produce auditable artifacts for comparison and reuse

## Workstreams

### Workstream A: runtime and interfaces

- harden module boundaries and avoid circular imports
- standardize runtime context propagation for sensor models
- keep XML load behavior deterministic for file and string paths
- expand contract tests for startup and scenario initialization

### Workstream B: sensor modeling

- close calibration loops for P1/N1
- replace A2 fallback-first behavior with trained artifact workflow
- extend family coverage in staged order
- keep model parameterization explicit in editable tip XML templates

### Workstream C: benchmarks and validation

- freeze benchmark tasks, seeds, and replay protocol
- version validation datasets and calibration artifacts
- auto-generate force/displacement and sensing-fit comparison plots
- track confidence intervals and run-to-run variance

### Workstream D: fitness and optimization

- define objective decomposition and normalization
- add optimizer adapters (random, evolutionary, Bayesian)
- support checkpoint/resume and budget-aware early stop
- enforce reproducible ranking summaries under fixed seeds

### Workstream E: registry, reporting, docs

- keep experiment registry + metadata schema as first-class interface
- auto-generate report bundles (plots, configs, seeds, versions)
- update docs in the same change set as contract changes
- require review gates for release-quality docs and reproducibility

## Current state snapshot

- runtime/UI/control baseline is stable for daily workflows
- phase-1 sensor families are implemented (P1, N1, A2)
- startup/import boundary work has improved stability
- benchmark and optimization layers exist but still need stronger automation contracts

## Quality gates

- reproducibility: same seed yields stable score distributions
- traceability: every score links to manifest, controller, scenario, sensor config, seed
- comparability: new models evaluated against frozen baselines
- scientific grounding: calibration tied to paper observations or explicit assumptions
- documentation fidelity: docs updated with contract changes

## Change checklist (before merge)

1. Update impacted docs.
2. Run sanity + focused tests for touched areas.
3. Confirm no stale paths or naming drift.
4. Keep fallback behavior explicit when data/artifacts are missing.
5. Include a concise handoff block in PR/task notes.

## Handoff block template

```text
Summary:
- What changed
- Why it changed

Code changes:
- Files touched
- Symbols/behaviors added, changed, removed

Behavior impact:
- Runtime/UI/config/model effects
- Compatibility notes

Validation:
- Commands run
- Test outcomes

Next steps:
- Remaining tasks
- Risks and assumptions
```

## Validation matrix

```bash
# Baseline safety
bash src/scripts/check_sanity.sh
python -m pytest src/tests -q

# Runtime/UI-sensitive changes
python -m pytest src/tests/test_physics_thread_gripper_mapping.py src/tests/test_shared_state_controller_io.py -q

# Control/config-sensitive changes
python -m pytest src/tests/test_robot_profile_defaults.py src/tests/test_shared_state_controller_io.py -q
```
