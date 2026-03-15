# Control Modeling

Goal: keep force control physically credible for soft contact while keeping the controller path compact and testable.

**Navigation:** [Home](../README.md) · [Getting Started](./getting-started.md) · [Architecture](./simulator-architecture.md) · [Control + Onboarding](./control-and-robot-onboarding.md) · [Sensor Modeling](./sensor-modeling.md) · [Control Modeling](./control-modeling.md) · [Collaboration](./collaboration-playbook.md) · [Paper Summary](./paper-summary-hardman-2025.md) · [Graph Analysis](./reference/codebase-graph-analysis.md) · [Modularization](./reference/modularization-program.md) · [N1 Equations](./reference/n1-equation-sheet.md)

## Current runtime behavior

- controllers: PID and MPC
- shared force intent policy is centralized
- MPC has contact-phase behavior (pre-contact, track, release)
- soft-contact adaptation is implemented with runtime modes:
  - NO_CONTACT
  - RIGID
  - SOFT_ELASTIC
- mode detection uses measured force-rise behavior with hysteresis
- rigid observer gains remain explicit and user-configurable

## Scope kept in

- robust force tracking inside current MuJoCo loop
- stable behavior around first contact
- lightweight adaptation for compliant fingertips
- runtime tuning through shared UI state
- stable fallback behavior on solver issues

## Scope kept out (for now)

- plastic deformation switching in core controller logic
- slip-specific MPC mode in core path
- full nonlinear soft-contact dynamics in prediction model

## Technical direction

### A. Keep the proven path tight

- preserve only runtime-proven contact modes
- keep detection tied to measured dF/dt, not command proxies
- keep fallback bounded and explicit

### B. Data-driven soft tuning

- benchmark script for mode timeline + dF/dt distribution
- tune soft thresholds per sensor family preset (N1/P1/A2/G1)
- lock acceptance thresholds for soft-tip force tracking

### C. Small model upgrades behind flags

- optional soft-mode smoothing term in MPC objective
- optional horizon adaptation behind feature flag
- rigid path remains default behavior

### D. Co-design integration

- bind controller presets to sensor family presets
- version validated preset bundles
- integrate validation report generation into model-validation scripts

## Quality gates for control changes

Every control update should include:

- passing MPC unit tests
- passing controller/shared-state integration tests
- bounded output guarantees preserved
- short behavior delta report (overshoot, settling, mode churn)

Minimum metrics:

- force RMSE at low and medium targets
- overshoot percentage
- settling time
- mode-switch frequency under fixed seeds
- solver fallback activation rate

## Compactness rules

- prefer one proven path over many speculative branches
- remove dead branches tied to deferred ideas
- keep adaptation logic localized to MPC
- keep UI/runtime synchronization explicit
- add tests for each behavior claim

## Definition of done for this stage

- soft-contact adaptation stable across benchmark scenarios
- mode detection reproducible with low chatter
- rigid tuning remains user-configurable
- docs and code behavior stay aligned
- no unnecessary branches remain in MPC core path
