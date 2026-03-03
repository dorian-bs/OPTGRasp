# OPT Documentation

**Navigation:** [Index](README.md) · [Quickstart](quickstart.md) · [Architecture](architecture.md) · [Controllers](controllers.md) · [Configuration](configuration.md) · [New Robot Onboarding](new_robot_onboarding.md) · [LLM Handoff](llm_handoff.md) · [Docs Maintenance](docs_maintenance.md)

This folder is the canonical documentation entry point.

## Start Here

- Setup and day-to-day commands: [Quickstart](quickstart.md)
- Runtime design and module map: [Architecture](architecture.md)
- PID/MPC behavior and tuning knobs: [Controllers](controllers.md)
- Scenarios, profiles, persistence, and XML overrides: [Configuration](configuration.md)
- Onboard unseen robot XMLs quickly: [New Robot Onboarding](new_robot_onboarding.md)
- AI window handoff + rapid triage checklist: [LLM Handoff](llm_handoff.md)
- Morphology-sensor co-design delivery plan: [Roadmap](roadmap.md)
- Documentation update rules: [Docs Maintenance](docs_maintenance.md)

## Documentation Scope

Use this docs set to:

- Running and validating the project locally
- Understand runtime/control behavior
- Extending scenarios, robot profiles, and controllers
- Updating persisted config contracts safely

Recent structural update:

- Interactive runtime internals were modularized in `interactive/runtime/physics_thread.py` and `interactive/ui/manager.py`; see [Architecture](architecture.md) for helper-level ownership.

## Update Checklist

When code changes, update only affected topic files:

1. Command or script changes -> `quickstart.md`
2. Runtime flow or module ownership changes -> `architecture.md`
3. Controller logic or knob changes -> `controllers.md`
4. Profile schema, scenarios, or XML override changes -> `configuration.md`
5. New robot onboarding flow or defaults -> `new_robot_onboarding.md`
6. AI handoff contract/triage or validation defaults changes -> `llm_handoff.md`
7. Documentation process/convention changes -> `docs_maintenance.md`

Keep this index short and link-driven.