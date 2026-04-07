---
type: prompt
status: active
updated: 2026-04-07
tags: [prompt, documentation, control, robots, docstrings, type-annotations]
decision: 1B
---

# Prompt 1B — Control + Robots Annotations

## Prompt Text

You are executing documentation overhaul batch 1B.

Prerequisite: None (Phase 1 — can run immediately).

Objective:
- Bring all 14 files in `robotics/control/` and `robotics/robots/` to full documentation compliance.
- Add missing return type annotations to public methods.
- Ensure no "Execute X" placeholder docstrings remain.

Mandatory context:
- Read `docs/prompt-packs/documentation-overhaul-2026-04-07/shared-context.md` first.
- Read `CLAUDE.md` fully.
- Read `docs/control.md` for domain context.

Primary scope:
- `src/robot_grasp/robotics/__init__.py` (VERIFY — likely compliant)
- `src/robot_grasp/robotics/control/__init__.py` (VERIFY)
- `src/robot_grasp/robotics/control/base.py` (VERIFY — already excellent)
- `src/robot_grasp/robotics/control/defaults.py` (VERIFY — likely compliant)
- `src/robot_grasp/robotics/control/force_intent.py` (MODIFY — add return types to 6+ public methods)
- `src/robot_grasp/robotics/control/mpc.py` (MODIFY — add docstrings and return types to private helpers)
- `src/robot_grasp/robotics/control/pid.py` (VERIFY — likely compliant)
- `src/robot_grasp/robotics/control/inference/__init__.py` (VERIFY)
- `src/robot_grasp/robotics/control/inference/actuator_limits.py` (MINOR MODIFY — add docstrings to `_parse_ctrlrange` and `_score_match`)
- `src/robot_grasp/robotics/control/inference/actuator_controls.py` (MINOR MODIFY — add docstrings to private helpers)
- `src/robot_grasp/robotics/control/inference/topology.py` (MINOR MODIFY — add docstrings to ~8 private functions)
- `src/robot_grasp/robotics/robots/__init__.py` (VERIFY)
- `src/robot_grasp/robotics/robots/control_plugins.py` (VERIFY — likely compliant)
- `src/robot_grasp/robotics/robots/profiles.py` (VERIFY — already excellent)

## Detailed Task List

### control/force_intent.py
This file has good docstrings on most public methods but is missing explicit return
type annotations on several:
1. Add return type to `is_release_target` (returns `bool`).
2. Add return type to `select_phase` (returns `ForceControlPhase`).
3. Add return type to `precontact_command` (returns `tuple[float, bool]`).
4. Add return type to `release_open_ratio` (returns `float`).
5. Add return type to `release_command` (returns `tuple[float, bool]`).
6. Add return type to `open_loop_direct_command` (returns `tuple[float, bool]`).
7. Add return type to `_coerce_config_value` and `_coerce_release_contact_state`.
8. Ensure `sync_from_source` and `sync_config_from` have `-> None`.

### control/mpc.py
1. Add docstrings to `_apply_open_loop_phase`, `_handle_precontact_phase`, `_handle_release_phase`, `_set_release_observer_state` — each needs a one-line summary.
2. Add return type annotations to these private helpers.
3. Verify all other methods have return types.

### control/inference/topology.py
1. Add brief docstrings to the 8 private helper functions: `_actuator_name`, `_name_rank`, `_default_side_signs`, and others.
2. These are small single-purpose helpers, so one-line docstrings suffice.

### De-boilerplate module docstring invariants
Several files in `control/` share identical invariant text. Make each file's invariants
specific. For example:
- `force_intent.py`: focus on phase transition safety and bounds enforcement.
- `mpc.py`: focus on solver rebuild triggers and warm-start validity.
- `pid.py`: focus on anti-windup and low-pass filter tuning.

## Validation

```bash
python -m pytest src/tests/test_mpc_controller.py src/tests/test_pid_controller.py src/tests/test_controller_lifecycle_mpc_horizon_refresh.py -q
```

## Deliverables

1. 14 files with full docstring and type annotation compliance.
2. All shared boilerplate invariant text replaced with file-specific content.
3. Zero placeholder docstrings.

## Checkpoint Summary Format

Report: files modified, placeholders replaced, type annotations added, module docstrings
refreshed, test results, bugs noticed (do not fix), deviations from plan.
