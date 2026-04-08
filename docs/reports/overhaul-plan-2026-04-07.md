---
type: report
status: active
updated: 2026-04-07
tags: [overhaul, plan, report]
---

# OPT Codebase Overhaul Plan

**Date:** 2026-04-07
**Scope:** Complete project evolution — structural + behavioral + capability
**Branch:** alphaVersion
**Method:** Full audit of all 116 source files, 41 test files, 10 docs, and agentic infrastructure

---

## Executive Summary

The OPT project is architecturally mature but has reached a plateau. The existing architecture-refactor prompt pack (12 prompts) addresses structural debt. This overhaul plan goes further — it defines **4 phases** with **28 prompt packs** that evolve the codebase from a well-organized tactile grasp simulator into a production-grade sim-to-real transfer platform.

**Phase 1:** Structural Foundation (existing 12 prompts, refined)
**Phase 2:** Behavioral Evolution (9 new prompt packs — new capabilities)
**Phase 3:** Robustness & Quality (4 new prompt packs — hardening)
**Phase 4:** Platform Maturity (3 new prompt packs — ecosystem readiness)

---

## Current State Assessment

### Strengths
- Clean dual-thread architecture (UIManager <-> SharedState <-> PhysicsThread)
- 437 tests with 50 self-enforcing governance tests
- Zero `print()` in source — structured logging enforced
- Sophisticated contact pre-filtering and sensor pipeline
- Well-tested CMA-ES optimization with event-driven evaluation
- 6 domain agents with bidirectional hand-off protocols

### Critical Bottlenecks
| ID | Issue | Lines | Impact |
|----|-------|------:|--------|
| C1 | UIOptimizationMixin: engine + UI in one file | 4,598 | Cannot optimize without DearPyGui |
| C2 | SharedState: state + persistence + eval lifecycle | 1,814 | Undeclared cross-thread contract |
| C3 | PinchTaskEnv: loading + contact + sensors + obs | 1,071 | Contact analysis untestable |
| C4 | Config <-> Robotics dependency cycle | — | Config is not a clean foundation |
| C5 | No formal Controller Protocol | — | Duck-typed, hasattr-checked |
| C6 | P1 sensor family = IdealSensor alias | — | Placeholder, no distinct physics |
| C7 | No multi-channel N1 aggregation in model class | — | Documented but unimplemented |
| C8 | Temperature context defined but unused | — | Dead feature path |
| C9 | 4 pre-existing optimization fitness test failures | — | Polling path telemetry sync broken |
| C10 | No early stopping / convergence detection in CMA-ES | — | Runs full generation count always |

### Capability Gaps
1. No tangential/friction force tracking (normal-only)
2. No velocity/acceleration observation extraction
3. No multi-objective optimization (single scalar fitness)
4. No cross-validation against held-out scenarios
5. No dynamic recalibration infrastructure
6. No file-based scenario definitions
7. No formal JSON schema validation for persistence
8. No type checking infrastructure (mypy/pyright)
9. No A2 inverse model (trivial `_last_force_n` return)
10. Hardcoded 5D channel assumption in all scenarios

---

## Phase 1 — Structural Foundation

> Execute the existing architecture-refactor prompt pack (12 prompts) with the refinements below.
> This phase resolves all C1-C5 structural debt items.

### Pack 1.0: Architecture Refactor (existing, 12 prompts)

The existing prompt pack at `.github/prompts/architecture-refactor.prompt.md` is well-designed. Execute as-is with these refinements:

**Refinement for Prompt 1 (Config-Robotics Cycle):**
- Also move `infer_model_actuator_controls` to `robotics/control/inference/actuator_controls.py`
- Add silent-failure logging to `parse_xml_root` (use `log_event` with level=DEBUG)

**Refinement for Prompt 2 (Extract Optimization Engine):**
- The extracted `OptimizationEngine` should expose a `should_stop()` hook for Phase 2 convergence detection
- Include the `_ParallelBatchWorkerSession` in the extraction

