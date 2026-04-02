from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from .bounds import normalize_scenario_runtime_tuning_map
from .normalization import clamp_float, normalize_plot_slot_assignments


@dataclass(frozen=True)
class SetupRecipePieces:
    """Typed view over recipe piece sections with dict-only values."""

    xml_map: dict[str, Any]
    scenario: dict[str, Any]
    controller_profile: dict[str, Any]
    control: dict[str, Any]
    sensor_models: dict[str, Any]
    camera_defaults: dict[str, Any]
    plot_defaults: dict[str, Any]


def build_compact_setup_recipe_payload(state: Any, ui_defaults_module: Any) -> dict[str, Any]:
    """Build schema v2 compact autosave payload from active state."""
    with state.lock:
        return {
            "schema_version": 2,
            "use_live_preferences": True,
            "pieces": {
                "xml_map": {
                    "xml_file": str(getattr(state, "xml_file", "") or ""),
                    "gravity_scale": float(getattr(state, "gravity_scale", ui_defaults_module.DEFAULT_GRAVITY_SCALE)),
                },
                "scenario": {
                    "scenario_id": str(getattr(state, "scenario_id", ui_defaults_module.DEFAULT_SCENARIO_ID) or ui_defaults_module.DEFAULT_SCENARIO_ID),
                },
                "controller_profile": {
                    "profile_name": str(getattr(state, "active_profile", "") or ""),
                },
            },
        }


