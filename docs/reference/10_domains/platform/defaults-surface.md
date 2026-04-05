---
type: reference
domain: platform
status: active
updated: 2026-04-05
tags: [platform, defaults, config, contracts]
---

# Defaults Surface

## Related

- [Reference Home](../../00_home/opt-local-brain-home.md)
- [Domain References](../domains-index.md)
- [Control Modeling](../../../simulator-usage/control-modeling.md)
- [Sensor Modeling](../../../simulator-usage/sensor-modeling.md)
- [Shared State and Persistence](../runtime/shared-state-persistence.md)

## Why This Note Exists

OPT exposes many defaults through grouped Python modules instead of scattering them across UI callbacks, controller constructors, or sensor helpers.

This note is the stable map for those grouped surfaces and the helper APIs that new code should prefer.

## Primary Modules

- `robot_grasp.robotics.control.defaults`
- `robot_grasp.robotics.sensing.defaults`
- `robot_grasp.ui.runtime.shared.defaults`

## Surface

This project now exposes defaults through three domain modules:

- `robot_grasp.robotics.control.defaults`
- `robot_grasp.robotics.sensing.defaults`
- `robot_grasp.ui.runtime.shared.defaults`

Each module still exports flat `DEFAULT_*` constants for direct use, but also provides grouped dictionaries and helper functions for easier discovery and safer consumption.

## Control Defaults

Import path:

```python
from robot_grasp.robotics.control import defaults as control_defaults
```

Main grouped blocks:

- `control_defaults.CONTROLLER_CATALOG`
- `control_defaults.COMMAND_DEFAULTS`
- `control_defaults.COMMAND_BOUNDS`
- `control_defaults.PID_DEFAULTS`
- `control_defaults.PID_BOUNDS`
- `control_defaults.MPC_DEFAULTS`
- `control_defaults.MPC_BOUNDS`
- `control_defaults.RUNTIME_CONTROLLER_LIMITS`
- `control_defaults.CONSTRUCTOR_FALLBACK_LIMITS`
- `control_defaults.FORCE_INTENT_DEFAULTS`
- `control_defaults.MPC_OBSERVER_DEFAULTS`
- `control_defaults.DEFAULTS_SECTIONS` (canonical section registry used by export)

Helpers:

- `control_defaults.export_defaults()` returns a deep-copied snapshot of all grouped sections.
- `control_defaults.default_tuning_for_controller(controller_type)` returns PID or MPC tuning defaults based on controller type.

Example:

```python
defaults = control_defaults.export_defaults()
mpc_tuning = control_defaults.default_tuning_for_controller("MPC")
```

## Sensing Defaults

Import path:

```python
from robot_grasp.robotics.sensing import defaults as sensor_defaults
```

Main grouped blocks:

- `sensor_defaults.SENSOR_MODEL_DEFAULTS`
- `sensor_defaults.SENSOR_FAMILY_DEFAULTS`
- `sensor_defaults.TIP_BACKEND_DEFAULTS`
- `sensor_defaults.TIP_GEOMETRY_DEFAULTS`
- `sensor_defaults.TIP_PROFILE_DEFAULTS`
- `sensor_defaults.ANALYTICAL_SENSOR_DEFAULTS`
- `sensor_defaults.SURROGATE_SENSOR_DEFAULTS`
- `sensor_defaults.SENSOR_CONTEXT_DEFAULTS`
- `sensor_defaults.DEFAULTS_SECTIONS` (canonical section registry used by export)

Profile helpers:

- `sensor_defaults.canonical_tip_material_profile(name)`
- `sensor_defaults.default_tip_material_profile_for_family(family)`
- `sensor_defaults.tip_contact_params_for_material_profile(profile_name)`
- `sensor_defaults.default_sensor_config_entry(model_name, channel=..., include_processor=...)`

Tip-profile note:

- `TIP_MATERIAL_PROFILE_PARAMS` is now the canonical profile map and includes material (`young`, `damping`, `poisson`) plus contact-facing defaults (`friction`, `conaffinity`).
- Legacy `tip_contact_profile`, `contact_profile`, and `material_profile` fields are removed; use `tip_material_profile` only.

Export helper:

- `sensor_defaults.export_defaults()` returns a deep-copied snapshot, including grouped sections and profile maps.

Example:

```python
profile = sensor_defaults.default_tip_material_profile_for_family("A2")
cfg = sensor_defaults.export_defaults()
```

## UI Runtime Defaults

Import path:

```python
import robot_grasp.ui.runtime.shared.defaults as ui_defaults
```

Main grouped blocks:

- `ui_defaults.RUNTIME_DEFAULTS`
- `ui_defaults.CONTROL_RUNTIME_DEFAULTS`
- `ui_defaults.CONTROLLER_TYPE_DEFAULTS`
- `ui_defaults.CONTROL_PASSTHROUGH_DEFAULTS`
- `ui_defaults.SENSING_PASSTHROUGH_DEFAULTS`
- `ui_defaults.PID_RUNTIME_DEFAULTS`
- `ui_defaults.MPC_RUNTIME_DEFAULTS`
- `ui_defaults.CAMERA_DEFAULTS`
- `ui_defaults.PLOT_DEFAULTS`
- `ui_defaults.PLOT_AXIS_DEFAULTS`
- `ui_defaults.OPTIMIZATION_DEFAULTS`
- `ui_defaults.DEFAULTS_SECTIONS` (canonical section registry used by export)

Helpers:

- `ui_defaults.default_input_filter_alpha_for_controller(controller_type)`
- `ui_defaults.default_sampling_rate_for_controller(controller_type)`
- `ui_defaults.optimization_preferences_defaults()`
- `ui_defaults.export_defaults()`

MPC slider conversion helpers remain available:

- `ui_defaults.mpc_q_to_log10(value)` / `ui_defaults.mpc_q_from_log10(value)`
- `ui_defaults.mpc_r_to_log10(value)` / `ui_defaults.mpc_r_from_log10(value)`

Example:

```python
ui_cfg = ui_defaults.export_defaults()
pid_rate = ui_defaults.default_sampling_rate_for_controller("PID")
```

Runtime helpers also include object-material preset normalization:

- `ui_defaults.canonical_object_material_preset(name)`
- `ui_defaults.object_material_preset_params(name)`

These should be used when applying object-contact behavior presets from UI or recipe payloads.

## Usage and Extension Guidance

- Prefer grouped dictionaries and helper functions in new code.
- Keep using single constants only when a call site needs exactly one value.
- Use `export_defaults()` in diagnostics, snapshots, and UI schema generation.
- Avoid mutating grouped dictionaries in place; treat them as read-only configuration.

## Guardrails

- Keep grouped sections canonical and explicitly named.
- Keep helper behavior deterministic and side-effect free.
- Prefer canonical value normalization over compatibility aliases.
- Keep the defaults layer as the owner of reusable configuration constants rather than duplicating them in runtime code.

## Primary Tests

- `src/tests/test_defaults_modules.py`
