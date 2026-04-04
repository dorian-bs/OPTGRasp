---
type: skill
status: active
updated: 2026-04-04
version: 1.0
tags: [skill, testing, validation, routing]
name: "Focused Validation Router"
description: "Select minimal high-signal tests for touched modules while preserving critical control/runtime and UI/shared-state safety checks."
inputs: [touched_paths, change_type]
outputs: [test_command_list, rationale]
trigger-patterns: ["run tests", "validation", "regression", "quality gate"]
---

Route validation by contract surface.

## Routing Rules

1. Control/runtime/physics edits:
   - `python -m pytest src/tests/test_mpc_controller.py src/tests/test_pid_controller.py src/tests/test_controller_lifecycle_mpc_horizon_refresh.py src/tests/test_runtime_sample_queue.py -q`
2. UI/shared-state/dashboard edits:
   - `python -m pytest src/tests/test_shared_state_controller_io.py src/tests/test_dashboard_helpers.py src/tests/test_dashboard_mixin_characterization.py -q`
3. XML/config scenario edits:
   - prioritize `src/tests/test_pinch_task_xml_paths.py`, `src/tests/test_xml_builder.py`, and scenario sync tests.
4. Agentic governance edits:
   - `python -m pytest src/tests/test_agentic_markdown_governance_contract.py -q`

## Output Contract

Return ordered commands plus one-line reason per command. Avoid full-suite defaults unless explicitly requested.
