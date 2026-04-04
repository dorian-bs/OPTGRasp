"""Runtime module for robot_grasp.robotics.sensing.

Role in runtime architecture:
    Implements tactile sensing models, presets, and helpers used for sim-to-real realism.
Key collaborators:
    - `robot_grasp.config.paths.ROOT_DIR`
    - `robot_grasp.config.runtime_logging.log_event`
Invariants and safety constraints:
    - Keep sensing behavior grounded in calibration-driven model assumptions.
    - Preserve explicit saturation and fallback behavior for modeled and idealized paths.
"""


from __future__ import annotations

import importlib
from typing import Any


_EXPORT_TO_MODULE = {
    "BaseSensor": "models",
    "IdealSensor": "models",
    "PassiveMechanicalSensor": "models",
    "AnalyticalPneumaticSensor": "models",
    "SurrogateSensor": "models",
    "build_sensor_processor": "factory",
    "infer_sensor_family": "factory",
    "infer_is_ac_model": "factory",
    "infer_is_electrical_model": "factory",
    "infer_is_passive_model": "factory",
    "infer_default_sensor_context": "factory",
    "sensor_preset_for_model": "presets",
    "recommended_model_for_sensor": "presets",
    "auto_sensor_overrides_for_xml": "presets",
    "list_sensor_model_options": "utils",
    "resolve_sensor_model_mat_path": "utils",
    "available_sensor_names_from_xml": "utils",
    "torque_scalar": "utils",
    "obs_scalar": "utils",
    "pick_tactile_pair": "utils",
    "compute_side_torque_mean": "utils",
    "sensor_measurement_bounds": "utils",
    "sensor_force_bounds": "utils",
    "render_tip_xml_fragment": "tip_xml_library",
}

__all__ = [
    "BaseSensor",
    "IdealSensor",
    "PassiveMechanicalSensor",
    "AnalyticalPneumaticSensor",
    "SurrogateSensor",
    "build_sensor_processor",
    "infer_sensor_family",
    "infer_is_ac_model",
    "infer_is_electrical_model",
    "infer_is_passive_model",
    "infer_default_sensor_context",
    "sensor_preset_for_model",
    "recommended_model_for_sensor",
    "auto_sensor_overrides_for_xml",
    "list_sensor_model_options",
    "resolve_sensor_model_mat_path",
    "available_sensor_names_from_xml",
    "torque_scalar",
    "obs_scalar",
    "pick_tactile_pair",
    "compute_side_torque_mean",
    "sensor_measurement_bounds",
    "sensor_force_bounds",
    "render_tip_xml_fragment",
]


def __getattr__(name: str) -> Any:
    module_name = _EXPORT_TO_MODULE.get(name)
    if module_name is None:
        raise AttributeError(f"module '{__name__}' has no attribute '{name}'")

    module = importlib.import_module(f"{__name__}.{module_name}")
    value = getattr(module, name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted(set(globals().keys()) | set(__all__))