**Refinement for Prompt 9 (Test Consolidation):**
- Also fix the 4 known failures in `test_optimization_fitness_components.py` — the root cause is the polling evaluator's `optimization_debug_update_seq` / `optimization_debug_update_event` mechanism not being simulated by `_FitnessDummy`

**Refinement for Prompt 12 (Docs Update):**
- Add the undocumented `docs/llm-workflow.md` and `docs/paper-hardman-2025.md` to CLAUDE.md Key Paths table
- Update `docs/testing.md` to include the 11 undocumented test files
- Fix stale reference: `test_optimization_parallel_workers.py` → `test_optimization_parallel_worker_runtime.py`
- Reconcile test command cross-references between CLAUDE.md and domain docs

**Execution:** Groups A→B→C→D→E as defined in the existing prompt pack.
**Agent:** AOPT orchestrator with delegation to domain specialists.
**Estimated prompts:** 12
**Validation:** Full suite `python -m pytest src/tests -q` after each group.

---

## Phase 2 — Behavioral Evolution

> New capabilities that take the simulation to the next level.
> Each pack is self-contained with its own agent routing, validation, and rollback.

### Pack 2.1: P1 Sensor Physics — Passive Mechanical Model

**Goal:** Replace the P1=IdealSensor alias with a real passive mechanical sensing model that accounts for material compliance, hysteresis, and frequency-dependent attenuation.

**Agent:** Sensor specialist

**Affected files:**
- `robotics/sensing/models.py` — new `PassiveMechanicalSensor` class
- `robotics/sensing/defaults.py` (or `constants.py` post-Phase 1) — P1 model parameters
- `robotics/sensing/presets.py` — P1 preset generator
- `robotics/sensing/factory.py` — P1 routing update
- `docs/sensing.md` — P1 behavioral contract

**Behavioral specification:**
1. First-order low-pass compliance: `F_sensed = alpha * F_applied + (1-alpha) * F_prev` where alpha derives from material Young's modulus and contact frequency
2. Hysteresis loop: loading/unloading paths differ by a configurable energy-loss fraction
3. Saturation: soft clamp at material-dependent force ceiling
4. Temperature placeholder: Read `context_temperature_c` but apply identity scaling (ready for Phase 2.7)

**Validation:**
```bash
python -m pytest src/tests/test_sensor_physics_models.py src/tests/test_sensor_presets.py src/tests/test_sensor_channel_bounds.py -q
```

**New tests:**
- `test_p1_compliance_attenuates_step_input` — step force → sensed force undershoots
- `test_p1_hysteresis_loop_area_positive` — loading/unloading path encloses non-zero area
- `test_p1_saturation_clips_at_material_ceiling`
- `test_p1_reset_clears_hysteresis_state`

---

### Pack 2.2: Multi-Channel N1 Aggregation

**Goal:** Implement the documented blend/quantile aggregation inside `AnalyticalPneumaticSensor` so the model class matches `docs/n1-equations.md`.

**Agent:** Sensor specialist

**Affected files:**
- `robotics/sensing/models.py` — extend `AnalyticalPneumaticSensor` for multi-channel
- `docs/n1-equations.md` — clarify Q25 notation
- `ui/runtime/physics/mixins/sensor.py` — simplify `_aggregate_tactile_force` (delegate to model)

**Behavioral specification:**
1. 1-channel: direct pass-through (unchanged)
2. 2-channel: `F = w1*F1 + w2*F2` with blend weights from `docs/n1-equations.md`
3. 3+ channel: median of channels, blended with lower quantile (Q25) at weight 0.65

**Validation:**
```bash
python -m pytest src/tests/test_sensor_physics_models.py -q
```

**New tests:**
- `test_n1_two_channel_blend_weights_sum_to_one`
- `test_n1_three_channel_quantile_aggregation_rejects_outlier`
- `test_n1_single_channel_unchanged`

---

### Pack 2.3: Tangential Force and Friction Tracking

**Goal:** Extend the observation pipeline to track tangential forces and friction coefficients alongside normal forces.

**Agent:** Runtime specialist + Sensor specialist

