---
type: prompt
status: active
updated: 2026-04-04
tags: [prompt, finalization, docs, validation, handoff]
decision: 6A
---

# Prompt 6A - Finalization, Validation, And Handoff

## Prompt Text

You are executing OPT controller overhaul batch 6A.

Objective:
- Finalize the controller overhaul with full focused validation and clear handoff artifacts.
- Ensure intent contracts, docs, and architecture notes remain aligned.

Mandatory context:
- Read docs/reference/20_programs/controller-overhaul-pack-2026-04-04/shared-context.md first.

Primary scope:
- docs/reference/60_code-map/modules/ touched module notes
- docs/simulator-usage/control-modeling.md if contracts changed
- src/robot_grasp/robotics/control/ files changed during earlier batches
- src/tests files touched by earlier batches

Rules:
1. Explicitly label intentional behavior changes in the summary.
2. Include impact and risk notes for low-force contact behavior changes.
3. Keep documentation updates concise and contract-focused.
4. If architecture-level boundaries changed, regenerate code-map artifacts.
5. Do not leave pending TODO behavior decisions undocumented.

Implementation checklist:
1. Run full focused controller/runtime validation set.
2. Update module notes/docs only where behavior contracts changed.
3. Regenerate code-map notes if architectural boundaries moved.
4. Produce final report with what changed, why, and residual risks.
5. Include suggested follow-up tasks with priority labels.

Validation commands:
- python -m pytest src/tests/test_mpc_controller.py src/tests/test_pid_controller.py src/tests/test_controller_lifecycle_mpc_horizon_refresh.py src/tests/test_runtime_sample_queue.py -q
- python -m pytest src/tests/test_shared_state_controller_io.py src/tests/test_dashboard_helpers.py src/tests/test_dashboard_mixin_characterization.py -q
- python -m pytest src/tests -q

Optional architecture command when needed:
- bash src/scripts/generate_obsidian_map.sh

Exit criteria:
1. Focused tests are green and reported.
2. Behavior changes are explicitly documented.
3. Docs and module intent notes are updated where required.
4. Final handoff report is complete and actionable.
