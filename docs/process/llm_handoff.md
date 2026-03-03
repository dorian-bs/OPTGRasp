# LLM Handoff

**Navigation:** [Project README](../../README.md) · [Quickstart](../getting-started/quickstart.md) · [Architecture](../runtime/architecture.md) · [Controllers](../control/controllers.md) · [Configuration](../configuration/configuration.md) · [New Robot Onboarding](../configuration/new_robot_onboarding.md)

This file is the lightweight handoff contract for AI-assisted edits across sessions/windows.

## Handoff Template

Use this format when passing work to another window/agent:

- Scope changed: files/modules touched
- Behavior changed: runtime/UI/config impact
- Validation run: commands + result
- Open risks: known caveats or follow-ups

## Minimum Validation by Area

- Runtime/UI edits:
  - `bash src/scripts/check_sanity.sh`
  - `python -m pytest src/tests/test_physics_thread_gripper_mapping.py src/tests/test_shared_state_controller_io.py`
- Configuration/profile schema edits:
  - `python -m pytest src/tests/test_robot_profile_defaults.py src/tests/test_shared_state_controller_io.py`

## Notes

- Keep changes surgical and source-of-truth aligned.
- If persistence keys change, update both docs and backward-compatibility behavior in `SharedState`.
- Prefer explicit file paths in handoffs to avoid ambiguity.