**Affected files:**
- `simulator/contact_analysis.py` (post-Phase 1) — add tangential force aggregation
- `simulator/pinch_task.py` — extend observation dict with `__tangential_forces__`
- `ui/runtime/physics/mixins/sensor.py` — aggregate tangential channels
- `ui/runtime/shared/state.py` — add tangential telemetry fields to snapshot
- `ui/dashboard/analysis/plotting.py` — new tangential force plot series

**Behavioral specification:**
1. For each contact: decompose force into normal and tangential components using contact frame
2. Aggregate tangential force per sensor site using same routing as normal force
3. Compute instantaneous friction coefficient: `mu = |F_tangential| / max(F_normal, epsilon)`
4. Expose as observation: `contact_tangent_force_n`, `contact_friction_estimate`
5. Gate behind `include_tangential_forces` flag (default True for UI, False for optimization)

**Invariant:** No change to normal force computation paths. Tangential tracking is additive-only.

**Validation:**
```bash
python -m pytest src/tests/test_pinch_task_xml_paths.py src/tests/test_contact_prefilter_fast_obs.py src/tests/test_runtime_sample_queue.py -q
```

**New tests:**
- `test_tangential_force_zero_when_no_sliding`
- `test_friction_estimate_bounded_zero_one`
- `test_tangential_gate_disabled_in_optimization`
- `test_tangential_force_sign_consistent_with_normal`

---

### Pack 2.4: Velocity and Acceleration Observations

**Goal:** Extract kinematic state (joint velocities, body accelerations, gripper velocity) from MuJoCo and expose through the observation pipeline.

**Agent:** Runtime specialist

**Affected files:**
- `simulator/pinch_task.py` — add `_get_kinematic_observations()` method
- `ui/runtime/physics/mixins/loop.py` — publish kinematic telemetry
- `ui/runtime/shared/state.py` — kinematic snapshot fields
- `docs/architecture.md` — document kinematic observation path

**Behavioral specification:**
1. Joint velocities: `data.qvel[joint_id]` for each actuated joint
2. Body accelerations: `data.cacc[body_id]` for fingertip bodies
3. Gripper closing velocity: derivative of finger joint positions
4. Object velocity: `data.qvel[free_joint_id]` for grasped object (6-DOF)
5. All gated behind `include_kinematics` flag (default True for UI, False for optimization fast path)

**Validation:**
```bash
python -m pytest src/tests/test_pinch_task_xml_paths.py src/tests/test_physics_thread_gripper_mapping.py -q
```

---

### Pack 2.5: CMA-ES Convergence Detection and Early Stopping

**Goal:** Add convergence-based early termination to the CMA-ES loop, reducing wasted compute on already-converged populations.

**Agent:** Optimization specialist

**Affected files:**
- `optimization/core/engine.py` (post-Phase 1) — convergence detector
- `optimization/core/evolution.py` — covariance condition number tracking
- `docs/optimization.md` — convergence criteria documentation

**Behavioral specification:**
1. Track rolling fitness improvement: `delta_fitness = best_fitness(gen) - best_fitness(gen - window)`
2. Track covariance condition number: `kappa = max(eigenvalues) / min(eigenvalues)`
3. Early stop when ALL of:
   - `abs(delta_fitness) < fitness_tolerance` for `patience` consecutive generations
   - `kappa < max_condition_number` (covariance not degenerate)
   - Minimum `min_generations` have elapsed
4. Defaults: `fitness_tolerance=1e-4`, `patience=5`, `max_condition_number=1e6`, `min_generations=10`
5. Emit `log_event` on early stop with reason and generation count

**Validation:**
```bash
python -m pytest src/tests/test_optimization_runtime_speed_scale.py src/tests/test_optimization_scale_normalization.py -q
```

**New tests:**
- `test_early_stop_triggers_on_flat_fitness`
- `test_early_stop_respects_min_generations`
- `test_early_stop_blocked_by_degenerate_covariance`
- `test_no_early_stop_when_fitness_improving`

---

### Pack 2.6: File-Based Scenario Definitions

**Goal:** Move scenario keyframe data from Python source to JSON files, and add support for user-defined scenarios.

**Agent:** Runtime specialist

