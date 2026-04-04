---
type: review-index
status: active
updated: 2026-04-04
tags: [reviews, control, runtime, safety]
---

# Control Runtime Safety Reviews

Periodic safety-oriented reviews for control-loop behavior, fallback semantics, and runtime cadence integrity.

## Naming

- `control-runtime-safety-review-YYYY-MM-DD.md`

## Typical Validation Bundle

```bash
python -m pytest \
  src/tests/test_mpc_controller.py \
  src/tests/test_pid_controller.py \
  src/tests/test_controller_lifecycle_mpc_horizon_refresh.py \
  src/tests/test_runtime_sample_queue.py -q
```
