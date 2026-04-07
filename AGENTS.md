# AGENTS - OPT Repository Operating Contract

Repository-level execution contract for autonomous coding agents.
Read this first before making changes.

## Mission

Optimize tactile grasp simulation for realistic sim-to-real transfer.

**Priority order:**
1. Physical and control realism.
2. Deterministic runtime behavior.
3. Performance and developer velocity.
4. Convenience and compatibility scaffolding.

## Non-Negotiable Invariants

1. Do not reduce realism in sensing/control pipelines for superficial speed gains.
2. Keep force-control outputs bounded and fallback behavior explicit.
3. Preserve lock-safe UI/physics interactions through SharedState.
4. Preserve deterministic scenario synchronization and reset lifecycle behavior.
5. Keep XML path/string loading behavior consistent.

## Fast Navigation

| Surface | Path |
|---------|------|
| Architecture | `docs/architecture.md` |
| Control system | `docs/control.md` |
| Sensor modeling | `docs/sensing.md` |
| Optimization | `docs/optimization.md` |
| LLM workflow | `docs/llm-workflow.md` |
| Testing | `docs/testing.md` |

## Execution Loop

1. Understand touched modules before editing.
2. Check guardrails from relevant doc.
3. Implement smallest coherent batch.
4. Run focused tests for touched invariants.
5. Update docs when behavior contracts change.

## Logging Contract

Use `robot_grasp.config.runtime_logging`:
- `configure_runtime_logging()` / `log_event()`
- `OPT_LOG_LEVEL` (default INFO), `OPT_LOG_FORMAT` (text/json), `OPT_LOG_FILE`, `OPT_RUN_ID`

## Test Guidance

Control/runtime safety:

```bash
python -m pytest \
  src/tests/test_mpc_controller.py \
  src/tests/test_pid_controller.py \
  src/tests/test_controller_lifecycle_mpc_horizon_refresh.py \
  src/tests/test_runtime_sample_queue.py -q
```

UI/shared-state:

```bash
python -m pytest \
  src/tests/test_shared_state_controller_io.py \
  src/tests/test_dashboard_helpers.py \
  src/tests/test_dashboard_mixin_characterization.py -q
```

Sensor modeling:

```bash
python -m pytest \
  src/tests/test_sensor_presets.py \
  src/tests/test_sensor_physics_models.py \
  src/tests/test_sensor_channel_bounds.py \
  src/tests/test_sensor_sign_inference.py -q
```

Full suite:

```bash
python -m pytest src/tests -q
```
