# Prompt 1 — Render Cadence Decoupling

## Priority: P0 | Risk: Low | Target: 15.4% stage share

## Context

Read the shared context first:
- `docs/reference/20_programs/runtime-render-telemetry-optimization-pack-2026-04-06/shared-context.md`
- `docs/reference/60_code-map/module-intent-registry.json`

## Problem

`capture_frame()` is called every physics loop iteration when rendering is
enabled. At 96 Hz physics rate, this means 96 render calls/second. MuJoCo's
`mjr_render` + `mjr_readPixels` consume 1.607 ms per call (15.4% of loop time).

Most UI consumers (DearPyGUI viewport) only display at 30–60 fps. Rendering
at 96 fps wastes compute on frames the UI never displays.

## Objective

Decouple render frame capture from physics loop rate:

1. Add a configurable `render_max_fps` parameter (default: 30 fps for
   optimization, 60 fps for interactive).
2. In `PhysicsThread.run()`, call `capture_frame()` only when
   `(time.perf_counter() - last_render_time) >= (1.0 / render_max_fps)`.
3. Keep the existing `_should_capture_frame()` method as the top-level gate.

## Implementation

Target file: `src/robot_grasp/ui/runtime/physics/thread.py`

1. Add instance variable `_render_min_interval_s` initialized from
   `state.optimization_render_max_fps` or a default.
2. Add `_last_render_wall_s` timestamp, initialized to 0.
3. In the `_should_capture_frame()` method, add a time-based gate:
   ```python
   now = time.perf_counter()
   if (now - self._last_render_wall_s) < self._render_min_interval_s:
       return False
   ```
4. Update `_last_render_wall_s` after successful frame capture.
5. Add `render_fps_target` to `_loop_state_snapshot()` reads so it can
   be changed at runtime via SharedState.

## Constraints

- Do NOT change the physics stepping rate — only skip render calls.
- Keep render output pixel-identical when a frame IS captured.
- The "render" stage timing in `_record_runtime_perf` should still measure
  actual render calls (not time spent deciding to skip).
- Default render FPS must be 60 for interactive to avoid visible stutter.

## Expected Impact

At 30 fps render: render calls drop from ~96/s to ~30/s. Stage share drops
from 15.4% to ~5%. Effective compute utilization at 1× drops from 26% to ~22%.

## Validation

```bash
python -m pytest src/tests/test_mpc_controller.py src/tests/test_pid_controller.py src/tests/test_controller_lifecycle_mpc_horizon_refresh.py -q
python run/architecture/profile_unified.py --suite quick --duration 8 --warmup 3
```

Compare render stage share before/after. Expected: ~3× reduction.