**Affected files:**
- `config/scenarios/catalog.py` — JSON loader replacing inline arrays
- `config/paths.py` — `SCENARIO_DATA_DIR`
- `data/scenarios/*.json` — 5 exported scenario files
- `docs/architecture.md` — scenario lifecycle documentation

**Behavioral specification:**
1. Ship 5 canonical scenarios as `data/scenarios/{id}.json`
2. JSON schema: `{"scenario_id", "label", "channels", "keyframes", "force_targets", "default_camera"}`
3. `SCENARIO_REGISTRY` populated at import time from all `.json` files in `SCENARIO_DATA_DIR`
4. User-added JSON files auto-discovered on next import/restart
5. Fallback to `manual_hold` for invalid/missing files (existing behavior preserved)
6. Support variable channel counts per scenario (remove hardcoded 5D assumption)

**Validation:**
```bash
python -m pytest src/tests/test_scenario_registry.py src/tests/test_scenario_force_target_sync.py -q
```

**New tests:**
- `test_json_scenario_round_trip_matches_original`
- `test_custom_scenario_auto_discovered`
- `test_invalid_json_falls_back_to_manual_hold`
- `test_variable_channel_count_scenario`

---

### Pack 2.7: A2 Surrogate Inverse Model

**Goal:** Replace the trivial `_last_force_n` return in `SurrogateSensor.infer_force()` with a learned inverse mapping.

**Agent:** Sensor specialist

**Affected files:**
- `robotics/sensing/models.py` — `SurrogateSensor.infer_force()` implementation
- `robotics/sensing/factory.py` — inverse model artifact loading
- `run/model_validation/train_a2_surrogate.py` — train inverse alongside forward
- `docs/sensing.md` — A2 inverse model documentation

**Behavioral specification:**
1. Load inverse MLP from NPZ artifact (separate `inverse_weights` key)
2. Inverse maps `signal_vector -> force_estimate`
3. Fallback to `_last_force_n` when inverse weights not available (backward compatible)
4. Clamp output to `[0, max_force_n]`
5. Training: add inverse training objective to `train_a2_surrogate.py` with proper train/val split

**Validation:**
```bash
python -m pytest src/tests/test_sensor_physics_models.py -q
```

**New tests:**
- `test_a2_inverse_produces_non_trivial_force`
- `test_a2_inverse_fallback_when_no_weights`
- `test_a2_inverse_output_clamped_to_bounds`
- `test_a2_inverse_consistency_with_forward`

---

### Pack 2.8: Scenario Cross-Validation for Optimization

**Goal:** Split scenario pool into train/validation sets during optimization, reporting generalization fitness alongside training fitness.

**Agent:** Optimization specialist

**Affected files:**
- `optimization/core/engine.py` (post-Phase 1) — validation evaluation loop
- `optimization/core/fitness.py` (post-Phase 1) — validation fitness computation
- `optimization/headless_runner.py` — validation reporting
- `docs/optimization.md` — cross-validation documentation

**Behavioral specification:**
1. Split scenario pool: 80% train, 20% validation (configurable)
2. After each generation: evaluate best candidate on validation scenarios
3. Track validation fitness separately from training fitness
4. Report generalization gap: `gap = abs(train_fitness - val_fitness) / abs(train_fitness)`
5. Emit warning when gap > 0.2 (potential overfitting)
6. Validation always uses event-driven path (no polling path fragility)

**Validation:**
```bash
python -m pytest src/tests/test_optimization_scenario_sampling.py src/tests/test_optimization_fitness_components.py -q
```

**New tests:**
- `test_validation_split_disjoint_from_training`
- `test_generalization_gap_computed_correctly`
- `test_validation_uses_event_driven_path`
- `test_single_scenario_skips_validation`

---

### Pack 2.9: Thread-Safe XML Build Cache

**Goal:** Make the XML build cache thread-safe and add proper LRU eviction.

**Agent:** Runtime specialist

**Affected files:**
- `config/xml/builder.py` — lock-protected `_xml_build_cache` with LRU
- `ui/runtime/physics/mixins/env.py` — cache clear coordination

