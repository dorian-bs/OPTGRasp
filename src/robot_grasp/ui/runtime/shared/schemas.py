"""JSON schema definitions and structural validation for persisted data formats.

Role in runtime architecture:
    Provides schema definitions (as plain Python dicts) and a lightweight
    structural validator for all persistence payloads.  Used by
    ``PersistenceService`` to validate data on load and save without
    requiring the external ``jsonschema`` package.

Key collaborators:
    - ``robot_grasp.ui.runtime.shared.persistence.PersistenceService``
      calls ``validate_payload`` on every load/save path.

Invariants and safety constraints:
    - Validation never raises -- always returns ``(is_valid, errors)``.
    - On load, invalid data triggers a warning but falls back to defaults.
    - On save, invalid data is rejected with a logged error.
    - Schemas use a minimal subset of JSON Schema vocabulary that the
      built-in validator can handle without external dependencies.
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

# ------------------------------------------------------------------
# Type mapping for basic validation
# ------------------------------------------------------------------

_PY_TYPE_MAP: dict[str, tuple[type, ...]] = {
    "string": (str,),
    "number": (int, float),
    "integer": (int,),
    "boolean": (bool,),
    "object": (dict,),
    "array": (list,),
}

# ------------------------------------------------------------------
# Schema definitions
# ------------------------------------------------------------------

CONTROLLER_PROFILE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["controller_type", "control_mode"],
    "properties": {
        "schema_version": {"type": "integer"},
        "controller_type": {"type": "string"},
        "control_mode": {"type": "string"},
        "force_command_mode": {"type": "string"},
        "target_force": {"type": "number"},
        "position_target": {"type": "number"},
        "lift_target": {"type": "number"},
        "xml_control_values": {"type": "object"},
        "sensor_model_overrides": {"type": "object"},
        "sensor_sign_mode": {"type": "string"},
        "pid_kp": {"type": "number"},
        "pid_ki": {"type": "number"},
        "pid_kd": {"type": "number"},
        "mpc_q": {"type": "number"},
        "mpc_r": {"type": "number"},
        "mpc_lf": {"type": "number"},
        "mpc_ld": {"type": "number"},
        "mpc_horizon": {"type": "integer"},
        "out_limit": {"type": "number"},
        "max_vel": {"type": "number"},
        "sensor_saturation_limits_enabled": {"type": "boolean"},
        "sensor_sync_all_tips": {"type": "boolean"},
        "controller_input_filter_enabled": {"type": "boolean"},
        "controller_input_filter_alpha": {"type": "number"},
        "controller_sampling_rate_hz": {"type": "number"},
        "topology_prox_weight": {"type": "number"},
        "topology_dist_weight": {"type": "number"},
        "topology_balance_gain": {"type": "number"},
        "topology_cross_coupling": {"type": "number"},
        "scenario_id": {"type": "string"},
        "gravity_scale": {"type": "number"},
        "plot_time_window": {"type": "number"},
        "plot_full_history": {"type": "boolean"},
        "plot_show_legends": {"type": "boolean"},
        "plot_auto_pad_ratio": {"type": "number"},
        "plot_layout_preset": {"type": "string"},
        "plot_curve_visibility": {"type": "object"},
        "plot_slot_assignments": {"type": "object"},
    },
}

SENSOR_PREFERENCES_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": [],
    "properties": {
        "schema_version": {"type": "integer"},
        "selected_sensor_family": {"type": "string"},
        "fixed_sensor_family": {"type": "string"},
        "sensor_sign_mode": {"type": "string"},
        "sensor_saturation_limits_enabled": {"type": "boolean"},
        "sensor_sync_all_tips": {"type": "boolean"},
    },
}

PLOT_PREFERENCES_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": [],
    "properties": {
        "schema_version": {"type": "integer"},
        "plot_time_window": {"type": "number"},
        "plot_full_history": {"type": "boolean"},
        "plot_show_legends": {"type": "boolean"},
        "plot_auto_pad_ratio": {"type": "number"},
        "plot_layout_preset": {"type": "string"},
        "show_force_plot": {"type": "boolean"},
        "show_adc_plot": {"type": "boolean"},
        "show_torque_plot": {"type": "boolean"},
        "show_diag_plot": {"type": "boolean"},
        "show_force_location_plot": {"type": "boolean"},
        "show_optimization_evolution_plot": {"type": "boolean"},
        "force_auto_ylim": {"type": "boolean"},
        "force_y_min": {"type": "number"},
        "force_y_max": {"type": "number"},
        "adc_auto_ylim": {"type": "boolean"},
        "adc_y_min": {"type": "number"},
        "adc_y_max": {"type": "number"},
        "torque_auto_ylim": {"type": "boolean"},
        "torque_y_min": {"type": "number"},
        "torque_y_max": {"type": "number"},
        "diag_auto_ylim": {"type": "boolean"},
        "diag_y_min": {"type": "number"},
        "diag_y_max": {"type": "number"},
        "plot_curve_visibility": {"type": "object"},
        "plot_slot_assignments": {"type": "object"},
        "ui_target_fps": {"type": "number"},
        "camera_render_max_fps": {"type": "number"},
        "live_preview_enabled": {"type": "boolean"},
        "camera_azimuth": {"type": "number"},
        "camera_elevation": {"type": "number"},
        "camera_distance": {"type": "number"},
        "camera_lookat_x": {"type": "number"},
        "camera_lookat_y": {"type": "number"},
        "camera_lookat_z": {"type": "number"},
    },
}

OPTIMIZATION_PREFERENCES_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": [],
    "properties": {
        "schema_version": {"type": "integer"},
        "optimization_sensor_groups_text": {"type": "string"},
        "optimization_link_selected_tips": {"type": "boolean"},
        "optimization_sensor_families_text": {"type": "string"},
        "optimization_sensor_family_evolution_mode": {"type": "string"},
        "optimization_noise_quality_presets_text": {"type": "string"},
        "optimization_scenarios_text": {"type": "string"},
        "optimization_pop_size": {"type": "integer"},
        "optimization_parallel_workers": {"type": "integer"},
        "optimization_generations": {"type": "integer"},
        "optimization_eval_duration_s": {"type": "number"},
        "optimization_mutation_std_ratio": {"type": "number"},
        "optimization_elite_count": {"type": "integer"},
        "optimization_coevolve_material": {"type": "boolean"},
        "optimization_material_mode": {"type": "string"},
        "optimization_material_range_scope": {"type": "string"},
        "optimization_material_family_ranges_json": {"type": "string"},
        "optimization_material_presets_text": {"type": "string"},
        "optimization_material_preset_scope": {"type": "string"},
        "optimization_material_family_presets_json": {"type": "string"},
        "optimization_coevolve_controller": {"type": "boolean"},
        "optimization_run_headless": {"type": "boolean"},
        "optimization_seed": {"type": "integer"},
        "optimization_algorithm": {"type": "string"},
        "optimization_use_noisy_measurement": {"type": "boolean"},
        "optimization_runtime_speed_scale": {"type": "number"},
        "optimization_result_name": {"type": "string"},
        "optimization_fitness_tracking_weight": {"type": "number"},
        "optimization_fitness_overshoot_weight": {"type": "number"},
        "optimization_fitness_smoothness_weight": {"type": "number"},
        "optimization_fitness_effort_weight": {"type": "number"},
        "optimization_fitness_cost_weight": {"type": "number"},
        "optimization_fitness_grid_enabled": {"type": "boolean"},
        "optimization_fitness_tracking_min": {"type": "number"},
        "optimization_fitness_tracking_max": {"type": "number"},
        "optimization_fitness_tracking_samples": {"type": "integer"},
        "optimization_fitness_overshoot_min": {"type": "number"},
        "optimization_fitness_overshoot_max": {"type": "number"},
        "optimization_fitness_overshoot_samples": {"type": "integer"},
        "optimization_fitness_smoothness_min": {"type": "number"},
        "optimization_fitness_smoothness_max": {"type": "number"},
        "optimization_fitness_smoothness_samples": {"type": "integer"},
        "optimization_fitness_effort_min": {"type": "number"},
        "optimization_fitness_effort_max": {"type": "number"},
        "optimization_fitness_effort_samples": {"type": "integer"},
        "optimization_fitness_cost_min": {"type": "number"},
        "optimization_fitness_cost_max": {"type": "number"},
        "optimization_fitness_cost_samples": {"type": "integer"},
        "optimization_fitness_warmup_skip_s": {"type": "number"},
    },
}

SETUP_RECIPE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["pieces"],
    "properties": {
        "schema_version": {"type": "integer"},
        "recipe_name": {"type": "string"},
        "pieces": {
            "type": "object",
            "required": [],
            "properties": {
                "xml_map": {"type": "object"},
                "scenario": {"type": "object"},
                "controller_profile": {"type": "object"},
                "control": {"type": "object"},
                "sensor_models": {"type": "object"},
                "camera_defaults": {"type": "object"},
                "plot_defaults": {"type": "object"},
            },
        },
    },
}

OPTIMIZATION_RESULT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["schema_version"],
    "properties": {
        "schema_version": {"type": "integer"},
        "saved_name": {"type": "string"},
        "saved_at_utc": {"type": "string"},
        "best_fitness": {"type": "number"},
        "best_genome": {"type": "object"},
        "best_candidate": {"type": "object"},
        "best_candidates": {"type": "array"},
        "batch_best_candidates": {"type": "array"},
        "generation_count": {"type": "integer"},
        "elapsed_seconds": {"type": "number"},
        "scenarios": {"type": "array"},
        "scenario_details": {"type": "array"},
        "scenario_selection": {"type": "object"},
        "fitness_weights": {"type": "object"},
        "fitness_component_summary": {"type": "object"},
        "search_space": {"type": "object"},
        "evaluation_settings": {"type": "object"},
        "comparison_row": {"type": "object"},
        "result_analysis_notes": {"type": "array"},
        "generation_mean_history": {"type": "array"},
        "generation_best_history": {"type": "array"},
        "per_family_best_history": {"type": "object"},
        "per_family_stats": {"type": "object"},
        "cross_validation": {"type": "object"},
    },
}

# ------------------------------------------------------------------
# Schema registry: maps logical names to schema dicts
# ------------------------------------------------------------------

SCHEMA_REGISTRY: dict[str, dict[str, Any]] = {
    "controller_profile": CONTROLLER_PROFILE_SCHEMA,
    "sensor_preferences": SENSOR_PREFERENCES_SCHEMA,
    "plot_preferences": PLOT_PREFERENCES_SCHEMA,
    "optimization_preferences": OPTIMIZATION_PREFERENCES_SCHEMA,
    "setup_recipe": SETUP_RECIPE_SCHEMA,
    "optimization_result": OPTIMIZATION_RESULT_SCHEMA,
}

# ------------------------------------------------------------------
# Structural validator
# ------------------------------------------------------------------


def _validate_node(data: Any, schema: dict[str, Any], path: str) -> list[str]:
    """Validate a single node against its schema descriptor.

    Returns a list of human-readable error strings (empty == valid).
    """
    errors: list[str] = []

    # Top-level type check.
    expected_type = schema.get("type")
    if expected_type:
        py_types = _PY_TYPE_MAP.get(expected_type)
        if py_types is not None:
            # bool is a subtype of int in Python -- exclude it for "integer"/"number".
            if expected_type in ("integer", "number") and isinstance(data, bool):
                errors.append(f"{path}: expected {expected_type}, got bool")
                return errors
            if not isinstance(data, py_types):
                errors.append(f"{path}: expected {expected_type}, got {type(data).__name__}")
                return errors

    # If not a dict, no deeper checks.
    if not isinstance(data, dict):
        return errors

    # Required field checks.
    for req in schema.get("required", []):
        if req not in data:
            errors.append(f"{path}: missing required field '{req}'")

    # Property type checks (only for fields that are present).
    properties = schema.get("properties", {})
    for field_name, field_schema in properties.items():
        if field_name not in data:
            continue
        field_value = data[field_name]
        field_type = field_schema.get("type")
        if field_type is None:
            continue
        child_path = f"{path}.{field_name}"

        # Recurse into nested objects that have their own properties.
        if field_type == "object" and "properties" in field_schema:
            if isinstance(field_value, dict):
                errors.extend(_validate_node(field_value, field_schema, child_path))
            else:
                errors.append(f"{child_path}: expected object, got {type(field_value).__name__}")
            continue

        py_types = _PY_TYPE_MAP.get(field_type)
        if py_types is None:
            continue

        # bool/int disambiguation.
        if field_type in ("integer", "number") and isinstance(field_value, bool):
            errors.append(f"{child_path}: expected {field_type}, got bool")
            continue
        if not isinstance(field_value, py_types):
            errors.append(f"{child_path}: expected {field_type}, got {type(field_value).__name__}")

    return errors


def validate_payload(
    data: Any,
    schema_name: str,
) -> tuple[bool, list[str]]:
    """Validate *data* against the named schema.

    Args:
        data: the deserialized JSON payload.
        schema_name: key into ``SCHEMA_REGISTRY``.

    Returns:
        ``(is_valid, errors)`` -- *is_valid* is ``True`` when *errors* is empty.
        Never raises.
    """
    schema = SCHEMA_REGISTRY.get(schema_name)
    if schema is None:
        return True, []  # Unknown schema -- skip validation.
    try:
        errors = _validate_node(data, schema, schema_name)
    except Exception as exc:  # noqa: BLE001
        return False, [f"{schema_name}: validation internal error: {exc}"]
    return len(errors) == 0, errors
