# OPT — Tactile Grasp Simulation

> **LLM Agent Entry Point**: This file is your starting point. Read it fully
> before any task. For domain work, also read the relevant doc from Key Paths.

## Behavioral Directives
- Do NOT reduce sensing or control realism for speed gains.
- Do NOT call DearPyGui item APIs from worker threads.
- Do NOT use `print()` for diagnostics — use `log_event()` from `robot_grasp.config.runtime_logging`.
- Do NOT modify SharedState without lock protection.
- Do NOT add backward-compatibility shims — fix the interface directly.
- Do NOT read more than 5 files before starting implementation — load on demand.
- Do NOT catch bare `Exception` — always catch the narrowest applicable types.
- Do NOT let any single source file grow past 1,000 lines — decompose into sub-mixins or modules.
- Do NOT modify GPU/JAX code (`optimization/gpu/`) until explicitly instructed by the user. This includes `pid_jax.py`, `mpc_jax.py`, `sensors_jax.py`, `evaluator.py`, `batching.py`, and `availability.py`. Known parity issues exist and will be addressed in a dedicated pass — do not attempt fixes preemptively.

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

## Evolving Governance
Invariants, frozen references, and governance files CAN be updated when the change is
justified, documented in the commit message, and all tests remain green. The goal is
quality evolution, not stasis.

## Architecture
- **Dual-thread**: UIManager <-> SharedState <-> PhysicsThread
- **Sensors**: ideal (pass-through), P1 (passive), N1 (analytical pneumatic), A2 (MLP surrogate)
- **Control**: ForceIntentPolicy -> PID or MPC (CasADi QP) -> topology mapping -> MuJoCo ctrl
- **Optimization**: CMA-ES headless evolution reusing SharedState + PhysicsThread

## Key Paths

| Surface | Path |
|---------|------|
| Docs index | `docs/index.md` |
| Installation | `docs/setup/installation.md` |
| First run | `docs/setup/first-run.md` |
| Runtime architecture | `docs/design/runtime-architecture.md` |
| Module map | `docs/design/module-map.md` |
| Control system | `docs/design/control-system.md` |
| Sensor modeling | `docs/design/sensor-modeling.md` |
| UI subsystem | `docs/design/ui-subsystem.md` |
| Optimization engine | `docs/design/optimization-engine.md` |
| N1 equations | `docs/reference/n1-equation-sheet.md` |
| Paper reference | `docs/reference/paper-hardman-2025.md` |
| Parameter ranges | `docs/reference/parameter-ranges.md` |
| Troubleshooting | `docs/reference/troubleshooting.md` |
| Robot onboarding | `docs/guides/robot-onboarding.md` |
| Tuning controllers | `docs/guides/tuning-controllers.md` |
| Adding sensors | `docs/guides/adding-sensor-families.md` |
| Force-response validation | `docs/guides/force-response-validation.md` |
| Test organization | `docs/testing/test-organization.md` |
| Test commands | `docs/testing/test-commands.md` |
| LLM workflow | `docs/llm/agent-workflow.md` |

## Layered Loading
- **Always read**: This file (`CLAUDE.md`) — invariants, structure, commands.
- **Read before editing domain code**: The relevant `docs/` file for the touched domain.
- **Read on demand**: Source files for the specific modules being changed.
- **Do not pre-read**: Other agents' source modules, unrelated docs, test files (read only when debugging).

## Project Layout
```
src/robot_grasp/
  config/          # Paths, logging, scenarios, XML parsing
  robotics/
    control/       # PID, MPC, ForceIntentPolicy, inference, base ABC, defaults
    sensing/       # Sensor models, factory, presets, sign inference, geometry, calibration
    robots/        # Robot profiles, control plugins
  simulator/       # MuJoCo PinchTaskEnv, contact analysis
  optimization/
    core/          # Engine, evolution, fitness, defaults
    variables/     # Variable registry
  ui/
    dashboard/     # DearPyGui dashboard (layout, controls, plots, protocols)
    runtime/       # App assembly, physics thread, SharedState, persistence
src/tests/         # 830+ tests, Python 3.13
run/               # Entry points (UI, optimization, profiling, validation)
data/              # XML scenes, control profiles, sensor models, scenarios
```

## Documentation Structure

All documentation lives under `docs/` in categorized subdirectories. No loose
`.md` files in `docs/` root except `index.md`.

| Directory | Purpose | Examples |
|-----------|---------|---------|
| `setup/` | Installation and first-run | prerequisites, bootstrap, env vars |
| `design/` | System design and domain architecture | runtime, control, sensing, UI, optimization |
| `reference/` | Stable lookup tables and frozen references | equations, parameter ranges, paper refs |
| `guides/` | Step-by-step how-to procedures | onboarding, tuning, adding sensors |
| `testing/` | Test organization and commands | coverage map, focused commands |
| `llm/` | LLM agent workflow and tooling | agent stack, skills, hooks |
| `reports/` | Time-stamped audits and reports | architecture audit, refactor reports |
| `prompt-packs/` | Prompt packs (archival and active) | grouped prompt sequences |

**Rules:**
- New docs MUST be placed in the appropriate subdirectory — never in `docs/` root.
- Files use kebab-case names (e.g. `runtime-architecture.md`).
- Every doc requires YAML frontmatter: `type`, `status`, `updated`, `tags`.
- When adding a new doc, update `docs/index.md` and the Key Paths table above.
- Test commands are canonically defined in this file — do not duplicate in domain docs.
- Frozen reference files (paper, equations) must not be condensed or reduced.

## Execution Loop
1. Understand touched modules before editing
2. Check guardrails from relevant doc
3. Implement smallest coherent batch
4. Run focused tests for touched invariants
5. Update docs when behavior contracts change

## Test Commands (Canonical Source)

All agents, skills, and prompts reference this section.
Do not duplicate these commands in other files.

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
- **Module docstrings**: one-line summary + "Role in runtime architecture:", "Key collaborators:", "Invariants and safety constraints:" — content must be file-specific, not boilerplate (`__init__.py`: one-sentence minimum; test files: one-line scope identifier)
- **Class docstrings**: imperative one-line summary + purpose/lifecycle — never "Implement X behavior"
- **Function/method docstrings**: imperative mood ("Compute X", not "Computes" or "Execute X"), Google-style Args/Returns/Raises — public and protected required; private only when >15 lines or non-obvious
- **Type annotations**: all parameters and return types annotated; use `X | None` not `Optional[X]`
- **No type duplication**: types live in signatures, not repeated in docstrings
- **Exception handling**: catch specific types (`ValueError`, `OSError`, `KeyError`), never bare `Exception`
- Use structured logging, not print()

## Known Issues
- CasADi QP solver may return stale solutions when horizon parameters change mid-run — always trigger a controller reset.
- DearPyGui item tags are API contracts — renaming tags breaks persistence and must be migrated explicitly.
- Sensor sign conventions differ between model families — check `docs/design/sensor-modeling.md` before modifying inference paths.
- `optimization.py` was decomposed into sub-mixins (`orchestration.py`, `headless.py`, `workers.py`) — `mock.patch()` targets in tests must reference the module where the code lives, not the original monolith.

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
