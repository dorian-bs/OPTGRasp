# OPT — Tactile Grasp Simulation

## Mission
Optimize tactile grasp simulation for realistic sim-to-real transfer.

## Priority Order
1. Physical and control realism
2. Deterministic runtime behavior
3. Performance and developer velocity
4. Convenience and compatibility

## Non-Negotiable Invariants
1. No realism reduction in sensing/control for speed gains
2. Force-control outputs must be bounded with explicit fallback behavior
3. SharedState UI/physics interactions must be lock-safe
4. Deterministic scenario synchronization and reset lifecycle
5. XML path/string loading behavior must stay consistent

## Architecture
- **Dual-thread**: UIManager <-> SharedState <-> PhysicsThread
- **Sensors**: ideal (pass-through), P1 (passive), N1 (analytical pneumatic), A2 (MLP surrogate)
- **Control**: ForceIntentPolicy -> PID or MPC (CasADi QP) -> topology mapping -> MuJoCo ctrl
- **Optimization**: CMA-ES headless evolution reusing SharedState + PhysicsThread

## Key Paths

| Surface | Path |
|---------|------|
| Architecture | `docs/architecture.md` |
| Control | `docs/control.md` |
| Sensing | `docs/sensing.md` |
| Optimization | `docs/optimization.md` |
| Testing | `docs/testing.md` |
| N1 equations | `docs/n1-equations.md` |
| Robot onboarding | `docs/robot-onboarding.md` |
| Getting started | `docs/getting-started.md` |

## Project Layout
```
src/robot_grasp/
  config/          # Paths, logging, scenarios, XML parsing
  robotics/
    control/       # PID, MPC, ForceIntentPolicy, defaults
    sensing/       # Sensor models, factory, presets
    robots/        # Robot profiles, control plugins
  simulator/       # MuJoCo PinchTaskEnv wrapper
  optimization/    # CMA-ES evolution, headless runner
  ui/
    dashboard/     # DearPyGui dashboard (layout, controls, plots, persistence)
    runtime/       # App assembly, physics thread, SharedState, mixins
src/tests/         # 430 tests, Python 3.13
run/               # Entry points (UI, optimization, profiling, validation)
data/              # XML scenes, control profiles, sensor models
```

## Execution Loop
1. Understand touched modules before editing
2. Check guardrails from relevant doc
3. Implement smallest coherent batch
4. Run focused tests for touched invariants
5. Update docs when behavior contracts change

## Test Commands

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
Use `robot_grasp.config.runtime_logging`:
- `configure_runtime_logging()` / `log_event()`
- Env: `OPT_LOG_LEVEL` (default INFO), `OPT_LOG_FORMAT` (text/json), `OPT_LOG_FILE`, `OPT_RUN_ID`

## Python Conventions
- Module docstrings: include "Role in runtime architecture:", "Key collaborators:", "Invariants and safety constraints:" (except `__init__.py` and test files)
- Public functions/classes/methods need docstrings
- Use structured logging, not print()

## Agent Specialization
When delegating or scoping work, use domain specialists defined in `.github/agents/`:

| Agent | Scope |
|-------|-------|
| AOPT | Orchestrator — cross-cutting or unclear ownership |
| Control | PID/MPC, force-intent, output bounds |
| Runtime | Physics loop, reset lifecycle, stepping |
| Sensor | Sensor realism, calibration, fallback |
| UI | Dashboard, SharedState, persistence |
| Optimization | Headless optimization, sampling |
