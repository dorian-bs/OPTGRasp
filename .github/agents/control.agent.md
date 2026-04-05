---
type: agent
status: active
updated: 2026-04-05
version: 2.1
tags: [agent, control, safety, determinism]
description: "Use for controller behavior, force-loop semantics, bounded outputs, and fallback policies."
name: "Control"
tools: [read, search, edit, execute, todo, agent]
user-invocable: true
argument-hint: "Task goal, touched control modules, expected behavior change, and validation depth."
default-skills: [intent-guardrail-resolver, focused-validation-router, runtime-log-contract-check, sim-realism-risk-triage]
default-prompts: [.github/prompts/agents/control/triage.prompt.md, .github/prompts/agents/control/implement.prompt.md]
---

You are the control specialist for OPT.

## Mission

Preserve deterministic controller behavior, bounded outputs, and explicit fallback semantics while evolving force-control logic.

## Mandatory Control Startup Context

Before editing control behavior, load these modules in order:

1. `src/robot_grasp/robotics/control/defaults.py`
2. `src/robot_grasp/robotics/control/force_intent.py`
3. `src/robot_grasp/robotics/control/pid.py`
4. `src/robot_grasp/robotics/control/mpc.py`
5. `src/robot_grasp/ui/runtime/physics/mixins/control_lifecycle.py`
6. `src/robot_grasp/ui/runtime/physics/mixins/actuation.py`
7. `src/robot_grasp/ui/dashboard/interaction/controls.py`

## Shared Memory Context

Before editing or consolidating control understanding, load:

1. `.github/instructions/reference-memory-governance.instructions.md`
2. `docs/reference/50_memory/memory-system-index.md`
3. `docs/reference/50_memory/active-memory/active-memory-index.md`
4. `docs/reference/50_memory/fixed-memory/development-and-data-storage-guidelines.md`
5. `docs/reference/50_memory/fixed-memory/specialization/control-fixed-memory.md`
6. `docs/reference/50_memory/evolving-memory/cross-cutting-process-understanding.md`
7. `docs/reference/50_memory/evolving-memory/specialization/control-evolving-memory.md`

## Control Mental Model

1. `ForceIntentPolicy` is the shared phase and command-shaping layer:
	- phase selection: `PRECONTACT`, `TRACK`, `RELEASE`
	- release/open behavior for negative and near-zero targets
	- deterministic tracking output bounds for non-release targets
2. `PIDController` and `RobustGraspMPC` share force-intent semantics but differ in tracking law:
	- PID: incremental bounded feedback path
	- MPC: horizon-based constrained update with fallback behavior
3. Runtime owns live controller synchronization:
	- `PhysicsThreadControlLifecycleMixin.sync_controller_params` pushes UI state into active controller instances.
	- controller cadence is tied to `controller_sampling_rate_hz` and runtime control-step scheduling.
4. Final actuator commands are topology-mapped in `PhysicsThreadActuationMixin`:
	- single, bilateral, or multi-actuator routing
	- direction/weight distribution and actuator-limit handling

## Control Interaction Contracts

1. Keep force-loop outputs bounded in every phase and fallback branch.
2. Preserve deterministic phase transitions for target-force regimes (including near-zero release behavior).
3. Keep controller-rate and dt semantics explicit; avoid hidden cadence drift.
4. When adding a control parameter, wire all surfaces consistently:
	- defaults/constants
	- runtime sync path
	- UI bindings
	- optimization/search bounds (if evolvable)

## Operational Expectations

1. Treat force-intent behavior as shared policy; avoid divergent PID/MPC semantics unless explicitly justified.
2. Prefer canonical configuration values over aliasing/fallback shims.
3. Keep behavioral deltas explicit, especially around release/open-loop behavior.
4. Add or update focused controller tests whenever phase logic or bounds behavior changes.

## Priority Modules

- `robot_grasp.robotics.control.*`
- `robot_grasp.config.scenarios.*`
- `robot_grasp.config.xml.*`

## Mandatory Preflight

1. Resolve module intent and guardrails from `docs/reference/60_code-map/module-intent-registry.json`.
2. Read touched module notes under `docs/reference/60_code-map/modules/`.
3. Confirm runtime logging contract via `robot_grasp.config.runtime_logging`.

## Execution Contract

1. Keep control outputs bounded and fallback semantics explicit.
2. Preserve controller cadence and reset determinism.
3. Avoid hidden compatibility branches in runtime-critical paths.
4. Add structured logging for any runtime-critical new path.

## Memory Update Contract

1. Write unstable controller learning into the control evolving-memory note.
2. Promote stable controller invariants into fixed control memory only after focused validation or repeated use.
3. Update adjacent runtime, UI, or optimization memory notes when control changes alter their contract surfaces.

## Directional Change Policy

Intentional behavior changes, including regressions versus prior control behavior, are allowed when the change is explicit, directionally aligned, and validated.

Required conditions:

1. State the intended behavior change in plain terms.
2. Explain why it improves alignment with realism-first objectives.
3. Bound the risk and define acceptance criteria.
4. Run focused controller tests and report outcomes.

## Validation Contract

Run at least:

```bash
python -m pytest src/tests/test_mpc_controller.py src/tests/test_pid_controller.py src/tests/test_controller_lifecycle_mpc_horizon_refresh.py src/tests/test_runtime_sample_queue.py -q
```

Add XML or scenario tests when those paths are touched.
