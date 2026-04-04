---
type: review
status: active
updated: 2026-04-04
tags: [llm, workflow, audit, governance, toolkit]
---

# Agentic Pipeline Audit (2026-04-04)

## Scope

Audit the complete OPT LLM agentic pipeline across:

- `.github` governance assets (agents, prompts, instructions, hooks, workflows)
- workflow mirror notes in `docs/reference/40_llm-workflow`
- contract tests in `src/tests/test_agentic_markdown_governance_contract.py`
- historical demand signals from code-map hotspots, git churn, test churn, and repository memory index themes

## Evidence Used

### 1. Code-map hotspots (generated index)

Highest hotspot modules are concentrated in runtime, UI mixins, control, sensing integration, and optimization orchestration. Top entries include:

- `robot_grasp.ui.runtime.physics.thread`
- `robot_grasp.ui.dashboard.interaction.controls`
- `robot_grasp.ui.dashboard.manager`
- `robot_grasp.ui.runtime.physics.mixins.env`
- `robot_grasp.optimization.headless_runner`
- `robot_grasp.robotics.control.mpc`
- `robot_grasp.robotics.control.pid`

### 2. Historical git churn (coarse path aggregation)

Observed top edit density from git history:

1. `src/robot_grasp/ui`
2. `src/robot_grasp/robotics`
3. `docs/reference/60_code-map`
4. `src/robot_grasp/config`
5. `src/robot_grasp/optimization`

This confirms persistent pressure in runtime UI wiring, control/sensing internals, and contract docs.

### 3. Historical test churn

Most frequently touched tests are concentrated in XML/config loading, sensing, runtime mapping, and shared-state:

- `src/tests/test_xml_builder.py`
- `src/tests/test_sensor_presets.py`
- `src/tests/test_sensor_physics_models.py`
- `src/tests/test_physics_thread_gripper_mapping.py`
- `src/tests/test_pinch_task_xml_paths.py`
- `src/tests/test_shared_state_controller_io.py`
- `src/tests/test_optimization_runtime_speed_scale.py`

### 4. Repository memory index themes

Persistent repository-memory entries repeatedly reference:

- runtime scheduler and profiling
- controller fallback/cadence guards (MPC/PID)
- sensor canonicalization, saturation, and noise contracts
- UI shared-state and dashboard strict-mode fixes
- defaults/persistence schema stabilization
- optimization scale normalization and sampling behavior

## Severity-Ordered Findings

## High

1. Specialist coverage gap:
   - Existing active agents covered only general development and Python documentation overhaul.
   - High-churn subsystem ownership (runtime/control, sensing, UI/shared-state, optimization, governance) lacked first-class specialized agents.

2. Prompt drift and stale planning surface:
   - Legacy sensor/controller overhaul prompt remained draft-heavy and path-misaligned with active module structure.
   - Prompt campaign architecture did not map cleanly to recurring subsystem operations.

3. Hook linkage gap:
   - Governance checks validated metadata and index presence, but did not validate prompt->agent resolution, campaign-folder alignment, or agent default skill/prompt references.

## Medium

1. Missing reusable skill layer:
   - Common high-signal workflows (intent resolution, test routing, realism-risk triage, registry sync) were repeated in prose rather than captured as reusable skill contracts.

2. Python gate routing narrowness:
   - Post-tool Python gate primarily routed control/UI tests and missed direct routing for sensing and optimization-heavy changes.

## Low

1. Workflow mirror incompleteness:
   - `docs/reference/40_llm-workflow/agentic-assets-registry.md` mirrored only a subset of active `.github` surfaces.

## Audit Conclusion

The pipeline had a good governance foundation but lacked domain-specialized execution units and linkage-aware enforcement. This caused a mismatch between actual development pressure and available agentic tooling.

The redesign implemented on 2026-04-04 introduces:

- specialist agents aligned to historical hotspot domains
- a reusable skill library for deterministic execution patterns
- campaign-structured prompts per specialist role
- stronger hook and test enforcement for cross-asset linkage integrity
- synchronized source and mirror registries
