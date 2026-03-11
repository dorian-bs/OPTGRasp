import logging
from pathlib import Path

import dearpygui.dearpygui as dpg
import numpy as np
import scipy.io as sio

logger = logging.getLogger(__name__)

from robot_grasp.config.scenarios import scenario_id_to_label, scenario_label_to_id
from robot_grasp.config.system.paths import ASSETS_DIR, DATA_DIR
from robot_grasp.robotics.control.inference.actuator_limits import infer_lift_target_bounds, infer_pid_gain_bounds
from robot_grasp.config.xml.controls import infer_runtime_actuator_controls
from robot_grasp.robotics.sensing.utils import (
    available_sensor_names_from_xml,
    list_sensor_model_options,
    resolve_sensor_model_mat_path,
)
from robot_grasp.robotics.sensing.presets import auto_sensor_overrides_for_xml
from robot_grasp.ui.runtime.shared import defaults as ui_defaults


class UIControlsMixin:
    SENSOR_CONFIG_ITEMS = ("normal", "bent", "straight")

    def _set_lift_slider(self, sender, app_data, user_data):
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

    def _xml_control_specs(self):
        with self.state.lock:
            return list(getattr(self.state, "xml_control_specs", []))

    def _find_lift_spec(self):
        specs = self._xml_control_specs()
        for spec in specs:
            if bool(spec.get("is_lift", False)):
                return spec
        return None

    @staticmethod
    def _is_finger_spec(spec):
        name = str(spec.get("actuator_name", "")).lower()
        joint = str(spec.get("joint_name", "")).lower()
        if bool(spec.get("is_lift", False)):
            return False
        tokens = ("finger", "grip", "claw", "left", "right", "prox", "dist", "j1", "j2")
        return any(t in name for t in tokens) or any(t in joint for t in tokens)

    def _sync_position_target_bounds(self):
        specs = self._xml_control_specs()
        finger_specs = [s for s in specs if self._is_finger_spec(s)]
        if not finger_specs:
            self._position_target_bounds = (-1.0, 1.0)
            return

        max_abs = 0.0
        for spec in finger_specs:
            lo = float(spec.get("min_value", -1.0))
            hi = float(spec.get("max_value", 1.0))
            max_abs = max(max_abs, abs(lo), abs(hi))

        max_abs = float(max(0.2, max_abs))
        self._position_target_bounds = (-max_abs, max_abs)

    def _sync_position_target_slider_bounds(self):
        lo, hi = self._position_target_bounds
        for tag in ("ui_position_target",):
            if not dpg.does_item_exist(tag):
                continue
            dpg.configure_item(tag, min_value=float(lo), max_value=float(hi))
            curr = float(dpg.get_value(tag))
            dpg.set_value(tag, float(np.clip(curr, lo, hi)))

    def _refresh_xml_control_schema(self, xml_rel_path, reset_values=False):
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
            return "N1_normal"
        return "ideal"

    @staticmethod
    def _is_tactile_tip_sensor_name(sensor_name):
        lname = str(sensor_name or "").lower()
        has_tip = "tip" in lname
        has_tactile = ("tactile" in lname) or ("touch" in lname)
        return bool(has_tip and has_tactile)

    @classmethod
    def _sanitize_sensor_config(cls, config_name):
        cfg = str(config_name or "normal").strip().lower()
        if cfg not in cls.SENSOR_CONFIG_ITEMS:
            return "normal"
        return cfg

    @staticmethod
    def _sensor_model_family(model_name):
        stem = Path(str(model_name or "").strip()).stem
        if stem.lower().startswith("sensor_"):
            stem = stem[7:]
        family = stem.split("_", 1)[0].upper() if stem else ""
        return family or "IDEAL"

    @classmethod
    def _sensor_model_config(cls, model_name):
        lname = str(model_name or "").strip().lower()
        if lname.endswith("_bent"):
            return "bent"
        if lname.endswith("_straight"):
            return "straight"
        if lname.endswith("_normal"):
            return "normal"
        return "normal"

    @classmethod
    def _split_sensor_model_family_config(cls, model_name):
        family = cls._sensor_model_family(model_name)
        config_name = cls._sensor_model_config(model_name)
        if family == "IDEAL":
            return "ideal", "normal"
        return family, config_name

    @classmethod
    def _build_sensor_model_name(cls, family_name, config_name):
        family = str(family_name or "ideal").strip().upper()
        if not family or family == "IDEAL":
            return "ideal"
        cfg = cls._sanitize_sensor_config(config_name)
        return f"{family}_{cfg}"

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

    def _sensor_channel_combo_items(self, model_name, selected_channel=0):
        try:
            selected_idx = max(0, int(selected_channel))
        except (TypeError, ValueError):
            selected_idx = 0

        model_key = str(model_name or "ideal").strip() or "ideal"
        cached_max = self.sensor_channel_combo_cache.get(model_key)
        default_max = 0 if model_key.lower() == "ideal" else 7
        max_channel_idx = int(cached_max) if cached_max is not None else int(default_max)

        if cached_max is None and model_key.lower() != "ideal":
            mat_path = resolve_sensor_model_mat_path(model_key, DATA_DIR)
            if mat_path is not None and Path(mat_path).exists():
                try:
                    data = sio.loadmat(str(mat_path))
                    measurements = np.asarray(data.get("measurements", np.empty((0, 0))))
                    if measurements.ndim <= 1:
                        channel_count = 1 if measurements.size > 0 else 0
                    else:
                        channel_count = int(max(0, measurements.shape[1]))
                    max_channel_idx = max(0, channel_count - 1)
                except Exception:
                    logger.debug("Could not infer channel count from %s", mat_path, exc_info=True)
                    max_channel_idx = 0
            self.sensor_channel_combo_cache[model_key] = int(max(default_max, max_channel_idx))

        highest = max(int(max_channel_idx), int(selected_idx), 0)
        return [str(i) for i in range(highest + 1)]

    def _active_tip_sensor_names(self):
        with self.state.lock:
            overrides = dict(getattr(self.state, "sensor_model_overrides", {}) or {})

        names = sorted([name for name in overrides.keys() if self._is_tactile_tip_sensor_name(name)])
        if names:
            return names

        fallback = sorted([name for name in self.sensor_row_tags.keys() if self._is_tactile_tip_sensor_name(name)])
        return fallback

    def _update_tip_sensor_overrides(self, sensor_name, *, family_name=None, config_name=None, channel_idx=None):
        src_sensor = str(sensor_name or "").strip()
        if not src_sensor:
            return []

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

            target_names = tip_names if sync_all else [src_sensor]

            for target_sensor in target_names:
                prev = dict(overrides.get(target_sensor, {}) or {})
                prev_model = str(prev.get("model", self._default_model_for_sensor_name(target_sensor)) or "ideal").strip() or "ideal"
                prev_family, prev_config = self._split_sensor_model_family_config(prev_model)

                next_family = prev_family if family_name is None else ("ideal" if str(family_name).lower() == "ideal" else str(family_name).upper())
                next_config = self._sanitize_sensor_config(prev.get("config", prev_config) if config_name is None else config_name)

                if next_family == "ideal":
                    next_config = "normal"

                try:
                    prev_channel_idx = int(prev.get("channel", 0))
                except (TypeError, ValueError):
                    prev_channel_idx = 0
                next_channel_idx = max(0, int(prev_channel_idx if channel_idx is None else channel_idx))

                model_name = self._build_sensor_model_name(next_family, next_config)
                stored_family, stored_config = self._split_sensor_model_family_config(model_name)
                extra_cfg = {k: v for k, v in prev.items() if k not in {"model", "channel", "family", "config"}}
                overrides[target_sensor] = {
                    "model": model_name,
                    "channel": next_channel_idx,
                    "family": stored_family,
                    "config": stored_config,
                    **extra_cfg,
                }

            self.state.sensor_model_overrides = overrides

        return list(target_names)

    def _sensor_model_items(self):
        models = list_sensor_model_options(DATA_DIR)
        filtered = []
        for model_name in models:
            lname = str(model_name).lower()
            stem = str(model_name).replace("\\", "/").split("/")[-1]
            if stem.lower().startswith("sensor_"):
                stem = stem[7:]
            family = stem.split("_", 1)[0].upper()
            if lname == "ideal":
                continue
            if ("human" in lname) or ("temp" in lname):
                continue
            if family in {"P1", "P2", "T1", "T2"}:
                continue
            filtered.append(model_name)
        return ["ideal"] + filtered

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
                family_name, inferred_config = self._split_sensor_model_family_config(model_name)
                config_name = self._sanitize_sensor_config(cfg.get("config", inferred_config))
                try:
                    channel_idx = int(cfg.get("channel", 0))
                except (TypeError, ValueError):
                    channel_idx = 0
                extra_cfg = {k: v for k, v in cfg.items() if k not in {"model", "channel", "family", "config"}}
                normalized[str(sensor_name)] = {
                    "model": model_name,
                    "channel": max(0, channel_idx),
                    "family": family_name,
                    "config": config_name,
                    **extra_cfg,
                }

        with self.state.lock:
            self.state.sensor_model_overrides = normalized

        return available

    def _set_sensor_model_override(self, sender, app_data, user_data):
        sensor_name = str(user_data or "").strip()
        if not sensor_name:
            return
        selected_family = str(app_data or "ideal").strip() or "ideal"
        self._update_tip_sensor_overrides(sensor_name, family_name=selected_family)
        with self.state.lock:
            xml_rel = str(getattr(self.state, "xml_file", "") or "")
        self._sync_sensor_config_controls(xml_rel_path=xml_rel, reset_values=False)

        self._request_full_env_reset(preserve_camera=True)

    def _set_sensor_config_override(self, sender, app_data, user_data):
        sensor_name = str(user_data or "").strip()
        if not sensor_name:
            return
        requested_config = self._sanitize_sensor_config(app_data)
        self._update_tip_sensor_overrides(sensor_name, config_name=requested_config)
        with self.state.lock:
            xml_rel = str(getattr(self.state, "xml_file", "") or "")
        self._sync_sensor_config_controls(xml_rel_path=xml_rel, reset_values=False)

        self._request_full_env_reset(preserve_camera=True)

    def _set_sensor_channel_override(self, sender, app_data, user_data):
        sensor_name = str(user_data or "").strip()
        if not sensor_name:
            return
        try:
            channel_idx = int(app_data)
        except (TypeError, ValueError):
            channel_idx = 0
        self._update_tip_sensor_overrides(sensor_name, channel_idx=max(0, channel_idx))
        with self.state.lock:
            xml_rel = str(getattr(self.state, "xml_file", "") or "")
        self._sync_sensor_config_controls(xml_rel_path=xml_rel, reset_values=False)
        self._request_full_env_reset(preserve_camera=True)

    def _sync_sensor_config_controls(self, xml_rel_path=None, reset_values=False):
        if not dpg.does_item_exist(self.sensor_control_group_tag):
            return

        if xml_rel_path is None:
            with self.state.lock:
                xml_rel_path = str(getattr(self.state, "xml_file", "") or "")

        sensor_names = self._normalize_sensor_overrides_for_xml(xml_rel_path, reset_values=reset_values)
        sensor_names = [s for s in sensor_names if self._is_tactile_tip_sensor_name(s)]
        active_names = set(sensor_names)

        for sensor_name in list(self.sensor_row_tags.keys()):
            if sensor_name in active_names:
                continue
            row_tag = self.sensor_row_tags.pop(sensor_name)
            if dpg.does_item_exist(row_tag):
                dpg.delete_item(row_tag)
            self.sensor_model_combo_tags.pop(sensor_name, None)
            self.sensor_config_combo_tags.pop(sensor_name, None)
            self.sensor_channel_input_tags.pop(sensor_name, None)

        with self.state.lock:
            overrides = dict(getattr(self.state, "sensor_model_overrides", {}) or {})

        recommended = auto_sensor_overrides_for_xml(
            xml_rel_path=str(xml_rel_path or ""),
            available_sensors=list(sensor_names),
        )

        family_items = self._sensor_family_items()
        for sensor_name in sensor_names:
            cfg = dict(overrides.get(sensor_name, {}) or {})
            rec_cfg = dict(recommended.get(sensor_name, {}) or {})
            model_name = str(cfg.get("model", rec_cfg.get("model", self._default_model_for_sensor_name(sensor_name))) or "ideal")
            family_name, inferred_config = self._split_sensor_model_family_config(model_name)
            config_name = self._sanitize_sensor_config(cfg.get("config", rec_cfg.get("config", inferred_config)))
            try:
                channel_idx = int(cfg.get("channel", rec_cfg.get("channel", 0)))
            except (TypeError, ValueError):
                channel_idx = 0
            channel_idx = max(0, channel_idx)

            family_combo_items = list(family_items)
            if family_name not in family_combo_items:
                family_combo_items.append(family_name)
            config_combo_items = list(self.SENSOR_CONFIG_ITEMS)
            channel_combo_items = self._sensor_channel_combo_items(model_name, selected_channel=channel_idx)
            channel_value = str(channel_idx)
            if channel_value not in channel_combo_items:
                channel_combo_items.append(channel_value)
                channel_combo_items.sort(key=lambda x: int(x))

            row_tag = self.sensor_row_tags.get(sensor_name)
            combo_tag = self.sensor_model_combo_tags.get(sensor_name)
            config_tag = self.sensor_config_combo_tags.get(sensor_name)
            chan_tag = self.sensor_channel_input_tags.get(sensor_name)

            if row_tag is None or not dpg.does_item_exist(row_tag):
                row_tag = f"ui_sensor_row_{self._safe_tag(sensor_name)}"
                combo_tag = f"ui_sensor_family_{self._safe_tag(sensor_name)}"
                config_tag = f"ui_sensor_config_{self._safe_tag(sensor_name)}"
                chan_tag = f"ui_sensor_channel_{self._safe_tag(sensor_name)}"
                self.sensor_row_tags[sensor_name] = row_tag
                self.sensor_model_combo_tags[sensor_name] = combo_tag
                self.sensor_config_combo_tags[sensor_name] = config_tag
                self.sensor_channel_input_tags[sensor_name] = chan_tag

                with dpg.group(parent=self.sensor_control_group_tag, tag=row_tag):
                    dpg.add_text(sensor_name)
                    dpg.add_combo(
                        family_combo_items,
                        label="Family",
                        default_value=family_name,
                        width=190,
                        callback=self._set_sensor_model_override,
                        user_data=sensor_name,
                        tag=combo_tag,
                    )
                    dpg.add_combo(
                        config_combo_items,
                        label="Config",
                        default_value=config_name,
                        width=190,
                        enabled=(family_name != "ideal"),
                        callback=self._set_sensor_config_override,
                        user_data=sensor_name,
                        tag=config_tag,
                    )
                    dpg.add_combo(
                        channel_combo_items,
                        label="Channel",
                        default_value=channel_value,
                        width=190,
                        callback=self._set_sensor_channel_override,
                        user_data=sensor_name,
                        tag=chan_tag,
                    )
                    dpg.add_separator()
            else:
                if combo_tag and dpg.does_item_exist(combo_tag):
                    dpg.configure_item(combo_tag, items=family_combo_items)
                    dpg.set_value(combo_tag, family_name)
                if config_tag and dpg.does_item_exist(config_tag):
                    dpg.configure_item(config_tag, items=config_combo_items)
                    dpg.set_value(config_tag, config_name)
                    dpg.configure_item(config_tag, enabled=(family_name != "ideal"))
                if chan_tag and dpg.does_item_exist(chan_tag):
                    dpg.configure_item(chan_tag, items=channel_combo_items)
                    dpg.set_value(chan_tag, channel_value)

        has_sensors = bool(sensor_names)
        self._set_ui_visibility_if_exists(self.sensor_empty_text_tag, not has_sensors)

    def _sync_main_command_ui_visibility(self):
        with self.state.lock:
            control_mode = str(getattr(self.state, "control_mode", ui_defaults.DEFAULT_CONTROL_MODE))

        show_force = control_mode == "Force"
        show_position = control_mode == "Position"

        self._set_ui_visibility_if_exists("ui_target_force", show_force)
        self._set_ui_visibility_if_exists("ui_position_target", show_position)

    def _sync_live_force_target_slider(self):
        if not dpg.does_item_exist("ui_target_force"):
            with self.state.lock:
                self.state.ui_target_force_active = False
            return

        try:
            is_active = bool(dpg.is_item_active("ui_target_force"))
        except Exception:
            logger.debug("Could not query ui_target_force active state", exc_info=True)
            is_active = False

        with self.state.lock:
            self.state.ui_target_force_active = is_active
            target_force = float(getattr(self.state, "target_force", 0.0))

        if is_active:
            return

        try:
            slider_val = float(dpg.get_value("ui_target_force"))
        except Exception:
            logger.debug("Could not read ui_target_force slider value", exc_info=True)
            slider_val = target_force

        if abs(slider_val - target_force) > 1e-9:
            dpg.set_value("ui_target_force", target_force)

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

    def _set_var(self, sender, app_data, user_data):
        value = app_data
        if user_data == "scenario_id":
            value = scenario_label_to_id(str(app_data))
        elif user_data == "force_command_mode":
            value = str(app_data)
            if value not in ui_defaults.FORCE_COMMAND_MODES:
                value = ui_defaults.DEFAULT_FORCE_COMMAND_MODE
        elif user_data == "sensor_sign_mode":
            value = str(app_data).strip().lower()
            if value not in ui_defaults.SENSOR_SIGN_MODES:
                value = ui_defaults.DEFAULT_SENSOR_SIGN_MODE_FALLBACK
        elif user_data == "position_target":
            lo, hi = self._position_target_bounds
            value = float(np.clip(float(app_data), lo, hi))
        elif user_data == "gravity_scale":
            value = float(np.clip(float(app_data), ui_defaults.GRAVITY_SCALE_MIN, ui_defaults.GRAVITY_SCALE_MAX))
        elif user_data == "mpc_lf":
            value = float(np.clip(float(app_data), ui_defaults.MPC_LF_MIN, ui_defaults.MPC_LF_MAX))
        elif user_data == "mpc_ld":
            value = float(np.clip(float(app_data), ui_defaults.MPC_LD_MIN, ui_defaults.MPC_LD_MAX))
        elif user_data == "plot_auto_pad_ratio":
            value = float(np.clip(float(app_data), ui_defaults.PLOT_AUTO_PAD_RATIO_MIN, ui_defaults.PLOT_AUTO_PAD_RATIO_MAX))
        elif user_data == "sensor_noise_scale":
            value = float(np.clip(float(app_data), ui_defaults.SENSOR_NOISE_SCALE_MIN, ui_defaults.SENSOR_NOISE_SCALE_MAX))

        with self.state.lock:
            setattr(self.state, user_data, value)

        if user_data == "mpc_ld":
            self._set_ui_value_if_exists("ui_mpc_ld", value)
            self._set_ui_value_if_exists("ui_mpc_ld_exact", value)

        if user_data == "xml_file":
            self._handle_xml_file_change(str(app_data))
        elif user_data == "scenario_id":
            self._trigger_reset()
        elif user_data == "gravity_scale":
            self._request_full_env_reset(preserve_camera=True)
        elif user_data == "sensor_sign_mode":
            self._request_full_env_reset(preserve_camera=True)
        elif user_data in {"sensor_physics_enabled", "sensor_deformation_enabled", "sensor_noise_enabled", "sensor_noise_scale"}:
            self._request_full_env_reset(preserve_camera=True)
        elif user_data == "plot_show_legends":
            self._sync_plot_legend_visibility()
        if user_data in ("control_mode", "controller_type", "force_command_mode"):
            self._sync_controller_ui_visibility()

    def _toggle_mode(self, sender, app_data):
        with self.state.lock:
            self.state.mode = "run" if self.state.mode == "pause" else "pause"
            mode_str = self.state.mode
        dpg.set_item_label(sender, "Pause Sim" if mode_str == "run" else "Resume Sim")

    def _sync_pause_button_label(self):
        if not dpg.does_item_exist("ui_btn_pause"):
            return
        with self.state.lock:
            mode_str = str(getattr(self.state, "mode", ui_defaults.DEFAULT_MODE))
        dpg.set_item_label("ui_btn_pause", "Pause Sim" if mode_str == "run" else "Resume Sim")

    def _set_remove_sensor_saturation_limits(self, sender=None, app_data=None, user_data=None):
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

    def _sync_sensor_saturation_button_state(self):
        if not dpg.does_item_exist("ui_chk_remove_sensor_saturation"):
            return

        with self.state.lock:
            enabled = bool(getattr(self.state, "sensor_saturation_limits_enabled", ui_defaults.DEFAULT_SENSOR_SATURATION_LIMITS_ENABLED))

        dpg.set_value("ui_chk_remove_sensor_saturation", not enabled)

    def _trigger_reset(self):
        self._clear_runtime_traces(capture_previous_run=True)
        self._reset_all_controls(zero_target_force=True)
        with self.state.lock:
            self.state.ui_target_force_active = False
        self._request_sim_reset(preserve_camera=True)
        if dpg.does_item_exist("ui_btn_pause"):
            dpg.set_item_label("ui_btn_pause", "Pause Sim")

    def _trigger_reset_controls(self, sender=None, app_data=None, user_data=None):
        self._reset_all_controls(zero_target_force=True)

    def _reset_all_controls(self, zero_target_force=False):
        with self.state.lock:
            current_target_force = 0.0 if bool(zero_target_force) else float(getattr(self.state, "target_force", 1.0))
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

    def _sync_controller_ui_visibility(self):
        with self.state.lock:
            control_mode = str(getattr(self.state, "control_mode", ui_defaults.DEFAULT_CONTROL_MODE))
            controller_type = str(getattr(self.state, "controller_type", ui_defaults.DEFAULT_CONTROLLER_TYPE))
            force_command_mode = str(getattr(self.state, "force_command_mode", ui_defaults.DEFAULT_FORCE_COMMAND_MODE) or ui_defaults.DEFAULT_FORCE_COMMAND_MODE)

        self._sync_main_command_ui_visibility()
        is_force_mode = (control_mode == "Force")
        is_closed_loop_force = is_force_mode and (force_command_mode == ui_defaults.DEFAULT_FORCE_COMMAND_MODE)

        if dpg.does_item_exist("ui_controller_type"):
            dpg.configure_item("ui_controller_type", show=is_closed_loop_force)
        if dpg.does_item_exist("ui_force_command_mode"):
            dpg.configure_item("ui_force_command_mode", show=is_force_mode)
        if dpg.does_item_exist("ui_pid_group"):
            dpg.configure_item("ui_pid_group", show=(is_closed_loop_force and controller_type == "PID"))
        if dpg.does_item_exist("ui_mpc_group"):
            dpg.configure_item("ui_mpc_group", show=(is_closed_loop_force and controller_type == "MPC"))

    def _capture_manual_control_snapshot(self):
        with self.state.lock:
            return {
                "target_force": float(getattr(self.state, "target_force", ui_defaults.DEFAULT_TARGET_FORCE)),
                "force_command_mode": str(getattr(self.state, "force_command_mode", ui_defaults.DEFAULT_FORCE_COMMAND_MODE) or ui_defaults.DEFAULT_FORCE_COMMAND_MODE),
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
                "sensor_saturation_limits_enabled": bool(getattr(self.state, "sensor_saturation_limits_enabled", ui_defaults.DEFAULT_SENSOR_SATURATION_LIMITS_ENABLED)),
                "sensor_physics_enabled": bool(getattr(self.state, "sensor_physics_enabled", ui_defaults.DEFAULT_SENSOR_PHYSICS_ENABLED)),
                "sensor_deformation_enabled": bool(getattr(self.state, "sensor_deformation_enabled", ui_defaults.DEFAULT_SENSOR_DEFORMATION_ENABLED)),
                "sensor_noise_enabled": bool(getattr(self.state, "sensor_noise_enabled", ui_defaults.DEFAULT_SENSOR_NOISE_ENABLED)),
                "sensor_noise_scale": float(getattr(self.state, "sensor_noise_scale", ui_defaults.DEFAULT_SENSOR_NOISE_SCALE)),
                "sensor_sync_all_tips": bool(getattr(self.state, "sensor_sync_all_tips", ui_defaults.DEFAULT_SENSOR_SYNC_ALL_TIPS)),
                "topology_prox_weight": float(getattr(self.state, "topology_prox_weight", ui_defaults.DEFAULT_TOPOLOGY_PROX_WEIGHT)),
                "topology_dist_weight": float(getattr(self.state, "topology_dist_weight", ui_defaults.DEFAULT_TOPOLOGY_DIST_WEIGHT)),
                "topology_balance_gain": float(getattr(self.state, "topology_balance_gain", ui_defaults.DEFAULT_TOPOLOGY_BALANCE_GAIN)),
                "topology_cross_coupling": float(getattr(self.state, "topology_cross_coupling", ui_defaults.DEFAULT_TOPOLOGY_CROSS_COUPLING)),
            }

    def _restore_manual_control_snapshot(self, snapshot):
        if not isinstance(snapshot, dict):
            return

        with self.state.lock:
            for field in (
                "target_force", "force_command_mode", "sensor_sign_mode", "position_target",
                "lift_target", "pid_kp", "pid_ki", "pid_kd", "mpc_q", "mpc_r", "mpc_lf", "mpc_ld",
                "out_limit", "max_vel", "sensor_saturation_limits_enabled",
                "sensor_physics_enabled", "sensor_deformation_enabled", "sensor_noise_enabled", "sensor_noise_scale",
                "sensor_sync_all_tips",
                "topology_prox_weight", "topology_dist_weight",
                "topology_balance_gain", "topology_cross_coupling",
            ):
                if field in snapshot:
                    setattr(self.state, field, snapshot[field])

            if "mpc_horizon" in snapshot:
                self.state.mpc_horizon = int(snapshot["mpc_horizon"])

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

    def _sync_ui_from_state(self):
        with self.state.lock:
            updates = {
                "ui_target_force": self.state.target_force,
                "ui_control_mode": self.state.control_mode,
                "ui_force_command_mode": str(getattr(self.state, "force_command_mode", ui_defaults.DEFAULT_FORCE_COMMAND_MODE) or ui_defaults.DEFAULT_FORCE_COMMAND_MODE),
                "ui_sensor_sign_mode": str(getattr(self.state, "sensor_sign_mode", ui_defaults.DEFAULT_SENSOR_SIGN_MODE_FALLBACK) or ui_defaults.DEFAULT_SENSOR_SIGN_MODE_FALLBACK),
                "ui_controller_type": self.state.controller_type,
                "ui_position_target": self.state.position_target,
                "ui_lift_target": self.state.lift_target,
                "ui_pid_kp": self.state.pid_kp,
                "ui_pid_ki": self.state.pid_ki,
                "ui_pid_kd": self.state.pid_kd,
                "ui_mpc_q": self.state.mpc_q,
                "ui_mpc_r": self.state.mpc_r,
                "ui_mpc_lf": self.state.mpc_lf,
                "ui_mpc_ld": self.state.mpc_ld,
                "ui_mpc_ld_exact": self.state.mpc_ld,
                "ui_topology_prox": self.state.topology_prox_weight,
                "ui_topology_dist": self.state.topology_dist_weight,
                "ui_topology_bal": self.state.topology_balance_gain,
                "ui_topology_cross": self.state.topology_cross_coupling,
                "ui_sensor_physics_enabled": bool(getattr(self.state, "sensor_physics_enabled", ui_defaults.DEFAULT_SENSOR_PHYSICS_ENABLED)),
                "ui_sensor_deformation_enabled": bool(getattr(self.state, "sensor_deformation_enabled", ui_defaults.DEFAULT_SENSOR_DEFORMATION_ENABLED)),
                "ui_sensor_noise_enabled": bool(getattr(self.state, "sensor_noise_enabled", ui_defaults.DEFAULT_SENSOR_NOISE_ENABLED)),
                "ui_sensor_noise_scale": float(getattr(self.state, "sensor_noise_scale", ui_defaults.DEFAULT_SENSOR_NOISE_SCALE)),
                "ui_sensor_sync_all_tips": bool(getattr(self.state, "sensor_sync_all_tips", ui_defaults.DEFAULT_SENSOR_SYNC_ALL_TIPS)),
                "ui_plot_time_window": self.state.plot_time_window,
                "ui_plot_full_history": self.state.plot_full_history,
                "ui_plot_show_legends": bool(getattr(self.state, "plot_show_legends", ui_defaults.DEFAULT_PLOT_SHOW_LEGENDS)),
                "ui_force_auto_ylim": self.state.force_auto_ylim,
                "ui_force_y_min": self.state.force_y_min,
                "ui_force_y_max": self.state.force_y_max,
                "ui_adc_auto_ylim": self.state.adc_auto_ylim,
                "ui_adc_y_min": self.state.adc_y_min,
                "ui_adc_y_max": self.state.adc_y_max,
                "ui_torque_auto_ylim": self.state.torque_auto_ylim,
                "ui_torque_y_min": self.state.torque_y_min,
                "ui_torque_y_max": self.state.torque_y_max,
                "ui_diag_auto_ylim": self.state.diag_auto_ylim,
                "ui_diag_y_min": self.state.diag_y_min,
                "ui_diag_y_max": self.state.diag_y_max,
                "ui_show_force_plot": self.state.show_force_plot,
                "ui_show_adc_plot": self.state.show_adc_plot,
                "ui_show_torque_plot": self.state.show_torque_plot,
                "ui_show_diag_plot": self.state.show_diag_plot,
                "ui_scenario_combo": scenario_id_to_label(self.state.scenario_id),
                "ui_gravity_scale": float(getattr(self.state, "gravity_scale", ui_defaults.DEFAULT_GRAVITY_SCALE)),
                "ui_setup_recipe_name": self.state.setup_recipe_name,
                "ui_plot_auto_pad_ratio": float(getattr(self.state, "plot_auto_pad_ratio", ui_defaults.DEFAULT_PLOT_AUTO_PAD_RATIO)),
                "ui_plot_layout_preset": str(getattr(self.state, "plot_layout_preset", ui_defaults.DEFAULT_PLOT_LAYOUT_PRESET)),
                "ui_save_name": str(getattr(self.state, "save_name", "") or ""),
            }
            if hasattr(self.state, "mpc_horizon"):
                updates["ui_mpc_horizon"] = self.state.mpc_horizon

        for tag, value in updates.items():
            self._set_ui_value_if_exists(tag, value)
        self._sync_controller_ui_visibility()
        self._sync_plot_visibility()
        self._sync_plot_legend_visibility()
        self._sync_position_target_slider_bounds()
        self._sync_xml_secondary_controls()
        self._sync_sensor_config_controls(self.state.xml_file, reset_values=False)
        self._update_pid_slider_bounds(self.state.xml_file)
        self._sync_sensor_saturation_button_state()
        if dpg.does_item_exist("ui_plot_prev_run_overlay"):
            self._suppress_prev_overlay_callback = True
            try:
                dpg.set_value("ui_plot_prev_run_overlay", bool(getattr(self, "show_previous_run_overlay", False)))
            finally:
                self._suppress_prev_overlay_callback = False
