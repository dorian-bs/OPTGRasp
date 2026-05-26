"""Runtime module for robot_grasp.ui.dashboard.interaction.controls.

Role in runtime architecture:
    Implements dashboard interaction, layout, persistence, and visualization adapters.
Key collaborators:
    - `robot_grasp.config.scenarios.scenario_id_to_label`
    - `robot_grasp.config.scenarios.scenario_label_to_id`
    - `robot_grasp.config.paths.ASSETS_DIR`
    - `robot_grasp.config.paths.DATA_DIR`
Invariants and safety constraints:
    - Preserve lock-safe SharedState access boundaries between UI and physics threads.
    - Keep runtime state transitions explicit and deterministic across reset/start/stop operations.
"""

import logging
from pathlib import Path

import dearpygui.dearpygui as dpg
import numpy as np

logger = logging.getLogger(__name__)

from robot_grasp.config.scenarios import scenario_id_to_label, scenario_label_to_id
from robot_grasp.config.paths import ASSETS_DIR
from robot_grasp.robotics.control.inference.actuator_limits import infer_lift_target_bounds, infer_pid_gain_bounds
from robot_grasp.robotics.control.inference.actuator_controls import infer_runtime_actuator_controls
from robot_grasp.robotics.sensing.utils import (
    available_sensor_names_from_xml,
    list_sensor_model_options,
)
from robot_grasp.robotics.sensing.presets import auto_sensor_overrides_for_xml
from robot_grasp.robotics.sensing import defaults as sensor_defaults
import robot_grasp.ui.runtime.shared.defaults as ui_defaults
from robot_grasp.ui.dashboard.helpers.bounds import (
    infer_position_target_bounds,
)
from robot_grasp.ui.dashboard.helpers.mapping import (
    sensor_row_label as build_sensor_row_label,
    sensor_sync_group_map as build_sensor_sync_group_map,
    sensor_sync_group_signature as build_sensor_sync_group_signature,
    sensor_sync_representatives as build_sensor_sync_representatives,
    synced_sensor_peers_for_source as build_synced_sensor_peers_for_source,
)
from robot_grasp.ui.dashboard.helpers.normalization import (
    clamp_float as clamp_float_value,
)