def build_full_setup_recipe_payload(
    state: Any,
    *,
    sensor_prefs: Mapping[str, Any],
    plot_prefs: Mapping[str, Any],
    ui_defaults_module: Any,
) -> dict[str, Any]:
    """Build schema v1 setup recipe payload preserving existing compatibility keys."""
    with state.lock:
        return {
            "schema_version": 1,
            "pieces": {
                "xml_map": {
                    "xml_file": str(getattr(state, "xml_file", "") or ""),
                    "gravity_scale": float(getattr(state, "gravity_scale", ui_defaults_module.DEFAULT_GRAVITY_SCALE)),
                    "sensor_noise_master_enabled": bool(sensor_prefs.get("sensor_noise_master_enabled", getattr(ui_defaults_module, "DEFAULT_SENSOR_NOISE_MASTER_ENABLED", False))),
                    "sensor_noise_components": dict(sensor_prefs.get("sensor_noise_components", {}) or {}),
                    "object_noise_scale": float(sensor_prefs.get("object_noise_scale", ui_defaults_module.DEFAULT_OBJECT_NOISE_SCALE)),
                    "grasped_object_material_preset": str(sensor_prefs.get("grasped_object_material_preset", getattr(ui_defaults_module, "DEFAULT_OBJECT_MATERIAL_PRESET", "balanced"))),
                },
                "scenario": {
                    "scenario_id": str(getattr(state, "scenario_id", ui_defaults_module.DEFAULT_SCENARIO_ID) or ui_defaults_module.DEFAULT_SCENARIO_ID),
                    "scenario_end_time_s": float(sensor_prefs.get("scenario_end_time_s", getattr(ui_defaults_module, "DEFAULT_SCENARIO_END_TIME_S", 8.0))),
                    "scenario_max_force_n": float(sensor_prefs.get("scenario_max_force_n", getattr(ui_defaults_module, "DEFAULT_SCENARIO_MAX_FORCE_N", 1.0))),
                    "scenario_runtime_tuning": dict(sensor_prefs.get("scenario_runtime_tuning", {}) or {}),
                },
                "controller_profile": {
                    "profile_name": str(getattr(state, "active_profile", "") or ""),
                },
                "control": {
                    "control_mode": str(getattr(state, "control_mode", ui_defaults_module.DEFAULT_CONTROL_MODE) or ui_defaults_module.DEFAULT_CONTROL_MODE),
                    "force_command_mode": str(getattr(state, "force_command_mode", ui_defaults_module.DEFAULT_FORCE_COMMAND_MODE) or ui_defaults_module.DEFAULT_FORCE_COMMAND_MODE),
                    "sensor_sign_mode": str(getattr(state, "sensor_sign_mode", ui_defaults_module.DEFAULT_SENSOR_SIGN_MODE_FALLBACK) or ui_defaults_module.DEFAULT_SENSOR_SIGN_MODE_FALLBACK),
                    "controller_sampling_rate_hz": float(getattr(state, "controller_sampling_rate_hz", ui_defaults_module.DEFAULT_CONTROLLER_SAMPLING_RATE_HZ)),
                },
                "sensor_models": {
                    "overrides": dict(sensor_prefs.get("sensor_model_overrides", {}) or {}),
                    "saturation_limits_enabled": bool(getattr(state, "sensor_saturation_limits_enabled", ui_defaults_module.DEFAULT_SENSOR_SATURATION_LIMITS_ENABLED)),
                    "sync_all_tips": bool(sensor_prefs.get("sensor_sync_all_tips", ui_defaults_module.DEFAULT_SENSOR_SYNC_ALL_TIPS)),
                    "controller_input_filter_enabled": bool(getattr(state, "controller_input_filter_enabled", ui_defaults_module.DEFAULT_CONTROLLER_INPUT_FILTER_ENABLED)),
                    "controller_input_filter_method": str(
                        ui_defaults_module.canonical_input_filter_method(
                            getattr(state, "controller_input_filter_method", ui_defaults_module.DEFAULT_CONTROLLER_INPUT_FILTER_METHOD)
                        )
                    ),
                    "controller_input_filter_alpha": float(getattr(state, "controller_input_filter_alpha", ui_defaults_module.DEFAULT_CONTROLLER_INPUT_FILTER_ALPHA)),
                    "controller_input_filter_beta": float(getattr(state, "controller_input_filter_beta", ui_defaults_module.DEFAULT_CONTROLLER_INPUT_FILTER_BETA)),
                    "controller_input_filter_gamma": float(getattr(state, "controller_input_filter_gamma", ui_defaults_module.DEFAULT_CONTROLLER_INPUT_FILTER_GAMMA)),
                },
                "camera_defaults": {
                    "azimuth": float(getattr(state, "camera_azimuth", ui_defaults_module.DEFAULT_RECIPE_CAMERA_AZIMUTH)),
                    "elevation": float(getattr(state, "camera_elevation", ui_defaults_module.DEFAULT_RECIPE_CAMERA_ELEVATION)),
                    "distance": float(getattr(state, "camera_distance", ui_defaults_module.DEFAULT_RECIPE_CAMERA_DISTANCE)),
                    "lookat": [
                        float(getattr(state, "camera_lookat_x", ui_defaults_module.DEFAULT_RECIPE_CAMERA_LOOKAT_X)),
                        float(getattr(state, "camera_lookat_y", ui_defaults_module.DEFAULT_RECIPE_CAMERA_LOOKAT_Y)),
                        float(getattr(state, "camera_lookat_z", ui_defaults_module.DEFAULT_RECIPE_CAMERA_LOOKAT_Z)),
                    ],
                },
                "plot_defaults": {
                    "plot_time_window": float(getattr(state, "plot_time_window", ui_defaults_module.DEFAULT_PLOT_TIME_WINDOW)),
                    "plot_full_history": bool(getattr(state, "plot_full_history", ui_defaults_module.DEFAULT_PLOT_FULL_HISTORY)),
                    "plot_show_legends": bool(getattr(state, "plot_show_legends", ui_defaults_module.DEFAULT_PLOT_SHOW_LEGENDS)),
                    "plot_auto_pad_ratio": float(getattr(state, "plot_auto_pad_ratio", ui_defaults_module.DEFAULT_PLOT_AUTO_PAD_RATIO)),
                    "show_force_plot": bool(getattr(state, "show_force_plot", ui_defaults_module.DEFAULT_SHOW_FORCE_PLOT)),
                    "show_adc_plot": bool(getattr(state, "show_adc_plot", ui_defaults_module.DEFAULT_SHOW_ADC_PLOT)),
                    "show_torque_plot": bool(getattr(state, "show_torque_plot", ui_defaults_module.DEFAULT_SHOW_TORQUE_PLOT)),
                    "show_diag_plot": bool(getattr(state, "show_diag_plot", ui_defaults_module.DEFAULT_SHOW_DIAG_PLOT)),
                    "show_force_location_plot": bool(getattr(state, "show_force_location_plot", ui_defaults_module.DEFAULT_SHOW_FORCE_LOCATION_PLOT)),
                    "plot_curve_visibility": dict(plot_prefs.get("plot_curve_visibility", {}) or {}),
                    "plot_slot_assignments": dict(plot_prefs.get("plot_slot_assignments", {}) or {}),
                },
            },
        }


def parse_setup_recipe_pieces(recipe: Any) -> SetupRecipePieces:
    """Extract recipe pieces while preserving backward compatibility."""
    recipe_map = dict(recipe or {}) if isinstance(recipe, Mapping) else {}
    pieces = recipe_map.get("pieces", recipe_map)
    if not isinstance(pieces, Mapping):
        pieces = {}

    def _piece(key: str) -> dict[str, Any]:
        val = pieces.get(key, {})
        return dict(val) if isinstance(val, Mapping) else {}

    return SetupRecipePieces(
        xml_map=_piece("xml_map"),
        scenario=_piece("scenario"),
        controller_profile=_piece("controller_profile"),
        control=_piece("control"),
        sensor_models=_piece("sensor_models"),
        camera_defaults=_piece("camera_defaults"),
        plot_defaults=_piece("plot_defaults"),
    )


