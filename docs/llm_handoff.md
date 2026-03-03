# LLM Handoff Playbook

**Navigation:** [Project README](../README.md) · [Docs Index](INDEX.md) · [Quickstart](quickstart.md) · [Architecture](architecture.md) · [Controllers](controllers.md) · [Configuration](configuration.md) · [LLM Handoff](llm_handoff.md) · [Docs Maintenance](docs_maintenance.md)

Purpose: fast context transfer between AI/chat windows and faster issue resolution with minimal rediscovery.

## Current Working Agreements

- Run tests from repo root with `python -m pytest`.
- Pytest discovery is intentionally scoped to `tests/` via `pyproject.toml` (`[tool.pytest.ini_options] testpaths = ["tests"]`).
- Archive/vendor trees under `workspace/` are not part of default quality gates.
- Keep UI and runtime changes surgical in:
  - `src/opt_grasp/ui/ui_manager.py`
  - `src/opt_grasp/ui/runtime/physics_thread.py`

## Critical Runtime Behavior (Do Not Regress)

### Scenario execution contract

- Scripted scenarios (`lift_cycle`, `squeeze_hold`, `grip_pulses`) must execute authored trajectories from `ScenarioPlayer.sample(...)`.
- `manual_hold` is the only scenario where manual/controller overrides drive gripper/lift command composition.
- In `physics_thread.py`, scripted scenarios should not be clobbered by:
  - force-mode gripper neutralization,
  - position-mode XML control reinjection,
  - topology control offsets.

### UI behavior contract

- Plot layout preset has a single source of truth: `Layout Preset` combo (`ui_plot_layout_preset`).
- Redundant preset buttons were removed intentionally.
- Lift slider displays units in UI (`%.4f m`).
- Camera panel bottom spacer directly above action buttons is intentionally removed.

## Fast Triage Map

- Scenario appears ineffective:
  1. Check selected scenario in UI (`ui_scenario_combo`).
  2. Inspect `debug_info["scenario_id"]` in `physics_thread.py` append path.
  3. Verify control path in `run()` around:
     - `action = self.scenario_player.sample(self.sys_time)`
     - conditional manual vs scripted override logic.

- UI control mismatch:
  1. Check DPG tag exists in `ui_manager.py`.
  2. Check `_sync_ui_from_state()` includes tag update.
  3. Check callbacks write to `SharedState` via `_set_var` or dedicated setter.

Note: current code keeps UI callbacks and plotting logic in `ui_manager.py` (single-file orchestration).

- XML actuator mismatch:
  1. Verify `infer_runtime_actuator_controls(...)` output.
  2. Verify `state.xml_control_values` keys match actuator names.
  3. Verify blocked indices logic in `_apply_position_mode_xml_controls`.

## Validation Shortlist

Run from repository root:

```bash
python -m pytest
python -m py_compile src/opt_grasp/ui/runtime/physics_thread.py src/opt_grasp/ui/ui_manager.py
```

If only scenario/runtime touched, minimum gate:

```bash
python -m pytest tests/test_shared_state_controller_io.py tests/test_robot_profile_defaults.py
```

## Handoff Template (Copy/Paste)

```text
Summary of change:
- <what changed>

Files touched:
- <path>
- <path>

Behavioral impact:
- <runtime/UI effect>

Validation run:
- <command>
- <result>

Open risks / follow-ups:
- <risk 1>
- <next step>
```

## Editing Rules for Future Windows

- Prefer fixing root cause over UI-only patching.
- Keep persisted schema changes explicit and documented in `docs/configuration.md`.
- Do not expand pytest scope to `workspace/` unless explicitly requested.
- After changing runtime flow, run at least targeted tests and one syntax check.
