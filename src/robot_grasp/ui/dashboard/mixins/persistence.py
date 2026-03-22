import dearpygui.dearpygui as dpg
import numpy as np
from robot_grasp.robotics.sensing import defaults as sensor_defaults
import robot_grasp.ui.runtime.shared.defaults as ui_defaults


class UIPersistenceMixin:
    def _save_setup_recipe_on_exit(self):
        """Persist current setup state on app exit using the latest recipe schema."""

        payload = self._build_setup_recipe_payload()
        with self.state.lock:
            preferred_name = str(getattr(self.state, "setup_recipe_name", "") or "").strip()

        if (not preferred_name) or self.state.is_protected_setup_recipe_name(preferred_name):
            preferred_name = "autosave_setup_recipe"

        saved = self.state.save_setup_recipe(preferred_name, payload)
        if saved:
            return True

        # Fallback suffixing when a chosen autosave name is not writable for any reason.
        base = "autosave_setup_recipe"
        saved_recipes = set(self.state.get_saved_setup_recipes())
        suffix = 1
        while suffix <= 50:
            candidate = f"{base}_{suffix}"
            normalized = self.state._normalize_setup_recipe_name(candidate)
            if normalized in saved_recipes and self.state.is_protected_setup_recipe_name(normalized):
                suffix += 1
                continue
            if self.state.save_setup_recipe(candidate, payload):
                return True
            suffix += 1
        return False

    def _build_setup_recipe_payload(self):
        with self.state.lock:
            return {
                "schema_version": 1,
                "pieces": {
                    "xml_map": {
                        "xml_file": str(getattr(self.state, "xml_file", "") or ""),
                        "gravity_scale": float(getattr(self.state, "gravity_scale", ui_defaults.DEFAULT_GRAVITY_SCALE)),
                        "sensor_noise_master_enabled": bool(getattr(self.state, "sensor_noise_master_enabled", getattr(ui_defaults, "DEFAULT_SENSOR_NOISE_MASTER_ENABLED", False))),
                        "sensor_noise_components": {
                            str(key): {
                                "enabled": bool(getattr(self.state, f"sensor_noise_{key}_enabled", ui_defaults.SENSOR_NOISE_COMPONENT_DEFAULT_ENABLED.get(key, False))),
                                "scale": float(getattr(self.state, f"sensor_noise_{key}_scale", ui_defaults.SENSOR_NOISE_COMPONENT_DEFAULT_SCALE.get(key, 0.0))),
                            }
                            for key in ui_defaults.SENSOR_NOISE_COMPONENT_KEYS
                        },
                        "object_noise_scale": float(getattr(self.state, "object_noise_scale", ui_defaults.DEFAULT_OBJECT_NOISE_SCALE)),
                        "grasped_object_material_preset": str(
                            ui_defaults.canonical_object_material_preset(
                                getattr(
                                    self.state,
                                    "grasped_object_material_preset",
                                    getattr(ui_defaults, "DEFAULT_OBJECT_MATERIAL_PRESET", "balanced"),
                                )
                            )
                        ),
                    },
                    "scenario": {
                        "scenario_id": str(getattr(self.state, "scenario_id", ui_defaults.DEFAULT_SCENARIO_ID) or ui_defaults.DEFAULT_SCENARIO_ID),
                        "scenario_end_time_s": float(getattr(self.state, "scenario_end_time_s", getattr(ui_defaults, "DEFAULT_SCENARIO_END_TIME_S", 8.0))),
                        "scenario_max_force_n": float(getattr(self.state, "scenario_max_force_n", getattr(ui_defaults, "DEFAULT_SCENARIO_MAX_FORCE_N", 1.0))),
                        "scenario_runtime_tuning": {
                            str(scenario_id): {
                                **({"end_time_s": float(tuning.get("end_time_s"))} if "end_time_s" in tuning else {}),
                                **({"max_force_n": float(tuning.get("max_force_n"))} if "max_force_n" in tuning else {}),
                            }
                            for scenario_id, tuning in dict(getattr(self.state, "scenario_runtime_tuning", {}) or {}).items()
                            if isinstance(scenario_id, str) and isinstance(tuning, dict)
                        },
                    },
                    "controller_profile": {
                        "profile_name": str(getattr(self.state, "active_profile", "") or ""),
                    },
                    "control": {
                        "control_mode": str(getattr(self.state, "control_mode", ui_defaults.DEFAULT_CONTROL_MODE) or ui_defaults.DEFAULT_CONTROL_MODE),
                        "force_command_mode": str(getattr(self.state, "force_command_mode", ui_defaults.DEFAULT_FORCE_COMMAND_MODE) or ui_defaults.DEFAULT_FORCE_COMMAND_MODE),
                        "sensor_sign_mode": str(getattr(self.state, "sensor_sign_mode", ui_defaults.DEFAULT_SENSOR_SIGN_MODE_FALLBACK) or ui_defaults.DEFAULT_SENSOR_SIGN_MODE_FALLBACK),
                        "controller_sampling_rate_hz": float(getattr(self.state, "controller_sampling_rate_hz", ui_defaults.DEFAULT_CONTROLLER_SAMPLING_RATE_HZ)),
                    },
                    "sensor_models": {
                        "overrides": dict(getattr(self.state, "sensor_model_overrides", {}) or {}),
                        "saturation_limits_enabled": bool(getattr(self.state, "sensor_saturation_limits_enabled", ui_defaults.DEFAULT_SENSOR_SATURATION_LIMITS_ENABLED)),
                        "sync_all_tips": bool(getattr(self.state, "sensor_sync_all_tips", ui_defaults.DEFAULT_SENSOR_SYNC_ALL_TIPS)),
                        "controller_input_filter_enabled": bool(getattr(self.state, "controller_input_filter_enabled", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ENABLED)),
                        "controller_input_filter_method": str(
                            ui_defaults.canonical_input_filter_method(
                                getattr(self.state, "controller_input_filter_method", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_METHOD)
                            )
                        ),
                        "controller_input_filter_alpha": float(getattr(self.state, "controller_input_filter_alpha", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ALPHA)),
                        "controller_input_filter_beta": float(getattr(self.state, "controller_input_filter_beta", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_BETA)),
                        "controller_input_filter_gamma": float(getattr(self.state, "controller_input_filter_gamma", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_GAMMA)),
                    },
                    "camera_defaults": {
                        "azimuth": float(getattr(self.state, "camera_azimuth", ui_defaults.DEFAULT_RECIPE_CAMERA_AZIMUTH)),
                        "elevation": float(getattr(self.state, "camera_elevation", ui_defaults.DEFAULT_RECIPE_CAMERA_ELEVATION)),
                        "distance": float(getattr(self.state, "camera_distance", ui_defaults.DEFAULT_RECIPE_CAMERA_DISTANCE)),
                        "lookat": [
                            float(getattr(self.state, "camera_lookat_x", ui_defaults.DEFAULT_RECIPE_CAMERA_LOOKAT_X)),
                            float(getattr(self.state, "camera_lookat_y", ui_defaults.DEFAULT_RECIPE_CAMERA_LOOKAT_Y)),
                            float(getattr(self.state, "camera_lookat_z", ui_defaults.DEFAULT_RECIPE_CAMERA_LOOKAT_Z)),
                        ],
                    },
                    "plot_defaults": {
                        "plot_time_window": float(getattr(self.state, "plot_time_window", ui_defaults.DEFAULT_PLOT_TIME_WINDOW)),
                        "plot_full_history": bool(getattr(self.state, "plot_full_history", ui_defaults.DEFAULT_PLOT_FULL_HISTORY)),
                        "plot_show_legends": bool(getattr(self.state, "plot_show_legends", ui_defaults.DEFAULT_PLOT_SHOW_LEGENDS)),
                        "plot_auto_pad_ratio": float(getattr(self.state, "plot_auto_pad_ratio", ui_defaults.DEFAULT_PLOT_AUTO_PAD_RATIO)),
                        "show_force_plot": bool(getattr(self.state, "show_force_plot", ui_defaults.DEFAULT_SHOW_FORCE_PLOT)),
                        "show_adc_plot": bool(getattr(self.state, "show_adc_plot", ui_defaults.DEFAULT_SHOW_ADC_PLOT)),
                        "show_torque_plot": bool(getattr(self.state, "show_torque_plot", ui_defaults.DEFAULT_SHOW_TORQUE_PLOT)),
                        "show_diag_plot": bool(getattr(self.state, "show_diag_plot", ui_defaults.DEFAULT_SHOW_DIAG_PLOT)),
                        "show_force_location_plot": bool(getattr(self.state, "show_force_location_plot", ui_defaults.DEFAULT_SHOW_FORCE_LOCATION_PLOT)),
                        "plot_curve_visibility": {
                            str(key): bool(value)
                            for key, value in dict(getattr(self.state, "plot_curve_visibility", {}) or {}).items()
                            if isinstance(key, str)
                        },
                        "plot_slot_assignments": {
                            str(slot): str(plot_key)
                            for slot, plot_key in dict(getattr(self.state, "plot_slot_assignments", {}) or {}).items()
                            if isinstance(slot, str)
                        },
                    },
                },
            }

    def _apply_setup_recipe(self, recipe_name):
        recipe = self.state.load_setup_recipe(recipe_name)
        if not isinstance(recipe, dict):
            return

        manual_snapshot = self._capture_manual_control_snapshot()
        pieces = recipe.get("pieces", recipe)
        if not isinstance(pieces, dict):
            pieces = {}

        xml_piece = pieces.get("xml_map", {}) if isinstance(pieces.get("xml_map", {}), dict) else {}
        scenario_piece = pieces.get("scenario", {}) if isinstance(pieces.get("scenario", {}), dict) else {}
        profile_piece = pieces.get("controller_profile", {}) if isinstance(pieces.get("controller_profile", {}), dict) else {}
        control_piece = pieces.get("control", {}) if isinstance(pieces.get("control", {}), dict) else {}
        sensor_piece = pieces.get("sensor_models", {}) if isinstance(pieces.get("sensor_models", {}), dict) else {}
        camera_piece = pieces.get("camera_defaults", {}) if isinstance(pieces.get("camera_defaults", {}), dict) else {}
        plot_piece = pieces.get("plot_defaults", {}) if isinstance(pieces.get("plot_defaults", {}), dict) else {}

        selected_xml = str(xml_piece.get("xml_file", "") or "")
        if selected_xml in self.available_xmls:
            self._set_ui_value_if_exists("ui_xml_file", selected_xml)
            self._handle_xml_file_change(selected_xml)

        gravity_scale = xml_piece.get("gravity_scale", None)
        if gravity_scale is not None:
            try:
                gravity_scale = float(gravity_scale)
            except (TypeError, ValueError):
                gravity_scale = ui_defaults.DEFAULT_GRAVITY_SCALE
            gravity_scale = float(np.clip(gravity_scale, ui_defaults.GRAVITY_SCALE_MIN, ui_defaults.GRAVITY_SCALE_MAX))
            with self.state.lock:
                self.state.gravity_scale = gravity_scale

        component_payload = xml_piece.get("sensor_noise_components", None)
        component_state = {}
        if isinstance(component_payload, dict):
            for key in ui_defaults.SENSOR_NOISE_COMPONENT_KEYS:
                piece = component_payload.get(key, {})
                if not isinstance(piece, dict):
                    piece = {}
                enabled = bool(piece.get("enabled", ui_defaults.SENSOR_NOISE_COMPONENT_DEFAULT_ENABLED.get(key, False)))
                try:
                    scale = float(piece.get("scale", ui_defaults.SENSOR_NOISE_COMPONENT_DEFAULT_SCALE.get(key, 0.0)))
                except (TypeError, ValueError):
                    scale = float(ui_defaults.SENSOR_NOISE_COMPONENT_DEFAULT_SCALE.get(key, 0.0))
                scale = float(np.clip(scale, ui_defaults.SENSOR_NOISE_SCALE_MIN, ui_defaults.SENSOR_NOISE_SCALE_MAX))
                component_state[key] = {"enabled": enabled, "scale": scale}
        else:
            # Backward compatibility with single-noise recipes.
            raw_sensor_noise_type = str(xml_piece.get("sensor_noise_type", ui_defaults.DEFAULT_SENSOR_NOISE_TYPE) or ui_defaults.DEFAULT_SENSOR_NOISE_TYPE).strip().lower()
            raw_sensor_noise_scale = xml_piece.get("sensor_noise_scale", ui_defaults.DEFAULT_SENSOR_NOISE_SCALE)
            try:
                sensor_noise_scale = float(raw_sensor_noise_scale)
            except (TypeError, ValueError):
                sensor_noise_scale = float(ui_defaults.DEFAULT_SENSOR_NOISE_SCALE)
            sensor_noise_scale = float(np.clip(sensor_noise_scale, ui_defaults.SENSOR_NOISE_SCALE_MIN, ui_defaults.SENSOR_NOISE_SCALE_MAX))
            for key in ui_defaults.SENSOR_NOISE_COMPONENT_KEYS:
                component_state[key] = {
                    "enabled": bool(raw_sensor_noise_type == key and sensor_noise_scale > 0.0),
                    "scale": float(sensor_noise_scale if raw_sensor_noise_type == key else ui_defaults.SENSOR_NOISE_COMPONENT_DEFAULT_SCALE.get(key, 0.0)),
                }

        raw_object_noise_scale = xml_piece.get("object_noise_scale", ui_defaults.DEFAULT_OBJECT_NOISE_SCALE)
        try:
            object_noise_scale = float(raw_object_noise_scale)
        except (TypeError, ValueError):
            object_noise_scale = float(ui_defaults.DEFAULT_OBJECT_NOISE_SCALE)
        object_noise_scale = float(np.clip(object_noise_scale, ui_defaults.OBJECT_NOISE_SCALE_MIN, ui_defaults.OBJECT_NOISE_SCALE_MAX))

        with self.state.lock:
            raw_noise_master = xml_piece.get("sensor_noise_master_enabled", None)
            if raw_noise_master is None:
                self.state.sensor_noise_master_enabled = any(
                    bool(component_state.get(key, {}).get("enabled", False))
                    for key in ui_defaults.SENSOR_NOISE_COMPONENT_KEYS
                )
            else:
                self.state.sensor_noise_master_enabled = bool(raw_noise_master)
            for key in ui_defaults.SENSOR_NOISE_COMPONENT_KEYS:
                setattr(self.state, f"sensor_noise_{key}_enabled", bool(component_state.get(key, {}).get("enabled", False)))
                setattr(self.state, f"sensor_noise_{key}_scale", float(component_state.get(key, {}).get("scale", 0.0)))
            self.state.object_noise_scale = object_noise_scale
            self.state.grasped_object_material_preset = ui_defaults.canonical_object_material_preset(
                xml_piece.get(
                    "grasped_object_material_preset",
                    getattr(ui_defaults, "DEFAULT_OBJECT_MATERIAL_PRESET", "balanced"),
                )
            )

        scenario_id = str(scenario_piece.get("scenario_id", "") or "")
        if scenario_id:
            with self.state.lock:
                self.state.scenario_id = scenario_id

        raw_scenario_tuning_map = scenario_piece.get("scenario_runtime_tuning", {})
        parsed_scenario_tuning_map = {}
        if isinstance(raw_scenario_tuning_map, dict):
            for raw_key, raw_value in raw_scenario_tuning_map.items():
                key = str(raw_key or "").strip()
                if not key or not isinstance(raw_value, dict):
                    continue
                item = {}
                if "end_time_s" in raw_value:
                    try:
                        parsed_end = float(raw_value.get("end_time_s", getattr(ui_defaults, "DEFAULT_SCENARIO_END_TIME_S", 8.0)))
                    except (TypeError, ValueError):
                        parsed_end = float(getattr(ui_defaults, "DEFAULT_SCENARIO_END_TIME_S", 8.0))
                    item["end_time_s"] = float(np.clip(
                        parsed_end,
                        float(getattr(ui_defaults, "SCENARIO_END_TIME_MIN_S", 0.25)),
                        float(getattr(ui_defaults, "SCENARIO_END_TIME_MAX_S", 60.0)),
                    ))
                if "max_force_n" in raw_value:
                    try:
                        parsed_force = float(raw_value.get("max_force_n", getattr(ui_defaults, "DEFAULT_SCENARIO_MAX_FORCE_N", 1.0)))
                    except (TypeError, ValueError):
                        parsed_force = float(getattr(ui_defaults, "DEFAULT_SCENARIO_MAX_FORCE_N", 1.0))
                    item["max_force_n"] = float(np.clip(
                        parsed_force,
                        float(getattr(ui_defaults, "SCENARIO_MAX_FORCE_MIN_N", 0.05)),
                        float(getattr(ui_defaults, "SCENARIO_MAX_FORCE_MAX_N", 25.0)),
                    ))
                parsed_scenario_tuning_map[key] = item

        raw_scenario_end_time = scenario_piece.get("scenario_end_time_s", None)
        raw_scenario_max_force = scenario_piece.get("scenario_max_force_n", None)
        with self.state.lock:
            self.state.scenario_runtime_tuning = dict(parsed_scenario_tuning_map)
            if raw_scenario_end_time is not None:
                try:
                    parsed_end = float(raw_scenario_end_time)
                except (TypeError, ValueError):
                    parsed_end = float(getattr(ui_defaults, "DEFAULT_SCENARIO_END_TIME_S", 8.0))
                self.state.scenario_end_time_s = float(np.clip(
                    parsed_end,
                    float(getattr(ui_defaults, "SCENARIO_END_TIME_MIN_S", 0.25)),
                    float(getattr(ui_defaults, "SCENARIO_END_TIME_MAX_S", 60.0)),
                ))
            if raw_scenario_max_force is not None:
                try:
                    parsed_force = float(raw_scenario_max_force)
                except (TypeError, ValueError):
                    parsed_force = float(getattr(ui_defaults, "DEFAULT_SCENARIO_MAX_FORCE_N", 1.0))
                self.state.scenario_max_force_n = float(np.clip(
                    parsed_force,
                    float(getattr(ui_defaults, "SCENARIO_MAX_FORCE_MIN_N", 0.05)),
                    float(getattr(ui_defaults, "SCENARIO_MAX_FORCE_MAX_N", 25.0)),
                ))

            active_scenario_id = str(getattr(self.state, "scenario_id", ui_defaults.DEFAULT_SCENARIO_ID) or ui_defaults.DEFAULT_SCENARIO_ID)
            active_tuning = dict(self.state.scenario_runtime_tuning.get(active_scenario_id, {}) or {})
            if "end_time_s" in active_tuning:
                self.state.scenario_end_time_s = float(active_tuning.get("end_time_s", self.state.scenario_end_time_s))
            if "max_force_n" in active_tuning:
                self.state.scenario_max_force_n = float(active_tuning.get("max_force_n", self.state.scenario_max_force_n))

        control_mode = str(control_piece.get("control_mode", "") or "")
        force_command_mode = str(control_piece.get("force_command_mode", "") or "")
        sensor_sign_mode = str(control_piece.get("sensor_sign_mode", "") or "").strip().lower()
        raw_sampling_rate = control_piece.get("controller_sampling_rate_hz", ui_defaults.DEFAULT_CONTROLLER_SAMPLING_RATE_HZ)
        try:
            sampling_rate = float(raw_sampling_rate)
        except (TypeError, ValueError):
            sampling_rate = float(ui_defaults.DEFAULT_CONTROLLER_SAMPLING_RATE_HZ)
        sampling_rate = float(np.clip(sampling_rate, ui_defaults.CONTROLLER_SAMPLING_RATE_MIN_HZ, ui_defaults.CONTROLLER_SAMPLING_RATE_MAX_HZ))
        with self.state.lock:
            if control_mode in ui_defaults.CONTROL_MODES:
                self.state.control_mode = control_mode
            if force_command_mode in ui_defaults.FORCE_COMMAND_MODES:
                self.state.force_command_mode = force_command_mode
            if sensor_sign_mode in ui_defaults.SENSOR_SIGN_MODES:
                self.state.sensor_sign_mode = sensor_sign_mode
            self.state.controller_sampling_rate_hz = sampling_rate

        raw_sensor_overrides = sensor_piece.get("overrides", {}) if isinstance(sensor_piece, dict) else {}
        parsed_sensor_overrides = {}
        if isinstance(raw_sensor_overrides, dict):
            for sensor_name, cfg in raw_sensor_overrides.items():
                if not isinstance(sensor_name, str) or not isinstance(cfg, dict):
                    continue
                model_name = str(cfg.get("model", "") or "").strip()
                if not model_name:
                    continue
                try:
                    channel_idx = int(cfg.get("channel", 0))
                except (TypeError, ValueError):
                    channel_idx = 0
                extra_cfg = {k: v for k, v in cfg.items() if k not in {"model", "channel"}}
                raw_tip_body = extra_cfg.pop("tip_body", extra_cfg.pop("tip_body_type", None))
                if raw_tip_body is not None:
                    extra_cfg["tip_body"] = sensor_defaults.canonical_tip_body_type(raw_tip_body)
                parsed_sensor_overrides[str(sensor_name)] = {
                    "model": model_name,
                    "channel": max(0, channel_idx),
                    **extra_cfg,
                }
        with self.state.lock:
            self.state.sensor_model_overrides = parsed_sensor_overrides
            self.state.sensor_saturation_limits_enabled = bool(sensor_piece.get("saturation_limits_enabled", ui_defaults.DEFAULT_SENSOR_SATURATION_LIMITS_ENABLED))
            self.state.sensor_sync_all_tips = bool(sensor_piece.get("sync_all_tips", ui_defaults.DEFAULT_SENSOR_SYNC_ALL_TIPS))
            self.state.controller_input_filter_enabled = bool(sensor_piece.get("controller_input_filter_enabled", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ENABLED))
            self.state.controller_input_filter_method = str(
                ui_defaults.canonical_input_filter_method(
                    sensor_piece.get("controller_input_filter_method", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_METHOD)
                )
            )
            raw_alpha = sensor_piece.get("controller_input_filter_alpha", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ALPHA)
            try:
                alpha = float(raw_alpha)
            except (TypeError, ValueError):
                alpha = float(ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ALPHA)
            self.state.controller_input_filter_alpha = float(np.clip(alpha, ui_defaults.CONTROLLER_INPUT_FILTER_ALPHA_MIN, ui_defaults.CONTROLLER_INPUT_FILTER_ALPHA_MAX))
            raw_beta = sensor_piece.get("controller_input_filter_beta", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_BETA)
            try:
                beta = float(raw_beta)
            except (TypeError, ValueError):
                beta = float(ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_BETA)
            self.state.controller_input_filter_beta = float(np.clip(beta, ui_defaults.CONTROLLER_INPUT_FILTER_BETA_MIN, ui_defaults.CONTROLLER_INPUT_FILTER_BETA_MAX))
            raw_gamma = sensor_piece.get("controller_input_filter_gamma", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_GAMMA)
            try:
                gamma = float(raw_gamma)
            except (TypeError, ValueError):
                gamma = float(ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_GAMMA)
            self.state.controller_input_filter_gamma = float(np.clip(gamma, ui_defaults.CONTROLLER_INPUT_FILTER_GAMMA_MIN, ui_defaults.CONTROLLER_INPUT_FILTER_GAMMA_MAX))
        self.state.save_sensor_preferences()
        self._sync_sensor_config_controls(self.state.xml_file, reset_values=False)
        self._sync_sensor_saturation_button_state()

        if camera_piece:
            self._apply_default_camera_config(camera_piece)

        if plot_piece:
            with self.state.lock:
                for key in (
                    "plot_time_window",
                    "plot_full_history",
                    "plot_show_legends",
                    "plot_auto_pad_ratio",
                    "show_force_plot",
                    "show_adc_plot",
                    "show_torque_plot",
                    "show_diag_plot",
                    "show_force_location_plot",
                ):
                    if key in plot_piece:
                        setattr(self.state, key, plot_piece[key])
                loaded_curve_visibility = plot_piece.get("plot_curve_visibility", None)
                if isinstance(loaded_curve_visibility, dict):
                    self.state.plot_curve_visibility = {
                        str(key): bool(value)
                        for key, value in loaded_curve_visibility.items()
                        if isinstance(key, str)
                    }
                loaded_slot_assignments = plot_piece.get("plot_slot_assignments", None)
                if isinstance(loaded_slot_assignments, dict):
                    merged = dict(ui_defaults.DEFAULT_PLOT_SLOT_ASSIGNMENTS)
                    for slot_key in ui_defaults.PLOT_SLOT_KEYS:
                        value = loaded_slot_assignments.get(slot_key, merged.get(slot_key))
                        if isinstance(value, str) and value:
                            merged[slot_key] = str(value)
                    self.state.plot_slot_assignments = merged

        profile_name = str(profile_piece.get("profile_name", "") or "")
        if profile_name and profile_name in self.state.get_saved_configs():
            self._load_controller(None, profile_name)

        self._restore_manual_control_snapshot(manual_snapshot)
        self.state._set_last_used_setup_recipe(recipe_name)
        with self.state.lock:
            self.state.setup_recipe_name = str(recipe_name).replace(".json", "")

        self.state.save_plot_preferences()

        self._sync_ui_from_state()
        self._sync_plot_visibility()
        self._set_ui_value_if_exists("ui_setup_recipe_combo", self.state.active_setup_recipe)
        self._request_full_env_reset(preserve_camera=True)

    def _refresh_setup_recipe_list(self):
        recipes = self.state.get_saved_setup_recipes()
        if not dpg.does_item_exist("ui_setup_recipe_combo"):
            return
        dpg.configure_item("ui_setup_recipe_combo", items=recipes)
        selected = dpg.get_value("ui_setup_recipe_combo")
        if selected not in recipes and recipes:
            dpg.set_value("ui_setup_recipe_combo", recipes[0])

    def _save_setup_recipe(self, sender, app_data):
        self._ensure_editable_setup_recipe_name()
        with self.state.lock:
            recipe_name = str(getattr(self.state, "setup_recipe_name", "") or "").strip()
        if not recipe_name:
            recipe_name = ui_defaults.DEFAULT_SETUP_RECIPE_NAME
        payload = self._build_setup_recipe_payload()
        if self.state.save_setup_recipe(recipe_name, payload):
            self._refresh_setup_recipe_list()
            self._set_ui_value_if_exists("ui_setup_recipe_combo", self.state.active_setup_recipe)

    def _ensure_editable_setup_recipe_name(self):
        with self.state.lock:
            current_name = str(getattr(self.state, "setup_recipe_name", "") or "")
        if not self.state.is_protected_setup_recipe_name(current_name):
            return

        base_name = f"{ui_defaults.DEFAULT_SETUP_RECIPE_NAME}_copy"
        saved_recipes = set(self.state.get_saved_setup_recipes())
        candidate = base_name
        suffix = 1
        while self.state._normalize_setup_recipe_name(candidate) in saved_recipes:
            candidate = f"{base_name}_{suffix}"
            suffix += 1

        with self.state.lock:
            self.state.setup_recipe_name = candidate
        self._set_ui_value_if_exists("ui_setup_recipe_name", candidate)

    def _load_setup_recipe(self, sender, app_data):
        selected = str(app_data or "")
        if not selected and dpg.does_item_exist("ui_setup_recipe_combo"):
            selected = str(dpg.get_value("ui_setup_recipe_combo") or "")
        if not selected:
            return
        self._apply_setup_recipe(selected)

    def _delete_setup_recipe(self, sender=None, app_data=None, user_data=None):
        selected = ""
        if dpg.does_item_exist("ui_setup_recipe_combo"):
            selected = str(dpg.get_value("ui_setup_recipe_combo") or "")

        if not selected:
            with self.state.lock:
                selected = str(getattr(self.state, "setup_recipe_name", "") or "")

        if not selected:
            return

        if self.state.delete_setup_recipe(selected):
            self._refresh_setup_recipe_list()
            recipes = self.state.get_saved_setup_recipes()
            next_selection = recipes[0] if recipes else ""
            self._set_ui_value_if_exists("ui_setup_recipe_combo", next_selection)
            if next_selection:
                with self.state.lock:
                    self.state.setup_recipe_name = str(next_selection).replace(".json", "")
                self._set_ui_value_if_exists("ui_setup_recipe_name", self.state.setup_recipe_name)

    def _reset_gravity_scale(self, sender=None, app_data=None, user_data=None):
        with self.state.lock:
            self.state.gravity_scale = ui_defaults.DEFAULT_GRAVITY_SCALE
        self._set_ui_value_if_exists("ui_gravity_scale", ui_defaults.DEFAULT_GRAVITY_SCALE)
        self._request_full_env_reset(preserve_camera=True)

    def _reset_sensor_noise_settings(self, sender=None, app_data=None, user_data=None):
        with self.state.lock:
            self.state.sensor_noise_type = ui_defaults.DEFAULT_SENSOR_NOISE_TYPE
            self.state.sensor_noise_scale = ui_defaults.DEFAULT_SENSOR_NOISE_SCALE
            self.state.sensor_noise_master_enabled = bool(getattr(ui_defaults, "DEFAULT_SENSOR_NOISE_MASTER_ENABLED", False))
            for key in ui_defaults.SENSOR_NOISE_COMPONENT_KEYS:
                setattr(self.state, f"sensor_noise_{key}_enabled", False)
                setattr(self.state, f"sensor_noise_{key}_scale", float(ui_defaults.SENSOR_NOISE_COMPONENT_DEFAULT_SCALE.get(key, 0.0)))
        self._set_ui_value_if_exists("ui_sensor_noise_type", ui_defaults.DEFAULT_SENSOR_NOISE_TYPE)
        self._set_ui_value_if_exists("ui_sensor_noise_scale", ui_defaults.DEFAULT_SENSOR_NOISE_SCALE)
        self._set_ui_value_if_exists("ui_noise_all_enabled", False)
        self._set_ui_value_if_exists("ui_noise_white_enabled", False)
        self._set_ui_value_if_exists("ui_noise_pink_enabled", False)
        self._set_ui_value_if_exists("ui_noise_quantization_enabled", False)
        self._set_ui_value_if_exists("ui_noise_impulse_enabled", False)
        self._set_ui_value_if_exists("ui_noise_white_scale", 0.0)
        self._set_ui_value_if_exists("ui_noise_pink_scale", 0.0)
        self._set_ui_value_if_exists("ui_noise_quantization_scale", 0.0)
        self._set_ui_value_if_exists("ui_noise_impulse_scale", 0.0)
        self.state.save_sensor_preferences()

    def _reset_object_noise_settings(self, sender=None, app_data=None, user_data=None):
        with self.state.lock:
            self.state.object_noise_scale = ui_defaults.DEFAULT_OBJECT_NOISE_SCALE
        self._set_ui_value_if_exists("ui_object_noise_scale", ui_defaults.DEFAULT_OBJECT_NOISE_SCALE)
        self._request_full_env_reset(preserve_camera=True)

    def _save_controller(self, sender, app_data):
        self._ensure_editable_save_name()
        if self.state.save_controller():
            self._refresh_config_list()
            self._set_ui_value_if_exists("ui_config_combo", self.state.active_profile)

    def _delete_controller(self, sender=None, app_data=None, user_data=None):
        selected = ""
        if dpg.does_item_exist("ui_config_combo"):
            selected = str(dpg.get_value("ui_config_combo") or "")

        if not selected:
            with self.state.lock:
                selected = str(getattr(self.state, "save_name", "") or "")

        if not selected:
            return

        if self.state.delete_controller(selected):
            self._refresh_config_list()
            configs = self.state.get_saved_configs()
            next_selection = configs[0] if configs else ui_defaults.DEFAULT_CONTROLLER_CONFIG_FILENAME
            self._set_ui_value_if_exists("ui_config_combo", next_selection)
            with self.state.lock:
                self.state.save_name = str(next_selection).replace(".json", "")
            self._set_ui_value_if_exists("ui_save_name", self.state.save_name)

    def _ensure_editable_save_name(self):
        with self.state.lock:
            current_name = str(getattr(self.state, "save_name", "") or "")
        if not self.state.is_protected_controller_config_name(current_name):
            return

        base_name = f"{ui_defaults.DEFAULT_CONTROLLER_CONFIG_NAME}_copy"
        saved_configs = set(self.state.get_saved_configs())
        candidate = base_name
        suffix = 1
        while self.state._normalize_controller_config_name(candidate) in saved_configs:
            candidate = f"{base_name}_{suffix}"
            suffix += 1

        with self.state.lock:
            self.state.save_name = candidate
        self._set_ui_value_if_exists("ui_save_name", candidate)

    def _reset_controller(self):
        snapshot = getattr(self, "_startup_controller_snapshot", None)

        def _snapshot_float(field, fallback):
            if not isinstance(snapshot, dict):
                return float(fallback)
            try:
                return float(snapshot.get(field, fallback))
            except (TypeError, ValueError):
                return float(fallback)

        def _snapshot_int(field, fallback):
            if not isinstance(snapshot, dict):
                return int(fallback)
            try:
                return int(snapshot.get(field, fallback))
            except (TypeError, ValueError):
                return int(fallback)

        with self.state.lock:
            controller_type = str(getattr(self.state, "controller_type", ui_defaults.DEFAULT_CONTROLLER_TYPE) or ui_defaults.DEFAULT_CONTROLLER_TYPE)
            if controller_type not in ui_defaults.CONTROLLER_TYPES:
                controller_type = ui_defaults.DEFAULT_CONTROLLER_TYPE

            pid_kp_default = _snapshot_float("pid_kp", ui_defaults.DEFAULT_PID_KP)
            pid_ki_default = _snapshot_float("pid_ki", ui_defaults.DEFAULT_PID_KI)
            pid_kd_default = _snapshot_float("pid_kd", ui_defaults.DEFAULT_PID_KD)
            mpc_q_default = _snapshot_float("mpc_q", ui_defaults.DEFAULT_MPC_Q)
            mpc_r_default = _snapshot_float("mpc_r", ui_defaults.DEFAULT_MPC_R)
            mpc_lf_default = _snapshot_float("mpc_lf", ui_defaults.DEFAULT_MPC_LF)
            mpc_ld_default = _snapshot_float("mpc_ld", ui_defaults.DEFAULT_MPC_LD)
            mpc_horizon_default = _snapshot_int("mpc_horizon", ui_defaults.DEFAULT_MPC_HORIZON)

            if controller_type == "PID":
                self.state.pid_kp = float(np.clip(pid_kp_default, float(getattr(self.state, "pid_kp_min", 0.0)), float(getattr(self.state, "pid_kp_max", 0.5))))
                self.state.pid_ki = float(np.clip(pid_ki_default, float(getattr(self.state, "pid_ki_min", 0.0)), float(getattr(self.state, "pid_ki_max", 0.2))))
                self.state.pid_kd = float(np.clip(pid_kd_default, float(getattr(self.state, "pid_kd_min", 0.0)), float(getattr(self.state, "pid_kd_max", 0.1))))
            elif controller_type == "MPC":
                self.state.mpc_q = float(np.clip(mpc_q_default, ui_defaults.MPC_Q_MIN, ui_defaults.MPC_Q_MAX))
                self.state.mpc_r = float(np.clip(mpc_r_default, ui_defaults.MPC_R_MIN, ui_defaults.MPC_R_MAX))
                self.state.mpc_lf = float(np.clip(mpc_lf_default, ui_defaults.MPC_LF_MIN, ui_defaults.MPC_LF_MAX))
                self.state.mpc_ld = float(np.clip(mpc_ld_default, ui_defaults.MPC_LD_MIN, ui_defaults.MPC_LD_MAX))
                self.state.mpc_horizon = int(np.clip(mpc_horizon_default, ui_defaults.MPC_HORIZON_MIN, ui_defaults.MPC_HORIZON_MAX))

        self._sync_ui_from_state()
        self._request_sim_reset(preserve_camera=True)

    def _load_controller(self, sender, app_data):
        if app_data:
            with self.state.lock:
                prev_gravity = float(getattr(self.state, "gravity_scale", ui_defaults.DEFAULT_GRAVITY_SCALE))
                prev_controller_type = str(getattr(self.state, "controller_type", ui_defaults.DEFAULT_CONTROLLER_TYPE) or ui_defaults.DEFAULT_CONTROLLER_TYPE)
            normalized_name = self.state._normalize_controller_config_name(app_data)
            self.state.load_controller(app_data)
            if normalized_name == ui_defaults.DEFAULT_CONTROLLER_CONFIG_FILENAME:
                with self.state.lock:
                    if prev_controller_type in ui_defaults.CONTROLLER_TYPES:
                        self.state.controller_type = prev_controller_type
                    active_type = str(getattr(self.state, "controller_type", ui_defaults.DEFAULT_CONTROLLER_TYPE) or ui_defaults.DEFAULT_CONTROLLER_TYPE)
                    if active_type == "MPC":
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
            self.state.save_plot_preferences()
            self.state.save_sensor_preferences()
            self._ensure_editable_save_name()
            self._sync_ui_from_state()
            with self.state.lock:
                curr_gravity = float(getattr(self.state, "gravity_scale", ui_defaults.DEFAULT_GRAVITY_SCALE))
            if abs(curr_gravity - prev_gravity) > 1e-9:
                self._request_sim_reset(preserve_camera=True)

    def _load_selected_controller(self, sender=None, app_data=None, user_data=None):
        selected = ""
        if dpg.does_item_exist("ui_config_combo"):
            selected = str(dpg.get_value("ui_config_combo") or "")
        if selected:
            self._load_controller(None, selected)

    def _refresh_config_list(self):
        configs = self.state.get_saved_configs()
        if not configs:
            configs = [ui_defaults.DEFAULT_CONTROLLER_CONFIG_NAME]
        if not dpg.does_item_exist("ui_config_combo"):
            return
        dpg.configure_item("ui_config_combo", items=configs)
        current = dpg.get_value("ui_config_combo")
        if current not in configs:
            dpg.set_value("ui_config_combo", configs[0])
