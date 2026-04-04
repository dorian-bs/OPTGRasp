---
type: memory
memory-class: fixed
specialization: runtime
status: active
updated: 2026-04-05
stability: consolidated
backing-evidence: .github/agents/runtime.agent.md,docs/reference/60_code-map/module-intent-registry.json
tags: [memory, fixed, runtime, determinism]
---

# Runtime Fixed Memory

## Canonical Guidance

- Preserve deterministic runtime cadence, reset behavior, and simulator-thread ownership.
- Keep UI and physics boundaries explicit: UI must not step MuJoCo, and physics must not call DearPyGui item APIs.
- Keep runtime observability structured and bounded, especially around sample queues, reset, and control-step scheduling.
- Prefer explicit lifecycle stages over hidden side effects.

## Update Triggers

- reset lifecycle changes
- runtime sample queue semantics change
- simulator stepping cadence or scheduling changes

## Validation Backing

- `src/tests/test_controller_lifecycle_mpc_horizon_refresh.py`
- `src/tests/test_runtime_sample_queue.py`
- `src/tests/test_physics_thread_gripper_mapping.py`

## Data And Storage Implications

- Runtime contract changes usually need both specialization memory updates and a dated review note when behavior becomes materially different.