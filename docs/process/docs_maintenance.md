# Docs Maintenance

**Navigation:** [Project README](../README.md) · [Quickstart](../getting-started/quickstart.md) · [Architecture](../runtime/architecture.md) · [Controllers](../control/controllers.md) · [Configuration](../configuration/configuration.md) · [New Robot Onboarding](../configuration/new_robot_onboarding.md) · [LLM Handoff](llm_handoff.md) · [Roadmap](roadmap.md)

## Documentation Contract

This docs set is modular by design. Keep each file focused:

- `docs/getting-started/quickstart.md`: install, run commands, quality gates
- `docs/runtime/architecture.md`: runtime/module ownership
- `docs/control/controllers.md`: PID/MPC behavior and controller knobs
- `docs/configuration/configuration.md`: scenarios, profiles, schema, XML overrides
- `docs/configuration/new_robot_onboarding.md`: first-load defaults and profile onboarding flow
- `docs/process/llm_handoff.md`: cross-window AI handoff, triage shortcuts, validation defaults
- `docs/process/roadmap.md`: long-range implementation planning

## Editing Rules

1. Update only affected topic files
2. Avoid duplicate explanations across files
3. Keep commands copy-pasteable from repository root
4. Prefer behavior statements verified from source code
5. Keep section names stable to reduce link churn

## Required Updates by Change Type

### Command or script changed

- Update `docs/getting-started/quickstart.md`

### Runtime flow/module ownership changed

- Update `docs/runtime/architecture.md`

### Controller logic or knobs changed

- Update `docs/control/controllers.md`
- If persisted fields changed, update `docs/configuration/configuration.md`

### Scenario/profile/schema/XML override changed

- Update `docs/configuration/configuration.md`

### New robot defaulting/onboarding changed

- Update `docs/configuration/new_robot_onboarding.md`

### AI handoff or workflow contract changed

- Update `docs/process/llm_handoff.md`

## Minimal Review Checklist

Before merging doc updates:

- Links between docs files resolve
- Commands are valid for current repo layout
- New persisted fields are documented
- No stale references to removed modules/scripts
- Source paths match current tree (`src/robot_grasp/ui/ui_manager.py`, `src/robot_grasp/ui/runtime/physics_thread.py`)

## Optional Structure Growth

Current structure is already split by topic. Keep this separation and avoid moving files back to a flat layout.