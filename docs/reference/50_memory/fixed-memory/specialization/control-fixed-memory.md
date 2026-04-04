---
type: memory
memory-class: fixed
specialization: control
status: active
updated: 2026-04-05
stability: consolidated
backing-evidence: .github/agents/control.agent.md,docs/reference/60_code-map/module-intent-registry.json
tags: [memory, fixed, control, safety]
---

# Control Fixed Memory

## Canonical Guidance

- Keep force-loop outputs bounded in every phase and fallback branch.
- Preserve shared `ForceIntentPolicy` semantics across PID and MPC unless divergence is intentional and validated.
- Keep controller cadence and rate semantics explicit across defaults, runtime scheduling, UI controls, and optimization bounds.
- Treat oscillation, overshoot, or hidden fallback changes as blocking regressions until proven safe.

## Update Triggers

- controller phase logic changes
- bounds or fallback semantics change
- runtime cadence or control-rate wiring changes

## Validation Backing

- `src/tests/test_mpc_controller.py`
- `src/tests/test_pid_controller.py`
- `src/tests/test_controller_lifecycle_mpc_horizon_refresh.py`

## Data And Storage Implications

- Stable controller invariants belong here; transient tuning experiments belong in evolving memory or dated reviews, not fixed guidance.