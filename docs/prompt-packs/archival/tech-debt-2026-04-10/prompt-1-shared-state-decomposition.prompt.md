---
type: prompt
status: active
updated: 2026-04-10
tags: [tech-debt, shared-state, decomposition, thread-safety, dataclass]
depends-on: []
---

# Prompt 1 -- SharedState Decomposition

> **Read first**: `shared-context.md` (this pack), then
> `src/robot_grasp/ui/runtime/shared/state.py` (full file -- 1943 lines),
> `src/robot_grasp/ui/runtime/shared/constants.py` (lines 120-140, re-export chain),
> `src/robot_grasp/ui/runtime/shared/defaults.py` (lines 1-30, role confusion).

## Objective

Decompose `SharedState` from a 1943-line god object into a lean coordinator
(~600 lines) that composes typed sub-objects for each responsibility domain.
Fix critical thread-safety races and eliminate duplicated validation logic.

## Background

SharedState mixes 8 unrelated domains: simulation playback, controller tuning
(PID/MPC), sensor configuration, rendering/camera, plot/dashboard, optimization
state, persistence, and topology weights. It has ~120 attributes with no type
annotations, 18+ copy-pasted try/float/clamp blocks, a lockless write in
`check_eval_target()`, and 14 redundant `PersistenceService` instantiations.
Constants are aliased through 5 layers making authoritative definitions untraceable.

## What to Implement

### 1. Create typed sub-objects as frozen dataclasses or mutable state groups

Extract these attribute clusters from `SharedState.__init__` into dedicated
dataclass modules under `src/robot_grasp/ui/runtime/shared/`:

**`camera_state.py`** (~60 lines):
```python
@dataclass
class CameraState:
    """Mutable camera configuration for the render viewport."""
    mode: str = "free"
    camera_id: int = -1
    azimuth: float = -90.0
    elevation: float = -30.0
    distance: float = 0.45
    lookat_x: float = 0.0
    lookat_y: float = 0.0
    lookat_z: float = 0.15
```

**`controller_state.py`** (~120 lines):
```python
@dataclass
class PIDState:
    """PID controller tuning parameters."""
    kp: float
    ki: float
    kd: float
    # Include min/max bounds as class-level constants, not instance attrs

@dataclass
class MPCState:
    """MPC controller tuning parameters."""
    q: float
    r: float
    lf: float
    ld: float
    horizon: int

@dataclass
class ControllerInputFilterState:
    """Input filter configuration for the active controller."""
    enabled: bool = False
    method: str = "ema"
    alpha: float = 0.3
    beta: float = 0.0
    gamma: float = 0.0
```

**`sensor_state.py`** (~80 lines):
```python
@dataclass
class SensorNoiseConfig:
    """Sensor noise injection configuration."""
    master_enabled: bool = False
    white_enabled: bool = True
    white_scale: float = 1.0
    pink_enabled: bool = False
    pink_scale: float = 1.0
    quantization_enabled: bool = False
    quantization_scale: float = 1.0
    impulse_enabled: bool = False
    impulse_scale: float = 1.0
```

**`plot_state.py`** (~80 lines):
```python
@dataclass
class PlotState:
    """Plot/dashboard visibility and layout configuration."""
    time_window: float = 10.0
    full_history: bool = False
    show_legends: bool = True
    auto_pad_ratio: float = 0.1
    layout_preset: str = "default"
    # ... show_*_plot flags, curve visibility, slot assignments
```

**`optimization_state.py`** (~100 lines):
```python
@dataclass
class OptimizationRunState:
    """Optimization run status, history, and preferences."""
    running: bool = False
    stop_requested: bool = False
    generation: int = 0
    best_fitness: float = float("-inf")
    # ... history deques, preference values
```

### 2. Compose sub-objects in SharedState

Replace the flat ~120 attributes with:
```python
class SharedState:
    def __init__(self, ...):
        self.lock = threading.Lock()
        self.camera = CameraState(...)
        self.pid = PIDState(...)
        self.mpc = MPCState(...)
        self.input_filter = ControllerInputFilterState(...)
        self.sensor_noise = SensorNoiseConfig(...)
        self.plot = PlotState(...)
        self.optimization = OptimizationRunState(...)
        # Keep remaining simulation/playback attrs directly on self
```

Update `PhysicsStateSnapshot` to compose the same sub-objects (frozen copies).

### 3. Fix thread-safety bugs

