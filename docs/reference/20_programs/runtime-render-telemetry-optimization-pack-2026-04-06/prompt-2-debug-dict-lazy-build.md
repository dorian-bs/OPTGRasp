# Prompt 2 — Debug Dict Lazy Construction

## Priority: P1 | Risk: Low | Target: 1.6% stage share

## Context

Read the shared context first:
- `docs/reference/20_programs/runtime-render-telemetry-optimization-pack-2026-04-06/shared-context.md`

## Problem

`_append_plot_and_debug()` in `loop.py` builds a large `debug_payload` dict
on every telemetry-publish tick. The dict has ~60 keys including nested dicts
for tactile maps, MPC state, and compatibility info. Construction takes
0.168 ms (1.6% of loop). Most fields change rarely (MPC params, sensor signs,
compatibility profile) — only force/time values change every tick.

## Objective

Reduce debug dict construction cost by splitting into:
1. **Static fields** — rebuilt only on reset or config change (MPC state,
   compatibility info, sensor signs, plugin info).
2. **Dynamic fields** — updated every tick (sim_time, forces, controller state).

## Implementation

Target file: `src/robot_grasp/ui/runtime/physics/mixins/loop.py`

1. Add `_debug_static_payload: dict` instance variable, initially empty.
2. In `init_env()` (or `_post_env_reset_updates()`), rebuild the static
   portion: compatibility, plugin, sensor signs, MPC range limits, topology.
3. In `_append_plot_and_debug()`, build only the dynamic portion and merge:
   ```python
   debug_payload = dict(self._debug_static_payload)
   debug_payload.update({
       "sim_time_s": float(self.sys_time),
       "target_force": float(target),
       "smart_force": float(smart_force),
       # ... other per-tick fields
   })
   ```
4. Refresh `_debug_static_payload` whenever:
   - `init_env()` is called (reset)
   - Controller type changes
   - MPC horizon/Q/R changes

## Constraints

- `state.debug_info` content must be identical — no missing or wrong keys.
- Static fields must be refreshed on ANY config change, not just reset.
- The headless optimization fast path must remain unchanged.
- Lock-safety: static payload is only written on the physics thread, so no
  lock needed for the instance variable.

## Expected Impact

~50% reduction in telemetry_publish stage time (0.168 ms → ~0.08 ms).
Marginal at the loop level but measurable in cProfile cumulative time.

## Validation

```bash
python -m pytest src/tests/test_shared_state_controller_io.py src/tests/test_dashboard_helpers.py -q
python run/architecture/profile_unified.py --suite quick --duration 8 --warmup 3
```

Verify: `telemetry_publish` stage drops, `debug_info` content is identical.
