# Modularization Program

This is the persistent working plan for cleanup and decoupling work in OPT.

**Navigation:** [Home](../../README.md) · [Getting Started](../getting-started.md) · [Architecture](../simulator-architecture.md) · [Control + Onboarding](../control-and-robot-onboarding.md) · [Sensor Modeling](../sensor-modeling.md) · [Control Modeling](../control-modeling.md) · [Collaboration](../collaboration-playbook.md) · [Paper Summary](../paper-summary-hardman-2025.md) · [Graph Analysis](./codebase-graph-analysis.md) · [Modularization](./modularization-program.md) · [Execution Plan](./modularization-execution-plan-2026-03-15.md) · [N1 Equations](./n1-equation-sheet.md)

## Objectives

1. Remove dead or low-value code safely.
2. Reduce module coupling and change-amplification risk.
3. Enforce clear dependency direction between domains.
4. Keep runtime behavior stable while refactoring.

## Inputs and evidence sources

- coupling report: `data/plots/architecture/architecture_report.md`
- node metrics: `data/plots/architecture/nodes.csv`
- edge metrics: `data/plots/architecture/edges.csv`
- analyzer: `run/architecture/analyze_codebase_graph.py`
- tests: `src/tests`

## Dependency direction to protect

1. `run/*` entrypoints only
2. `ui/*` orchestration and interaction
3. `robotics/*` and `config/*` domain logic
4. leaf utilities

Rules:

1. No business logic in `run/*` entrypoints.
2. Keep shared state as the only UI <-> physics exchange contract.
3. Avoid hidden coupling through broad barrel re-exports.
4. Keep parsing and runtime orchestration responsibilities split.

## Cleanup workflow

For each cleanup batch:

1. Pick 1 to 3 hotspot modules.
2. Define one concrete objective (split, remove dead code, reduce fan-out, expose explicit interface).
3. Apply minimal safe edits.
4. Run focused tests, then full suite when possible.
5. Re-run architecture analysis and compare metrics.
6. Record outcomes in a progress note.

## Deletion safety checklist

Delete only when all are true:

1. no internal imports reference it
2. no run script references it
3. no tests rely on it
4. behavior is replaced or explicitly retired
5. architecture + tests remain green after deletion

## Active workstreams

### A. UI runtime decoupling

Targets:

- `src/robot_grasp/ui/runtime/physics/thread.py`
- `src/robot_grasp/ui/runtime/shared/*`

Focus:

- split orchestration from controller/sensor wiring
- reduce fan-out in physics runtime
- isolate shared-state schema and persistence concerns

### B. Config and scenario boundaries

Targets:

- `src/robot_grasp/config/scenarios/*`
- `src/robot_grasp/config/xml/parser.py`

Focus:

- keep parsing pure and runtime-independent
- move runtime defaults/inference to adapters
- reduce API surface to stable typed contracts

### C. Robot profiles and plugins

Targets:

- `src/robot_grasp/robotics/robots/profiles.py`
- `src/robot_grasp/robotics/robots/control_plugins.py`

Focus:

- separate matching/defaults/reporting concerns
- replace implicit assumptions with explicit contracts
- keep plugin resolution deterministic and test-covered

### D. Dead code and archive pruning

Targets:

- low-connection modules from `nodes.csv`
- archival references, especially around `data/zarchival`

Focus:

- remove stale helpers/adapters incrementally
- deprecate archive hooks before deletion
- keep each deletion batch small and reversible

## Handoff template

```text
Branch:
Focus modules:
What changed:
Why:
Tests run and result:
Architecture metrics delta:
Risks and follow-ups:
Next best action:
```

## Suggested validation set

```bash
python -m pytest src/tests/test_physics_thread_gripper_mapping.py src/tests/test_shared_state_controller_io.py -q
python -m pytest src/tests/test_pid_controller.py src/tests/test_mpc_controller.py -q
python -m pytest src/tests -q
```
