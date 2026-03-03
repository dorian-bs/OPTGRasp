# Docs Maintenance

**Navigation:** [Project README](../README.md) · [Quickstart](quickstart.md) · [Architecture](architecture.md) · [Controllers](controllers.md) · [Configuration](configuration.md) · [New Robot Onboarding](new_robot_onboarding.md) · [Docs Maintenance](docs_maintenance.md)

## Documentation Contract

This docs set is modular by design. Keep each file focused:

- `quickstart.md`: install, run commands, quality gates
- `architecture.md`: runtime/module ownership
- `controllers.md`: PID/MPC behavior and controller knobs
- `configuration.md`: scenarios, profiles, schema, XML overrides
- `new_robot_onboarding.md`: first-load defaults and profile onboarding flow
- `llm_handoff.md`: cross-window AI handoff, triage shortcuts, validation defaults

## Editing Rules

1. Update only affected topic files
2. Avoid duplicate explanations across files
3. Keep commands copy-pasteable from repository root
4. Prefer behavior statements verified from source code
5. Keep section names stable to reduce link churn

## Required Updates by Change Type

### Command or script changed

- Update `quickstart.md`

### Runtime flow/module ownership changed

- Update `architecture.md`

### Controller logic or knobs changed

- Update `controllers.md`
- If persisted fields changed, update `configuration.md`

### Scenario/profile/schema/XML override changed

- Update `configuration.md`

### New robot defaulting/onboarding changed

- Update `new_robot_onboarding.md`

### AI handoff or workflow contract changed

- Update `llm_handoff.md`

## Minimal Review Checklist

Before merging doc updates:

- Links between docs files resolve
- Commands are valid for current repo layout
- New persisted fields are documented
- No stale references to removed modules/scripts
- Source paths match current tree (`src/opt_grasp/ui/ui_manager.py`, `src/opt_grasp/ui/runtime/physics_thread.py`)

## Optional Structure Growth

If docs become large, add subfolders:

- `docs/runtime/`
- `docs/control/`
- `docs/config/`

Do not add a second docs landing page; keep the root `README.md` as the primary entrypoint and link topic docs directly.