**Behavioral specification:**
1. Wrap `_xml_build_cache` with `threading.Lock`
2. Replace FIFO eviction with `functools.lru_cache` or `collections.OrderedDict`-based LRU
3. Cache clear coordinated through `clear_xml_cache()` (existing API preserved)
4. Max size remains 4 (configurable)

**Validation:**
```bash
python -m pytest src/tests/test_xml_builder.py -q
```

**New tests:**
- `test_xml_cache_thread_safe_concurrent_access`
- `test_xml_cache_lru_eviction_order`
- `test_xml_cache_clear_removes_all_entries`

---

## Phase 3 — Robustness & Quality

> Hardening for production readiness.

### Pack 3.1: Type Checking Infrastructure

**Goal:** Add mypy/pyright configuration and type annotations to critical paths.

**Agent:** AOPT orchestrator

**Affected files:**
- `pyproject.toml` — mypy config section
- Critical modules: `SharedState`, `PinchTaskEnv`, `ControllerBase`, sensor models, `ForceIntentPolicy`

**Execution:**
1. Add `[tool.mypy]` to `pyproject.toml` with `strict = false` initially
2. Add type stubs for mujoco if needed
3. Annotate the 10 highest-traffic modules (controller base, sensor models, SharedState, physics snapshot, forge intent policy, scenario models, persistence payloads, contact analysis, optimization engine, evolution)
4. Run `mypy src/robot_grasp/ --ignore-missing-imports` and fix errors
5. Add mypy check to CI/governance tests

**Validation:**
```bash
mypy src/robot_grasp/ --ignore-missing-imports
python -m pytest src/tests -q
```

---

### Pack 3.2: JSON Schema Validation for Persistence

**Goal:** Add formal JSON schema validation for all persisted data formats.

**Agent:** UI specialist

**Affected files:**
- `ui/runtime/shared/persistence.py` (post-Phase 1) — schema validation on load
- `data/schemas/*.json` — JSON Schema files for each format
- `docs/architecture.md` — persistence schema documentation

**Behavioral specification:**
1. Define JSON Schema v7 for: controller_profile, sensor_preferences, plot_preferences, optimization_preferences, setup_recipe, optimization_result
2. Validate on load (warn on failure, fallback to defaults — existing behavior)
3. Validate on save (reject invalid payloads with `log_event` error)
4. Schema version field becomes enforced (migration path for v1 → v2)

**Validation:**
```bash
python -m pytest src/tests/test_shared_state_controller_io.py -q
```

---

### Pack 3.3: Integration Test Suite

**Goal:** Add end-to-end tests that exercise the full UIManager-to-PhysicsThread pipeline without DearPyGui.

**Agent:** AOPT orchestrator

**Affected files:**
- `src/tests/test_integration_headless.py` — new
- `src/tests/test_integration_optimization.py` — new

**Behavioral specification:**
1. `test_integration_headless.py`: Load validation XML, create SharedState + PhysicsThread, run 100 steps, verify observations are non-zero, verify controller output is bounded
2. `test_integration_optimization.py`: Run a 2-generation CMA-ES optimization with pop_size=4, verify fitness is finite, verify result JSON is valid
3. Both marked `@pytest.mark.integration` and `@pytest.mark.slow`
4. Both use real MuJoCo physics (require mujoco installed)

**Validation:**
```bash
python -m pytest src/tests/test_integration_headless.py src/tests/test_integration_optimization.py -q
```

---

### Pack 3.4: Environment Variable Path Overrides

**Goal:** Allow data directory paths to be overridden via environment variables for containerized/CI deployments.

**Agent:** Runtime specialist

**Affected files:**
- `config/paths.py` — env var fallbacks for each path constant
- `docs/getting-started.md` — document env vars

**Behavioral specification:**
1. `OPT_DATA_ROOT` overrides `DATA_ROOT_DIR`
2. `OPT_ASSETS_DIR` overrides `ASSETS_DIR`
3. `OPT_PERSISTENCE_DIR` overrides `RUNTIME_PERSISTENCE_DIR`
4. `OPT_RESULTS_DIR` overrides `OPTIMIZATION_RESULTS_DIR`
5. All overrides are optional — default behavior unchanged
6. Remove import-time `mkdir` side effects (replace with `ensure_dirs()` called by entry points)