class UIControlsMixin:
    """Handle widget callbacks and state updates for controller and sensor panels."""
    _TIP_MATERIAL_PROFILE_CUSTOM = "custom"
    _SENSOR_MODALITY_TOKEN_MAP = (
        ("tactile", ("tactile", "touch", "taxel")),
        ("torque", ("torque", "effort")),
        ("encoder", ("encoder", "enc", "position")),
        ("force", ("force", "load")),
    )
    _SENSOR_GROUP_DESCRIPTOR_TOKENS = (
        "array",
        "tip",
        "pad",
        "joint",
        "wrist",
        "palm",
        "finger",
        "gripper",
        "dist",
        "prox",
    )
    _SENSOR_SIDE_TOKENS = {
        "left", "right", "l", "r", "front", "rear", "inner", "outer", "top", "bottom",
    }

    @staticmethod
    def _clamp_float(value: object, lo: float, hi: float, fallback: float) -> float:
        """Clamp a value to [lo, hi], returning fallback on parse failure."""
        return clamp_float_value(value, float(lo), float(hi), float(fallback))

    def _scenario_runtime_tuning_for(self, scenario_id: str | None) -> dict:
        """Return runtime tuning parameters (end_time_s, max_force_n, max_displacement_deg) for the given scenario."""
        scenario_key = str(scenario_id or ui_defaults.DEFAULT_SCENARIO_ID).strip() or ui_defaults.DEFAULT_SCENARIO_ID
        with self.state.lock:
            tuning_map = dict(getattr(self.state, "scenario_runtime_tuning", {}) or {})
            item = dict(tuning_map.get(scenario_key, {}) or {})

        max_force = float(item.get("max_force_n", getattr(ui_defaults, "DEFAULT_SCENARIO_MAX_FORCE_N", 1.0)))
        max_force = float(np.clip(
            max_force,
            float(getattr(ui_defaults, "SCENARIO_MAX_FORCE_MIN_N", 0.05)),
            float(getattr(ui_defaults, "SCENARIO_MAX_FORCE_MAX_N", 25.0)),
        ))

        end_time = item.get("end_time_s", getattr(ui_defaults, "DEFAULT_SCENARIO_END_TIME_S", 8.0))
        end_time = float(np.clip(
            float(end_time),
            float(getattr(ui_defaults, "SCENARIO_END_TIME_MIN_S", 0.25)),
            float(getattr(ui_defaults, "SCENARIO_END_TIME_MAX_S", 60.0)),
        ))

        max_displacement = float(item.get(
            "max_displacement_deg",
            getattr(ui_defaults, "DEFAULT_SCENARIO_MAX_DISPLACEMENT_DEG", 30.0),
        ))
        max_displacement = float(np.clip(
            max_displacement,
            float(getattr(ui_defaults, "SCENARIO_MAX_DISPLACEMENT_MIN_DEG", 0.0)),
            float(getattr(ui_defaults, "SCENARIO_MAX_DISPLACEMENT_MAX_DEG", 90.0)),
        ))

        return {
            "scenario_id": scenario_key,
            "end_time_s": end_time,
            "max_force_n": max_force,
            "max_displacement_deg": max_displacement,
        }

    def _set_active_scenario_runtime_tuning(self, scenario_id: str | None) -> None:
        """Set SharedState scenario end-time, max-force, and max-displacement from stored tuning for the given scenario."""
        tuning = self._scenario_runtime_tuning_for(scenario_id)
        with self.state.lock:
            self.state.scenario_end_time_s = float(
                tuning.get("end_time_s", getattr(ui_defaults, "DEFAULT_SCENARIO_END_TIME_S", 8.0))
                if tuning.get("end_time_s", None) is not None
                else float(getattr(ui_defaults, "DEFAULT_SCENARIO_END_TIME_S", 8.0))
            )
            self.state.scenario_max_force_n = float(tuning.get("max_force_n", getattr(ui_defaults, "DEFAULT_SCENARIO_MAX_FORCE_N", 1.0)))
            self.state.scenario_max_displacement_deg = float(
                tuning.get(
                    "max_displacement_deg",
                    getattr(ui_defaults, "DEFAULT_SCENARIO_MAX_DISPLACEMENT_DEG", 30.0),
                )
            )

    def _sync_scenario_runtime_tuning_ui(self) -> None:
        """Sync scenario runtime tuning UI widgets to match the currently edited scenario."""
        edit_id = getattr(self, "_scenario_tuning_edit_id", None)
        if not edit_id:
            with self.state.lock:
                edit_id = str(getattr(self.state, "scenario_id", ui_defaults.DEFAULT_SCENARIO_ID) or ui_defaults.DEFAULT_SCENARIO_ID)
        tuning = self._scenario_runtime_tuning_for(edit_id)
        self._set_ui_value_if_exists("ui_scenario_tuning_edit_combo", scenario_id_to_label(edit_id))
        self._set_ui_value_if_exists("ui_scenario_end_time_s", tuning["end_time_s"])
        self._set_ui_value_if_exists("ui_scenario_max_force_n", tuning["max_force_n"])
        self._set_ui_value_if_exists("ui_scenario_max_displacement_deg", tuning["max_displacement_deg"])

    def _on_scenario_tuning_edit_change(self, sender: int, app_data: object, user_data: object | None = None) -> None:
        """Switch which scenario's tuning is shown in the editor fields."""
        scenario_id = scenario_label_to_id(str(app_data))
        self._scenario_tuning_edit_id = scenario_id
        tuning = self._scenario_runtime_tuning_for(scenario_id)
        self._set_ui_value_if_exists("ui_scenario_end_time_s", tuning["end_time_s"])
        self._set_ui_value_if_exists("ui_scenario_max_force_n", tuning["max_force_n"])
        self._set_ui_value_if_exists("ui_scenario_max_displacement_deg", tuning["max_displacement_deg"])

    def _set_scenario_tuning_field(self, sender: int, app_data: object, user_data: object | None = None) -> None:
        """Write a scenario tuning field for the currently selected editing scenario."""
        field = str(user_data or "")
        value = float(app_data)
        edit_id = getattr(self, "_scenario_tuning_edit_id", None)
        if not edit_id:
            with self.state.lock:
                edit_id = str(getattr(self.state, "scenario_id", ui_defaults.DEFAULT_SCENARIO_ID) or ui_defaults.DEFAULT_SCENARIO_ID)

        with self.state.lock:
            tuning_map = dict(getattr(self.state, "scenario_runtime_tuning", {}) or {})
            scenario_tuning = dict(tuning_map.get(edit_id, {}) or {})
            scenario_tuning[field] = value
            tuning_map[edit_id] = scenario_tuning
            self.state.scenario_runtime_tuning = tuning_map

            active_id = str(getattr(self.state, "scenario_id", ui_defaults.DEFAULT_SCENARIO_ID) or ui_defaults.DEFAULT_SCENARIO_ID)
            if edit_id == active_id:
                if field == "end_time_s":
                    self.state.scenario_end_time_s = value
                elif field == "max_force_n":
                    self.state.scenario_max_force_n = value
                elif field == "max_displacement_deg":
                    self.state.scenario_max_displacement_deg = value

        self.state.save_sensor_preferences()

    def _normalize_callback_value(self, field_name: str, app_data: object) -> object:
        """Normalize and validate a callback value based on field-specific rules."""
        field = str(field_name or "").strip()
        if not field:
            return app_data

        if field == "scenario_id":
            return scenario_label_to_id(str(app_data))

        if field == "force_command_mode":
            return str(ui_defaults.canonical_force_command_mode(app_data))

        if field == "controller_input_filter_method":
            allowed_methods = {
                str(ui_defaults.canonical_input_filter_method(v)).strip().lower()
                for v in list(getattr(ui_defaults, "CONTROLLER_INPUT_FILTER_METHOD_ITEMS", ("lpf", "abg", "robust_lpf")))
            }
            value = str(ui_defaults.canonical_input_filter_method(app_data)).strip().lower()
            if value in allowed_methods:
                return value
            return str(
                ui_defaults.canonical_input_filter_method(
                    getattr(self.state, "controller_input_filter_method", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_METHOD)
                )
            ).strip().lower()

        strict_choice_fields = {
            "sensor_sign_mode": (
                {str(v).strip().lower() for v in ui_defaults.SENSOR_SIGN_MODES},
                str(ui_defaults.DEFAULT_SENSOR_SIGN_MODE_FALLBACK).strip().lower(),
                True,
            ),
            "sensor_noise_type": (
                {str(v).strip().lower() for v in ui_defaults.SENSOR_NOISE_TYPES},
                str(ui_defaults.DEFAULT_SENSOR_NOISE_TYPE).strip().lower(),
                True,
            ),
            "grasped_object_material_preset": (
                {
                    str(v).strip()
                    for v in list(getattr(ui_defaults, "OBJECT_MATERIAL_PRESET_ITEMS", (getattr(ui_defaults, "DEFAULT_OBJECT_MATERIAL_PRESET", "balanced"),)))
                },
                str(getattr(ui_defaults, "DEFAULT_OBJECT_MATERIAL_PRESET", "balanced")).strip(),
                False,
            ),
            "grasped_object_shape": (
                {str(v).strip() for v in list(getattr(ui_defaults, "OBJECT_SHAPE_OPTIONS", ("cube",)))},
                str(getattr(ui_defaults, "DEFAULT_OBJECT_SHAPE", "cube")).strip(),
                True,
            ),
            "grasped_object_size_preset": (
                {str(v).strip() for v in list(getattr(ui_defaults, "OBJECT_SIZE_PRESET_OPTIONS", ("medium",)))},
                str(getattr(ui_defaults, "DEFAULT_OBJECT_SIZE_PRESET", "medium")).strip(),
                True,
            ),
        }

        if field in strict_choice_fields:
            allowed_values, fallback, lower_case = strict_choice_fields[field]
            value = str(app_data or "").strip()
            if lower_case:
                value = value.lower()
            return value if value in allowed_values else fallback

        float_clamp_fields = {
            "scenario_end_time_s": (
                float(getattr(ui_defaults, "SCENARIO_END_TIME_MIN_S", 0.25)),
                float(getattr(ui_defaults, "SCENARIO_END_TIME_MAX_S", 60.0)),
                float(getattr(ui_defaults, "DEFAULT_SCENARIO_END_TIME_S", 8.0)),
            ),
            "scenario_max_force_n": (
                float(getattr(ui_defaults, "SCENARIO_MAX_FORCE_MIN_N", 0.05)),
                float(getattr(ui_defaults, "SCENARIO_MAX_FORCE_MAX_N", 25.0)),
                float(getattr(ui_defaults, "DEFAULT_SCENARIO_MAX_FORCE_N", 1.0)),
            ),
            "scenario_max_displacement_deg": (
                float(getattr(ui_defaults, "SCENARIO_MAX_DISPLACEMENT_MIN_DEG", 0.0)),
                float(getattr(ui_defaults, "SCENARIO_MAX_DISPLACEMENT_MAX_DEG", 90.0)),
                float(getattr(ui_defaults, "DEFAULT_SCENARIO_MAX_DISPLACEMENT_DEG", 30.0)),
            ),
            "gravity_scale": (
                ui_defaults.GRAVITY_SCALE_MIN,
                ui_defaults.GRAVITY_SCALE_MAX,
                ui_defaults.DEFAULT_GRAVITY_SCALE,
            ),
            "sensor_noise_scale": (
                ui_defaults.SENSOR_NOISE_SCALE_MIN,
                ui_defaults.SENSOR_NOISE_SCALE_MAX,
                ui_defaults.DEFAULT_SENSOR_NOISE_SCALE,
            ),
            "object_noise_scale": (
                ui_defaults.OBJECT_NOISE_SCALE_MIN,
                ui_defaults.OBJECT_NOISE_SCALE_MAX,
                ui_defaults.DEFAULT_OBJECT_NOISE_SCALE,
            ),
            "mpc_lf": (ui_defaults.MPC_LF_MIN, ui_defaults.MPC_LF_MAX, ui_defaults.DEFAULT_MPC_LF),
            "mpc_ld": (ui_defaults.MPC_LD_MIN, ui_defaults.MPC_LD_MAX, ui_defaults.DEFAULT_MPC_LD),
            "mpc_q": (ui_defaults.MPC_Q_MIN, ui_defaults.MPC_Q_MAX, ui_defaults.DEFAULT_MPC_Q),
            "mpc_r": (ui_defaults.MPC_R_MIN, ui_defaults.MPC_R_MAX, ui_defaults.DEFAULT_MPC_R),
            "pre_contact_velocity_scale": (
                ui_defaults.PRE_CONTACT_VELOCITY_SCALE_MIN,
                ui_defaults.PRE_CONTACT_VELOCITY_SCALE_MAX,
                getattr(self.state, "pre_contact_velocity_scale", ui_defaults.DEFAULT_PRE_CONTACT_VELOCITY_SCALE),
            ),
            "plot_auto_pad_ratio": (
                ui_defaults.PLOT_AUTO_PAD_RATIO_MIN,
                ui_defaults.PLOT_AUTO_PAD_RATIO_MAX,
                ui_defaults.DEFAULT_PLOT_AUTO_PAD_RATIO,
            ),
            "controller_input_filter_alpha": (
                ui_defaults.CONTROLLER_INPUT_FILTER_ALPHA_MIN,
                ui_defaults.CONTROLLER_INPUT_FILTER_ALPHA_MAX,
                getattr(self.state, "controller_input_filter_alpha", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ALPHA),
            ),
            "controller_input_filter_beta": (
                ui_defaults.CONTROLLER_INPUT_FILTER_BETA_MIN,
                ui_defaults.CONTROLLER_INPUT_FILTER_BETA_MAX,
                getattr(self.state, "controller_input_filter_beta", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_BETA),
            ),
            "controller_input_filter_gamma": (
                ui_defaults.CONTROLLER_INPUT_FILTER_GAMMA_MIN,
                ui_defaults.CONTROLLER_INPUT_FILTER_GAMMA_MAX,
                getattr(self.state, "controller_input_filter_gamma", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_GAMMA),
            ),
            "controller_sampling_rate_hz": (
                ui_defaults.CONTROLLER_SAMPLING_RATE_MIN_HZ,
                ui_defaults.CONTROLLER_SAMPLING_RATE_MAX_HZ,
                getattr(self.state, "controller_sampling_rate_hz", ui_defaults.DEFAULT_CONTROLLER_SAMPLING_RATE_HZ),
            ),
        }

        if field in float_clamp_fields:
            lo, hi, fallback = float_clamp_fields[field]
            return self._clamp_float(app_data, lo, hi, fallback)

        if field == "position_target":
            lo, hi = self._position_target_bounds
            return self._clamp_float(app_data, lo, hi, ui_defaults.DEFAULT_POSITION_TARGET)

        if field.startswith("sensor_noise_") and field.endswith("_enabled"):
            return bool(app_data)

        if field.startswith("sensor_noise_") and field.endswith("_scale"):
            return self._clamp_float(
                app_data,
                ui_defaults.SENSOR_NOISE_SCALE_MIN,
                ui_defaults.SENSOR_NOISE_SCALE_MAX,
                0.0,
            )

        if field == "mpc_horizon":
            try:
                parsed = int(app_data)
            except (TypeError, ValueError):
                parsed = int(ui_defaults.DEFAULT_MPC_HORIZON)
            return int(np.clip(parsed, ui_defaults.MPC_HORIZON_MIN, ui_defaults.MPC_HORIZON_MAX))

        return app_data

    def _apply_var_side_effects(self, field_name: str, app_data: object) -> None:
        """Trigger side effects (reset, persistence, UI sync) after a state field changes."""
        field = str(field_name or "").strip()
        if not field:
            return

        if field == "xml_file":
            self._handle_xml_file_change(str(app_data))
        elif field == "scenario_id":
            with self.state.lock:
                active_scenario_id = str(getattr(self.state, "scenario_id", ui_defaults.DEFAULT_SCENARIO_ID) or ui_defaults.DEFAULT_SCENARIO_ID)
            self._scenario_tuning_edit_id = active_scenario_id
            self._set_active_scenario_runtime_tuning(active_scenario_id)
            self._sync_scenario_runtime_tuning_ui()
            self.state.save_sensor_preferences()
            self._trigger_reset()
        elif field in {"scenario_end_time_s", "scenario_max_force_n", "scenario_max_displacement_deg"}:
            tuning_key_for_field = {
                "scenario_end_time_s": "end_time_s",
                "scenario_max_force_n": "max_force_n",
                "scenario_max_displacement_deg": "max_displacement_deg",
            }
            ui_widget_for_field = {
                "scenario_end_time_s": "ui_scenario_end_time_s",
                "scenario_max_force_n": "ui_scenario_max_force_n",
                "scenario_max_displacement_deg": "ui_scenario_max_displacement_deg",
            }
            default_for_field = {
                "scenario_end_time_s": float(getattr(ui_defaults, "DEFAULT_SCENARIO_END_TIME_S", 8.0)),
                "scenario_max_force_n": float(getattr(ui_defaults, "DEFAULT_SCENARIO_MAX_FORCE_N", 1.0)),
                "scenario_max_displacement_deg": float(getattr(ui_defaults, "DEFAULT_SCENARIO_MAX_DISPLACEMENT_DEG", 30.0)),
            }
            with self.state.lock:
                scenario_id = str(getattr(self.state, "scenario_id", ui_defaults.DEFAULT_SCENARIO_ID) or ui_defaults.DEFAULT_SCENARIO_ID)
                tuning_map = dict(getattr(self.state, "scenario_runtime_tuning", {}) or {})
                scenario_tuning = dict(tuning_map.get(scenario_id, {}) or {})
                scenario_tuning[tuning_key_for_field[field]] = float(
                    getattr(self.state, field, default_for_field[field])
                )
                tuning_map[scenario_id] = scenario_tuning
                self.state.scenario_runtime_tuning = tuning_map
            self.state.save_sensor_preferences()
            with self.state.lock:
                value = float(getattr(self.state, field, default_for_field[field]))
            self._set_ui_value_if_exists(ui_widget_for_field[field], value)
        elif field in {"gravity_scale", "sensor_sign_mode", "grasped_object_material_preset", "grasped_object_shape", "grasped_object_size_preset", "grasped_object_mass_kg", "grasped_object_mesh"}:
            self._request_full_env_reset(preserve_camera=True)
        elif field == "plot_show_legends":
            self._sync_plot_legend_visibility()
        elif field == "sensor_sync_all_tips":
            self.state.save_sensor_preferences()
            with self.state.lock:
                xml_rel = str(getattr(self.state, "xml_file", "") or "")
            self._sync_sensor_config_controls(xml_rel_path=xml_rel, reset_values=False)
        elif field in {"sensor_noise_type", "sensor_noise_scale", "object_noise_scale", "grasped_object_material_preset", "grasped_object_shape", "grasped_object_size_preset", "grasped_object_mass_kg", "grasped_object_mesh"} or field.startswith("sensor_noise_"):
            if field.startswith("sensor_noise_") and field not in {"sensor_noise_type", "sensor_noise_scale"}:
                with self.state.lock:
                    noise_type, noise_scale = self.state._primary_sensor_noise_component()
                    self.state.sensor_noise_type = str(noise_type)
                    self.state.sensor_noise_scale = float(noise_scale)
            self.state.save_sensor_preferences()
            if field.endswith("_enabled"):
                self._sync_sensor_noise_master_toggle()

        if field in {"control_mode", "controller_type", "force_command_mode"}:
            self._sync_controller_ui_visibility()
        if field == "controller_type":
            with self.state.lock:
                controller_type = str(getattr(self.state, "controller_type", ui_defaults.DEFAULT_CONTROLLER_TYPE) or ui_defaults.DEFAULT_CONTROLLER_TYPE)
                if controller_type == "MPC":
                    self.state.controller_input_filter_method = str(
                        ui_defaults.canonical_input_filter_method(
                            getattr(self.state, "mpc_controller_input_filter_method", ui_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_METHOD)
                        )
                    )
                    self.state.controller_input_filter_alpha = float(getattr(self.state, "mpc_controller_input_filter_alpha", ui_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_ALPHA))
                    self.state.controller_input_filter_beta = float(getattr(self.state, "mpc_controller_input_filter_beta", ui_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_BETA))
                    self.state.controller_input_filter_gamma = float(getattr(self.state, "mpc_controller_input_filter_gamma", ui_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_GAMMA))
                    self.state.controller_sampling_rate_hz = float(getattr(self.state, "mpc_controller_sampling_rate_hz", ui_defaults.DEFAULT_MPC_CONTROLLER_SAMPLING_RATE_HZ))
                else:
                    self.state.controller_input_filter_method = str(
                        ui_defaults.canonical_input_filter_method(
                            getattr(self.state, "pid_controller_input_filter_method", ui_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_METHOD)
                        )
                    )
                    self.state.controller_input_filter_alpha = float(getattr(self.state, "pid_controller_input_filter_alpha", ui_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_ALPHA))
                    self.state.controller_input_filter_beta = float(getattr(self.state, "pid_controller_input_filter_beta", ui_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_BETA))
                    self.state.controller_input_filter_gamma = float(getattr(self.state, "pid_controller_input_filter_gamma", ui_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_GAMMA))
                    self.state.controller_sampling_rate_hz = float(getattr(self.state, "pid_controller_sampling_rate_hz", ui_defaults.DEFAULT_PID_CONTROLLER_SAMPLING_RATE_HZ))
            self._set_ui_value_if_exists("ui_controller_input_filter_method", str(getattr(self.state, "controller_input_filter_method", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_METHOD)))
            self._set_ui_value_if_exists("ui_controller_input_filter_alpha", float(getattr(self.state, "controller_input_filter_alpha", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ALPHA)))
            self._set_ui_value_if_exists("ui_controller_input_filter_beta", float(getattr(self.state, "controller_input_filter_beta", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_BETA)))
            self._set_ui_value_if_exists("ui_controller_input_filter_gamma", float(getattr(self.state, "controller_input_filter_gamma", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_GAMMA)))
            self._set_ui_value_if_exists("ui_controller_sampling_rate_hz", float(getattr(self.state, "controller_sampling_rate_hz", ui_defaults.DEFAULT_CONTROLLER_SAMPLING_RATE_HZ)))
            self.state.save_sensor_preferences()
        if field in {
            "controller_input_filter_method",
            "controller_input_filter_alpha",
            "controller_input_filter_beta",
            "controller_input_filter_gamma",
            "controller_sampling_rate_hz",
        }:
            with self.state.lock:
                controller_type = str(getattr(self.state, "controller_type", ui_defaults.DEFAULT_CONTROLLER_TYPE) or ui_defaults.DEFAULT_CONTROLLER_TYPE)
                if controller_type == "MPC":
                    self.state.mpc_controller_input_filter_method = str(
                        ui_defaults.canonical_input_filter_method(
                            getattr(self.state, "controller_input_filter_method", ui_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_METHOD)
                        )
                    )
                    self.state.mpc_controller_input_filter_alpha = float(getattr(self.state, "controller_input_filter_alpha", ui_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_ALPHA))
                    self.state.mpc_controller_input_filter_beta = float(getattr(self.state, "controller_input_filter_beta", ui_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_BETA))
                    self.state.mpc_controller_input_filter_gamma = float(getattr(self.state, "controller_input_filter_gamma", ui_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_GAMMA))
                    self.state.mpc_controller_sampling_rate_hz = float(getattr(self.state, "controller_sampling_rate_hz", ui_defaults.DEFAULT_MPC_CONTROLLER_SAMPLING_RATE_HZ))
                else:
                    self.state.pid_controller_input_filter_method = str(
                        ui_defaults.canonical_input_filter_method(
                            getattr(self.state, "controller_input_filter_method", ui_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_METHOD)
                        )
                    )
                    self.state.pid_controller_input_filter_alpha = float(getattr(self.state, "controller_input_filter_alpha", ui_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_ALPHA))
                    self.state.pid_controller_input_filter_beta = float(getattr(self.state, "controller_input_filter_beta", ui_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_BETA))
                    self.state.pid_controller_input_filter_gamma = float(getattr(self.state, "controller_input_filter_gamma", ui_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_GAMMA))
                    self.state.pid_controller_sampling_rate_hz = float(getattr(self.state, "controller_sampling_rate_hz", ui_defaults.DEFAULT_PID_CONTROLLER_SAMPLING_RATE_HZ))
            self.state.save_sensor_preferences()

    def _sync_sensor_noise_master_toggle(self) -> None:
        """Sync the master noise toggle UI checkbox to SharedState."""
        with self.state.lock:
            master_enabled = bool(getattr(self.state, "sensor_noise_master_enabled", getattr(ui_defaults, "DEFAULT_SENSOR_NOISE_MASTER_ENABLED", False)))
        self._set_ui_value_if_exists("ui_noise_all_enabled", master_enabled)

    def _set_all_sensor_noise_components_enabled(
        self, sender: int | None = None, app_data: object | None = None, user_data: object | None = None
    ) -> None:
        """Set all sensor noise components enabled/disabled based on master toggle."""
        enabled = bool(app_data)
        with self.state.lock:
            self.state.sensor_noise_master_enabled = bool(enabled)
            noise_type, noise_scale = self.state._primary_sensor_noise_component()
            self.state.sensor_noise_type = str(noise_type)
            self.state.sensor_noise_scale = float(noise_scale)
        self._set_ui_value_if_exists("ui_noise_all_enabled", enabled)

        self.state.save_sensor_preferences()

    def _set_lift_slider(self, sender: int, app_data: float, user_data: object | None) -> None:
        """Set lift target from slider and update SharedState xml_control_values."""
        lift_spec = self._find_lift_spec()
        if lift_spec is None:
            return
        lift_name = str(lift_spec.get("actuator_name", "")).strip()
        if not lift_name:
            return
        lo = float(lift_spec.get("min_value", ui_defaults.DEFAULT_LIFT_TARGET_MIN))
        hi = float(lift_spec.get("max_value", ui_defaults.DEFAULT_LIFT_TARGET_MAX))
        target = float(np.clip(float(app_data), lo, hi))
        with self.state.lock:
            self.state.lift_target = target
            values = dict(getattr(self.state, "xml_control_values", {}) or {})
            values[lift_name] = target
            self.state.xml_control_values = values
        self._set_ui_value_if_exists("ui_lift_target", target)

    def _xml_control_specs(self) -> list:
        """Return the list of XML control specs from SharedState."""
        with self.state.lock:
            return list(getattr(self.state, "xml_control_specs", []))

    def _find_lift_spec(self) -> dict | None:
        """Return the actuator spec marked as lift, or None if not found."""
        specs = self._xml_control_specs()
        for spec in specs:
            if bool(spec.get("is_lift", False)):
                return spec
        return None

    @staticmethod
    def _is_finger_spec(spec: dict) -> bool:
        """Return True if the actuator spec is for a finger joint."""
        name = str(spec.get("actuator_name", "")).lower()
        joint = str(spec.get("joint_name", "")).lower()
        if bool(spec.get("is_lift", False)):
            return False
        tokens = ("finger", "grip", "claw", "left", "right", "prox", "dist", "j1", "j2")
        return any(t in name for t in tokens) or any(t in joint for t in tokens)

    def _sync_position_target_bounds(self) -> None:
        """Sync position target bounds from XML control specs."""
        specs = self._xml_control_specs()
        self._position_target_bounds = infer_position_target_bounds(
            specs,
            is_finger_spec=self._is_finger_spec,
            min_abs=0.2,
        )

    def _sync_position_target_slider_bounds(self) -> None:
        """Sync position target slider widget bounds from computed limits."""
        lo, hi = self._position_target_bounds
        for tag in ("ui_position_target",):
            if not dpg.does_item_exist(tag):
                continue
            dpg.configure_item(tag, min_value=float(lo), max_value=float(hi))
            curr = float(dpg.get_value(tag))
            dpg.set_value(tag, float(np.clip(curr, lo, hi)))

    def _refresh_xml_control_schema(self, xml_rel_path: str, reset_values: bool = False) -> None:
        """Refresh control specs from the given XML and update SharedState + UI."""
        specs = infer_runtime_actuator_controls(xml_rel_path)
        if not specs:
            lo, hi = infer_lift_target_bounds(xml_rel_path)
            specs = [
                {
                    "actuator_name": "cmd_lift",
                    "actuator_type": "position",
                    "joint_name": "lift_joint",
                    "min_value": float(lo),
                    "max_value": float(hi),
                    "default_value": 0.0 if (lo <= 0.0 <= hi) else float(0.5 * (lo + hi)),
                    "is_lift": True,
                }
            ]

        with self.state.lock:
            prev_values = dict(getattr(self.state, "xml_control_values", {}) or {})
            values = {}
            lift_name = ""
            for spec in specs:
                name = str(spec.get("actuator_name", "")).strip()
                if not name:
                    continue
                lo = float(spec.get("min_value", -1.0))
                hi = float(spec.get("max_value", 1.0))
                default_value = float(spec.get("default_value", 0.0))
                if reset_values:
                    chosen = default_value
                else:
                    chosen = prev_values.get(name, default_value)
                values[name] = float(np.clip(float(chosen), lo, hi))
                if bool(spec.get("is_lift", False)) and not lift_name:
                    lift_name = name

            self.state.xml_control_specs = specs
            self.state.xml_control_values = values
            self.state.lift_control_name = lift_name

            if lift_name and lift_name in values:
                lift_spec = next((s for s in specs if s.get("actuator_name") == lift_name), None)
                if lift_spec is not None:
                    lo = float(lift_spec.get("min_value", ui_defaults.DEFAULT_LIFT_TARGET_MIN))
                    hi = float(lift_spec.get("max_value", ui_defaults.DEFAULT_LIFT_TARGET_MAX))
                    self.state.lift_target_min = lo
                    self.state.lift_target_max = hi
                    self.state.lift_target = float(np.clip(float(values[lift_name]), lo, hi))

        self._sync_position_target_bounds()
        self._sync_position_target_slider_bounds()
        self._sync_xml_secondary_controls()
        if dpg.does_item_exist("ui_lift_target"):
            with self.state.lock:
                lo = float(getattr(self.state, "lift_target_min", ui_defaults.DEFAULT_LIFT_TARGET_MIN))
                hi = float(getattr(self.state, "lift_target_max", ui_defaults.DEFAULT_LIFT_TARGET_MAX))
                lift_value = float(getattr(self.state, "lift_target", ui_defaults.DEFAULT_LIFT_TARGET))
            dpg.configure_item("ui_lift_target", min_value=lo, max_value=hi)
            dpg.set_value("ui_lift_target", float(np.clip(lift_value, lo, hi)))

    def _set_xml_control_value(self, sender, app_data, user_data):
        actuator_name = str(user_data)
        value = float(app_data)

        with self.state.lock:
            values = dict(getattr(self.state, "xml_control_values", {}) or {})
            values[actuator_name] = value
            self.state.xml_control_values = values

            lift_name = str(getattr(self.state, "lift_control_name", "") or "")
            if actuator_name == lift_name:
                lo = float(getattr(self.state, "lift_target_min", ui_defaults.DEFAULT_LIFT_TARGET_MIN))
                hi = float(getattr(self.state, "lift_target_max", ui_defaults.DEFAULT_LIFT_TARGET_MAX))
                self.state.lift_target = float(np.clip(value, lo, hi))

    def _is_secondary_xml_spec(self, spec):
        if bool(spec.get("is_lift", False)):
            return False
        if self._is_finger_spec(spec):
            return False
        return True

    def _sync_xml_secondary_controls(self):
        if not dpg.does_item_exist(self.xml_control_group_tag):
            return

        with self.state.lock:
            specs = list(getattr(self.state, "xml_control_specs", []))
            values = dict(getattr(self.state, "xml_control_values", {}) or {})

        secondary_specs = [s for s in specs if self._is_secondary_xml_spec(s)]
        active_names = {str(s.get("actuator_name", "")).strip() for s in secondary_specs}
        active_names.discard("")

        for name in list(self.xml_secondary_control_tags.keys()):
            if name in active_names:
                continue
            tag = self.xml_secondary_control_tags.pop(name)
            if dpg.does_item_exist(tag):
                dpg.delete_item(tag)

        for spec in secondary_specs:
            name = str(spec.get("actuator_name", "")).strip()
            if not name:
                continue
            lo = float(spec.get("min_value", -1.0))
            hi = float(spec.get("max_value", 1.0))
            default_value = float(spec.get("default_value", 0.0))
            value = float(np.clip(float(values.get(name, default_value)), lo, hi))

            tag = self.xml_secondary_control_tags.get(name)
            if tag is None or not dpg.does_item_exist(tag):
                tag = f"ui_xml_ctrl_{self._safe_tag(name)}"
                self.xml_secondary_control_tags[name] = tag
                dpg.add_slider_float(
                    label=name,
                    default_value=value,
                    min_value=lo,
                    max_value=hi,
                    format="%.4f",
                    callback=self._set_xml_control_value,
                    user_data=name,
                    width=220,
                    parent=self.xml_control_group_tag,
                    tag=tag,
                )
            else:
                dpg.configure_item(tag, min_value=lo, max_value=hi)
                dpg.set_value(tag, value)

        has_secondary = bool(secondary_specs)
        self._set_ui_visibility_if_exists("ui_xml_control_section", has_secondary)
        self._set_ui_visibility_if_exists("ui_xml_control_empty", not has_secondary)

    @staticmethod
    def _default_model_for_sensor_name(sensor_name):
        lname = str(sensor_name or "").lower()
        if any(token in lname for token in ("tactile", "touch", "tip")):
            return "N1"
        return "ideal"

    @staticmethod
    def _is_tactile_tip_sensor_name(sensor_name):
        lname = str(sensor_name or "").lower()
        has_tip = "tip" in lname
        has_tactile = ("tactile" in lname) or ("touch" in lname)
        return bool(has_tip and has_tactile)

    @classmethod
    def _sensor_sync_group_signature(cls, sensor_name):
        return build_sensor_sync_group_signature(
            str(sensor_name),
            modality_token_map=cls._SENSOR_MODALITY_TOKEN_MAP,
            descriptor_tokens=cls._SENSOR_GROUP_DESCRIPTOR_TOKENS,
            side_tokens=cls._SENSOR_SIDE_TOKENS,
        )

    @classmethod
    def _sensor_sync_group_map(cls, sensor_names):
        return build_sensor_sync_group_map(
            list(sensor_names or []),
            modality_token_map=cls._SENSOR_MODALITY_TOKEN_MAP,
            descriptor_tokens=cls._SENSOR_GROUP_DESCRIPTOR_TOKENS,
            side_tokens=cls._SENSOR_SIDE_TOKENS,
        )

    @classmethod
    def _sensor_sync_representatives(cls, sensor_names):
        return build_sensor_sync_representatives(
            list(sensor_names or []),
            modality_token_map=cls._SENSOR_MODALITY_TOKEN_MAP,
            descriptor_tokens=cls._SENSOR_GROUP_DESCRIPTOR_TOKENS,
            side_tokens=cls._SENSOR_SIDE_TOKENS,
        )

    @classmethod
    def _synced_sensor_peers_for_source(cls, src_sensor, candidate_names):
        return build_synced_sensor_peers_for_source(
            str(src_sensor),
            list(candidate_names or []),
            modality_token_map=cls._SENSOR_MODALITY_TOKEN_MAP,
            descriptor_tokens=cls._SENSOR_GROUP_DESCRIPTOR_TOKENS,
            side_tokens=cls._SENSOR_SIDE_TOKENS,
        )

    @classmethod
    def _sensor_row_label(cls, sensor_name, *, sync_all, group_map):
        return build_sensor_row_label(
            str(sensor_name),
            sync_all=bool(sync_all),
            group_map=group_map,
            modality_token_map=cls._SENSOR_MODALITY_TOKEN_MAP,
            descriptor_tokens=cls._SENSOR_GROUP_DESCRIPTOR_TOKENS,
            side_tokens=cls._SENSOR_SIDE_TOKENS,
        )

    @staticmethod
    def _sensor_model_family(model_name):
        stem = Path(str(model_name or "").strip()).stem
        if stem.lower().startswith("sensor_"):
            stem = stem[7:]
        family = stem.split("_", 1)[0].upper() if stem else ""
        return family or "IDEAL"

    @staticmethod
    def _sensor_family_display_name(family_name):
        family = str(family_name or "").strip().upper()
        if not family or family == "IDEAL":
            return "ideal"
        return family

    @classmethod
    def _build_sensor_model_name(cls, family_name):
        family = str(family_name or "ideal").strip().upper()
        if not family or family == "IDEAL":
            return "ideal"
        return family

    def _sensor_family_items(self):
        family_items = ["ideal"]
        seen = {"IDEAL"}
        for model_name in self._sensor_model_items():
            family = self._sensor_model_family(model_name)
            if family in seen:
                continue
            seen.add(family)
            family_items.append(family)
        return family_items

    @staticmethod
    def _sensor_tip_body_items():
        return list(sensor_defaults.TIP_BODY_TYPE_OPTIONS)

    @staticmethod
    def _normalize_tip_body_type(raw_value):
        return sensor_defaults.canonical_tip_body_type(raw_value)

    @staticmethod
    def _tip_profile_field_for_body(tip_body_type):
        return "tip_material_profile"

    @staticmethod
    def _tip_profile_items_for_body(tip_body_type):
        return list(sensor_defaults.TIP_MATERIAL_PROFILE_OPTIONS)

    @staticmethod
    def _canonical_tip_profile_for_body(tip_body_type, profile_name):
        return sensor_defaults.canonical_tip_material_profile(profile_name)

    @staticmethod
    def _default_tip_profile_for_family_and_body(family_name, tip_body_type):
        _ = sensor_defaults.canonical_tip_body_type(tip_body_type)
        return sensor_defaults.default_tip_material_profile_for_family(family_name)

    @staticmethod
    def _tip_material_defaults_for_profile(profile_name):
        profile = sensor_defaults.canonical_tip_material_profile(profile_name)
        params = sensor_defaults.tip_material_profile_params(profile)
        young = float(params.get("young", "2.4e4"))
        damping = float(params.get("damping", "0.06"))
        poisson = float(params.get("poisson", "0.35")) if "poisson" in params else 0.35
        return {
            "tip_material_profile": profile,
            "young": young,
            "damping": damping,
            "poisson": poisson,
        }

    @staticmethod
    def _tip_material_value_from_cfg(cfg, key, fallback):
        try:
            return float(cfg.get(key, fallback))
        except (TypeError, ValueError, AttributeError):
            return float(fallback)

    def _resolve_tip_profile_for_sensor_cfg(self, cfg, *, tip_body_type, family_name):
        if not isinstance(cfg, dict):
            return self._default_tip_profile_for_family_and_body(family_name, tip_body_type)

        if str(cfg.get("tip_material_profile_mode", "")).strip().lower() == self._TIP_MATERIAL_PROFILE_CUSTOM:
            return self._TIP_MATERIAL_PROFILE_CUSTOM

        raw_value = cfg.get("tip_material_profile", None)

        if raw_value is None:
            return self._default_tip_profile_for_family_and_body(family_name, tip_body_type)
        return self._canonical_tip_profile_for_body(tip_body_type, raw_value)

    def _active_tip_sensor_names(self):
        with self.state.lock:
            overrides = dict(getattr(self.state, "sensor_model_overrides", {}) or {})

        names = sorted([name for name in overrides.keys() if self._is_tactile_tip_sensor_name(name)])
        if names:
            return names

        fallback = sorted([name for name in self.sensor_row_tags.keys() if self._is_tactile_tip_sensor_name(name)])
        return fallback

    def _update_tip_sensor_overrides(
        self,
        sensor_name,
        *,
        family_name=None,
        channel_idx=None,
        tip_body_type=None,
        tip_profile=None,
        material_params=None,
    ):
        src_sensor = str(sensor_name or "").strip()
        if not src_sensor:
            return []

        changed = False
        with self.state.lock:
            sync_all = bool(getattr(self.state, "sensor_sync_all_tips", ui_defaults.DEFAULT_SENSOR_SYNC_ALL_TIPS))
            overrides = dict(getattr(self.state, "sensor_model_overrides", {}) or {})

            tip_names = sorted([name for name in overrides.keys() if self._is_tactile_tip_sensor_name(name)])
            for visible_name in self.sensor_row_tags.keys():
                if self._is_tactile_tip_sensor_name(visible_name) and visible_name not in tip_names:
                    tip_names.append(str(visible_name))
            tip_names = sorted(set(tip_names))
            if src_sensor not in tip_names:
                tip_names.append(src_sensor)
                tip_names = sorted(tip_names)

            if sync_all:
                target_names = self._synced_sensor_peers_for_source(src_sensor, tip_names)
            else:
                target_names = [src_sensor]

            for target_sensor in target_names:
                prev = dict(overrides.get(target_sensor, {}) or {})
                prev_model = str(prev.get("model", self._default_model_for_sensor_name(target_sensor)) or "ideal").strip() or "ideal"
                prev_family = self._sensor_model_family(prev_model)

                prev_tip_body = prev.get("tip_body", prev.get("tip_body_type", sensor_defaults.DEFAULT_TIP_BODY_TYPE))
                prev_tip_body = self._normalize_tip_body_type(prev_tip_body)
                prev_tip_profile = self._resolve_tip_profile_for_sensor_cfg(
                    prev,
                    tip_body_type=prev_tip_body,
                    family_name=prev_family,
                )
                has_tip_body_field = ("tip_body" in prev) or ("tip_body_type" in prev)
                has_tip_profile_field = any(
                    key in prev for key in ("tip_material_profile",)
                )
                prev_profile_mode = str(prev.get("tip_material_profile_mode", "")).strip().lower()
                was_custom = prev_profile_mode == self._TIP_MATERIAL_PROFILE_CUSTOM

                next_family = prev_family if family_name is None else ("ideal" if str(family_name).lower() == "ideal" else str(family_name).upper())

                try:
                    prev_channel_idx = int(prev.get("channel", 0))
                except (TypeError, ValueError):
                    prev_channel_idx = 0
                next_channel_idx = max(0, int(prev_channel_idx if channel_idx is None else channel_idx))

                next_tip_body = prev_tip_body if tip_body_type is None else self._normalize_tip_body_type(tip_body_type)
                family_changed = bool(family_name is not None and next_family != prev_family)
                tip_body_changed = bool(tip_body_type is not None and next_tip_body != prev_tip_body)

                if tip_profile is not None:
                    next_tip_profile = self._canonical_tip_profile_for_body(next_tip_body, tip_profile)
                elif family_changed or tip_body_changed:
                    next_tip_profile = self._default_tip_profile_for_family_and_body(next_family, next_tip_body)
                else:
                    next_tip_profile = self._resolve_tip_profile_for_sensor_cfg(
                        prev,
                        tip_body_type=next_tip_body,
                        family_name=next_family,
                    )

                resolved_profile_for_defaults = next_tip_profile
                if resolved_profile_for_defaults == self._TIP_MATERIAL_PROFILE_CUSTOM:
                    resolved_profile_for_defaults = self._default_tip_profile_for_family_and_body(next_family, next_tip_body)
                profile_defaults = self._tip_material_defaults_for_profile(resolved_profile_for_defaults)
                preset_changed = bool(tip_profile is not None and next_tip_profile != prev_tip_profile)

                extra_cfg = {
                    k: v
                    for k, v in prev.items()
                    if k
                    not in {
                        "model",
                        "channel",
                        "tip_body_type",
                        "tip_body",
                        "tip_material_profile",
                        "tip_contact_profile",
                        "contact_profile",
                    }
                }

                if preset_changed:
                    # Preset selection should reset per-field material edits to preset defaults.
                    extra_cfg.pop("young", None)
                    extra_cfg.pop("damping", None)
                    extra_cfg.pop("poisson", None)

                if isinstance(material_params, dict):
                    for mat_key in ("young", "damping", "poisson"):
                        if mat_key in material_params:
                            extra_cfg[mat_key] = float(material_params[mat_key])

                model_name = self._build_sensor_model_name(next_family)
                next_cfg = {
                    "model": model_name,
                    "channel": next_channel_idx,
                    **extra_cfg,
                }
                should_set_tip_body = (tip_body_type is not None) or has_tip_body_field
                if (
                    tip_body_type is not None
                    and not has_tip_body_field
                    and next_tip_body == sensor_defaults.DEFAULT_TIP_BODY_TYPE
                ):
                    should_set_tip_body = False
                if should_set_tip_body:
                    next_cfg["tip_body"] = next_tip_body

                should_set_tip_profile = preset_changed or family_changed or tip_body_changed or has_tip_profile_field
                if should_set_tip_profile:
                    tip_profile_field = self._tip_profile_field_for_body(next_tip_body)
                    next_cfg[tip_profile_field] = resolved_profile_for_defaults

                if preset_changed:
                    next_cfg["young"] = float(profile_defaults["young"])
                    next_cfg["damping"] = float(profile_defaults["damping"])
                    next_cfg["poisson"] = float(profile_defaults["poisson"])
                    next_cfg["tip_material_profile_mode"] = "profile"
                elif family_changed or tip_body_changed:
                    next_cfg["tip_material_profile_mode"] = "profile"
                elif was_custom:
                    next_cfg["tip_material_profile_mode"] = "custom"

                if isinstance(material_params, dict):
                    next_cfg["tip_material_profile_mode"] = "custom"
                    next_cfg["tip_material_profile"] = resolved_profile_for_defaults

                prev_cfg = dict(overrides.get(target_sensor, {}) or {})
                if prev_cfg != next_cfg:
                    overrides[target_sensor] = next_cfg
                    changed = True

            if changed:
                self.state.sensor_model_overrides = overrides

        return list(target_names), bool(changed)

    def _sensor_model_items(self):
        models = list_sensor_model_options()
        filtered = []
        for model_name in models:
            lname = str(model_name).lower()
            if ("human" in lname) or ("temp" in lname):
                continue
            filtered.append(str(model_name))

        if "ideal" not in filtered:
            filtered.insert(0, "ideal")

        seen = set()
        ordered = []
        for model_name in filtered:
            key = str(model_name).strip()
            if not key or key in seen:
                continue
            seen.add(key)
            ordered.append(key)
        return ordered

    def _normalize_sensor_overrides_for_xml(self, xml_rel_path, reset_values=False):
        xml_rel = str(xml_rel_path or "").strip()
        xml_path = ASSETS_DIR / xml_rel if xml_rel else None
        available = sorted(available_sensor_names_from_xml(xml_path)) if xml_path else []
        available_set = set(available)

        with self.state.lock:
            existing = dict(getattr(self.state, "sensor_model_overrides", {}) or {})

        normalized = {}
        if not reset_values:
            for sensor_name, cfg in existing.items():
                if sensor_name not in available_set or not isinstance(cfg, dict):
                    continue
                model_name = str(cfg.get("model", "") or "").strip()
                if not model_name:
                    continue

                family_name = self._sensor_model_family(model_name)
                try:
                    channel_idx = int(cfg.get("channel", 0))
                except (TypeError, ValueError):
                    channel_idx = 0
                extra_cfg = {k: v for k, v in cfg.items() if k not in {"model", "channel"}}

                raw_tip_body = extra_cfg.pop("tip_body", extra_cfg.pop("tip_body_type", None))
                if raw_tip_body is not None:
                    extra_cfg["tip_body"] = self._normalize_tip_body_type(raw_tip_body)
                legacy_profile_keys = [
                    key
                    for key in ("tip_contact_profile", "contact_profile", "material_profile")
                    if key in extra_cfg
                ]
                if legacy_profile_keys:
                    raise ValueError(
                        "Legacy tip profile keys are not supported: "
                        + ", ".join(sorted(legacy_profile_keys))
                        + ". Use tip_material_profile only."
                    )

                raw_tip_material_profile = extra_cfg.pop("tip_material_profile", None)
                if raw_tip_material_profile is not None:
                    extra_cfg["tip_material_profile"] = sensor_defaults.canonical_tip_material_profile(raw_tip_material_profile)
                normalized[str(sensor_name)] = {
                    "model": self._build_sensor_model_name(family_name),
                    "channel": max(0, channel_idx),
                    **extra_cfg,
                }

        with self.state.lock:
            self.state.sensor_model_overrides = normalized

        return available

    def _apply_sensor_override_update(
        self,
        sensor_name,
        *,
        family_name=None,
        channel_idx=None,
        tip_body_type=None,
        tip_profile=None,
        material_params=None,
    ):
        _, changed = self._update_tip_sensor_overrides(
            sensor_name,
            family_name=family_name,
            channel_idx=channel_idx,
            tip_body_type=tip_body_type,
            tip_profile=tip_profile,
            material_params=material_params,
        )
        if not changed:
            return

        self.state.save_sensor_preferences()
        with self.state.lock:
            xml_rel = str(getattr(self.state, "xml_file", "") or "")
        self._sync_sensor_config_controls(xml_rel_path=xml_rel, reset_values=False)
        self._request_full_env_reset(preserve_camera=True)

    def _set_sensor_model_override(self, sender, app_data, user_data):
        sensor_name = str(user_data or "").strip()
        if not sensor_name:
            return
        selected_family = str(app_data or "ideal").strip() or "ideal"
        self._apply_sensor_override_update(sensor_name, family_name=selected_family)

    def _set_sensor_tip_body_override(self, sender, app_data, user_data):
        sensor_name = str(user_data or "").strip()
        if not sensor_name:
            return
        selected = self._normalize_tip_body_type(app_data)
        self._apply_sensor_override_update(sensor_name, tip_body_type=selected)

    def _set_sensor_tip_profile_override(self, sender, app_data, user_data):
        sensor_name = str(user_data or "").strip()
        if not sensor_name:
            return
        if str(app_data or "").strip().lower() == self._TIP_MATERIAL_PROFILE_CUSTOM:
            return
        self._apply_sensor_override_update(sensor_name, tip_profile=app_data)

    def _set_sensor_tip_material_scalar(self, sender, app_data, user_data):
        if not isinstance(user_data, tuple) or len(user_data) != 2:
            return
        sensor_name = str(user_data[0] or "").strip()
        field_name = str(user_data[1] or "").strip()
        if not sensor_name or field_name not in {"young", "damping", "poisson"}:
            return

        try:
            raw = float(app_data)
        except (TypeError, ValueError):
            return

        if field_name == "young":
            bounded = float(np.clip(raw, 1e3, 2e5))
        elif field_name == "damping":
            bounded = float(np.clip(raw, 0.0, 0.35))
        else:
            bounded = float(np.clip(raw, 0.0, 0.49))

        self._apply_sensor_override_update(sensor_name, material_params={field_name: bounded})

    def _toggle_pin_previous_run_mode(self, sender=None, app_data=None, user_data=None):
        enabled = bool(app_data)
        self.pin_previous_run_mode = enabled
        self._set_ui_visibility_if_exists(self.pin_previous_run_button_tag, enabled)

    def _pin_current_run_as_previous(self, sender=None, app_data=None, user_data=None):
        before = self.previous_run_snapshot
        self._capture_previous_run_snapshot()
        after = self.previous_run_snapshot
        if isinstance(after, dict) and after is not before:
            self._last_plotted_t = None

    def _sync_sensor_config_controls(self, xml_rel_path=None, reset_values=False):
        if not dpg.does_item_exist(self.sensor_control_group_tag):
            return

        if xml_rel_path is None:
            with self.state.lock:
                xml_rel_path = str(getattr(self.state, "xml_file", "") or "")

        sensor_names = self._normalize_sensor_overrides_for_xml(xml_rel_path, reset_values=reset_values)
        sensor_names = [s for s in sensor_names if self._is_tactile_tip_sensor_name(s)]
        with self.state.lock:
            sync_all = bool(getattr(self.state, "sensor_sync_all_tips", ui_defaults.DEFAULT_SENSOR_SYNC_ALL_TIPS))

        sensor_group_map = self._sensor_sync_group_map(sensor_names)
        visible_sensor_names = self._sensor_sync_representatives(sensor_names) if sync_all else list(sensor_names)
        active_names = set(visible_sensor_names)

        for sensor_name in list(self.sensor_row_tags.keys()):
            if sensor_name in active_names:
                continue
            row_tag = self.sensor_row_tags.pop(sensor_name)
            if dpg.does_item_exist(row_tag):
                dpg.delete_item(row_tag)
            self.sensor_model_combo_tags.pop(sensor_name, None)
            self.sensor_tip_profile_combo_tags.pop(sensor_name, None)
            self.sensor_tip_body_combo_tags.pop(sensor_name, None)
            self.sensor_tip_young_tags.pop(sensor_name, None)
            self.sensor_tip_damping_tags.pop(sensor_name, None)
            self.sensor_tip_poisson_tags.pop(sensor_name, None)

        with self.state.lock:
            overrides = dict(getattr(self.state, "sensor_model_overrides", {}) or {})

        recommended = auto_sensor_overrides_for_xml(
            xml_rel_path=str(xml_rel_path or ""),
            available_sensors=list(sensor_names),
        )

        family_items = self._sensor_family_items()
        tip_body_items = self._sensor_tip_body_items()
        for sensor_name in visible_sensor_names:
            cfg = dict(overrides.get(sensor_name, {}) or {})
            rec_cfg = dict(recommended.get(sensor_name, {}) or {})
            model_name = str(cfg.get("model", rec_cfg.get("model", self._default_model_for_sensor_name(sensor_name))) or "ideal")

            family_name = self._sensor_model_family(model_name)
            display_family_name = self._sensor_family_display_name(family_name)

            tip_body_value = cfg.get("tip_body", cfg.get("tip_body_type", rec_cfg.get("tip_body", sensor_defaults.DEFAULT_TIP_BODY_TYPE)))
            tip_body_value = self._normalize_tip_body_type(tip_body_value)

            family_combo_items = list(family_items)
            if display_family_name not in family_combo_items:
                family_combo_items.append(display_family_name)
            merged_cfg = dict(rec_cfg)
            merged_cfg.update(cfg)
            tip_profile_items = self._tip_profile_items_for_body(tip_body_value)
            tip_profile_value = self._resolve_tip_profile_for_sensor_cfg(
                merged_cfg,
                tip_body_type=tip_body_value,
                family_name=family_name,
            )
            if tip_profile_value == self._TIP_MATERIAL_PROFILE_CUSTOM:
                tip_profile_items.append(self._TIP_MATERIAL_PROFILE_CUSTOM)
            if tip_profile_value not in tip_profile_items:
                tip_profile_items.append(tip_profile_value)

            profile_for_defaults = tip_profile_value
            if profile_for_defaults == self._TIP_MATERIAL_PROFILE_CUSTOM:
                profile_for_defaults = self._default_tip_profile_for_family_and_body(family_name, tip_body_value)
            profile_defaults = self._tip_material_defaults_for_profile(profile_for_defaults)
            young_value = self._tip_material_value_from_cfg(merged_cfg, "young", profile_defaults["young"])
            damping_value = self._tip_material_value_from_cfg(merged_cfg, "damping", profile_defaults["damping"])
            poisson_value = self._tip_material_value_from_cfg(merged_cfg, "poisson", profile_defaults["poisson"])

            row_tag = self.sensor_row_tags.get(sensor_name)
            combo_tag = self.sensor_model_combo_tags.get(sensor_name)
            tip_profile_tag = self.sensor_tip_profile_combo_tags.get(sensor_name)
            tip_body_tag = self.sensor_tip_body_combo_tags.get(sensor_name)
            young_tag = self.sensor_tip_young_tags.get(sensor_name)
            damping_tag = self.sensor_tip_damping_tags.get(sensor_name)
            poisson_tag = self.sensor_tip_poisson_tags.get(sensor_name)
            row_label = self._sensor_row_label(sensor_name, sync_all=sync_all, group_map=sensor_group_map)

            if row_tag is None or not dpg.does_item_exist(row_tag):
                row_tag = f"ui_sensor_row_{self._safe_tag(sensor_name)}"
                combo_tag = f"ui_sensor_family_{self._safe_tag(sensor_name)}"
                tip_profile_tag = f"ui_sensor_tip_profile_{self._safe_tag(sensor_name)}"
                tip_body_tag = f"ui_sensor_tip_body_{self._safe_tag(sensor_name)}"
                young_tag = f"ui_sensor_tip_young_{self._safe_tag(sensor_name)}"
                damping_tag = f"ui_sensor_tip_damping_{self._safe_tag(sensor_name)}"
                poisson_tag = f"ui_sensor_tip_poisson_{self._safe_tag(sensor_name)}"
                self.sensor_row_tags[sensor_name] = row_tag
                self.sensor_model_combo_tags[sensor_name] = combo_tag
                self.sensor_tip_profile_combo_tags[sensor_name] = tip_profile_tag
                self.sensor_tip_body_combo_tags[sensor_name] = tip_body_tag
                self.sensor_tip_young_tags[sensor_name] = young_tag
                self.sensor_tip_damping_tags[sensor_name] = damping_tag
                self.sensor_tip_poisson_tags[sensor_name] = poisson_tag

                with dpg.tree_node(
                    label=row_label,
                    parent=self.sensor_control_group_tag,
                    tag=row_tag,
                    default_open=False,
                ):
                    dpg.add_combo(
                        family_combo_items,
                        label="Family",
                        default_value=display_family_name,
                        width=190,
                        callback=self._set_sensor_model_override,
                        user_data=sensor_name,
                        tag=combo_tag,
                    )
                    dpg.add_combo(
                        tip_body_items,
                        label="Body Backend",
                        default_value=tip_body_value,
                        width=190,
                        callback=self._set_sensor_tip_body_override,
                        user_data=sensor_name,
                        tag=tip_body_tag,
                    )
                    dpg.add_combo(
                        tip_profile_items,
                        label="Material Profile",
                        default_value=tip_profile_value,
                        width=190,
                        callback=self._set_sensor_tip_profile_override,
                        user_data=sensor_name,
                        tag=tip_profile_tag,
                    )
                    with dpg.tree_node(
                        label="Material Sliders",
                        default_open=False,
                        bullet=True,
                        tag=f"ui_sensor_material_roll_{self._safe_tag(sensor_name)}",
                    ):
                        dpg.add_slider_float(
                            label="Young's Modulus",
                            default_value=float(np.clip(young_value, 1e3, 2e5)),
                            min_value=1e3,
                            max_value=2e5,
                            format="%.0f",
                            callback=self._set_sensor_tip_material_scalar,
                            user_data=(sensor_name, "young"),
                            width=190,
                            tag=young_tag,
                        )
                        dpg.add_slider_float(
                            label="Damping",
                            default_value=float(np.clip(damping_value, 0.0, 0.35)),
                            min_value=0.0,
                            max_value=0.35,
                            format="%.4f",
                            callback=self._set_sensor_tip_material_scalar,
                            user_data=(sensor_name, "damping"),
                            width=190,
                            tag=damping_tag,
                        )
                        dpg.add_slider_float(
                            label="Poisson",
                            default_value=float(np.clip(poisson_value, 0.0, 0.49)),
                            min_value=0.0,
                            max_value=0.49,
                            format="%.4f",
                            callback=self._set_sensor_tip_material_scalar,
                            user_data=(sensor_name, "poisson"),
                            width=190,
                            tag=poisson_tag,
                        )
            else:
                dpg.configure_item(row_tag, label=row_label)
                if combo_tag and dpg.does_item_exist(combo_tag):
                    dpg.configure_item(combo_tag, items=family_combo_items)
                    dpg.set_value(combo_tag, display_family_name)
                if tip_profile_tag and dpg.does_item_exist(tip_profile_tag):
                    dpg.configure_item(tip_profile_tag, items=tip_profile_items)
                    dpg.set_value(tip_profile_tag, tip_profile_value)
                if tip_body_tag and dpg.does_item_exist(tip_body_tag):
                    dpg.configure_item(tip_body_tag, items=tip_body_items)
                    dpg.set_value(tip_body_tag, tip_body_value)
                if young_tag and dpg.does_item_exist(young_tag):
                    dpg.configure_item(young_tag, min_value=1e3, max_value=2e5)
                    dpg.set_value(young_tag, float(np.clip(young_value, 1e3, 2e5)))
                if damping_tag and dpg.does_item_exist(damping_tag):
                    dpg.configure_item(damping_tag, min_value=0.0, max_value=0.35)
                    dpg.set_value(damping_tag, float(np.clip(damping_value, 0.0, 0.35)))
                if poisson_tag and dpg.does_item_exist(poisson_tag):
                    dpg.configure_item(poisson_tag, min_value=0.0, max_value=0.49)
                    dpg.set_value(poisson_tag, float(np.clip(poisson_value, 0.0, 0.49)))

        has_sensors = bool(visible_sensor_names)
        self._set_ui_visibility_if_exists(self.sensor_empty_text_tag, not has_sensors)
        self._sync_sensor_measurement_axis_labels()

    def _sync_main_command_ui_visibility(self):
        with self.state.lock:
            control_mode = str(getattr(self.state, "control_mode", ui_defaults.DEFAULT_CONTROL_MODE))

        show_force = control_mode == "Force"
        show_position = control_mode == "Position"

        self._set_ui_visibility_if_exists("ui_target_force", show_force)
        self._set_ui_visibility_if_exists("ui_position_target", show_position)

    def _update_pid_slider_bounds(self, xml_rel_path):
        bounds = infer_pid_gain_bounds(xml_rel_path)
        kp_lo, kp_hi = bounds["kp"]
        ki_lo, ki_hi = bounds["ki"]
        kd_lo, kd_hi = bounds["kd"]

        with self.state.lock:
            self.state.pid_kp_min, self.state.pid_kp_max = float(kp_lo), float(kp_hi)
            self.state.pid_ki_min, self.state.pid_ki_max = float(ki_lo), float(ki_hi)
            self.state.pid_kd_min, self.state.pid_kd_max = float(kd_lo), float(kd_hi)
            self.state.pid_kp = float(np.clip(self.state.pid_kp, kp_lo, kp_hi))
            self.state.pid_ki = float(np.clip(self.state.pid_ki, ki_lo, ki_hi))
            self.state.pid_kd = float(np.clip(self.state.pid_kd, kd_lo, kd_hi))

        if dpg.does_item_exist("ui_pid_kp"):
            dpg.configure_item("ui_pid_kp", min_value=float(kp_lo), max_value=float(kp_hi))
            dpg.set_value("ui_pid_kp", float(np.clip(dpg.get_value("ui_pid_kp"), kp_lo, kp_hi)))
        if dpg.does_item_exist("ui_pid_ki"):
            dpg.configure_item("ui_pid_ki", min_value=float(ki_lo), max_value=float(ki_hi))
            dpg.set_value("ui_pid_ki", float(np.clip(dpg.get_value("ui_pid_ki"), ki_lo, ki_hi)))
        if dpg.does_item_exist("ui_pid_kd"):
            dpg.configure_item("ui_pid_kd", min_value=float(kd_lo), max_value=float(kd_hi))
            dpg.set_value("ui_pid_kd", float(np.clip(dpg.get_value("ui_pid_kd"), kd_lo, kd_hi)))

    def _set_var(self, sender: int, app_data: object, user_data: str | None) -> None:
        """Set a SharedState field from a widget callback and apply side effects."""
        field = str(user_data or "").strip()
        if not field:
            return

        value = self._normalize_callback_value(field, app_data)

        with self.state.lock:
            setattr(self.state, field, value)

        if field == "mpc_ld":
            self._set_ui_value_if_exists("ui_mpc_ld", value)
            self._set_ui_value_if_exists("ui_mpc_ld_exact", value)

        self._apply_var_side_effects(field, app_data)

    def _set_mpc_q_log_slider(self, sender: int, app_data: float, user_data: object | None = None) -> None:
        """Set MPC Q parameter from log10 slider value."""
        log10_q = self._clamp_float(
            app_data,
            ui_defaults.MPC_Q_LOG10_MIN,
            ui_defaults.MPC_Q_LOG10_MAX,
            ui_defaults.mpc_q_to_log10(ui_defaults.DEFAULT_MPC_Q),
        )
        linear_q = ui_defaults.mpc_q_from_log10(log10_q)

        with self.state.lock:
            self.state.mpc_q = float(linear_q)

        self._set_ui_value_if_exists("ui_mpc_q", float(log10_q))

    def _set_mpc_r_log_slider(self, sender: int, app_data: float, user_data: object | None = None) -> None:
        """Set MPC R parameter from log10 slider value."""
        log10_r = self._clamp_float(
            app_data,
            ui_defaults.MPC_R_LOG10_MIN,
            ui_defaults.MPC_R_LOG10_MAX,
            ui_defaults.mpc_r_to_log10(ui_defaults.DEFAULT_MPC_R),
        )
        linear_r = ui_defaults.mpc_r_from_log10(log10_r)

        with self.state.lock:
            self.state.mpc_r = float(linear_r)

        self._set_ui_value_if_exists("ui_mpc_r", float(log10_r))

    def _toggle_mode(self, sender: int, app_data: object) -> None:
        """Handle pause/resume button click by toggling simulation mode."""
        with self.state.lock:
            self.state.mode = "run" if self.state.mode == "pause" else "pause"
            mode_str = self.state.mode
        dpg.set_item_label(sender, "Pause Sim" if mode_str == "run" else "Resume Sim")

    def _sync_pause_button_label(self) -> None:
        """Sync pause button label to match current simulation mode."""
        if not dpg.does_item_exist("ui_btn_pause"):
            return
        with self.state.lock:
            mode_str = str(getattr(self.state, "mode", ui_defaults.DEFAULT_MODE))
        dpg.set_item_label("ui_btn_pause", "Pause Sim" if mode_str == "run" else "Resume Sim")

    def _sync_camera_panel_visibility(self, live_preview_on: bool) -> None:
        """Show or hide the camera panel based on the live preview toggle."""
        tag = getattr(self, "camera_panel_tag", None)
        if tag is None or not dpg.does_item_exist(tag):
            return
        currently_shown = dpg.is_item_shown(tag)
        if live_preview_on and not currently_shown:
            dpg.show_item(tag)
        elif not live_preview_on and currently_shown:
            dpg.hide_item(tag)

    def _set_remove_sensor_saturation_limits(
        self, sender: int | None = None, app_data: object | None = None, user_data: object | None = None
    ) -> None:
        """Handle remove sensor saturation limits checkbox and trigger reset if changed."""
        remove_limits = bool(app_data)
        new_enabled = not remove_limits

        changed = False
        with self.state.lock:
            old_enabled = bool(getattr(self.state, "sensor_saturation_limits_enabled", ui_defaults.DEFAULT_SENSOR_SATURATION_LIMITS_ENABLED))
            if old_enabled != new_enabled:
                self.state.sensor_saturation_limits_enabled = bool(new_enabled)
                changed = True

        self._sync_sensor_saturation_button_state()
        if changed:
            self._request_full_env_reset(preserve_camera=True)

    def _sync_sensor_saturation_button_state(self) -> None:
        """Sync sensor saturation checkbox to match SharedState."""
        if not dpg.does_item_exist("ui_chk_remove_sensor_saturation"):
            return

        with self.state.lock:
            enabled = bool(getattr(self.state, "sensor_saturation_limits_enabled", ui_defaults.DEFAULT_SENSOR_SATURATION_LIMITS_ENABLED))

        dpg.set_value("ui_chk_remove_sensor_saturation", not enabled)

    def _trigger_reset(self) -> None:
        """Clear traces, reset controls, request simulation reset, and update pause button."""
        self._clear_runtime_traces(capture_previous_run=True)
        self._reset_all_controls(zero_target_force=True)
        self._request_sim_reset(preserve_camera=True)
        if dpg.does_item_exist("ui_btn_pause"):
            dpg.set_item_label("ui_btn_pause", "Pause Sim")

    def _trigger_reset_controls(
        self, sender: int | None = None, app_data: object | None = None, user_data: object | None = None
    ) -> None:
        """Reset all manual controls to defaults via button callback."""
        self._reset_all_controls(zero_target_force=True)

    def _reset_controller_configuration_defaults(
        self, sender: int | None = None, app_data: object | None = None, user_data: object | None = None
    ) -> None:
        """Reset controller configuration to defaults and trigger simulation reset."""
        with self.state.lock:
            controller_type = str(getattr(self.state, "controller_type", ui_defaults.DEFAULT_CONTROLLER_TYPE) or ui_defaults.DEFAULT_CONTROLLER_TYPE)
            if controller_type not in ui_defaults.CONTROLLER_TYPES:
                controller_type = str(ui_defaults.DEFAULT_CONTROLLER_TYPE)
            self.state.control_mode = str(ui_defaults.DEFAULT_CONTROL_MODE)
            self.state.force_command_mode = str(ui_defaults.DEFAULT_FORCE_COMMAND_MODE)
            self.state.controller_type = controller_type
            self.state.controller_input_filter_enabled = bool(ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ENABLED)

            self.state.pid_controller_input_filter_method = str(ui_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_METHOD)
            self.state.mpc_controller_input_filter_method = str(ui_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_METHOD)
            self.state.pid_controller_input_filter_alpha = float(ui_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_ALPHA)
            self.state.mpc_controller_input_filter_alpha = float(ui_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_ALPHA)
            self.state.pid_controller_input_filter_beta = float(ui_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_BETA)
            self.state.mpc_controller_input_filter_beta = float(ui_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_BETA)
            self.state.pid_controller_input_filter_gamma = float(ui_defaults.DEFAULT_PID_CONTROLLER_INPUT_FILTER_GAMMA)
            self.state.mpc_controller_input_filter_gamma = float(ui_defaults.DEFAULT_MPC_CONTROLLER_INPUT_FILTER_GAMMA)
            self.state.pid_controller_sampling_rate_hz = float(ui_defaults.DEFAULT_PID_CONTROLLER_SAMPLING_RATE_HZ)
            self.state.mpc_controller_sampling_rate_hz = float(ui_defaults.DEFAULT_MPC_CONTROLLER_SAMPLING_RATE_HZ)
            self.state.pre_contact_velocity_scale = float(ui_defaults.DEFAULT_PRE_CONTACT_VELOCITY_SCALE)

            if controller_type == "MPC":
                self.state.controller_input_filter_method = str(self.state.mpc_controller_input_filter_method)
                self.state.controller_input_filter_alpha = float(self.state.mpc_controller_input_filter_alpha)
                self.state.controller_input_filter_beta = float(self.state.mpc_controller_input_filter_beta)
                self.state.controller_input_filter_gamma = float(self.state.mpc_controller_input_filter_gamma)
                self.state.controller_sampling_rate_hz = float(self.state.mpc_controller_sampling_rate_hz)
            else:
                self.state.controller_input_filter_method = str(self.state.pid_controller_input_filter_method)
                self.state.controller_input_filter_alpha = float(self.state.pid_controller_input_filter_alpha)
                self.state.controller_input_filter_beta = float(self.state.pid_controller_input_filter_beta)
                self.state.controller_input_filter_gamma = float(self.state.pid_controller_input_filter_gamma)
                self.state.controller_sampling_rate_hz = float(self.state.pid_controller_sampling_rate_hz)

        self._sync_ui_from_state()
        self.state.save_sensor_preferences()
        self._request_sim_reset(preserve_camera=True)

    def _reset_all_controls(self, zero_target_force: bool = False) -> None:
        """Reset all manual control values to defaults and update UI widgets."""
        with self.state.lock:
            current_target_force = (
                float(ui_defaults.DEFAULT_TARGET_FORCE)
                if bool(zero_target_force)
                else float(getattr(self.state, "target_force", ui_defaults.DEFAULT_TARGET_FORCE))
            )
            self.state.target_force = current_target_force
            self.state.position_target = 0.0
            specs = list(getattr(self.state, "xml_control_specs", []))
            values = {}
            for spec in specs:
                name = str(spec.get("actuator_name", "")).strip()
                if not name:
                    continue
                lo = float(spec.get("min_value", -1.0))
                hi = float(spec.get("max_value", 1.0))
                default_value = float(spec.get("default_value", 0.0))
                values[name] = float(np.clip(default_value, lo, hi))
            self.state.xml_control_values = values

            lift_name = str(getattr(self.state, "lift_control_name", "") or "")
            if lift_name and lift_name in values:
                lo = float(getattr(self.state, "lift_target_min", ui_defaults.DEFAULT_LIFT_TARGET_MIN))
                hi = float(getattr(self.state, "lift_target_max", ui_defaults.DEFAULT_LIFT_TARGET_MAX))
                self.state.lift_target = float(np.clip(values[lift_name], lo, hi))
            else:
                lo = float(getattr(self.state, "lift_target_min", ui_defaults.DEFAULT_LIFT_TARGET_MIN))
                hi = float(getattr(self.state, "lift_target_max", ui_defaults.DEFAULT_LIFT_TARGET_MAX))
                self.state.lift_target = float(np.clip(0.0, lo, hi))

        self._set_ui_value_if_exists("ui_target_force", current_target_force)
        self._set_ui_value_if_exists("ui_position_target", 0.0)
        with self.state.lock:
            lift_value = float(getattr(self.state, "lift_target", 0.0))
        self._set_ui_value_if_exists("ui_lift_target", lift_value)

    def _sync_controller_ui_visibility(self) -> None:
        """Show or hide controller UI sections based on control mode and type."""
        with self.state.lock:
            control_mode = str(getattr(self.state, "control_mode", ui_defaults.DEFAULT_CONTROL_MODE))
            controller_type = str(getattr(self.state, "controller_type", ui_defaults.DEFAULT_CONTROLLER_TYPE))

        self._sync_main_command_ui_visibility()
        is_force_mode = (control_mode == "Force")

        if dpg.does_item_exist("ui_controller_type"):
            dpg.configure_item("ui_controller_type", show=is_force_mode)
        if dpg.does_item_exist("ui_pid_group"):
            dpg.configure_item("ui_pid_group", show=(is_force_mode and controller_type == "PID"))
        if dpg.does_item_exist("ui_mpc_group"):
            dpg.configure_item("ui_mpc_group", show=(is_force_mode and controller_type == "MPC"))

    def _capture_manual_control_snapshot(self) -> dict:
        """Capture a snapshot of current manual control values for profile save/restore."""
        with self.state.lock:
            return {
                "target_force": float(getattr(self.state, "target_force", ui_defaults.DEFAULT_TARGET_FORCE)),
                "force_command_mode": str(
                    ui_defaults.canonical_force_command_mode(
                        getattr(self.state, "force_command_mode", ui_defaults.DEFAULT_FORCE_COMMAND_MODE)
                    )
                ),
                "sensor_sign_mode": str(getattr(self.state, "sensor_sign_mode", ui_defaults.DEFAULT_SENSOR_SIGN_MODE_FALLBACK) or ui_defaults.DEFAULT_SENSOR_SIGN_MODE_FALLBACK),
                "position_target": float(getattr(self.state, "position_target", ui_defaults.DEFAULT_POSITION_TARGET)),
                "lift_target": float(getattr(self.state, "lift_target", ui_defaults.DEFAULT_LIFT_TARGET)),
                "xml_control_values": dict(getattr(self.state, "xml_control_values", {}) or {}),
                "pid_kp": float(getattr(self.state, "pid_kp", ui_defaults.DEFAULT_PID_KP)),
                "pid_ki": float(getattr(self.state, "pid_ki", ui_defaults.DEFAULT_PID_KI)),
                "pid_kd": float(getattr(self.state, "pid_kd", ui_defaults.DEFAULT_PID_KD)),
                "mpc_q": float(getattr(self.state, "mpc_q", ui_defaults.DEFAULT_MPC_Q)),
                "mpc_r": float(getattr(self.state, "mpc_r", ui_defaults.DEFAULT_MPC_R)),
                "mpc_lf": float(getattr(self.state, "mpc_lf", ui_defaults.DEFAULT_MPC_LF)),
                "mpc_ld": float(getattr(self.state, "mpc_ld", ui_defaults.DEFAULT_MPC_LD)),
                "mpc_horizon": int(getattr(self.state, "mpc_horizon", ui_defaults.DEFAULT_MPC_HORIZON)),
                "out_limit": float(getattr(self.state, "out_limit", ui_defaults.DEFAULT_OUT_LIMIT)),
                "max_vel": float(getattr(self.state, "max_vel", ui_defaults.DEFAULT_MAX_VEL)),
                "pre_contact_velocity_scale": float(getattr(self.state, "pre_contact_velocity_scale", ui_defaults.DEFAULT_PRE_CONTACT_VELOCITY_SCALE)),
                "sensor_saturation_limits_enabled": bool(getattr(self.state, "sensor_saturation_limits_enabled", ui_defaults.DEFAULT_SENSOR_SATURATION_LIMITS_ENABLED)),
                "sensor_sync_all_tips": bool(getattr(self.state, "sensor_sync_all_tips", ui_defaults.DEFAULT_SENSOR_SYNC_ALL_TIPS)),
                "controller_input_filter_enabled": bool(getattr(self.state, "controller_input_filter_enabled", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ENABLED)),
                "controller_input_filter_method": str(
                    ui_defaults.canonical_input_filter_method(
                        getattr(self.state, "controller_input_filter_method", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_METHOD)
                    )
                ),
                "controller_input_filter_alpha": float(getattr(self.state, "controller_input_filter_alpha", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ALPHA)),
                "controller_input_filter_beta": float(getattr(self.state, "controller_input_filter_beta", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_BETA)),
                "controller_input_filter_gamma": float(getattr(self.state, "controller_input_filter_gamma", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_GAMMA)),
                "controller_sampling_rate_hz": float(getattr(self.state, "controller_sampling_rate_hz", ui_defaults.DEFAULT_CONTROLLER_SAMPLING_RATE_HZ)),
                "topology_prox_weight": float(getattr(self.state, "topology_prox_weight", ui_defaults.DEFAULT_TOPOLOGY_PROX_WEIGHT)),
                "topology_dist_weight": float(getattr(self.state, "topology_dist_weight", ui_defaults.DEFAULT_TOPOLOGY_DIST_WEIGHT)),
                "topology_balance_gain": float(getattr(self.state, "topology_balance_gain", ui_defaults.DEFAULT_TOPOLOGY_BALANCE_GAIN)),
                "topology_cross_coupling": float(getattr(self.state, "topology_cross_coupling", ui_defaults.DEFAULT_TOPOLOGY_CROSS_COUPLING)),
            }

    def _restore_manual_control_snapshot(self, snapshot: dict | None) -> None:
        """Restore manual control values from a saved snapshot."""
        if not isinstance(snapshot, dict):
            return

        with self.state.lock:
            for field in (
                "target_force", "force_command_mode", "sensor_sign_mode", "position_target",
                "lift_target", "pid_kp", "pid_ki", "pid_kd", "mpc_q", "mpc_r", "mpc_lf", "mpc_ld",
                "out_limit", "max_vel", "pre_contact_velocity_scale", "sensor_saturation_limits_enabled",
                "sensor_sync_all_tips",
                "controller_input_filter_enabled", "controller_input_filter_method", "controller_input_filter_alpha",
                "controller_input_filter_beta", "controller_input_filter_gamma", "controller_sampling_rate_hz",
                "topology_prox_weight", "topology_dist_weight",
                "topology_balance_gain", "topology_cross_coupling",
            ):
                if field in snapshot:
                    setattr(self.state, field, snapshot[field])

            if "mpc_horizon" in snapshot:
                self.state.mpc_horizon = int(snapshot["mpc_horizon"])

            self.state.force_command_mode = str(
                ui_defaults.canonical_force_command_mode(
                    getattr(self.state, "force_command_mode", ui_defaults.DEFAULT_FORCE_COMMAND_MODE)
                )
            )

            self.state.controller_input_filter_enabled = bool(getattr(self.state, "controller_input_filter_enabled", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ENABLED))
            self.state.controller_input_filter_method = str(
                ui_defaults.canonical_input_filter_method(
                    getattr(self.state, "controller_input_filter_method", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_METHOD)
                )
            )
            self.state.controller_input_filter_alpha = float(np.clip(
                float(getattr(self.state, "controller_input_filter_alpha", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ALPHA)),
                ui_defaults.CONTROLLER_INPUT_FILTER_ALPHA_MIN,
                ui_defaults.CONTROLLER_INPUT_FILTER_ALPHA_MAX,
            ))
            self.state.controller_input_filter_beta = float(np.clip(
                float(getattr(self.state, "controller_input_filter_beta", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_BETA)),
                ui_defaults.CONTROLLER_INPUT_FILTER_BETA_MIN,
                ui_defaults.CONTROLLER_INPUT_FILTER_BETA_MAX,
            ))
            self.state.controller_input_filter_gamma = float(np.clip(
                float(getattr(self.state, "controller_input_filter_gamma", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_GAMMA)),
                ui_defaults.CONTROLLER_INPUT_FILTER_GAMMA_MIN,
                ui_defaults.CONTROLLER_INPUT_FILTER_GAMMA_MAX,
            ))
            self.state.controller_sampling_rate_hz = float(np.clip(
                float(getattr(self.state, "controller_sampling_rate_hz", ui_defaults.DEFAULT_CONTROLLER_SAMPLING_RATE_HZ)),
                ui_defaults.CONTROLLER_SAMPLING_RATE_MIN_HZ,
                ui_defaults.CONTROLLER_SAMPLING_RATE_MAX_HZ,
            ))
            self.state.pre_contact_velocity_scale = float(np.clip(
                float(getattr(self.state, "pre_contact_velocity_scale", ui_defaults.DEFAULT_PRE_CONTACT_VELOCITY_SCALE)),
                ui_defaults.PRE_CONTACT_VELOCITY_SCALE_MIN,
                ui_defaults.PRE_CONTACT_VELOCITY_SCALE_MAX,
            ))
            controller_type = str(getattr(self.state, "controller_type", ui_defaults.DEFAULT_CONTROLLER_TYPE) or ui_defaults.DEFAULT_CONTROLLER_TYPE)
            if controller_type == "MPC":
                self.state.mpc_controller_input_filter_method = str(self.state.controller_input_filter_method)
                self.state.mpc_controller_input_filter_alpha = float(self.state.controller_input_filter_alpha)
                self.state.mpc_controller_input_filter_beta = float(self.state.controller_input_filter_beta)
                self.state.mpc_controller_input_filter_gamma = float(self.state.controller_input_filter_gamma)
                self.state.mpc_controller_sampling_rate_hz = float(self.state.controller_sampling_rate_hz)
            else:
                self.state.pid_controller_input_filter_method = str(self.state.controller_input_filter_method)
                self.state.pid_controller_input_filter_alpha = float(self.state.controller_input_filter_alpha)
                self.state.pid_controller_input_filter_beta = float(self.state.controller_input_filter_beta)
                self.state.pid_controller_input_filter_gamma = float(self.state.controller_input_filter_gamma)
                self.state.pid_controller_sampling_rate_hz = float(self.state.controller_sampling_rate_hz)

            if "xml_control_values" in snapshot and isinstance(snapshot["xml_control_values"], dict):
                specs = list(getattr(self.state, "xml_control_specs", []))
                spec_bounds = {}
                for spec in specs:
                    name = str(spec.get("actuator_name", "")).strip()
                    if not name:
                        continue
                    spec_bounds[name] = (
                        float(spec.get("min_value", -1.0)),
                        float(spec.get("max_value", 1.0)),
                    )

                restored_values = dict(getattr(self.state, "xml_control_values", {}) or {})
                for name, raw_value in snapshot["xml_control_values"].items():
                    if name not in spec_bounds:
                        continue
                    lo, hi = spec_bounds[name]
                    restored_values[name] = float(np.clip(float(raw_value), lo, hi))
                self.state.xml_control_values = restored_values

    def _sync_ui_from_state(self) -> None:
        """Sync all UI widgets to match current SharedState values."""
        with self.state.lock:
            updates = {
                "ui_target_force": self.state.target_force,
                "ui_control_mode": self.state.control_mode,
                "ui_sensor_sign_mode": str(getattr(self.state, "sensor_sign_mode", ui_defaults.DEFAULT_SENSOR_SIGN_MODE_FALLBACK) or ui_defaults.DEFAULT_SENSOR_SIGN_MODE_FALLBACK),
                "ui_controller_type": self.state.controller_type,
                "ui_position_target": self.state.position_target,
                "ui_lift_target": self.state.lift_target,
                "ui_pid_kp": self.state.pid_kp,
                "ui_pid_ki": self.state.pid_ki,
                "ui_pid_kd": self.state.pid_kd,
                "ui_mpc_q": ui_defaults.mpc_q_to_log10(self.state.mpc_q),
                "ui_mpc_r": ui_defaults.mpc_r_to_log10(self.state.mpc_r),
                "ui_mpc_lf": self.state.mpc_lf,
                "ui_mpc_ld": self.state.mpc_ld,
                "ui_mpc_ld_exact": self.state.mpc_ld,
                "ui_pre_contact_velocity_scale": float(getattr(self.state, "pre_contact_velocity_scale", ui_defaults.DEFAULT_PRE_CONTACT_VELOCITY_SCALE)),
                "ui_topology_prox": self.state.topology_prox_weight,
                "ui_topology_dist": self.state.topology_dist_weight,
                "ui_topology_bal": self.state.topology_balance_gain,
                "ui_topology_cross": self.state.topology_cross_coupling,
                "ui_sensor_sync_all_tips": bool(getattr(self.state, "sensor_sync_all_tips", ui_defaults.DEFAULT_SENSOR_SYNC_ALL_TIPS)),
                "ui_controller_input_filter_enabled": bool(getattr(self.state, "controller_input_filter_enabled", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ENABLED)),
                "ui_controller_input_filter_method": str(
                    ui_defaults.canonical_input_filter_method(
                        getattr(self.state, "controller_input_filter_method", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_METHOD)
                    )
                ),
                "ui_controller_input_filter_alpha": float(getattr(self.state, "controller_input_filter_alpha", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ALPHA)),
                "ui_controller_input_filter_beta": float(getattr(self.state, "controller_input_filter_beta", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_BETA)),
                "ui_controller_input_filter_gamma": float(getattr(self.state, "controller_input_filter_gamma", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_GAMMA)),
                "ui_controller_sampling_rate_hz": float(getattr(self.state, "controller_sampling_rate_hz", ui_defaults.DEFAULT_CONTROLLER_SAMPLING_RATE_HZ)),
                "ui_plot_time_window": self.state.plot_time_window,
                "ui_plot_full_history": self.state.plot_full_history,
                "ui_plot_show_legends": bool(getattr(self.state, "plot_show_legends", ui_defaults.DEFAULT_PLOT_SHOW_LEGENDS)),
                "ui_scenario_combo": scenario_id_to_label(self.state.scenario_id),
                "ui_scenario_end_time_s": float(getattr(self.state, "scenario_end_time_s", getattr(ui_defaults, "DEFAULT_SCENARIO_END_TIME_S", 8.0))),
                "ui_scenario_max_force_n": float(getattr(self.state, "scenario_max_force_n", getattr(ui_defaults, "DEFAULT_SCENARIO_MAX_FORCE_N", 1.0))),
                "ui_scenario_max_displacement_deg": float(
                    getattr(
                        self.state,
                        "scenario_max_displacement_deg",
                        getattr(ui_defaults, "DEFAULT_SCENARIO_MAX_DISPLACEMENT_DEG", 30.0),
                    )
                ),
                "ui_gravity_scale": float(getattr(self.state, "gravity_scale", ui_defaults.DEFAULT_GRAVITY_SCALE)),
                "ui_sensor_noise_type": str(getattr(self.state, "sensor_noise_type", ui_defaults.DEFAULT_SENSOR_NOISE_TYPE) or ui_defaults.DEFAULT_SENSOR_NOISE_TYPE),
                "ui_sensor_noise_scale": float(getattr(self.state, "sensor_noise_scale", ui_defaults.DEFAULT_SENSOR_NOISE_SCALE)),
                "ui_noise_all_enabled": bool(getattr(self.state, "sensor_noise_master_enabled", getattr(ui_defaults, "DEFAULT_SENSOR_NOISE_MASTER_ENABLED", False))),
                "ui_noise_white_enabled": bool(getattr(self.state, "sensor_noise_white_enabled", False)),
                "ui_noise_pink_enabled": bool(getattr(self.state, "sensor_noise_pink_enabled", False)),
                "ui_noise_quantization_enabled": bool(getattr(self.state, "sensor_noise_quantization_enabled", False)),
                "ui_noise_impulse_enabled": bool(getattr(self.state, "sensor_noise_impulse_enabled", False)),
                "ui_noise_white_scale": float(getattr(self.state, "sensor_noise_white_scale", 0.0)),
                "ui_noise_pink_scale": float(getattr(self.state, "sensor_noise_pink_scale", 0.0)),
                "ui_noise_quantization_scale": float(getattr(self.state, "sensor_noise_quantization_scale", 0.0)),
                "ui_noise_impulse_scale": float(getattr(self.state, "sensor_noise_impulse_scale", 0.0)),
                "ui_object_noise_scale": float(getattr(self.state, "object_noise_scale", ui_defaults.DEFAULT_OBJECT_NOISE_SCALE)),
                "ui_grasped_object_material_preset": str(
                    ui_defaults.canonical_object_material_preset(
                        getattr(
                            self.state,
                            "grasped_object_material_preset",
                            getattr(ui_defaults, "DEFAULT_OBJECT_MATERIAL_PRESET", "balanced"),
                        )
                    )
                ),
                "ui_setup_recipe_name": self.state.setup_recipe_name,
                "ui_plot_auto_pad_ratio": float(getattr(self.state, "plot_auto_pad_ratio", ui_defaults.DEFAULT_PLOT_AUTO_PAD_RATIO)),
                "ui_save_name": str(getattr(self.state, "save_name", "") or ""),
                "ui_opt_population": int(getattr(self, "optimization_pop_size", ui_defaults.DEFAULT_OPTIMIZATION_POPULATION_SIZE)),
                "ui_opt_generations": int(getattr(self, "optimization_generations", ui_defaults.DEFAULT_OPTIMIZATION_GENERATIONS)),
                "ui_opt_eval_duration": float(getattr(self, "optimization_eval_duration_s", ui_defaults.DEFAULT_OPTIMIZATION_EVAL_DURATION_S)),
                "ui_opt_elites": int(getattr(self, "optimization_elite_count", ui_defaults.DEFAULT_OPTIMIZATION_ELITE_COUNT)),
                "ui_opt_mutation": float(getattr(self, "optimization_mutation_std_ratio", ui_defaults.DEFAULT_OPTIMIZATION_MUTATION_STD_RATIO)),
                "ui_opt_young_min": float(getattr(self, "optimization_young_min", ui_defaults.OPT_YOUNG_MIN)),
                "ui_opt_young_max": float(getattr(self, "optimization_young_max", ui_defaults.OPT_YOUNG_MAX)),
                "ui_opt_damping_min": float(getattr(self, "optimization_damping_min", ui_defaults.OPT_DAMPING_MIN)),
                "ui_opt_damping_max": float(getattr(self, "optimization_damping_max", ui_defaults.OPT_DAMPING_MAX)),
                "ui_opt_poisson_min": float(getattr(self, "optimization_poisson_min", ui_defaults.OPT_POISSON_MIN)),
                "ui_opt_poisson_max": float(getattr(self, "optimization_poisson_max", ui_defaults.OPT_POISSON_MAX)),
                "ui_opt_result_name": str(getattr(self, "optimization_result_name", "") or ""),
                "ui_opt_parallel_workers": str(
                    int(
                        getattr(
                            self,
                            "optimization_parallel_workers",
                            getattr(ui_defaults, "DEFAULT_OPTIMIZATION_PARALLEL_WORKERS", 1),
                        )
                    )
                ),
                "ui_opt_run_headless": bool(getattr(self, "optimization_run_headless", False)),
                "ui_opt_evo_moving_avg": bool(getattr(self, "optimization_evolution_use_moving_average", False)),
                "ui_opt_use_noisy_measurement": bool(getattr(self, "optimization_use_noisy_measurement", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_USE_NOISY_MEASUREMENT", True))),
                "ui_opt_algorithm": str(getattr(self, "optimization_algorithm", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_ALGORITHM", "ga")) or getattr(ui_defaults, "DEFAULT_OPTIMIZATION_ALGORITHM", "ga")),
                "ui_opt_speed_scale": float(getattr(self, "optimization_runtime_speed_scale", ui_defaults.DEFAULT_OPTIMIZATION_RUNTIME_SPEED_SCALE)),
                "ui_opt_cma_step_scale": float(getattr(self, "optimization_cma_step_scale", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_STEP_SCALE", 0.35))),
                "ui_opt_cma_mean_lr": float(getattr(self, "optimization_cma_mean_lr", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_MEAN_LR", 0.60))),
                "ui_opt_cma_cov_lr": float(getattr(self, "optimization_cma_cov_lr", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_COV_LR", 0.30))),
                "ui_opt_cma_elite_frac": float(getattr(self, "optimization_cma_elite_frac", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_ELITE_FRAC", 0.35))),
                "ui_opt_cma_cov_reg": float(getattr(self, "optimization_cma_cov_reg", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_COV_REG", 1e-5))),
                "ui_opt_cma_category_mut_prob": float(getattr(self, "optimization_cma_category_mutation_prob", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_CMA_CATEGORY_MUTATION_PROB", 0.20))),
                "ui_opt_fit_tracking_weight": float(getattr(self, "optimization_fitness_tracking_weight", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_TRACKING_WEIGHT", 1.0))),
                "ui_opt_fit_overshoot_weight": float(getattr(self, "optimization_fitness_overshoot_weight", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_OVERSHOOT_WEIGHT", 0.60))),
                "ui_opt_fit_smoothness_weight": float(getattr(self, "optimization_fitness_smoothness_weight", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_SMOOTHNESS_WEIGHT", 0.25))),
                "ui_opt_fit_effort_weight": float(getattr(self, "optimization_fitness_effort_weight", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_EFFORT_WEIGHT", 0.05))),
                "ui_opt_fit_cost_weight": float(getattr(self, "optimization_fitness_cost_weight", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_COST_WEIGHT", 0.0))),
                "ui_opt_fitness_grid_enabled": bool(getattr(self, "optimization_fitness_grid_enabled", False)),
                "ui_opt_fit_tracking_min": float(getattr(self, "optimization_fitness_tracking_min", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_TRACKING_WEIGHT", 1.0))),
                "ui_opt_fit_tracking_max": float(getattr(self, "optimization_fitness_tracking_max", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_TRACKING_WEIGHT", 1.0))),
                "ui_opt_fit_tracking_samples": str(max(1, min(99, int(getattr(self, "optimization_fitness_tracking_samples", 1))))),
                "ui_opt_fit_overshoot_min": float(getattr(self, "optimization_fitness_overshoot_min", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_OVERSHOOT_WEIGHT", 0.60))),
                "ui_opt_fit_overshoot_max": float(getattr(self, "optimization_fitness_overshoot_max", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_OVERSHOOT_WEIGHT", 0.60))),
                "ui_opt_fit_overshoot_samples": str(max(1, min(99, int(getattr(self, "optimization_fitness_overshoot_samples", 1))))),
                "ui_opt_fit_smoothness_min": float(getattr(self, "optimization_fitness_smoothness_min", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_SMOOTHNESS_WEIGHT", 0.25))),
                "ui_opt_fit_smoothness_max": float(getattr(self, "optimization_fitness_smoothness_max", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_SMOOTHNESS_WEIGHT", 0.25))),
                "ui_opt_fit_smoothness_samples": str(max(1, min(99, int(getattr(self, "optimization_fitness_smoothness_samples", 1))))),
                "ui_opt_fit_effort_min": float(getattr(self, "optimization_fitness_effort_min", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_EFFORT_WEIGHT", 0.05))),
                "ui_opt_fit_effort_max": float(getattr(self, "optimization_fitness_effort_max", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_EFFORT_WEIGHT", 0.05))),
                "ui_opt_fit_effort_samples": str(max(1, min(99, int(getattr(self, "optimization_fitness_effort_samples", 1))))),
                "ui_opt_fit_cost_min": float(getattr(self, "optimization_fitness_cost_min", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_COST_WEIGHT", 0.0))),
                "ui_opt_fit_cost_max": float(getattr(self, "optimization_fitness_cost_max", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_COST_WEIGHT", 0.0))),
                "ui_opt_fit_cost_samples": str(max(1, min(99, int(getattr(self, "optimization_fitness_cost_samples", 1))))),
                "ui_opt_fit_warmup_skip": float(getattr(self, "optimization_fitness_warmup_skip_s", getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FITNESS_WARMUP_SKIP_S", 0.05))),
                "ui_opt_current_run_params_advanced": str(self._optimization_current_run_params_text()) if hasattr(self, "_optimization_current_run_params_text") else "run parameters will appear after Start",
                "ui_opt_coevolve_material": bool(getattr(self, "optimization_coevolve_material", True)),
                "ui_opt_material_mode": str(getattr(self, "optimization_material_mode", "continuous") or "continuous"),
                "ui_opt_material_backend_body": str(getattr(self, "optimization_material_backend_body_type", sensor_defaults.DEFAULT_TIP_BODY_TYPE) or sensor_defaults.DEFAULT_TIP_BODY_TYPE),
                "ui_opt_material_fixed_family": str(getattr(self, "optimization_material_fixed_family", "ideal") or "ideal"),
                "ui_opt_material_fixed_young": float(getattr(self, "optimization_material_fixed_young", ui_defaults.OPT_YOUNG_MIN)),
                "ui_opt_material_fixed_damping": float(getattr(self, "optimization_material_fixed_damping", ui_defaults.OPT_DAMPING_MIN)),
                "ui_opt_material_fixed_poisson": float(getattr(self, "optimization_material_fixed_poisson", ui_defaults.OPT_POISSON_MIN)),
                "ui_opt_coevolve_controller": bool(getattr(self, "optimization_coevolve_controller", ui_defaults.DEFAULT_OPTIMIZATION_COEVOLVE_CONTROLLER)),
                "ui_opt_controller_genes": str(getattr(self, "optimization_controller_genes_text", "") or ""),
                "ui_opt_use_current_fixed": bool(getattr(self, "optimization_use_current_values_for_fixed", True)),
                "ui_opt_controller_types": str(getattr(self, "optimization_controller_types_text", ui_defaults.DEFAULT_OPTIMIZATION_CONTROLLER_TYPES)),
                "ui_opt_pid_kp_min": float(getattr(self, "optimization_pid_kp_min", ui_defaults.DEFAULT_PID_KP_MIN)),
                "ui_opt_pid_kp_max": float(getattr(self, "optimization_pid_kp_max", ui_defaults.DEFAULT_PID_KP_MAX)),
                "ui_opt_pid_ki_min": float(getattr(self, "optimization_pid_ki_min", ui_defaults.DEFAULT_PID_KI_MIN)),
                "ui_opt_pid_ki_max": float(getattr(self, "optimization_pid_ki_max", ui_defaults.DEFAULT_PID_KI_MAX)),
                "ui_opt_pid_kd_min": float(getattr(self, "optimization_pid_kd_min", ui_defaults.DEFAULT_PID_KD_MIN)),
                "ui_opt_pid_kd_max": float(getattr(self, "optimization_pid_kd_max", ui_defaults.DEFAULT_PID_KD_MAX)),
                "ui_opt_mpc_q_min": float(getattr(self, "optimization_mpc_q_min", ui_defaults.MPC_Q_MIN)),
                "ui_opt_mpc_q_max": float(getattr(self, "optimization_mpc_q_max", ui_defaults.MPC_Q_MAX)),
                "ui_opt_mpc_r_min": float(getattr(self, "optimization_mpc_r_min", ui_defaults.MPC_R_MIN)),
                "ui_opt_mpc_r_max": float(getattr(self, "optimization_mpc_r_max", ui_defaults.MPC_R_MAX)),
                "ui_opt_mpc_lf_min": float(getattr(self, "optimization_mpc_lf_min", ui_defaults.MPC_LF_MIN)),
                "ui_opt_mpc_lf_max": float(getattr(self, "optimization_mpc_lf_max", ui_defaults.MPC_LF_MAX)),
                "ui_opt_mpc_ld_min": float(getattr(self, "optimization_mpc_ld_min", ui_defaults.MPC_LD_MIN)),
                "ui_opt_mpc_ld_max": float(getattr(self, "optimization_mpc_ld_max", ui_defaults.MPC_LD_MAX)),
                "ui_opt_mpc_horizon_min": int(getattr(self, "optimization_mpc_horizon_min", ui_defaults.MPC_HORIZON_MIN)),
                "ui_opt_mpc_horizon_max": int(getattr(self, "optimization_mpc_horizon_max", ui_defaults.MPC_HORIZON_MAX)),
                "ui_opt_ctrl_rate_min_hz": float(getattr(self, "optimization_ctrl_rate_min_hz", ui_defaults.DEFAULT_OPTIMIZATION_CTRL_RATE_MIN_HZ)),
                "ui_opt_ctrl_rate_max_hz": float(getattr(self, "optimization_ctrl_rate_max_hz", ui_defaults.DEFAULT_OPTIMIZATION_CTRL_RATE_MAX_HZ)),
                "ui_opt_pre_contact_vel_scale_min": float(getattr(self, "optimization_pre_contact_velocity_scale_min", ui_defaults.DEFAULT_OPTIMIZATION_PRE_CONTACT_VELOCITY_SCALE_MIN)),
                "ui_opt_pre_contact_vel_scale_max": float(getattr(self, "optimization_pre_contact_velocity_scale_max", ui_defaults.DEFAULT_OPTIMIZATION_PRE_CONTACT_VELOCITY_SCALE_MAX)),
                "ui_opt_input_alpha_min": float(getattr(self, "optimization_input_alpha_min", ui_defaults.DEFAULT_OPTIMIZATION_INPUT_ALPHA_MIN)),
                "ui_opt_input_alpha_max": float(getattr(self, "optimization_input_alpha_max", ui_defaults.DEFAULT_OPTIMIZATION_INPUT_ALPHA_MAX)),
            }
            if hasattr(self.state, "mpc_horizon"):
                updates["ui_mpc_horizon"] = self.state.mpc_horizon
            for axis_key in ("force", "adc", "torque", "diag"):
                updates[f"ui_{axis_key}_auto_ylim"] = bool(getattr(self.state, f"{axis_key}_auto_ylim", True))
                updates[f"ui_{axis_key}_y_min"] = float(getattr(self.state, f"{axis_key}_y_min", 0.0))
                updates[f"ui_{axis_key}_y_max"] = float(getattr(self.state, f"{axis_key}_y_max", 1.0))
            slot_assignments = dict(getattr(self.state, "plot_slot_assignments", ui_defaults.DEFAULT_PLOT_SLOT_ASSIGNMENTS) or {})
            for slot_idx, slot_key in enumerate(ui_defaults.PLOT_SLOT_KEYS, start=1):
                updates[f"ui_plot_slot_select_{slot_idx}"] = str(
                    slot_assignments.get(slot_key, ui_defaults.DEFAULT_PLOT_SLOT_ASSIGNMENTS.get(slot_key, "force"))
                )

        for tag, value in updates.items():
            self._set_ui_value_if_exists(tag, value)
        self._sync_controller_ui_visibility()
        self._sync_plot_visibility()
        self._sync_scenario_runtime_tuning_ui()
        self._sync_plot_legend_visibility()
        self._sync_plot_curve_visibility()
        self._sync_plotted_curve_section_visibility()
        self._sync_sensor_measurement_axis_labels()
        self._sync_position_target_slider_bounds()
        self._sync_xml_secondary_controls()
        self._sync_sensor_config_controls(self.state.xml_file, reset_values=False)
        self._update_pid_slider_bounds(self.state.xml_file)
        self._sync_sensor_saturation_button_state()
        if hasattr(self, "_sync_optimization_search_space_checkboxes"):
            self._sync_optimization_search_space_checkboxes()
        if hasattr(self, "_sync_optimization_controller_gene_checkboxes"):
            self._sync_optimization_controller_gene_checkboxes()
        if hasattr(self, "_sync_optimization_section_visibility"):
            self._sync_optimization_section_visibility()
        if hasattr(self, "_sync_optimization_parallel_workers_ui"):
            self._sync_optimization_parallel_workers_ui()
        self._set_ui_value_if_exists("ui_pin_previous_run_mode", bool(getattr(self, "pin_previous_run_mode", False)))
        self._set_ui_visibility_if_exists(self.pin_previous_run_button_tag, bool(getattr(self, "pin_previous_run_mode", False)))
        if dpg.does_item_exist("ui_plot_prev_run_overlay"):
            self._suppress_prev_overlay_callback = True
            try:
                dpg.set_value("ui_plot_prev_run_overlay", bool(getattr(self, "show_previous_run_overlay", False)))
            finally:
                self._suppress_prev_overlay_callback = False
        self._sync_optimization_best_candidate_combo()
        self._sync_optimization_saved_result_list()
        self._sync_optimization_runtime_feedback()

    def _toggle_debug_window(self, sender: object = None, app_data: object = None, user_data: object = None) -> None:
        """Toggle visibility of the floating debug window."""
        visible = dpg.is_item_shown("ui_debug_window")
        if visible:
            dpg.hide_item("ui_debug_window")
            dpg.set_item_label("ui_btn_toggle_debug", "Show Debug")
        else:
            dpg.show_item("ui_debug_window")
            dpg.set_item_label("ui_btn_toggle_debug", "Hide Debug")

    def _on_debug_window_close(self, sender: object = None, app_data: object = None, user_data: object = None) -> None:
        """Handle debug window close via X button."""
        dpg.set_item_label("ui_btn_toggle_debug", "Show Debug")
