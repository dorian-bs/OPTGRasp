---
type: workflow
status: active
updated: 2026-04-05
tags: [llm, workflow, agentic, reliability, observability]
---

# Agentic Development Operating System

This note defines the high-reliability operating system for LLM-driven development in OPT.

## Core Principle

OPT is realism-first: preserve physically meaningful sensing/control behavior so simulator outputs remain useful for sim-to-real prototyping.

## Execution Stack

1. Intent layer
   - `docs/reference/60_code-map/module-intent-registry.json`
   - Generated per-module intent in `docs/reference/60_code-map/modules/*.md`

2. Decision layer
   - relevant `/memories/repo` entries for the touched subsystem
   - relevant `docs/reference/30_reviews/` and `docs/reference/20_programs/` notes when they add signal

3. Structure layer
   - `run/architecture/analyze_codebase_graph.py`
   - `run/architecture/export_obsidian_module_map.py`

4. Observability layer
   - `robot_grasp.config.runtime_logging.configure_runtime_logging`
   - `robot_grasp.config.runtime_logging.log_event`

5. Validation layer
   - Focused tests by module intent guardrails

## Fast Reliable Loop

1. Resolve touched modules from code map notes.
2. Read the most relevant repo-memory notes, reviews, or program notes for the touched domain when they add signal.
3. Read module guardrails and realism impact before editing.
4. Implement smallest coherent change batch.
5. Emit structured log events on runtime-critical paths.
6. Run focused tests tied to touched intent contracts.
7. Regenerate code map if architecture relationships changed.

## Realism Guardrails For Agents

1. Prefer empirically grounded sensor behavior over idealized shortcuts.
2. Keep controller output bounds and explicit fallback behavior.
3. Preserve runtime cadence semantics and deterministic reset behavior.
4. Keep scenario synchronization deterministic and test-covered.
5. Treat regressions in force-tracking behavior as blocking issues.

## Runtime Log Standard

Current log fields (text and JSON surfaces):

- `event`: machine-readable event key
- `run_id`: per-run trace identifier
- `component`: runtime surface (interactive_ui, headless_optimization, etc.)
- `logger`: module logger name
- `level`: severity
- `timestamp_utc`: event time

Recommended environment setup:

```bash
export OPT_LOG_LEVEL=INFO
export OPT_LOG_FORMAT=json
export OPT_LOG_FILE=data/plots/runtime_logs/latest.jsonl
```

## Quality Gates

Control/runtime changes:

```bash
python -m pytest \
  src/tests/test_mpc_controller.py \
  src/tests/test_pid_controller.py \
  src/tests/test_controller_lifecycle_mpc_horizon_refresh.py \
  src/tests/test_runtime_sample_queue.py -q
```

State/UI changes:

```bash
python -m pytest \
  src/tests/test_shared_state_controller_io.py \
  src/tests/test_dashboard_helpers.py \
  src/tests/test_dashboard_mixin_characterization.py -q
```

Architecture-impacting changes:

```bash
bash src/scripts/generate_obsidian_map.sh
```

## Failure Modes To Prevent

1. Compatibility creep that hides broken contracts.
2. Print-only diagnostics with no machine-readable event keys.
3. Runtime behavior changes without focused regression checks.
4. Module intent drift (new modules with no intent mapping).

## Maintenance Rule

Whenever a new module is introduced, add intent via either:

1. namespace rule in `module-intent-registry.json`, or
2. explicit module override for high-risk modules.