**`check_eval_target()` (line 641)**: The write `self._eval_sim_start = current_sim_time` must be inside `with self.lock:`. Restructure the method:
```python
def check_eval_target(self, current_sim_time: float) -> tuple[object, bool]:
    with self.lock:
        target = self._eval_target_sim_time
        if target is None:
            return None, False
        if self._eval_sim_start is None:
            self._eval_sim_start = current_sim_time
        elapsed = current_sim_time - self._eval_sim_start
    # ... rest outside lock is fine (reads local `elapsed`)
```

### 4. Extract `_clamp_float` validation helper

Create `src/robot_grasp/ui/runtime/shared/validation.py`:
```python
def clamp_float(
    value: object,
    default: float,
    lo: float,
    hi: float,
) -> float:
    """Parse value to float, clamp to [lo, hi], fallback to default."""
    try:
        result = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        result = default
    return max(lo, min(hi, result))
```

Replace all 18+ try/float/except/clamp blocks in `load_controller()` and
`load_sensor_preferences()` with calls to `clamp_float()`.

### 5. Eliminate constant re-export chain

In `constants.py`, remove the 20-line passthrough alias block (lines 120-128)
and the `CONTROL_PASSTHROUGH_DEFAULTS` dict. Have callers import directly from
`robotics.control.defaults` and `robotics.sensing.defaults`.

In `defaults.py`, remove the star import from `.constants` and the 100+
re-imports. Move the business logic functions (`object_material_params_from_continuous`,
`object_material_continuous_from_preset`, canonicalization functions) into a
dedicated `material_utils.py` if they stay in `ui/runtime/shared/`, or into
`robotics/sensing/` if they are domain-pure.

### 6. Clean up dead imports and defensive getattr overuse

Remove unused imports: `json`, `math`, `datetime`, `Optional`.

Replace `getattr(self, "optimization_speed_scale", 1.0)` (and the ~144 similar
patterns) with direct attribute access where the attribute is always initialized
in `__init__`. If a sub-object is used, access via `self.camera.azimuth` instead
of `getattr(self, "camera_azimuth", ...)`.

### 7. Consolidate controller-type filter dispatch

Extract a single method:
```python
def _sync_active_filter_from_type(self) -> None:
    """Copy per-controller-type filter params to the active filter state."""
    if self.controller_type == "MPC":
        self.input_filter.method = self.mpc_filter_method
        self.input_filter.alpha = self.mpc_filter_alpha
        # ...
    else:
        self.input_filter.method = self.pid_filter_method
        # ...
```

Replace the 4 duplicated dispatch sites with calls to this method.

### 8. Use `self.persistence` instance (not new PersistenceService per call)

Replace the 14 `@staticmethod`/`@classmethod` methods that create
`PersistenceService(RUNTIME_PERSISTENCE_DIR, OPTIMIZATION_RESULTS_DIR)` with
instance methods using `self.persistence`.

## Tests

**File**: `src/tests/test_shared_state_sub_objects.py` (~200 lines)

1. Test that each sub-object dataclass can be constructed with defaults
2. Test that `SharedState.__init__` populates all sub-objects
3. Test `clamp_float` with valid, invalid, boundary, and None inputs
4. Test `check_eval_target` thread-safety: start two threads, one calling
   `start_eval()` and the other calling `check_eval_target()` in a tight loop;
   assert `_eval_sim_start` is never set to a stale value
5. Test that `_sync_active_filter_from_type` correctly propagates PID and MPC
   filter params
6. Test `snapshot()` produces frozen copies of sub-objects

## Verification

```bash
python -m pytest src/tests/test_shared_state_controller_io.py src/tests/test_shared_state_sub_objects.py src/tests/test_dashboard_helpers.py -q
python -m pytest src/tests/test_layer_constraints.py -q
```

## Checkpoint Summary

- [ ] Sub-object dataclasses created (`camera_state.py`, `controller_state.py`, `sensor_state.py`, `plot_state.py`, `optimization_state.py`)
- [ ] SharedState composes sub-objects; `__init__` under 200 lines
- [ ] `state.py` is under 600 lines
- [ ] `check_eval_target` write is lock-protected
- [ ] `clamp_float` helper extracted; 18+ duplicate blocks replaced
- [ ] Constant re-export chain eliminated
- [ ] Dead imports removed
- [ ] Controller filter dispatch consolidated to one method
- [ ] 14 redundant PersistenceService instantiations replaced
- [ ] All existing tests pass
- [ ] New sub-object tests pass
