# LLM Development Workflow

Guide for using LLM agents to explore, modify, and validate OPT.

## Agent Stack

### Agents

| Agent | Scope | When to use |
|-------|-------|-------------|
| `AOPT` | Orchestrator | Default for cross-cutting or unclear ownership |
| `Control` | PID/MPC, force-intent, output bounds | Control module changes |
| `Runtime` | Physics loop, reset lifecycle, stepping | Runtime/simulator changes |
| `Sensor` | Sensor realism, calibration, fallback | Sensor family changes |
| `UI` | Dashboard, SharedState, persistence | UI/state changes |
| `Optimization` | Headless optimization, sampling | Optimization changes |

Agent definitions: `.github/agents/*.agent.md`

### Skills

| Skill | Purpose |
|-------|---------|
| `intent-guardrail-resolver` | Maps files to intent contracts, risk tiers, guardrails |
| `focused-validation-router` | Returns smallest test commands for touched subsystem |
| `runtime-log-contract-check` | Audits logging compliance |
| `sim-realism-risk-triage` | Flags sim-to-real regressions |
| `agentic-registry-sync` | Keeps agent/prompt/skill indexes synchronized |

Skill definitions: `.github/skills/*.skill.md`

### Prompts

Prompts in `.github/prompts/` organized by:
- `agents/<domain>/{triage,implement,plan,review}.prompt.md` - agent-scoped prompts
- `manual/governance/` - dispatch and audit flows
- `manual/periodic-reviews/` - domain review generators
- `manual/python-documentation/` - docstring campaign

## Safe Modification Loop

1. Read `AGENTS.md` for non-negotiable invariants.
2. Resolve touched modules in the codebase.
3. Make the smallest coherent change preserving realism and determinism.
4. Run focused tests for the touched subsystem.
5. Update docs when behavior contracts change.

## Validation Cheatsheet

```bash
# Control safety
python -m pytest src/tests/test_mpc_controller.py src/tests/test_pid_controller.py \
  src/tests/test_controller_lifecycle_mpc_horizon_refresh.py src/tests/test_runtime_sample_queue.py -q

# UI/shared-state
python -m pytest src/tests/test_shared_state_controller_io.py \
  src/tests/test_dashboard_helpers.py src/tests/test_dashboard_mixin_characterization.py -q

# Sensor modeling
python -m pytest src/tests/test_sensor_presets.py src/tests/test_sensor_physics_models.py \
  src/tests/test_sensor_channel_bounds.py src/tests/test_sensor_sign_inference.py -q

# Optimization
python -m pytest src/tests/test_optimization_runtime_speed_scale.py \
  src/tests/test_optimization_fitness_components.py src/tests/test_optimization_scenario_sampling.py -q

# Governance
python -m pytest src/tests/test_agentic_markdown_governance_contract.py \
  src/tests/test_hook_markdown_and_agentic_integrity_gates.py -q
```

## Runtime Logging

Use centralized logging via `robot_grasp.config.runtime_logging`:

```bash
export OPT_LOG_LEVEL=INFO
export OPT_LOG_FORMAT=json
export OPT_LOG_FILE=data/plots/runtime_logs/latest.jsonl
export OPT_RUN_ID=<optional-run-id>
```

Functions: `configure_runtime_logging()`, `log_event()`.

Log fields: `event`, `run_id`, `component`, `logger`, `level`, `timestamp_utc`.

## Governance Policy

- **Lifecycle states:** `active`, `draft`, `archived`.
- **Naming:** lowercase kebab-case with explicit suffixes (`.agent.md`, `.prompt.md`, `.skill.md`, `.instructions.md`).
- **Frontmatter:** all `.github` markdown assets require `type`, `status`, `updated`, `tags`.
- **Registry:** every active asset must appear in `.github/agentic-assets-registry.md`.
- **Changes:** structural changes under `.github/` logged in `.github/CHANGELOG.md`.

## Python Documentation Convention

Module docstrings use a three-section format:

```python
"""Runtime module for robot_grasp.<module.path>.

Role in runtime architecture:
    <Purpose statement>
Key collaborators:
    - `robot_grasp.<collaborator>`
Invariants and safety constraints:
    - <Constraint>
"""
```

Enforced by: hook gate (`post_tool_python_doc_gate.py`), contract tests (`test_python_documentation_convention_contract.py`), and instructions file (`.github/instructions/python-documentation-convention.instructions.md`).

## Toolkit Changes

When modifying the agentic toolkit itself, keep these synchronized:
- `.github/agentic-assets-registry.md`
- Domain-specific registries under `.github/`
- `.github/CHANGELOG.md`

Run governance tests after structural changes.
