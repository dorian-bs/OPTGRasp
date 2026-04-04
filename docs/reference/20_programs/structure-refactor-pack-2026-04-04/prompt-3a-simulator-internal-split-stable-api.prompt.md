---
type: prompt
status: active
updated: 2026-04-04
tags: [prompt, refactor, simulator, api-stability]
decision: 3A
---

# Prompt 3A - Simulator Internal Split With Stable API

## Prompt Text

You are executing OPT structure refactor choice 3A.

Objective:
- Split simulator pinch task internals into clearer modules.
- Preserve public import contract for external callers.
- Keep XML path and XML string loading equivalence unchanged.

Mandatory context:
- Read docs/reference/40_llm-workflow/structure-refactor-pack-2026-04-04/shared-context.md first.

Primary scope:
- src/robot_grasp/simulator/pinch_task.py
- src/robot_grasp/simulator/__init__.py
- src/robot_grasp/ui/runtime/physics/mixins/env.py
- src/tests/test_pinch_task_xml_paths.py
- src/tests/test_physics_thread_gripper_mapping.py

Target outcome:
- Internal pinch task responsibilities are split by concern, for example XML preprocessing, contact-force extraction, and env orchestration.
- Public import path robot_grasp.simulator.pinch_task remains valid after refactor.
- No single-file folder is created.

Suggested structure patterns:
1. If converting pinch_task.py into a package, ensure package has at least two Python files plus init.
2. Keep a stable export surface for PinchTaskEnv and helper functions used by tests.
3. Keep function call order and reset behavior deterministic.

Rules:
1. External API compatibility is required for this wave.
2. Do not silently alter sensor processor invocation order.
3. Preserve contact-force semantics and force sign behavior.
4. Avoid introducing compatibility shims outside stable export layer.
5. Do not create any folder under three Python files.

Implementation checklist:
1. Identify coarse concerns inside pinch_task and split into internal modules.
2. Keep stable symbols re-exported from robot_grasp.simulator.pinch_task.
3. Update internal imports with minimal behavior risk.
4. Keep tests readable by avoiding deep private import dependencies.
5. Run targeted tests and verify no regression in XML loading parity.

Validation commands:
- python -m pytest src/tests/test_pinch_task_xml_paths.py src/tests/test_physics_thread_gripper_mapping.py src/tests/test_runtime_sample_queue.py -q

Exit criteria:
1. Internal module boundaries are clearer than the monolith baseline.
2. Existing external import path remains operational.
3. XML loading mode equivalence and reset semantics remain intact.
4. No new folder contains exactly under three Python files.
5. Tests above pass.
