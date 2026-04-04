---
type: reference
status: active
updated: 2026-04-04
tags: [architecture, observability, logging, runtime]
---

# Runtime Observability Contract

This note defines runtime logging expectations for reliable diagnosis and LLM-assisted debugging.

Related:

- [Architecture Reviews](./architecture-reviews.md)
- [Codebase Graph Analysis](./codebase-graph-analysis.md)
- [Codebase Quality Review (2026-04-04)](../codebase-quality/codebase-quality-review-2026-04-04.md)

## Goal

Make runtime behavior traceable without relying on ad-hoc prints.

## Logger Bootstrap

Use centralized setup at process entrypoints:

- `robot_grasp.config.runtime_logging.configure_runtime_logging`

Supported entrypoints:

- `run/testing_ui/run_ui.py`
- `run/optimization/run_headless_optimization.py`
- `run/model_validation/train_a2_surrogate.py`

## Event Emission

Emit structured events through:

- `robot_grasp.config.runtime_logging.log_event`

Required fields:

1. `event` key (machine-readable)
2. human-readable `message`
3. context fields for reproducibility (xml, scenario, controller rate, etc.)

## Environment Controls

- `OPT_LOG_LEVEL`:
  - default `INFO`
  - set `DEBUG` for detailed diagnostics
- `OPT_LOG_FORMAT`:
  - `text` or `json`
- `OPT_LOG_FILE`:
  - optional output path for persistent logs
- `OPT_RUN_ID`:
  - optional external run identifier

## Critical Event Families

1. Entrypoint lifecycle
   - start and completion events
2. Environment compatibility and plugin resolution
3. Renderer initialization failures
4. Persistence actions and protected-config refusals
5. Headless optimization per-XML execution progress

## Anti-Patterns

1. Print statements in runtime-critical paths.
2. Logging messages without stable event keys.
3. Silent exception swallowing in control/sensing loops.
4. Hidden behavior changes with no log evidence.

## Verification

For runtime logging changes, run:

```bash
python -m pytest \
  src/tests/test_runtime_sample_queue.py \
  src/tests/test_controller_lifecycle_mpc_horizon_refresh.py -q
```

Then validate one manual run with JSON logs enabled:

```bash
OPT_LOG_FORMAT=json python run/testing_ui/run_ui.py
```