**Validation:**
```bash
python -m pytest src/tests/ -q
```

---

## Phase 4 — Platform Maturity

> Ecosystem readiness for external users and CI.

### Pack 4.1: pyproject.toml Modernization

**Goal:** Complete the project tooling configuration.

**Agent:** AOPT orchestrator

**Affected files:**
- `pyproject.toml` — ruff, mypy, coverage, markers, optional deps

**Execution:**
1. Add `[tool.ruff]` config with project conventions
2. Add `[tool.coverage]` with target 80% for critical modules
3. Register pytest markers: `slow`, `integration`, `subprocess`, `casadi`
4. Add `[project.optional-dependencies]` groups: `dev`, `test`, `docs`
5. Add CasADi and DearPyGui to documented optional dependencies

---

### Pack 4.2: Layer Constraint Enforcement Test

**Goal:** Automated test that prevents dependency layer violations from recurring.

**Agent:** AOPT orchestrator

**Affected files:**
- `src/tests/test_layer_constraints.py` — new

**Behavioral specification:**
1. `config/` must NOT import from `robotics/`, `simulator/`, `optimization/`, `ui/`
2. `robotics/` must NOT import from `simulator/`, `optimization/`, `ui/`
3. `simulator/` must NOT import from `optimization/`, `ui/`
4. `optimization/` must NOT import from `ui/`
5. Parse all `.py` files, extract imports, verify against constraint matrix
6. Whitelist mechanism for justified exceptions (documented inline)

---

### Pack 4.3: Documentation Completion

**Goal:** Close all documentation gaps identified in the audit.

**Agent:** AOPT orchestrator

**Affected files:**
- `docs/testing.md` — add 11 missing test files, fix stale references, add marker docs
- `docs/control.md` — add common failure modes, parameter ranges, CasADi stale-solution warning
- `docs/sensing.md` — expand P1, A2, sign conventions
- `docs/optimization.md` — add fitness components, gene encoding, convergence criteria, config schema
- `docs/getting-started.md` — add CasADi, DearPyGui, env vars, data directory docs
- `docs/n1-equations.md` — add numerical example, clarify Q25 notation
- `CLAUDE.md` — add Key Paths for llm-workflow.md and paper-hardman-2025.md

---

## Execution Strategy

### Dependency Graph

```
Phase 1 (Structural Foundation)
  Pack 1.0: Architecture Refactor [12 prompts, 5 groups]
    ↓
Phase 2 (Behavioral Evolution)
  ┌─ Pack 2.1: P1 Sensor Physics        ─┐
  ├─ Pack 2.2: Multi-Channel N1          ─┤  (independent, parallel)
  ├─ Pack 2.5: CMA-ES Convergence        ─┤
  ├─ Pack 2.6: File-Based Scenarios       ─┤
  └─ Pack 2.9: Thread-Safe XML Cache      ─┘
        ↓
  ┌─ Pack 2.3: Tangential Forces         ─┐
  ├─ Pack 2.4: Velocity Observations      ─┤  (depend on Phase 1 contact_analysis.py)
  └─ Pack 2.7: A2 Inverse Model          ─┘
        ↓
    Pack 2.8: Scenario Cross-Validation      (depends on 2.5 + 2.6)
        ↓
Phase 3 (Robustness & Quality)
  ┌─ Pack 3.1: Type Checking             ─┐
  ├─ Pack 3.2: JSON Schema Validation     ─┤  (independent, parallel)
  ├─ Pack 3.3: Integration Tests          ─┤
  └─ Pack 3.4: Env Var Path Overrides    ─┘
        ↓
Phase 4 (Platform Maturity)
  ┌─ Pack 4.1: pyproject.toml            ─┐
  ├─ Pack 4.2: Layer Constraints          ─┤  (independent, parallel)
  └─ Pack 4.3: Documentation Completion  ─┘
```

### Agent Routing per Pack

