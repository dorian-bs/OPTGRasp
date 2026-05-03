# OPT — Tactile Grasp Simulation

> **LLM Agent Entry Point**: Read this file fully before any task. For domain work, also read the relevant doc from Key Paths.

## Mission
Optimize tactile grasp simulation for realistic sim-to-real transfer.

## Priority Order
realism > determinism > performance > convenience

## Non-Negotiable Invariants
1. No realism reduction in sensing/control for speed gains.
2. Force-control outputs bounded with explicit fallback in every phase.
3. SharedState UI/physics interactions lock-safe; never call DearPyGui from worker threads.
4. Deterministic scenario synchronization and reset lifecycle.
5. XML path/string loading behavior must stay consistent.
6. Use `log_event()` from `robot_grasp.config.runtime_logging`, never `print()`.
7. No `except Exception:` in new code — catch the narrowest applicable types.
8. No backward-compatibility shims — fix interfaces directly.
9. No source file >1,000 lines — decompose.
10. Do NOT modify GPU/JAX code (`optimization/gpu/`: `pid_jax.py`, `mpc_jax.py`, `sensors_jax.py`, `evaluator.py`, `batching.py`, `availability.py`) without explicit instruction; known parity issues will be addressed in a dedicated pass.

Governance files (this file, agents, instructions, hooks) may be updated when justified, documented in the commit, and tests stay green.

## Architecture
- **Dual-thread**: UIManager <-> SharedState <-> PhysicsThread
- **Sensors**: ideal (pass-through), P1 (passive), N1 (analytical pneumatic), A2 (MLP surrogate)
- **Control**: ForceIntentPolicy -> PID or MPC (CasADi QP) -> topology mapping -> MuJoCo ctrl
- **Optimization**: CMA-ES headless evolution reusing SharedState + PhysicsThread

## Project Layout
```
src/robot_grasp/
  config/          paths, logging, scenarios, XML
  robotics/control/   PID, MPC, ForceIntentPolicy, base ABC, defaults
  robotics/sensing/   sensor models, factory, presets, sign inference
  robotics/robots/    robot profiles, control plugins
  simulator/          MuJoCo PinchTaskEnv, contact analysis
  optimization/core/  engine, evolution, fitness, defaults
  optimization/variables/  variable registry
  ui/dashboard/       DearPyGui dashboard
  ui/runtime/         app assembly, physics thread, SharedState, persistence
src/tests/   pytest suite, Python 3.13
run/         entry points (UI, optimization, profiling, validation)
data/        XML scenes, control profiles, sensor models, scenarios
```

## Key Paths

| Surface | Path |
|---|---|
| Docs index | `docs/index.md` |
| Installation | `docs/setup/installation.md` |
| First run | `docs/setup/first-run.md` |
| Runtime architecture | `docs/design/runtime-architecture.md` |
| Module map | `docs/design/module-map.md` |
| Control system | `docs/design/control-system.md` |
| Sensor modeling | `docs/design/sensor-modeling.md` |
| GPU acceleration | `docs/design/gpu-acceleration.md` |
| UI subsystem | `docs/design/ui-subsystem.md` |
| Optimization engine | `docs/design/optimization-engine.md` |
| Manufacturing cost model | `docs/reference/manufacturing-cost-model.md` |
| N1 equations | `docs/reference/n1-equation-sheet.md` |
| Paper reference | `docs/reference/paper-hardman-2025.md` |
| Parameter ranges | `docs/reference/parameter-ranges.md` |
| Troubleshooting | `docs/reference/troubleshooting.md` |
| Robot onboarding | `docs/guides/robot-onboarding.md` |
| Tuning controllers | `docs/guides/tuning-controllers.md` |
| Adding sensors | `docs/guides/adding-sensor-families.md` |
| Force-response validation | `docs/guides/force-response-validation.md` |
| Fingertip characterization | `docs/guides/fingertip-characterization.md` |
| Micro-profile workflow | `docs/guides/micro-profile-iterative-optimization.md` |
| Test organization | `docs/testing/test-organization.md` |
| Test commands | `docs/testing/test-commands.md` |
| LLM workflow | `docs/llm/agent-workflow.md` |
| MPC runtime cost report | `docs/reports/mpc-optimization-runtime-cost-2026-04-08.md` |
| Optimisation audit (2026-04-27) | `docs/reports/optimization-audit-2026-04-27.md` |
| Optimisation overhaul pack | `docs/prompt-packs/optimization-overhaul-2026-04-27/` |

## Layered Loading
1. Always read this file.
2. Read the domain doc matching touched paths.
3. Read at most 3 source files before first edit; load more on demand.
4. Do not pre-read unrelated modules or tests.

## Documentation Structure
All docs live in subdirectories under `docs/` (no loose files except `index.md`). Allowed: `setup/`, `design/`, `reference/`, `guides/`, `testing/`, `llm/`, `reports/`, `prompt-packs/`. Files use kebab-case. Every doc requires frontmatter (`type`, `status`, `updated`, `tags`). When adding a doc, update `docs/index.md` and the Key Paths table. Frozen references (paper, equations) must not be condensed.

## Execution Loop
1. Understand touched modules.
2. Check guardrails from the relevant doc.
3. Implement the smallest coherent batch.
4. Run focused tests for touched invariants.
5. Update docs when behavior contracts change.

## Test Commands (Canonical Source)

Full suite:
```bash
python -m pytest src/tests -q
```

Control/runtime:
```bash
python -m pytest src/tests/test_mpc_controller.py src/tests/test_pid_controller.py src/tests/test_controller_lifecycle_mpc_horizon_refresh.py src/tests/test_runtime_sample_queue.py -q
```

UI/SharedState:
```bash
python -m pytest src/tests/test_shared_state_controller_io.py src/tests/test_dashboard_helpers.py src/tests/test_dashboard_mixin_characterization.py -q
```

Sensor:
```bash
python -m pytest src/tests/test_sensor_presets.py src/tests/test_sensor_physics_models.py src/tests/test_sensor_channel_bounds.py src/tests/test_sensor_sign_inference.py -q
```

Optimization:
```bash
python -m pytest src/tests/test_optimization_runtime_speed_scale.py src/tests/test_optimization_fitness_components.py src/tests/test_optimization_scenario_sampling.py -q
```

Governance:
```bash
python -m pytest src/tests/test_agentic_markdown_governance_contract.py src/tests/test_hook_markdown_and_agentic_integrity_gates.py -q
```

## Logging
`configure_runtime_logging()` / `log_event()`. Env: `OPT_LOG_LEVEL` (default INFO), `OPT_LOG_FORMAT` (text/json), `OPT_LOG_FILE`, `OPT_RUN_ID`.

## Python Conventions
See `.github/instructions/python-documentation-convention.instructions.md` (auto-applied on every `*.py` edit and enforced by `post_tool_gate.py`).

## Known Issues
- CasADi QP may return stale solutions when horizon parameters change mid-run — trigger controller reset.
- DearPyGui item tags are persistence contracts — migrate explicitly on rename.
- Sensor sign conventions differ across model families — check `docs/design/sensor-modeling.md` before editing inference paths.
- `optimization.py` was decomposed into `orchestration.py`, `headless.py`, `workers.py` — `mock.patch()` targets must reference the module where the code now lives.

## Agent
No specialized subagent is configured. Use the default Claude Code agent and follow this file plus the matching `docs/design/` doc for any task.
