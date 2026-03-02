# OPT Documentation

This folder is the canonical documentation entrypoint for the project.

## Start Here

- Setup and day-to-day commands: [Quickstart](quickstart.md)
- Runtime design and code map: [Architecture](architecture.md)
- PID/MPC behavior and tuning knobs: [Controllers](controllers.md)
- Scenarios, profiles, persistence, XML overrides: [Configuration](configuration.md)
- How to keep docs maintainable as code evolves: [Docs Maintenance](docs_maintenance.md)

## Documentation Scope

Use this docs set for:

- Running and validating the project locally
- Understanding runtime/control behavior
- Extending scenarios, robot profiles, and controllers
- Updating persisted config contracts safely

## Update Checklist

When code changes, update only the affected topic files:

1. Command or script changes -> `quickstart.md`
2. Runtime flow or module ownership changes -> `architecture.md`
3. Controller logic or knobs changes -> `controllers.md`
4. Profile schema, scenarios, XML overrides -> `configuration.md`
5. Documentation process/conventions -> `docs_maintenance.md`

Keep this index short and link-driven.