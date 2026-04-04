---
type: prompt-pack
status: active
updated: 2026-04-02
tags: [llm, codex, refactor, compact-profile]
---

# Compact Profile Wave Prompts

This is the canonical prompt source for waves A-E.
Behavior simplification is allowed and expected when it reduces complexity.

## Global Prompt Header

Use this header before any wave section:

"You are implementing one wave of the compact-profile refactor. Prefer deletion over abstraction, keep only safety-critical invariants, and make strong simplification decisions. If a change requires a major behavior-contract shift, stop and ask for user approval with 2-3 options."

## Wave A - Redundancy Removal

Scope:

- `src/robot_grasp/ui/dashboard/helpers/normalization.py`
- `src/robot_grasp/ui/dashboard/interaction/controls.py`
- `src/robot_grasp/ui/dashboard/analysis/optimization.py`
- `src/robot_grasp/robotics/sensing/tip_xml_library.py`
- `src/robot_grasp/ui/runtime/physics/mixins/actuation.py`

Rules:

1. Inline trivial wrappers instead of creating abstractions.
2. Keep one clamp pathway per value type in dashboard flows.
3. Remove helpers with low reuse that hide control flow.

Output:

- Removed functions and callsite migrations.
- Before/after function and branch counts.

Verification:

- Focused normalization and optimization mapping tests.

## Wave B - Compatibility Purge

Scope:

- `src/robot_grasp/ui/runtime/shared/defaults.py`
- `src/robot_grasp/robotics/sensing/defaults.py`
- `src/robot_grasp/config/scenarios/catalog.py`
- `src/robot_grasp/ui/runtime/shared/state.py`

Rules:

1. Remove alias maps and legacy compatibility bridges.
2. Enforce strict canonical values.
3. Reject invalid legacy values explicitly.

Output:

- Removed compatibility behaviors.
- New strict input rules.
- Updated strict-value callsites.

Verification:

- Scenario and sensor default strict-mode tests.

## Wave C - Schema Narrowing

Scope:

- `src/robot_grasp/ui/dashboard/analysis/persistence.py`
- `src/robot_grasp/ui/dashboard/helpers/persistence_payloads.py`
- `src/robot_grasp/ui/dashboard/analysis/optimization.py`
- `src/robot_grasp/ui/runtime/shared/state.py`

Rules:

1. Keep one canonical schema for recipes and optimization preferences.
2. Remove legacy payload-shape parsing branches.
3. Fail fast on invalid schema.

Output:

- Final schema summary.
- Removed legacy fields.
- Migration note when needed.

Verification:

- Persistence-focused strict-schema tests and round-trip checks.

## Wave D - Orchestration Compaction

Scope:

- `src/robot_grasp/ui/runtime/physics/thread.py`
- `src/robot_grasp/ui/runtime/physics/mixins/env.py`
- `src/robot_grasp/optimization/headless_runner.py`
- `src/robot_grasp/ui/dashboard/manager.py`

Rules:

1. Reduce orchestration branch count and method size.
2. Remove low-value toggles and legacy paths.
3. Keep thread, lock, and event invariants.

Output:

- Before/after LOC and function lengths.
- Removed branches/toggles.
- Intentional feature loss report.

Verification:

- Runtime smoke tests + thread/control safety tests.

## Wave E - Test Reset

Scope:

- `src/tests/test_scenario_registry.py`
- `src/tests/test_sensor_presets.py`
- `src/tests/test_sensor_physics_models.py`
- `src/tests/test_shared_state_controller_io.py`
- `src/tests/test_dashboard_helpers.py`
- `src/tests/test_dashboard_mixin_characterization.py`

Rules:

1. Delete tests that only retain legacy compatibility behavior.
2. Replace matrix-heavy tests with compact parametrized tests.
3. Keep or strengthen safety-critical tests.

Output:

- Deleted tests with reason.
- Rewritten tests and new assertions.
- Net test count/LOC reduction.

Verification:

- Focused tests per edited module plus full suite.