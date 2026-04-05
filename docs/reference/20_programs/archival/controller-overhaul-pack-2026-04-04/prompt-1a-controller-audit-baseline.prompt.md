---
type: prompt
status: active
updated: 2026-04-04
tags: [prompt, audit, controller, baseline]
decision: 1A
---

# Prompt 1A - Controller Audit Baseline

## Prompt Text

You are executing OPT controller overhaul batch 1A.

Objective:
- Perform a deep read-first audit of the complete controller pipeline.
- Produce a risk-ranked baseline for refactor and behavior changes.
- Identify needless behaviors and duplicated logic that should be removed in later batches.

Mandatory context:
- Read docs/reference/20_programs/controller-overhaul-pack-2026-04-04/shared-context.md first.

Primary scope:
- src/robot_grasp/robotics/control/defaults.py
- src/robot_grasp/robotics/control/force_intent.py
- src/robot_grasp/robotics/control/pid.py
- src/robot_grasp/robotics/control/mpc.py
- src/robot_grasp/ui/runtime/physics/mixins/control_lifecycle.py
- src/robot_grasp/ui/runtime/physics/mixins/actuation.py
- src/robot_grasp/ui/dashboard/interaction/controls.py
- src/tests/test_pid_controller.py
- src/tests/test_mpc_controller.py
- src/tests/test_controller_lifecycle_mpc_horizon_refresh.py
- src/tests/test_runtime_sample_queue.py

Rules:
1. Do not modify behavior in this batch unless needed to unblock the audit tooling.
2. Identify intentional and unintentional control thresholds separately.
3. Explicitly map where phase selection and command shaping happen.
4. Capture deterministic-risk and realism-risk findings separately.
5. Include a proposed batch plan for 2A through 6A.

Implementation checklist:
1. Build a call-path map from UI/state inputs to controller outputs.
2. Inventory all threshold and clamp values affecting contact initiation.
3. Locate duplicated logic between PID and MPC.
4. Flag fragile behaviors under noise and near-zero target transitions.
5. Produce a short, severity-ranked findings list with file/line references.

Validation commands:
- python -m pytest src/tests/test_pid_controller.py src/tests/test_mpc_controller.py -q
- python -m pytest src/tests/test_controller_lifecycle_mpc_horizon_refresh.py src/tests/test_runtime_sample_queue.py -q

Exit criteria:
1. Audit report exists with severity-ranked findings.
2. Refactor candidates are grouped into discrete batches.
3. Threshold inventory identifies all contact gating points.
4. Baseline tests pass.