| Pack | Primary Agent | Support Agent(s) |
|------|--------------|------------------|
| 1.0 | AOPT | All specialists |
| 2.1 | Sensor | — |
| 2.2 | Sensor | — |
| 2.3 | Runtime | Sensor |
| 2.4 | Runtime | — |
| 2.5 | Optimization | — |
| 2.6 | Runtime | — |
| 2.7 | Sensor | — |
| 2.8 | Optimization | — |
| 2.9 | Runtime | — |
| 3.1 | AOPT | All |
| 3.2 | UI | — |
| 3.3 | AOPT | Runtime, Optimization |
| 3.4 | Runtime | — |
| 4.1 | AOPT | — |
| 4.2 | AOPT | — |
| 4.3 | AOPT | All |

### Per-Pack Execution Protocol

Every pack follows this protocol:
1. **Read**: CLAUDE.md + relevant domain doc + affected source files (max 5)
2. **Plan**: Confirm affected files, write step-by-step execution
3. **Implement**: Smallest coherent batch, test after each batch
4. **Validate**: Run pack-specific test command + full suite if structural changes
5. **Hand-off**: State done/remaining/files/test-status per AOPT hand-off format

### Prompt Template for Execution

Each pack should be executed as a prompt with this structure:

```markdown
## Pack {N}: {Title}

**Phase:** {1-4}
**Agent:** {primary} (support: {secondary})
**Read first:** CLAUDE.md, {domain-doc}, {source-files}

### Goal
{1-2 sentence objective}

### Behavioral Specification
{Numbered behavioral requirements}

### Affected Files
{Bulleted list with action: new/refactor/update}

### Execution Steps
{Numbered steps}

### Validation
{Test commands}

### New Tests
{Bulleted list of new test functions}

### Invariants
{What must NOT change}

### Hand-Off
- State: {done/partial}
- Remaining: {what's left}
- Files touched: {list}
- Test status: {pass/fail count}
```

---

## Metrics and Milestones

### Phase 1 Completion Criteria
- [ ] Zero `from robot_grasp.robotics` imports in `config/`
- [ ] Zero `from robot_grasp.ui` imports in `optimization/`
- [ ] SharedState < 600 lines (persistence extracted)
- [ ] UIOptimizationMixin < 1000 lines (engine extracted)
- [ ] PinchTaskEnv < 500 lines (contact analysis extracted)
- [ ] All controller methods type-annotated via ControllerBase
- [ ] 13 mixin Protocols defined
- [ ] Full test suite passes (437+ tests, 0 new failures)

### Phase 2 Completion Criteria
- [ ] P1 sensor produces distinct output from IdealSensor
- [ ] N1 multi-channel aggregation matches docs/n1-equations.md
- [ ] Tangential force and friction available in observations
- [ ] Kinematic state (velocity, acceleration) in observations
- [ ] CMA-ES stops early when converged
- [ ] Scenarios loadable from JSON files
- [ ] A2 inverse model produces non-trivial force estimates
- [ ] Optimization reports validation fitness alongside training fitness
- [ ] XML cache is thread-safe
- [ ] 30+ new tests added

### Phase 3 Completion Criteria
- [ ] mypy passes on critical modules (0 errors)
- [ ] All 6 persistence formats have JSON schemas
- [ ] 2 integration tests pass (headless + optimization)
- [ ] Data paths overridable via environment variables

### Phase 4 Completion Criteria
- [ ] pyproject.toml has ruff, mypy, coverage, markers
- [ ] Layer constraint test catches violations
- [ ] All docs accurate and complete (0 stale references)

---

## Risk Mitigation

| Risk | Mitigation |
|------|-----------|
| Phase 1 breaks existing behavior | Each prompt has rollback: `git stash` before, validate after |
| Phase 2 sensor changes reduce realism | Non-negotiable invariant: existing sensor outputs must not change for existing configurations |
| CMA-ES early stop reduces optimization quality | Conservative defaults (patience=5, min_generations=10); easily disabled |
| File-based scenarios break import-time behavior | Eager loading at import (match existing behavior) |
| Type checking introduces false positives | Start with `strict=false`, annotate incrementally |
| Integration tests are flaky in CI | Mark as `@pytest.mark.integration`, run separately |