def normalize_noise_components_from_xml_piece(xml_piece: Mapping[str, Any], ui_defaults_module: Any) -> dict[str, dict[str, Any]]:
    """Parse component-noise state, with support for legacy single-noise payloads."""
    component_payload = xml_piece.get("sensor_noise_components", None)
    component_state: dict[str, dict[str, Any]] = {}

    if isinstance(component_payload, Mapping):
        for key in ui_defaults_module.SENSOR_NOISE_COMPONENT_KEYS:
            piece = dict(component_payload.get(key, {}) or {})
            enabled = bool(piece.get("enabled", ui_defaults_module.SENSOR_NOISE_COMPONENT_DEFAULT_ENABLED.get(key, False)))
            scale = clamp_float(
                piece.get("scale", ui_defaults_module.SENSOR_NOISE_COMPONENT_DEFAULT_SCALE.get(key, 0.0)),
                ui_defaults_module.SENSOR_NOISE_SCALE_MIN,
                ui_defaults_module.SENSOR_NOISE_SCALE_MAX,
                float(ui_defaults_module.SENSOR_NOISE_COMPONENT_DEFAULT_SCALE.get(key, 0.0)),
            )
            component_state[key] = {"enabled": enabled, "scale": scale}
        return component_state

    raw_sensor_noise_type = str(xml_piece.get("sensor_noise_type", ui_defaults_module.DEFAULT_SENSOR_NOISE_TYPE) or ui_defaults_module.DEFAULT_SENSOR_NOISE_TYPE).strip().lower()
    sensor_noise_scale = clamp_float(
        xml_piece.get("sensor_noise_scale", ui_defaults_module.DEFAULT_SENSOR_NOISE_SCALE),
        ui_defaults_module.SENSOR_NOISE_SCALE_MIN,
        ui_defaults_module.SENSOR_NOISE_SCALE_MAX,
        ui_defaults_module.DEFAULT_SENSOR_NOISE_SCALE,
    )

    for key in ui_defaults_module.SENSOR_NOISE_COMPONENT_KEYS:
        component_state[key] = {
            "enabled": bool(raw_sensor_noise_type == key and sensor_noise_scale > 0.0),
            "scale": float(sensor_noise_scale if raw_sensor_noise_type == key else ui_defaults_module.SENSOR_NOISE_COMPONENT_DEFAULT_SCALE.get(key, 0.0)),
        }
    return component_state


def normalize_sensor_overrides_for_recipe(raw_overrides: Any, sensor_defaults_module: Any) -> dict[str, dict[str, Any]]:
    """Normalize persisted sensor override payloads for state injection."""
    parsed: dict[str, dict[str, Any]] = {}
    if not isinstance(raw_overrides, Mapping):
        return parsed

    for sensor_name, cfg in raw_overrides.items():
        if not isinstance(sensor_name, str) or not isinstance(cfg, Mapping):
            continue

        model_name = str(cfg.get("model", "") or "").strip()
        if not model_name:
            continue

        try:
            channel_idx = int(cfg.get("channel", 0))
        except (TypeError, ValueError):
            channel_idx = 0

        extra_cfg = {k: v for k, v in dict(cfg).items() if k not in {"model", "channel"}}
        raw_tip_body = extra_cfg.pop("tip_body", extra_cfg.pop("tip_body_type", None))
        if raw_tip_body is not None:
            extra_cfg["tip_body"] = sensor_defaults_module.canonical_tip_body_type(raw_tip_body)

        parsed[str(sensor_name)] = {
            "model": model_name,
            "channel": max(0, channel_idx),
            **extra_cfg,
        }

    return parsed


def normalize_plot_slot_assignments_from_piece(plot_piece: Mapping[str, Any], ui_defaults_module: Any, valid_plot_keys: list[str]) -> dict[str, str] | None:
    """Normalize slot assignment payload from a recipe plot section."""
    raw_assignments = plot_piece.get("plot_slot_assignments", None)
    if not isinstance(raw_assignments, Mapping):
        return None

    return normalize_plot_slot_assignments(
        dict(raw_assignments),
        default_assignments=ui_defaults_module.DEFAULT_PLOT_SLOT_ASSIGNMENTS,
        slot_keys=ui_defaults_module.PLOT_SLOT_KEYS,
        valid_plot_keys=valid_plot_keys,
    )


def normalize_scenario_tuning_from_piece(scenario_piece: Mapping[str, Any], ui_defaults_module: Any) -> dict[str, dict[str, float]]:
    """Normalize scenario-runtime tuning payload from recipe scenario section."""
    return normalize_scenario_runtime_tuning_map(
        scenario_piece.get("scenario_runtime_tuning", {}),
        end_time_default=float(getattr(ui_defaults_module, "DEFAULT_SCENARIO_END_TIME_S", 8.0)),
        end_time_min=float(getattr(ui_defaults_module, "SCENARIO_END_TIME_MIN_S", 0.25)),
        end_time_max=float(getattr(ui_defaults_module, "SCENARIO_END_TIME_MAX_S", 60.0)),
        max_force_default=float(getattr(ui_defaults_module, "DEFAULT_SCENARIO_MAX_FORCE_N", 1.0)),
        max_force_min=float(getattr(ui_defaults_module, "SCENARIO_MAX_FORCE_MIN_N", 0.05)),
        max_force_max=float(getattr(ui_defaults_module, "SCENARIO_MAX_FORCE_MAX_N", 25.0)),
    )
