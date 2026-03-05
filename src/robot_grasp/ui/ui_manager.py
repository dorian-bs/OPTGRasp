import dearpygui.dearpygui as dpg
import numpy as np
import re
import time
from robot_grasp.config.settings import ASSETS_DIR, DATA_DIR
from robot_grasp.config.scenarios import (
    list_scenario_labels,
    default_scenario_for_xml,
    default_camera_for_xml,
    scenario_id_to_label,
    scenario_label_to_id,
)
from robot_grasp.config.robot_profiles import default_controller_profile_for_xml
from robot_grasp.control.actuator_limits import infer_lift_target_bounds, infer_pid_gain_bounds
from robot_grasp.control.xml_controls import infer_runtime_actuator_controls
from robot_grasp.ui.runtime.utils.sensors import available_sensor_names_from_xml, list_sensor_model_options

class UIManager:
    def __init__(self, state, available_xmls):
        self.state = state
        self.available_xmls = available_xmls
        self.tex_tag = "mujoco_render_texture"
        self.camera_image_tag = "ui_camera_image"
        self.camera_panel_tag = "ui_camera_panel"
        self.camera_handlers_tag = "ui_camera_handlers"
        self._camera_drag_active = False
        self._camera_last_drag_delta = (0.0, 0.0)
        self._camera_last_mouse_pos = None
        self.dynamic_torque_tags = {}
        self.dynamic_torque_checks = {}
        self.dynamic_adc_tags = {}
        self.dynamic_force_tags = {}
        self.torque_channel_visibility = {}
        self.torque_selector_group_tag = "ui_torque_selector_group"
        self.camera_panel_height_regular = 500
        self.camera_image_size_regular = 400
        self.dashboard_window_tag = "ui_dashboard_window"
        self.left_panel_tag = "ui_left_panel"
        self.right_panel_tag = "ui_right_panel"
        self._responsive_layout_sig = None
        self._last_plotted_t = None
        self.xml_control_group_tag = "ui_xml_control_group"
        self.xml_control_slider_tags = {}
        self.xml_secondary_control_tags = {}
        self._position_target_bounds = (-1.0, 1.0)
        self.sensor_control_group_tag = "ui_sensor_control_group"
        self.sensor_empty_text_tag = "ui_sensor_control_empty"
        self.sensor_row_tags = {}
        self.sensor_model_combo_tags = {}
        self.sensor_channel_input_tags = {}

    @staticmethod
    def _safe_tag(name):
        return re.sub(r"[^a-zA-Z0-9_]", "_", name)

    @staticmethod
    def _aligned_xy(t_arr, y_arr):
        n = min(len(t_arr), len(y_arr))
        if n <= 0:
            return [], []
        return t_arr[-n:], y_arr[-n:]

    @staticmethod
    def _set_ui_value_if_exists(tag, value):
        if dpg.does_item_exist(tag):
            dpg.set_value(tag, value)

    def _get_viewport_height(self):
        fn_names = [
            "get_viewport_client_height",
            "get_viewport_height",
        ]
        for fn_name in fn_names:
            if hasattr(dpg, fn_name):
                try:
                    val = int(getattr(dpg, fn_name)())
                    if val > 0:
                        return val
                except Exception:
                    continue
        return 900

    def _get_viewport_width(self):
        fn_names = [
            "get_viewport_client_width",
            "get_viewport_width",
        ]
        for fn_name in fn_names:
            if hasattr(dpg, fn_name):
                try:
                    val = int(getattr(dpg, fn_name)())
                    if val > 0:
                        return val
                except Exception:
                    continue
        return 1600

    def _apply_responsive_layout(self, force=False):
        vw = max(900, int(self._get_viewport_width()))
        vh = max(640, int(self._get_viewport_height()))

        left_ratio = 0.30 if vw < 1300 else 0.27
        left_w = int(np.clip(vw * left_ratio, 400, 460))

        # Two columns of plots in right pane
        right_w = max(620, vw - left_w - 36)
        gap = 12
        plot_w = max(280, int((right_w - gap) / 2))
        plot_h = max(220, int((vh - 72) / 2))

        panel_base = self.camera_panel_height_regular
        panel_h = int(np.clip(panel_base, 320, max(340, int(vh * 0.62))))
        image_cap = self.camera_image_size_regular
        image_s = int(np.clip(min(image_cap, left_w - 20), 240, image_cap))
        helper_wrap = max(220, image_s - 10)

        sig = (vw, vh, left_w, plot_w, plot_h, panel_h, image_s)
        if (not force) and (sig == self._responsive_layout_sig):
            return

        if dpg.does_item_exist(self.dashboard_window_tag):
            dpg.configure_item(self.dashboard_window_tag, width=vw, height=vh)
        if dpg.does_item_exist(self.left_panel_tag):
            dpg.configure_item(self.left_panel_tag, width=left_w)
        if dpg.does_item_exist(self.camera_panel_tag):
            dpg.configure_item(self.camera_panel_tag, height=panel_h)
        if dpg.does_item_exist(self.camera_image_tag):
            dpg.configure_item(self.camera_image_tag, width=image_s, height=image_s)
        if dpg.does_item_exist("ui_camera_help"):
            dpg.configure_item("ui_camera_help", wrap=helper_wrap)

        for plot_tag in ("plot_force_tracking", "plot_adc", "plot_torque", "plot_diag"):
            if dpg.does_item_exist(plot_tag):
                dpg.configure_item(plot_tag, width=plot_w, height=plot_h)

        self._responsive_layout_sig = sig

    @staticmethod
    def _compute_ylim(values, auto_mode, manual_min, manual_max, pad_ratio=0.1):
        if not auto_mode:
            lo = float(manual_min)
            hi = float(manual_max)
            if hi <= lo:
                hi = lo + 1.0
            return lo, hi

        if not values:
            lo = float(manual_min)
            hi = float(manual_max)
            if hi <= lo:
                hi = lo + 1.0
            return lo, hi

        lo = float(min(values))
        hi = float(max(values))
        span = hi - lo
        if span < 1e-6:
            span = max(abs(hi), 1.0) * 0.2
            lo -= span
            hi += span
        else:
            pad = span * pad_ratio
            lo -= pad
            hi += pad
        return lo, hi

    def _ensure_dynamic_torque_series(self, channel_names):
        for channel in channel_names:
            if channel in self.dynamic_torque_tags:
                continue
            tag = f"s_trq_dyn_{self._safe_tag(channel)}"
            if not dpg.does_item_exist(tag):
                dpg.add_line_series([], [], label=channel, parent="y_axis_t", tag=tag)
            self.dynamic_torque_tags[channel] = tag
            self.torque_channel_visibility.setdefault(channel, True)

    def _ensure_dynamic_adc_series(self, channel_names):
        active = set(channel_names)

        for channel in list(self.dynamic_adc_tags.keys()):
            if channel not in active:
                series_tag = self.dynamic_adc_tags.pop(channel)
                if dpg.does_item_exist(series_tag):
                    dpg.delete_item(series_tag)

        for channel in channel_names:
            if channel in self.dynamic_adc_tags:
                continue
            tag = f"s_adc_dyn_{self._safe_tag(channel)}"
            if not dpg.does_item_exist(tag):
                dpg.add_line_series([], [], label=channel, parent="y_axis_a", tag=tag)
            self.dynamic_adc_tags[channel] = tag

    def _ensure_dynamic_force_series(self, channel_names):
        active = set(channel_names)

        for channel in list(self.dynamic_force_tags.keys()):
            if channel not in active:
                series_tag = self.dynamic_force_tags.pop(channel)
                if dpg.does_item_exist(series_tag):
                    dpg.delete_item(series_tag)

        for channel in channel_names:
            if channel in self.dynamic_force_tags:
                continue
            tag = f"s_force_dyn_{self._safe_tag(channel)}"
            if not dpg.does_item_exist(tag):
                dpg.add_line_series([], [], label=f"{channel} (Force)", parent="y_axis_f", tag=tag)
            self.dynamic_force_tags[channel] = tag

    def _toggle_torque_channel(self, sender, app_data, user_data):
        channel = user_data
        visible = bool(app_data)
        self.torque_channel_visibility[channel] = visible
        series_tag = self.dynamic_torque_tags.get(channel)
        if series_tag and dpg.does_item_exist(series_tag):
            dpg.configure_item(series_tag, show=visible)

    def _sync_torque_channel_controls(self, channel_names):
        active = set(channel_names)

        # Remove dynamic series for channels no longer present
        for channel in list(self.dynamic_torque_tags.keys()):
            if channel not in active:
                series_tag = self.dynamic_torque_tags.pop(channel)
                if dpg.does_item_exist(series_tag):
                    dpg.delete_item(series_tag)

        # Remove controls for channels no longer present
        for channel in list(self.dynamic_torque_checks.keys()):
            if channel not in active:
                chk_tag = self.dynamic_torque_checks.pop(channel)
                if dpg.does_item_exist(chk_tag):
                    dpg.delete_item(chk_tag)
                self.torque_channel_visibility.pop(channel, None)

        # Add controls for newly discovered channels
        for channel in channel_names:
            if channel in self.dynamic_torque_checks:
                continue
            chk_tag = f"ui_chk_trq_{self._safe_tag(channel)}"
            self.dynamic_torque_checks[channel] = chk_tag
            default_vis = self.torque_channel_visibility.get(channel, True)
            dpg.add_checkbox(
                label=channel,
                default_value=default_vis,
                callback=self._toggle_torque_channel,
                user_data=channel,
                parent=self.torque_selector_group_tag,
                tag=chk_tag,
            )

    def _apply_torque_visibility_preset(self, mode):
        for channel in self.dynamic_torque_tags.keys():
            if mode == "all":
                visible = True
            elif mode == "none":
                visible = False
            elif mode == "left":
                visible = "left" in channel.lower()
            elif mode == "right":
                visible = "right" in channel.lower()
            else:
                visible = True

            self.torque_channel_visibility[channel] = visible
            series_tag = self.dynamic_torque_tags.get(channel)
            if series_tag and dpg.does_item_exist(series_tag):
                dpg.configure_item(series_tag, show=visible)

            chk_tag = self.dynamic_torque_checks.get(channel)
            if chk_tag and dpg.does_item_exist(chk_tag):
                dpg.set_value(chk_tag, visible)

    def _preset_torque_all(self):
        self._apply_torque_visibility_preset("all")

    def _preset_torque_none(self):
        self._apply_torque_visibility_preset("none")

    def _preset_torque_left(self):
        self._apply_torque_visibility_preset("left")

    def _preset_torque_right(self):
        self._apply_torque_visibility_preset("right")

    def _sync_plot_visibility(self):
        plot_map = {
            "plot_force_tracking": bool(getattr(self.state, "show_force_plot", True)),
            "plot_adc": bool(getattr(self.state, "show_adc_plot", True)),
            "plot_torque": bool(getattr(self.state, "show_torque_plot", True)),
            "plot_diag": bool(getattr(self.state, "show_diag_plot", True)),
        }
        for tag, visible in plot_map.items():
            if dpg.does_item_exist(tag):
                dpg.configure_item(tag, show=visible)

    def _toggle_plot_item(self, sender, app_data, user_data):
        state_attr = str(user_data)
        with self.state.lock:
            setattr(self.state, state_attr, bool(app_data))
        self._sync_plot_visibility()

    def _set_plot_layout(self, mode):
        mode = str(mode or "all").strip().lower()
        if mode not in {"all", "control", "sensors", "force", "position", "validation"}:
            mode = "all"

        layout = {
            "show_force_plot": True,
            "show_adc_plot": True,
            "show_torque_plot": True,
            "show_diag_plot": True,
        }
        if mode == "control":
            layout = {
                "show_force_plot": True,
                "show_adc_plot": False,
                "show_torque_plot": True,
                "show_diag_plot": True,
            }
        elif mode == "sensors":
            layout = {
                "show_force_plot": True,
                "show_adc_plot": True,
                "show_torque_plot": True,
                "show_diag_plot": False,
            }
        elif mode == "force":
            layout = {
                "show_force_plot": True,
                "show_adc_plot": False,
                "show_torque_plot": False,
                "show_diag_plot": True,
            }
        elif mode == "position":
            layout = {
                "show_force_plot": False,
                "show_adc_plot": False,
                "show_torque_plot": True,
                "show_diag_plot": True,
            }
        elif mode == "validation":
            layout = {
                "show_force_plot": True,
                "show_adc_plot": True,
                "show_torque_plot": True,
                "show_diag_plot": True,
            }

        with self.state.lock:
            self.state.plot_layout_preset = mode
            for key, value in layout.items():
                setattr(self.state, key, value)

        for state_attr, chk_tag in [
            ("show_force_plot", "ui_show_force_plot"),
            ("show_adc_plot", "ui_show_adc_plot"),
            ("show_torque_plot", "ui_show_torque_plot"),
            ("show_diag_plot", "ui_show_diag_plot"),
        ]:
            if dpg.does_item_exist(chk_tag):
                dpg.set_value(chk_tag, bool(getattr(self.state, state_attr, True)))
        self._set_ui_value_if_exists("ui_plot_layout_preset", mode)
        self._sync_plot_visibility()

    def _set_plot_layout_preset(self, sender, app_data, user_data=None):
        self._set_plot_layout(str(app_data))

    def _set_lift_preset(self, value):
        lift_spec = self._find_lift_spec()
        if lift_spec is None:
            return
        lift_name = str(lift_spec.get("actuator_name", "")).strip()
        if not lift_name:
            return
        lo = float(lift_spec.get("min_value", -0.15))
        hi = float(lift_spec.get("max_value", 0.10))
        target = float(np.clip(float(value), lo, hi))
        with self.state.lock:
            self.state.lift_target = target
            values = dict(getattr(self.state, "xml_control_values", {}) or {})
            values[lift_name] = target
            self.state.xml_control_values = values
        self._set_ui_value_if_exists("ui_lift_target", target)

    def _nudge_lift(self, delta):
        lift_spec = self._find_lift_spec()
        if lift_spec is None:
            return
        lift_name = str(lift_spec.get("actuator_name", "")).strip()
        if not lift_name:
            return
        lo = float(lift_spec.get("min_value", -0.15))
        hi = float(lift_spec.get("max_value", 0.10))
        with self.state.lock:
            values = dict(getattr(self.state, "xml_control_values", {}) or {})
            curr = float(values.get(lift_name, getattr(self.state, "lift_target", 0.0)))
            nxt = float(np.clip(curr + float(delta), lo, hi))
            self.state.lift_target = nxt
            values[lift_name] = nxt
            self.state.xml_control_values = values
        self._set_ui_value_if_exists("ui_lift_target", nxt)

    def _set_lift_slider(self, sender, app_data, user_data):
        self._set_lift_preset(float(app_data))

    def _update_lift_slider_bounds(self, xml_rel_path):
        self._refresh_xml_control_schema(xml_rel_path, reset_values=False)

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
                    lo = float(lift_spec.get("min_value", -0.15))
                    hi = float(lift_spec.get("max_value", 0.10))
                    self.state.lift_target_min = lo
                    self.state.lift_target_max = hi
                    self.state.lift_target = float(np.clip(float(values[lift_name]), lo, hi))

        self._sync_position_target_bounds()
        self._sync_position_target_slider_bounds()
        self._sync_xml_secondary_controls()
        if dpg.does_item_exist("ui_lift_target"):
            with self.state.lock:
                lo = float(getattr(self.state, "lift_target_min", -0.15))
                hi = float(getattr(self.state, "lift_target_max", 0.10))
                lift_value = float(getattr(self.state, "lift_target", 0.0))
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
                lo = float(getattr(self.state, "lift_target_min", -0.15))
                hi = float(getattr(self.state, "lift_target_max", 0.10))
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

    def _sensor_model_items(self):
        models = list_sensor_model_options(DATA_DIR)
        filtered = []
        for model_name in models:
            lname = str(model_name).lower()
            if lname == "ideal":
                continue
            if ("human" in lname) or ("temp" in lname):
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
                try:
                    channel_idx = int(cfg.get("channel", 0))
                except (TypeError, ValueError):
                    channel_idx = 0
                normalized[str(sensor_name)] = {
                    "model": model_name,
                    "channel": max(0, channel_idx),
                }

        with self.state.lock:
            self.state.sensor_model_overrides = normalized

        return available

    def _set_sensor_model_override(self, sender, app_data, user_data):
        sensor_name = str(user_data or "").strip()
        if not sensor_name:
            return
        model_name = str(app_data or "ideal").strip() or "ideal"

        with self.state.lock:
            overrides = dict(getattr(self.state, "sensor_model_overrides", {}) or {})
            prev = dict(overrides.get(sensor_name, {}) or {})
            try:
                channel_idx = int(prev.get("channel", 0))
            except (TypeError, ValueError):
                channel_idx = 0
            overrides[sensor_name] = {
                "model": model_name,
                "channel": max(0, channel_idx),
            }
            self.state.sensor_model_overrides = overrides

        self._request_full_env_reset(preserve_camera=True)

    def _set_sensor_channel_override(self, sender, app_data, user_data):
        sensor_name = str(user_data or "").strip()
        if not sensor_name:
            return
        try:
            channel_idx = int(app_data)
        except (TypeError, ValueError):
            channel_idx = 0
        channel_idx = max(0, channel_idx)

        with self.state.lock:
            overrides = dict(getattr(self.state, "sensor_model_overrides", {}) or {})
            prev = dict(overrides.get(sensor_name, {}) or {})
            model_name = str(prev.get("model", self._default_model_for_sensor_name(sensor_name)) or "ideal")
            overrides[sensor_name] = {
                "model": model_name,
                "channel": channel_idx,
            }
            self.state.sensor_model_overrides = overrides

        input_tag = self.sensor_channel_input_tags.get(sensor_name)
        if input_tag and dpg.does_item_exist(input_tag):
            dpg.set_value(input_tag, channel_idx)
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
            self.sensor_channel_input_tags.pop(sensor_name, None)

        with self.state.lock:
            overrides = dict(getattr(self.state, "sensor_model_overrides", {}) or {})

        model_items = self._sensor_model_items()
        for sensor_name in sensor_names:
            cfg = dict(overrides.get(sensor_name, {}) or {})
            model_name = str(cfg.get("model", self._default_model_for_sensor_name(sensor_name)) or "ideal")
            try:
                channel_idx = int(cfg.get("channel", 0))
            except (TypeError, ValueError):
                channel_idx = 0
            channel_idx = max(0, channel_idx)

            combo_items = list(model_items)
            if model_name not in combo_items:
                combo_items.append(model_name)

            row_tag = self.sensor_row_tags.get(sensor_name)
            combo_tag = self.sensor_model_combo_tags.get(sensor_name)
            chan_tag = self.sensor_channel_input_tags.get(sensor_name)

            if row_tag is None or not dpg.does_item_exist(row_tag):
                row_tag = f"ui_sensor_row_{self._safe_tag(sensor_name)}"
                combo_tag = f"ui_sensor_model_{self._safe_tag(sensor_name)}"
                chan_tag = f"ui_sensor_channel_{self._safe_tag(sensor_name)}"
                self.sensor_row_tags[sensor_name] = row_tag
                self.sensor_model_combo_tags[sensor_name] = combo_tag
                self.sensor_channel_input_tags[sensor_name] = chan_tag

                with dpg.group(horizontal=True, parent=self.sensor_control_group_tag, tag=row_tag):
                    dpg.add_text(sensor_name)
                    dpg.add_combo(
                        combo_items,
                        default_value=model_name,
                        width=145,
                        callback=self._set_sensor_model_override,
                        user_data=sensor_name,
                        tag=combo_tag,
                    )
                    dpg.add_input_int(
                        label="Ch",
                        default_value=channel_idx,
                        min_value=0,
                        min_clamped=True,
                        width=80,
                        callback=self._set_sensor_channel_override,
                        user_data=sensor_name,
                        tag=chan_tag,
                    )
            else:
                if combo_tag and dpg.does_item_exist(combo_tag):
                    dpg.configure_item(combo_tag, items=combo_items)
                    dpg.set_value(combo_tag, model_name)
                if chan_tag and dpg.does_item_exist(chan_tag):
                    dpg.set_value(chan_tag, channel_idx)

        has_sensors = bool(sensor_names)
        self._set_ui_visibility_if_exists(self.sensor_empty_text_tag, not has_sensors)

    def _sync_main_command_ui_visibility(self):
        with self.state.lock:
            control_mode = str(getattr(self.state, "control_mode", "Force"))

        show_force = control_mode == "Force"
        show_position = control_mode == "Position"

        self._set_ui_visibility_if_exists("ui_target_force", show_force)
        self._set_ui_visibility_if_exists("ui_position_target", show_position)

    @staticmethod
    def _set_ui_visibility_if_exists(tag, show):
        if dpg.does_item_exist(tag):
            dpg.configure_item(tag, show=bool(show))

    def _sync_live_force_target_slider(self):
        if not dpg.does_item_exist("ui_target_force"):
            with self.state.lock:
                self.state.ui_target_force_active = False
            return

        try:
            is_active = bool(dpg.is_item_active("ui_target_force"))
        except Exception:
            is_active = False

        with self.state.lock:
            self.state.ui_target_force_active = is_active
            target_force = float(getattr(self.state, "target_force", 0.0))

        if is_active:
            return

        try:
            slider_val = float(dpg.get_value("ui_target_force"))
        except Exception:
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

    def _preset_lift_down(self):
        self._nudge_lift(-0.05)

    def _preset_lift_up(self):
        self._nudge_lift(0.05)

    def _apply_default_camera_config(self, camera_cfg):
        with self.state.lock:
            self.state.camera_mode = "free"
            self.state.camera_azimuth = float(camera_cfg.get("azimuth", self.state.camera_azimuth))
            self.state.camera_elevation = float(camera_cfg.get("elevation", self.state.camera_elevation))
            self.state.camera_distance = float(camera_cfg.get("distance", self.state.camera_distance))
            lookat = camera_cfg.get("lookat", None)
            if isinstance(lookat, (list, tuple)) and len(lookat) >= 3:
                self.state.camera_lookat_x = float(lookat[0])
                self.state.camera_lookat_y = float(lookat[1])
                self.state.camera_lookat_z = float(lookat[2])
            else:
                lookat_z = camera_cfg.get("lookat_z", camera_cfg.get("height", None))
                if lookat_z is not None:
                    self.state.camera_lookat_z = float(lookat_z)

    def _load_linked_profile_for_xml(self, selected_xml):
        linked_profile = default_controller_profile_for_xml(selected_xml)
        if not linked_profile:
            return
        saved = self.state.get_saved_configs()
        if linked_profile in saved:
            self._load_controller(None, linked_profile)
            if dpg.does_item_exist("ui_config_combo"):
                dpg.set_value("ui_config_combo", linked_profile)

    def _handle_xml_file_change(self, selected_xml):
        self.state.set_last_used_xml(selected_xml)
        self._refresh_xml_control_schema(selected_xml, reset_values=True)
        self._sync_sensor_config_controls(selected_xml, reset_values=True)
        self._update_pid_slider_bounds(selected_xml)

        default_scenario = default_scenario_for_xml(selected_xml)
        camera_cfg = default_camera_for_xml(selected_xml)
        with self.state.lock:
            self.state.preserve_camera_on_reset = False
            self.state.scenario_id = default_scenario
        self._apply_default_camera_config(camera_cfg)

        if dpg.does_item_exist("ui_scenario_combo"):
            dpg.set_value("ui_scenario_combo", scenario_id_to_label(default_scenario))
        self._sync_camera_controls()
        self._load_linked_profile_for_xml(selected_xml)
        self._trigger_reset()

    def _request_sim_reset(self, preserve_camera=True):
        with self.state.lock:
            self.state.preserve_camera_on_reset = bool(preserve_camera)
            self.state.reset_flag = True

    def _request_full_env_reset(self, preserve_camera=True):
        with self.state.lock:
            for deque_buf in self.state.plot_data.values():
                deque_buf.clear()
            for deque_buf in getattr(self.state, "torque_data", {}).values():
                deque_buf.clear()
            self.state.debug_info = {}
            self.state.mode = "run"

        self._clear_plot_series()
        self._request_sim_reset(preserve_camera=preserve_camera)
        if dpg.does_item_exist("ui_btn_pause"):
            dpg.set_item_label("ui_btn_pause", "Pause Sim")

    @staticmethod
    def _compute_x_limits(last_t, plot_cfg):
        if plot_cfg["full_history"]:
            x_pad = max(0.2, min(1.5, 0.02 * max(1.0, last_t)))
            return 0.0, last_t + x_pad

        t_window = max(1.0, plot_cfg["time_window"])
        x_pad = min(1.0, 0.08 * t_window)
        return max(0.0, last_t - t_window), last_t + x_pad

    @staticmethod
    def _set_diag_series_labels(controller_type):
        if controller_type == "PID":
            dpg.set_item_label("s_p", "P Component")
            dpg.set_item_label("s_i", "I Component")
            dpg.set_item_label("s_d", "D Component")
        elif controller_type == "MPC":
            dpg.set_item_label("s_p", "dU (Optimal Slew)")
            dpg.set_item_label("s_i", "d_est (Observer Force Offset)")
            dpg.set_item_label("s_d", "Tracking Error vs Estimator")

    @staticmethod
    def _update_debug_panel(debug_info):
        mode_val = debug_info.get("mode", "-")
        ctrl_val = debug_info.get("controller", "-")
        scen_val = debug_info.get("scenario_id", "-")
        tgt = debug_info.get("target_force", 0.0)
        smart = debug_info.get("smart_force", 0.0)
        raw_agg = debug_info.get("raw_force_aggregate", 0.0)
        raw_peak = debug_info.get("raw_force_peak", 0.0)
        ideal = debug_info.get("ideal_force", 0.0)
        tactile_force_map = debug_info.get("tactile_force_map", {})
        grip_cmd = debug_info.get("grip_cmd", 0.0)
        ptarget = debug_info.get("position_target", 0.0)
        tactile_channels = debug_info.get("active_tactile_channels", [])
        channels = debug_info.get("active_torque_channels", [])
        offsets = debug_info.get("joint_offsets", {})
        compat_profile = debug_info.get("compat_profile", "none")
        compat_resolved = bool(debug_info.get("compat_profile_resolved", False))
        compat_camera = debug_info.get("compat_camera_profile", "workspace_default")
        compat_fallback = bool(debug_info.get("compat_fallback_defaults", True))
        plugin_id = str(debug_info.get("control_plugin_id", "generic"))
        plugin_generic = bool(debug_info.get("control_plugin_generic", True))
        plugin_profile_match = bool(debug_info.get("control_plugin_profile_match", False))

        dpg.set_value("ui_dbg_mode", f"mode: {mode_val}")
        dpg.set_value("ui_dbg_ctrl", f"controller: {ctrl_val}")
        dpg.set_value("ui_dbg_scenario", f"scenario: {scen_val}")
        dpg.set_value(
            "ui_dbg_force",
            f"target/filtered/rawAgg/rawPeak/ideal: {tgt:.3f} / {smart:.3f} / {raw_agg:.3f} / {raw_peak:.3f} / {ideal:.3f}",
        )
        if isinstance(tactile_force_map, dict) and tactile_force_map:
            preview = ", ".join(
                [f"{k}={float(v):.3f}" for k, v in list(sorted(tactile_force_map.items()))[:3]]
            )
            if len(tactile_force_map) > 3:
                preview = f"{preview}, ..."
            dpg.set_value("ui_dbg_force_lr", f"tactile channels/force: {len(tactile_force_map)} ({preview})")
        else:
            dpg.set_value("ui_dbg_force_lr", f"tactile channels/force: {len(tactile_channels)}")
        dpg.set_value("ui_dbg_cmd", f"grip cmd: {float(grip_cmd):.4f}")
        dpg.set_value("ui_dbg_pos", f"position target: {ptarget:.4f}")
        dpg.set_value("ui_dbg_channels", f"active torque channels: {len(channels)}")
        dpg.set_value("ui_dbg_profile", f"detected profile: {compat_profile} (resolved={compat_resolved})")
        dpg.set_value("ui_dbg_camera", f"camera profile: {compat_camera} (fallback_defaults={compat_fallback})")
        dpg.set_value("ui_dbg_plugin", f"control plugin: {plugin_id} (generic={plugin_generic}, profile_match={plugin_profile_match})")

        if offsets:
            lines = [f"{k}: {v:+.5f}" for k, v in offsets.items()]
            dpg.set_value("ui_dbg_offsets", "\n".join(lines))
        else:
            dpg.set_value("ui_dbg_offsets", "-")
        
    def _set_var(self, sender, app_data, user_data):
        value = app_data
        if user_data == "scenario_id":
            value = scenario_label_to_id(str(app_data))
        elif user_data == "force_command_mode":
            value = str(app_data)
            if value not in {"Closed-loop", "Open-loop"}:
                value = "Closed-loop"
        elif user_data == "sensor_sign_mode":
            value = str(app_data).strip().lower()
            if value not in {"raw", "normalized"}:
                value = "raw"
        elif user_data == "position_target":
            lo, hi = self._position_target_bounds
            value = float(np.clip(float(app_data), lo, hi))
        elif user_data == "gravity_scale":
            value = float(np.clip(float(app_data), 0.10, 2.00))
        elif user_data == "release_contact_hysteresis":
            value = float(np.clip(float(app_data), 0.0, 0.2))
        elif user_data == "release_transition_ramp_time":
            value = float(np.clip(float(app_data), 0.0, 0.6))
        elif user_data == "plot_auto_pad_ratio":
            value = float(np.clip(float(app_data), 0.0, 0.6))

        with self.state.lock:
            setattr(self.state, user_data, value)
        
        # Automatically trigger environment reset if XML file is changed 
        if user_data == "xml_file":
            self._handle_xml_file_change(str(app_data))
        elif user_data == "scenario_id":
            self._trigger_reset()
        elif user_data == "gravity_scale":
            self._request_full_env_reset(preserve_camera=True)
        elif user_data == "sensor_sign_mode":
            self._request_full_env_reset(preserve_camera=True)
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
            mode_str = str(getattr(self.state, "mode", "run"))
        dpg.set_item_label("ui_btn_pause", "Pause Sim" if mode_str == "run" else "Resume Sim")

    def _trigger_reset(self):
        with self.state.lock:
            for deque_buf in self.state.plot_data.values():
                deque_buf.clear()
            for deque_buf in getattr(self.state, "torque_data", {}).values():
                deque_buf.clear()
            self.state.debug_info = {}

        self._clear_plot_series()
        self._reset_all_controls(zero_target_force=True)
        with self.state.lock:
            self.state.mode = "run"
            mode_str = "run"
            self.state.ui_target_force_active = False
            self.state.preserve_camera_on_reset = True
            self.state.reset_flag = True
        if dpg.does_item_exist("ui_btn_pause"):
            dpg.set_item_label("ui_btn_pause", "Pause Sim" if mode_str == "run" else "Resume Sim")

    def _trigger_reset_controls(self, sender=None, app_data=None, user_data=None):
        self._reset_all_controls(zero_target_force=True)

    def _clear_plot_series(self):
        empty_xy = [[], []]
        for tag in (
            "s_target",
            "s_force_filt",
            "s_force_raw_agg",
            "s_force_raw_peak",
            "s_force_ideal",
            "s_err",
            "s_tot",
            "s_p",
            "s_i",
            "s_d",
        ):
            if dpg.does_item_exist(tag):
                dpg.set_value(tag, empty_xy)

        for tag in self.dynamic_torque_tags.values():
            if dpg.does_item_exist(tag):
                dpg.set_value(tag, empty_xy)

        for tag in self.dynamic_adc_tags.values():
            if dpg.does_item_exist(tag):
                dpg.set_value(tag, empty_xy)

        for tag in self.dynamic_force_tags.values():
            if dpg.does_item_exist(tag):
                dpg.set_value(tag, empty_xy)

        self._last_plotted_t = None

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
                lo = float(getattr(self.state, "lift_target_min", -0.15))
                hi = float(getattr(self.state, "lift_target_max", 0.10))
                self.state.lift_target = float(np.clip(values[lift_name], lo, hi))
            else:
                lo = float(getattr(self.state, "lift_target_min", -0.15))
                hi = float(getattr(self.state, "lift_target_max", 0.10))
                self.state.lift_target = float(np.clip(0.0, lo, hi))

        self._set_ui_value_if_exists("ui_target_force", current_target_force)
        self._set_ui_value_if_exists("ui_position_target", 0.0)
        with self.state.lock:
            lift_value = float(getattr(self.state, "lift_target", 0.0))
        self._set_ui_value_if_exists("ui_lift_target", lift_value)

    def _sync_controller_ui_visibility(self):
        with self.state.lock:
            control_mode = str(getattr(self.state, "control_mode", "Force"))
            controller_type = str(getattr(self.state, "controller_type", "PID"))
            force_command_mode = str(getattr(self.state, "force_command_mode", "Closed-loop") or "Closed-loop")

        self._sync_main_command_ui_visibility()
        is_force_mode = (control_mode == "Force")
        is_closed_loop_force = is_force_mode and (force_command_mode == "Closed-loop")

        if dpg.does_item_exist("ui_controller_type"):
            dpg.configure_item("ui_controller_type", show=is_closed_loop_force)
        if dpg.does_item_exist("ui_force_command_mode"):
            dpg.configure_item("ui_force_command_mode", show=is_force_mode)
        if dpg.does_item_exist("ui_pid_group"):
            dpg.configure_item("ui_pid_group", show=(is_closed_loop_force and controller_type == "PID"))
        if dpg.does_item_exist("ui_mpc_group"):
            dpg.configure_item("ui_mpc_group", show=(is_closed_loop_force and controller_type == "MPC"))
        if dpg.does_item_exist("ui_release_smoothing_group"):
            dpg.configure_item("ui_release_smoothing_group", show=is_closed_loop_force)

    def _capture_manual_control_snapshot(self):
        with self.state.lock:
            return {
                "target_force": float(getattr(self.state, "target_force", 0.0)),
                "force_command_mode": str(getattr(self.state, "force_command_mode", "Closed-loop") or "Closed-loop"),
                "sensor_sign_mode": str(getattr(self.state, "sensor_sign_mode", "raw") or "raw"),
                "position_target": float(getattr(self.state, "position_target", 0.0)),
                "lift_target": float(getattr(self.state, "lift_target", 0.0)),
                "xml_control_values": dict(getattr(self.state, "xml_control_values", {}) or {}),
                "pid_kp": float(getattr(self.state, "pid_kp", 0.02)),
                "pid_ki": float(getattr(self.state, "pid_ki", 0.001)),
                "pid_kd": float(getattr(self.state, "pid_kd", 0.002)),
                "mpc_q": float(getattr(self.state, "mpc_q", 100.0)),
                "mpc_r": float(getattr(self.state, "mpc_r", 1.0)),
                "mpc_lf": float(getattr(self.state, "mpc_lf", 0.3)),
                "mpc_ld": float(getattr(self.state, "mpc_ld", 0.1)),
                "mpc_horizon": int(getattr(self.state, "mpc_horizon", 4)),
                "out_limit": float(getattr(self.state, "out_limit", 0.6)),
                "max_vel": float(getattr(self.state, "max_vel", 2.0)),
                "release_contact_hysteresis": float(getattr(self.state, "release_contact_hysteresis", 0.02)),
                "release_transition_ramp_time": float(getattr(self.state, "release_transition_ramp_time", 0.15)),
                "topology_prox_weight": float(getattr(self.state, "topology_prox_weight", 0.4)),
                "topology_dist_weight": float(getattr(self.state, "topology_dist_weight", 0.6)),
                "topology_balance_gain": float(getattr(self.state, "topology_balance_gain", 0.12)),
                "topology_cross_coupling": float(getattr(self.state, "topology_cross_coupling", 0.05)),
            }

    def _restore_manual_control_snapshot(self, snapshot):
        if not isinstance(snapshot, dict):
            return

        with self.state.lock:
            for field in (
                "target_force", "force_command_mode", "sensor_sign_mode", "position_target",
                "lift_target", "pid_kp", "pid_ki", "pid_kd", "mpc_q", "mpc_r", "mpc_lf", "mpc_ld",
                "out_limit", "max_vel", "release_contact_hysteresis", "release_transition_ramp_time",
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
                "ui_force_command_mode": str(getattr(self.state, "force_command_mode", "Closed-loop") or "Closed-loop"),
                "ui_sensor_sign_mode": str(getattr(self.state, "sensor_sign_mode", "raw") or "raw"),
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
                "ui_release_contact_hysteresis": float(getattr(self.state, "release_contact_hysteresis", 0.02)),
                "ui_release_transition_ramp_time": float(getattr(self.state, "release_transition_ramp_time", 0.15)),
                "ui_topology_prox": self.state.topology_prox_weight,
                "ui_topology_dist": self.state.topology_dist_weight,
                "ui_topology_bal": self.state.topology_balance_gain,
                "ui_topology_cross": self.state.topology_cross_coupling,
                "ui_plot_time_window": self.state.plot_time_window,
                "ui_plot_full_history": self.state.plot_full_history,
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
                "ui_gravity_scale": float(getattr(self.state, "gravity_scale", 1.0)),
                "ui_setup_recipe_name": self.state.setup_recipe_name,
                "ui_plot_auto_pad_ratio": float(getattr(self.state, "plot_auto_pad_ratio", 0.10)),
                "ui_plot_layout_preset": str(getattr(self.state, "plot_layout_preset", "all")),
                "ui_save_name": str(getattr(self.state, "save_name", "") or ""),
            }
            if hasattr(self.state, "mpc_horizon"):
                updates["ui_mpc_horizon"] = self.state.mpc_horizon

        for tag, value in updates.items():
            self._set_ui_value_if_exists(tag, value)
        self._sync_controller_ui_visibility()
        self._sync_plot_visibility()
        self._sync_position_target_slider_bounds()
        self._sync_xml_secondary_controls()
        self._sync_sensor_config_controls(self.state.xml_file, reset_values=False)
        self._update_pid_slider_bounds(self.state.xml_file)

    def _build_setup_recipe_payload(self):
        with self.state.lock:
            return {
                "schema_version": 1,
                "pieces": {
                    "xml_map": {
                        "xml_file": str(getattr(self.state, "xml_file", "") or ""),
                        "gravity_scale": float(getattr(self.state, "gravity_scale", 1.0)),
                    },
                    "scenario": {
                        "scenario_id": str(getattr(self.state, "scenario_id", "manual_hold") or "manual_hold"),
                    },
                    "controller_profile": {
                        "profile_name": str(getattr(self.state, "active_profile", "") or ""),
                    },
                    "control": {
                        "control_mode": str(getattr(self.state, "control_mode", "Force") or "Force"),
                        "force_command_mode": str(getattr(self.state, "force_command_mode", "Closed-loop") or "Closed-loop"),
                        "sensor_sign_mode": str(getattr(self.state, "sensor_sign_mode", "raw") or "raw"),
                    },
                    "sensor_models": {
                        "overrides": dict(getattr(self.state, "sensor_model_overrides", {}) or {}),
                    },
                    "camera_defaults": {
                        "azimuth": float(getattr(self.state, "camera_azimuth", -90.0)),
                        "elevation": float(getattr(self.state, "camera_elevation", -18.0)),
                        "distance": float(getattr(self.state, "camera_distance", 0.6)),
                        "lookat": [
                            float(getattr(self.state, "camera_lookat_x", 0.0)),
                            float(getattr(self.state, "camera_lookat_y", 0.0)),
                            float(getattr(self.state, "camera_lookat_z", 0.10)),
                        ],
                    },
                    "plot_defaults": {
                        "plot_time_window": float(getattr(self.state, "plot_time_window", 6.0)),
                        "plot_full_history": bool(getattr(self.state, "plot_full_history", False)),
                        "plot_auto_pad_ratio": float(getattr(self.state, "plot_auto_pad_ratio", 0.10)),
                        "plot_layout_preset": str(getattr(self.state, "plot_layout_preset", "all") or "all"),
                        "show_force_plot": bool(getattr(self.state, "show_force_plot", True)),
                        "show_adc_plot": bool(getattr(self.state, "show_adc_plot", True)),
                        "show_torque_plot": bool(getattr(self.state, "show_torque_plot", True)),
                        "show_diag_plot": bool(getattr(self.state, "show_diag_plot", True)),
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
                gravity_scale = 1.0
            gravity_scale = float(np.clip(gravity_scale, 0.10, 2.00))
            with self.state.lock:
                self.state.gravity_scale = gravity_scale

        scenario_id = str(scenario_piece.get("scenario_id", "") or "")
        if scenario_id:
            with self.state.lock:
                self.state.scenario_id = scenario_id

        control_mode = str(control_piece.get("control_mode", "") or "")
        force_command_mode = str(control_piece.get("force_command_mode", "") or "")
        sensor_sign_mode = str(control_piece.get("sensor_sign_mode", "") or "").strip().lower()
        with self.state.lock:
            if control_mode in {"Force", "Position"}:
                self.state.control_mode = control_mode
            if force_command_mode in {"Closed-loop", "Open-loop"}:
                self.state.force_command_mode = force_command_mode
            if sensor_sign_mode in {"raw", "normalized"}:
                self.state.sensor_sign_mode = sensor_sign_mode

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
                parsed_sensor_overrides[str(sensor_name)] = {
                    "model": model_name,
                    "channel": max(0, channel_idx),
                }
        with self.state.lock:
            self.state.sensor_model_overrides = parsed_sensor_overrides
        self._sync_sensor_config_controls(self.state.xml_file, reset_values=False)

        if camera_piece:
            self._apply_default_camera_config(camera_piece)

        if plot_piece:
            with self.state.lock:
                for key in (
                    "plot_time_window",
                    "plot_full_history",
                    "plot_auto_pad_ratio",
                    "show_force_plot",
                    "show_adc_plot",
                    "show_torque_plot",
                    "show_diag_plot",
                ):
                    if key in plot_piece:
                        setattr(self.state, key, plot_piece[key])
                if "plot_layout_preset" in plot_piece:
                    self.state.plot_layout_preset = str(plot_piece.get("plot_layout_preset", "all") or "all")

        profile_name = str(profile_piece.get("profile_name", "") or "")
        if profile_name and profile_name in self.state.get_saved_configs():
            self._load_controller(None, profile_name)

        self._restore_manual_control_snapshot(manual_snapshot)
        self.state._set_last_used_setup_recipe(recipe_name)
        with self.state.lock:
            self.state.setup_recipe_name = str(recipe_name).replace(".json", "")

        self._sync_ui_from_state()
        self._set_plot_layout(str(getattr(self.state, "plot_layout_preset", "all")))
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
            recipe_name = "default_setup_recipe"
        payload = self._build_setup_recipe_payload()
        if self.state.save_setup_recipe(recipe_name, payload):
            self._refresh_setup_recipe_list()
            self._set_ui_value_if_exists("ui_setup_recipe_combo", self.state.active_setup_recipe)

    def _ensure_editable_setup_recipe_name(self):
        with self.state.lock:
            current_name = str(getattr(self.state, "setup_recipe_name", "") or "")
        if not self.state.is_protected_setup_recipe_name(current_name):
            return

        base_name = "default_setup_recipe_copy"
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
            self.state.gravity_scale = 1.0
        self._set_ui_value_if_exists("ui_gravity_scale", 1.0)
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
            next_selection = configs[0] if configs else "default_config.json"
            self._set_ui_value_if_exists("ui_config_combo", next_selection)
            with self.state.lock:
                self.state.save_name = str(next_selection).replace(".json", "")
            self._set_ui_value_if_exists("ui_save_name", self.state.save_name)

    def _ensure_editable_save_name(self):
        with self.state.lock:
            current_name = str(getattr(self.state, "save_name", "") or "")
        if not self.state.is_protected_controller_config_name(current_name):
            return

        base_name = "default_config_copy"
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
        with self.state.lock:
            self.state.pid_kp = 0.02
            self.state.pid_ki = 0.001
            self.state.pid_kd = 0.002
            self.state.mpc_q = 100.0
            self.state.mpc_r = 1.0
            self.state.mpc_lf = 0.3
            self.state.mpc_ld = 0.1
            self.state.mpc_horizon = 4
            self.state.release_contact_hysteresis = 0.02
            self.state.release_transition_ramp_time = 0.15

        if dpg.does_item_exist("ui_pid_kp"):
            dpg.set_value("ui_pid_kp", 0.02)
        if dpg.does_item_exist("ui_pid_ki"):
            dpg.set_value("ui_pid_ki", 0.001)
        if dpg.does_item_exist("ui_pid_kd"):
            dpg.set_value("ui_pid_kd", 0.002)
        if dpg.does_item_exist("ui_mpc_q"):
            dpg.set_value("ui_mpc_q", 100.0)
        if dpg.does_item_exist("ui_mpc_r"):
            dpg.set_value("ui_mpc_r", 1.0)
        if dpg.does_item_exist("ui_mpc_lf"):
            dpg.set_value("ui_mpc_lf", 0.3)
        if dpg.does_item_exist("ui_mpc_ld"):
            dpg.set_value("ui_mpc_ld", 0.1)
        if dpg.does_item_exist("ui_mpc_horizon"):
            dpg.set_value("ui_mpc_horizon", 4)
        if dpg.does_item_exist("ui_release_contact_hysteresis"):
            dpg.set_value("ui_release_contact_hysteresis", 0.02)
        if dpg.does_item_exist("ui_release_transition_ramp_time"):
            dpg.set_value("ui_release_transition_ramp_time", 0.15)

        self._request_sim_reset(preserve_camera=True)
        
    def _load_controller(self, sender, app_data):
        if app_data:
            with self.state.lock:
                prev_gravity = float(getattr(self.state, "gravity_scale", 1.0))
            self.state.load_controller(app_data)
            self._ensure_editable_save_name()
            self._sync_ui_from_state()
            with self.state.lock:
                curr_gravity = float(getattr(self.state, "gravity_scale", 1.0))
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
            configs = ["default_config"]
        if not dpg.does_item_exist("ui_config_combo"):
            return
        dpg.configure_item("ui_config_combo", items=configs)
        current = dpg.get_value("ui_config_combo")
        if current not in configs:
            dpg.set_value("ui_config_combo", configs[0])

    def _sync_camera_controls(self):
        if dpg.does_item_exist("ui_camera_mode"):
            dpg.set_value("ui_camera_mode", self.state.camera_mode)
        if dpg.does_item_exist("ui_camera_azimuth"):
            dpg.set_value("ui_camera_azimuth", self.state.camera_azimuth)
        if dpg.does_item_exist("ui_camera_elevation"):
            dpg.set_value("ui_camera_elevation", self.state.camera_elevation)
        if dpg.does_item_exist("ui_camera_distance"):
            dpg.set_value("ui_camera_distance", self.state.camera_distance)
        if dpg.does_item_exist("ui_camera_lookat_x"):
            dpg.set_value("ui_camera_lookat_x", self.state.camera_lookat_x)
        if dpg.does_item_exist("ui_camera_lookat_y"):
            dpg.set_value("ui_camera_lookat_y", self.state.camera_lookat_y)
        if dpg.does_item_exist("ui_camera_lookat_z"):
            dpg.set_value("ui_camera_lookat_z", self.state.camera_lookat_z)

    @staticmethod
    def _is_ctrl_down():
        key_names = ["mvKey_Control", "mvKey_LControl", "mvKey_RControl"]
        for key_name in key_names:
            if hasattr(dpg, key_name):
                try:
                    if dpg.is_key_down(getattr(dpg, key_name)):
                        return True
                except Exception:
                    continue
        return False

    @staticmethod
    def _is_shift_down():
        key_names = ["mvKey_Shift", "mvKey_LShift", "mvKey_RShift"]
        for key_name in key_names:
            if hasattr(dpg, key_name):
                try:
                    if dpg.is_key_down(getattr(dpg, key_name)):
                        return True
                except Exception:
                    continue
        return False

    def _on_camera_mouse_down(self, sender, app_data):
        if not dpg.does_item_exist(self.camera_image_tag):
            return
        if not self._is_camera_hovered_or_active():
            return

        self._camera_drag_active = True
        self._camera_last_drag_delta = (0.0, 0.0)
        self._camera_last_mouse_pos = dpg.get_mouse_pos(local=False)
        with self.state.lock:
            self.state.camera_mode = "free"
        self._sync_camera_controls()

    def _on_camera_mouse_release(self, sender, app_data):
        self._camera_drag_active = False
        self._camera_last_drag_delta = (0.0, 0.0)
        self._camera_last_mouse_pos = None
        if hasattr(dpg, "mvMouseButton_Left"):
            try:
                dpg.reset_mouse_drag_delta(dpg.mvMouseButton_Left)
            except Exception:
                pass

    def _is_camera_hovered_or_active(self):
        target_tag = self.camera_panel_tag if dpg.does_item_exist(self.camera_panel_tag) else self.camera_image_tag
        if not dpg.does_item_exist(target_tag):
            return False

        try:
            if dpg.is_item_hovered(target_tag):
                return True
        except Exception:
            pass

        try:
            mx, my = dpg.get_mouse_pos(local=False)
            x0, y0 = dpg.get_item_rect_min(target_tag)
            x1, y1 = dpg.get_item_rect_max(target_tag)
            return (x0 <= mx <= x1) and (y0 <= my <= y1)
        except Exception:
            return False

    def _is_left_mouse_down(self):
        button = getattr(dpg, "mvMouseButton_Left", 0)
        try:
            return bool(dpg.is_mouse_button_down(button))
        except Exception:
            pass
        try:
            return bool(dpg.is_mouse_button_dragging(button))
        except Exception:
            return False

    def _poll_camera_orbit(self):
        if not dpg.does_item_exist(self.camera_image_tag):
            self._camera_drag_active = False
            self._camera_last_mouse_pos = None
            return

        ctrl_down = self._is_ctrl_down()
        shift_down = self._is_shift_down()
        over_cam = self._is_camera_hovered_or_active()

        # Drag mode requires at least one modifier key.
        if not (shift_down or ctrl_down):
            self._camera_drag_active = False
            self._camera_last_mouse_pos = None
            return

        if (not over_cam) and (not self._camera_drag_active):
            self._camera_last_mouse_pos = None
            return

        mouse_pos = dpg.get_mouse_pos(local=False)
        if self._camera_last_mouse_pos is None:
            self._camera_last_mouse_pos = mouse_pos
            self._camera_drag_active = True
            return

        ddx = float(mouse_pos[0] - self._camera_last_mouse_pos[0])
        ddy = float(mouse_pos[1] - self._camera_last_mouse_pos[1])
        self._camera_last_mouse_pos = mouse_pos
        self._camera_drag_active = True

        if ctrl_down and shift_down:
            self._apply_camera_vertical_drag_delta(ddy)
        elif ctrl_down:
            self._apply_camera_zoom_drag_delta(ddy)
        else:
            self._apply_camera_orbit_delta(ddx, ddy)

    def _apply_camera_orbit_delta(self, ddx, ddy):
        if abs(ddx) < 1e-9 and abs(ddy) < 1e-9:
            return
        orbit_sensitivity = 0.25
        with self.state.lock:
            self.state.camera_mode = "free"
            self.state.camera_azimuth = float(self.state.camera_azimuth - ddx * orbit_sensitivity)
            # Inverted vertical mapping for SHIFT+drag (top/down behavior requested).
            self.state.camera_elevation = float(np.clip(self.state.camera_elevation - ddy * orbit_sensitivity, -89.0, 89.0))
        self._sync_camera_controls()

    def _apply_camera_zoom_drag_delta(self, ddy):
        if abs(ddy) < 1e-9:
            return
        zoom_drag_sensitivity = 0.005
        with self.state.lock:
            self.state.camera_mode = "free"
            self.state.camera_distance = float(np.clip(self.state.camera_distance + (ddy * zoom_drag_sensitivity), 0.05, 6.0))
        self._sync_camera_controls()

    def _apply_camera_vertical_drag_delta(self, ddy):
        if abs(ddy) < 1e-9:
            return
        vertical_drag_sensitivity = 0.004
        with self.state.lock:
            self.state.camera_mode = "free"
            self.state.camera_lookat_z = float(np.clip(self.state.camera_lookat_z - (ddy * vertical_drag_sensitivity), -2.0, 2.0))
        self._sync_camera_controls()

    def _on_camera_mouse_drag(self, sender, app_data):
        if not self._camera_drag_active:
            return
        if not self._is_camera_hovered_or_active():
            return

        try:
            if hasattr(dpg, "mvMouseButton_Left"):
                drag_dx, drag_dy = dpg.get_mouse_drag_delta(dpg.mvMouseButton_Left)
            else:
                drag_dx, drag_dy = dpg.get_mouse_drag_delta(0)
        except Exception:
            return

        last_dx, last_dy = self._camera_last_drag_delta
        ddx = float(drag_dx) - float(last_dx)
        ddy = float(drag_dy) - float(last_dy)
        self._camera_last_drag_delta = (float(drag_dx), float(drag_dy))

        if abs(ddx) < 1e-9 and abs(ddy) < 1e-9:
            return
        self._apply_camera_orbit_delta(ddx, ddy)

    def _on_camera_mouse_move(self, sender, app_data):
        self._poll_camera_orbit()

    def _on_camera_mouse_wheel(self, sender, app_data):
        if not dpg.does_item_exist(self.camera_image_tag):
            return
        if not self._is_camera_hovered_or_active():
            return

        wheel_delta = float(app_data)
        if abs(wheel_delta) < 1e-9:
            return

        # Boost small trackpad deltas so scroll controls feel responsive.
        effective_delta = float(np.sign(wheel_delta) * max(abs(wheel_delta), 0.6))
        zoom_step = 0.16
        vertical_step = 0.06
        ctrl_pressed = self._is_ctrl_down()

        with self.state.lock:
            self.state.camera_mode = "free"
            if ctrl_pressed:
                self.state.camera_lookat_z = float(np.clip(self.state.camera_lookat_z + (effective_delta * vertical_step), -2.0, 2.0))
            else:
                self.state.camera_distance = float(np.clip(self.state.camera_distance - (effective_delta * zoom_step), 0.05, 6.0))
        self._sync_camera_controls()

    def _on_shortcut_pause(self, sender, app_data):
        if not self._is_ctrl_down():
            return
        with self.state.lock:
            self.state.mode = "run" if self.state.mode == "pause" else "pause"
        self._sync_pause_button_label()

    def _on_shortcut_reset(self, sender, app_data):
        if not self._is_ctrl_down():
            return
        self._trigger_reset()

    def _build_global_theme(self):
        with dpg.theme() as global_theme:
            with dpg.theme_component(dpg.mvAll):
                dpg.add_theme_color(dpg.mvThemeCol_WindowBg, (25, 25, 25, 255))
            with dpg.theme_component(dpg.mvPlot):
                dpg.add_theme_color(dpg.mvPlotCol_PlotBg, (18, 18, 18, 255), category=dpg.mvThemeCat_Plots)
        dpg.bind_theme(global_theme)

    def _build_texture_registry(self):
        h, w = self.state.render_h, self.state.render_w
        with dpg.texture_registry(show=False):
            dummy_tex = np.zeros(w * h * 4, dtype=np.float32)
            dpg.add_dynamic_texture(width=w, height=h, default_value=dummy_tex, tag=self.tex_tag)

    def _build_dashboard_window(self, compact_slider_w, compact_combo_w, compact_action_btn_w):
        icon_btn_w = 50
        with dpg.window(label="Tuning Dashboard", width=1600, height=900, no_collapse=True, no_close=True, no_move=True, tag=self.dashboard_window_tag):
            with dpg.group(horizontal=True):
                
                with dpg.child_window(width=420, border=True, tag=self.left_panel_tag):

                    with dpg.child_window(height=500, border=False, no_scrollbar=True, no_scroll_with_mouse=True, tag=self.camera_panel_tag):
                        dpg.add_text("LIVE SIMULATION PREVIEW")
                        dpg.add_separator()

                        dpg.add_image(self.tex_tag, width=400, height=400, tag=self.camera_image_tag)
                        dpg.add_text(
                            "Shift+drag: orbit | Ctrl+drag: zoom | Shift+Ctrl+drag: up/down | Ctrl+P: pause/resume | Ctrl+R: reset",
                            color=(170, 170, 170, 255),
                            wrap=390,
                            tag="ui_camera_help",
                        )

                        with dpg.handler_registry(tag=self.camera_handlers_tag):
                            dpg.add_mouse_move_handler(callback=self._on_camera_mouse_move)
                            dpg.add_mouse_wheel_handler(callback=self._on_camera_mouse_wheel)
                            if hasattr(dpg, "add_key_press_handler") and hasattr(dpg, "mvKey_P"):
                                dpg.add_key_press_handler(key=dpg.mvKey_P, callback=self._on_shortcut_pause)
                            if hasattr(dpg, "add_key_press_handler") and hasattr(dpg, "mvKey_R"):
                                dpg.add_key_press_handler(key=dpg.mvKey_R, callback=self._on_shortcut_reset)

                        with dpg.group(horizontal=True):
                            dpg.add_button(label="Pause Sim", callback=self._toggle_mode, width=190, tag="ui_btn_pause")
                            dpg.add_button(label="Reset Env", callback=self._trigger_reset, width=190)

                    # dpg.add_spacer(height=2)
                    with dpg.child_window(height=-1, autosize_x=True, border=False, horizontal_scrollbar=False, tag="ui_controls_scroll"):
                        self._refresh_xml_control_schema(self.state.xml_file, reset_values=False)

                        with dpg.collapsing_header(label="Environment", default_open=True, tag="ui_environment_rollup"):
                            dpg.add_combo(self.available_xmls, default_value=self.state.xml_file,
                                          label="XML Map", callback=self._set_var, user_data="xml_file", width=compact_combo_w, tag="ui_xml_file")
                            dpg.add_combo(
                                list_scenario_labels(),
                                default_value=scenario_id_to_label(self.state.scenario_id),
                                label="Scenario",
                                callback=self._set_var,
                                user_data="scenario_id",
                                width=compact_combo_w,
                                tag="ui_scenario_combo",
                            )

                            with dpg.collapsing_header(label="Setup & Simulation", default_open=False, tag="ui_env_setup_sim_section"):
                                dpg.add_checkbox(
                                    label="Auto Scenario Force Target",
                                    default_value=bool(getattr(self.state, "scenario_auto_target_force", True)),
                                    callback=self._set_var,
                                    user_data="scenario_auto_target_force",
                                    tag="ui_scenario_auto_target_force",
                                )

                                saved_setup_recipes = self.state.get_saved_setup_recipes()
                                default_setup_recipe = self.state.get_last_used_setup_recipe()
                                if default_setup_recipe not in saved_setup_recipes and saved_setup_recipes:
                                    default_setup_recipe = saved_setup_recipes[0]
                                if default_setup_recipe:
                                    self.state.active_setup_recipe = default_setup_recipe
                                recipe_items = saved_setup_recipes if saved_setup_recipes else [""]

                                dpg.add_combo(
                                    recipe_items,
                                    default_value=default_setup_recipe if saved_setup_recipes else "",
                                    label="Setup Recipe",
                                    callback=self._load_setup_recipe,
                                    width=compact_combo_w,
                                    tag="ui_setup_recipe_combo",
                                )
                                dpg.add_input_text(
                                    default_value=str(getattr(self.state, "setup_recipe_name", "default_setup_recipe")),
                                    width=compact_combo_w,
                                    callback=self._set_var,
                                    user_data="setup_recipe_name",
                                    tag="ui_setup_recipe_name",
                                )
                                with dpg.group(horizontal=True):
                                    dpg.add_button(label="Save", callback=self._save_setup_recipe, width=icon_btn_w)
                                    dpg.add_button(label="Load", callback=self._load_setup_recipe, width=icon_btn_w)
                                    dpg.add_button(label="Delete", callback=self._delete_setup_recipe, width=icon_btn_w)

                                dpg.add_slider_float(
                                    label="Gravity Scale",
                                    default_value=float(getattr(self.state, "gravity_scale", 1.0)),
                                    min_value=0.10,
                                    max_value=2.00,
                                    format="%.2fx",
                                    callback=self._set_var,
                                    user_data="gravity_scale",
                                    width=compact_slider_w,
                                    tag="ui_gravity_scale",
                                )
                                dpg.add_button(label="Reset Gravity", callback=self._reset_gravity_scale, width=compact_action_btn_w)

                            with dpg.collapsing_header(label="Sensor Models", default_open=False, tag="ui_sensor_models_section"):
                                dpg.add_text(
                                    "No MuJoCo sensors found for this XML.",
                                    color=(150, 150, 150, 255),
                                    tag=self.sensor_empty_text_tag,
                                )
                                dpg.add_group(tag=self.sensor_control_group_tag)

                        with dpg.tab_bar(tag="ui_controller_tab_bar"):
                            with dpg.tab(label="Controller", tag="ui_controller_tab"):
                                with dpg.collapsing_header(label="Controller Mode", default_open=True):
                                    dpg.add_combo(["Force", "Position"], default_value=self.state.control_mode, label="Control Mode",
                                                  callback=self._set_var, user_data="control_mode", width=compact_combo_w, tag="ui_control_mode")
                                    dpg.add_combo(["Closed-loop", "Open-loop"], default_value=str(getattr(self.state, "force_command_mode", "Closed-loop") or "Closed-loop"), label="Force Command",
                                                  callback=self._set_var, user_data="force_command_mode", width=compact_combo_w, tag="ui_force_command_mode")
                                    dpg.add_combo(["PID", "MPC"], default_value=self.state.controller_type, label="Controller Type",
                                                  callback=self._set_var, user_data="controller_type", width=compact_combo_w, tag="ui_controller_type")

                                with dpg.collapsing_header(label="Main Commands", default_open=True):
                                    dpg.add_slider_float(
                                        label="Force Target",
                                        default_value=self.state.target_force,
                                        min_value=-5.0,
                                        max_value=5.0,
                                        format="%.2f N",
                                        callback=self._set_var,
                                        user_data="target_force",
                                        width=compact_slider_w,
                                        tag="ui_target_force",
                                    )
                                    dpg.add_slider_float(
                                        label="Finger Target",
                                        default_value=float(getattr(self.state, "position_target", 0.0)),
                                        min_value=-1.0,
                                        max_value=1.0,
                                        format="%.4f",
                                        callback=self._set_var,
                                        user_data="position_target",
                                        width=compact_slider_w,
                                        tag="ui_position_target",
                                    )
                                    dpg.add_slider_float(
                                        label="Lift Target",
                                        default_value=float(getattr(self.state, "lift_target", 0.0)),
                                        min_value=float(getattr(self.state, "lift_target_min", -0.15)),
                                        max_value=float(getattr(self.state, "lift_target_max", 0.10)),
                                        format="%.4f m",
                                        callback=self._set_lift_slider,
                                        width=compact_slider_w,
                                        tag="ui_lift_target",
                                    )
                                    with dpg.group(horizontal=True):
                                        dpg.add_button(label="Reset", callback=self._trigger_reset_controls, width=198)

                                with dpg.collapsing_header(label="Additional Actuators", default_open=False, tag="ui_xml_control_section"):
                                    dpg.add_text("No additional actuator controls for this XML.", tag="ui_xml_control_empty")
                                    dpg.add_group(tag=self.xml_control_group_tag)

                                with dpg.collapsing_header(label="PID Gains", default_open=False, tag="ui_pid_group"):
                                    dpg.add_slider_float(label="Kp", default_value=self.state.pid_kp,
                                                         min_value=self.state.pid_kp_min, max_value=self.state.pid_kp_max,
                                                         format="%.5f", callback=self._set_var, user_data="pid_kp", width=compact_slider_w, tag="ui_pid_kp")
                                    dpg.add_slider_float(label="Ki", default_value=self.state.pid_ki,
                                                         min_value=self.state.pid_ki_min, max_value=self.state.pid_ki_max,
                                                         format="%.6f", callback=self._set_var, user_data="pid_ki", width=compact_slider_w, tag="ui_pid_ki")
                                    dpg.add_slider_float(label="Kd", default_value=self.state.pid_kd,
                                                         min_value=self.state.pid_kd_min, max_value=self.state.pid_kd_max,
                                                         format="%.6f", callback=self._set_var, user_data="pid_kd", width=compact_slider_w, tag="ui_pid_kd")
                                    dpg.add_button(label="Reset", callback=self._reset_controller, width=compact_action_btn_w)

                                with dpg.collapsing_header(label="MPC Params", default_open=False, tag="ui_mpc_group"):
                                    dpg.add_slider_float(label="Tracking Cost (Q)", default_value=100.0, min_value=1.0, max_value=1000.0,
                                                         format="%.1f", callback=self._set_var, user_data="mpc_q", width=compact_slider_w, tag="ui_mpc_q")
                                    dpg.add_slider_float(label="Slew Cost (R)", default_value=1.0, min_value=0.1, max_value=100.0,
                                                         format="%.1f", callback=self._set_var, user_data="mpc_r", width=compact_slider_w, tag="ui_mpc_r")
                                    dpg.add_slider_float(label="Observer L_f", default_value=0.3, min_value=0.0, max_value=1.0,
                                                         format="%.2f", callback=self._set_var, user_data="mpc_lf", width=compact_slider_w, tag="ui_mpc_lf")
                                    dpg.add_slider_float(label="Observer L_d", default_value=0.2, min_value=0.0, max_value=1.0,
                                                         format="%.2f", callback=self._set_var, user_data="mpc_ld", width=compact_slider_w, tag="ui_mpc_ld")
                                    dpg.add_slider_int(label="Horizon (N)", default_value=4, min_value=2, max_value=12,
                                                       callback=self._set_var, user_data="mpc_horizon", width=compact_slider_w, tag="ui_mpc_horizon")
                                    dpg.add_button(label="Reset", callback=self._reset_controller, width=compact_action_btn_w)

                                with dpg.collapsing_header(label="Release Smoothing", default_open=False, tag="ui_release_smoothing_group"):
                                    dpg.add_slider_float(
                                        label="Hysteresis",
                                        default_value=float(getattr(self.state, "release_contact_hysteresis", 0.02)),
                                        min_value=0.0,
                                        max_value=0.2,
                                        format="%.3f N",
                                        callback=self._set_var,
                                        user_data="release_contact_hysteresis",
                                        width=compact_slider_w,
                                        tag="ui_release_contact_hysteresis",
                                    )
                                    dpg.add_slider_float(
                                        label="Ramp Time",
                                        default_value=float(getattr(self.state, "release_transition_ramp_time", 0.15)),
                                        min_value=0.0,
                                        max_value=0.6,
                                        format="%.3f s",
                                        callback=self._set_var,
                                        user_data="release_transition_ramp_time",
                                        width=compact_slider_w,
                                        tag="ui_release_transition_ramp_time",
                                    )

                                saved_configs = self.state.get_saved_configs()
                                if not saved_configs:
                                    saved_configs = ["default_config"]
                                selected_profile = self.state.active_profile if self.state.active_profile in saved_configs else saved_configs[0]

                                with dpg.collapsing_header(label="Profile I/O", default_open=False):
                                    dpg.add_combo(saved_configs, default_value=selected_profile, label="Load Profile",
                                                  callback=self._load_controller, width=compact_combo_w, tag="ui_config_combo")
                                    dpg.add_input_text(default_value=self.state.save_name, width=compact_combo_w,
                                                       callback=self._set_var, user_data="save_name", tag="ui_save_name")
                                    with dpg.group(horizontal=True):
                                        dpg.add_button(label="Save", callback=self._save_controller, width=icon_btn_w)
                                        dpg.add_button(label="Load", callback=self._load_selected_controller, width=icon_btn_w)
                                        dpg.add_button(label="Delete", callback=self._delete_controller, width=icon_btn_w)

                        with dpg.collapsing_header(label="Advanced", default_open=False):
                            with dpg.tree_node(label="Sensor Sign", default_open=False):
                                dpg.add_combo(["raw", "normalized"], default_value=str(getattr(self.state, "sensor_sign_mode", "raw") or "raw"), label="Mode",
                                              callback=self._set_var, user_data="sensor_sign_mode", width=compact_combo_w, tag="ui_sensor_sign_mode")

                            with dpg.tree_node(label="Topology Model", default_open=False):
                                with dpg.tree_node(label="Joint Distribution", default_open=False):
                                    dpg.add_slider_float(label="Proximal Weight", default_value=0.6, min_value=0.0, max_value=1.0,
                                                         format="%.2f", callback=self._set_var, user_data="topology_prox_weight", width=compact_slider_w, tag="ui_topology_prox")
                                    dpg.add_slider_float(label="Distal Weight", default_value=0.4, min_value=0.0, max_value=1.0,
                                                         format="%.2f", callback=self._set_var, user_data="topology_dist_weight", width=compact_slider_w, tag="ui_topology_dist")

                                with dpg.tree_node(label="Finger Coupling", default_open=False):
                                    dpg.add_slider_float(label="Balance Gain", default_value=0.15, min_value=0.0, max_value=1.0,
                                                         format="%.2f", callback=self._set_var, user_data="topology_balance_gain", width=compact_slider_w, tag="ui_topology_bal")
                                    dpg.add_slider_float(label="Cross Coupling", default_value=0.10, min_value=0.0, max_value=1.0,
                                                         format="%.2f", callback=self._set_var, user_data="topology_cross_coupling", width=compact_slider_w, tag="ui_topology_cross")

                            with dpg.tree_node(label="Visualization", default_open=False):
                                with dpg.tree_node(label="Camera", default_open=False):
                                    dpg.add_combo(["auto", "free", "fixed"], default_value=self.state.camera_mode, label="Mode",
                                                  callback=self._set_var, user_data="camera_mode", width=compact_combo_w, tag="ui_camera_mode")
                                    dpg.add_slider_int(label="Fixed Camera ID", default_value=self.state.camera_id, min_value=0, max_value=32,
                                                       callback=self._set_var, user_data="camera_id", width=compact_slider_w)

                                    with dpg.tree_node(label="Pose", default_open=False):
                                        dpg.add_slider_float(label="Azimuth", default_value=self.state.camera_azimuth, min_value=-180.0, max_value=180.0,
                                                             callback=self._set_var, user_data="camera_azimuth", width=compact_slider_w, tag="ui_camera_azimuth")
                                        dpg.add_slider_float(label="Elevation", default_value=self.state.camera_elevation, min_value=-89.0, max_value=89.0,
                                                             callback=self._set_var, user_data="camera_elevation", width=compact_slider_w, tag="ui_camera_elevation")
                                        dpg.add_slider_float(label="Distance", default_value=self.state.camera_distance, min_value=0.05, max_value=3.0,
                                                             callback=self._set_var, user_data="camera_distance", width=compact_slider_w, tag="ui_camera_distance")

                                    with dpg.tree_node(label="LookAt", default_open=False):
                                        dpg.add_slider_float(label="LookAt X", default_value=self.state.camera_lookat_x, min_value=-1.0, max_value=1.0,
                                                             callback=self._set_var, user_data="camera_lookat_x", width=compact_slider_w, tag="ui_camera_lookat_x")
                                        dpg.add_slider_float(label="LookAt Y", default_value=self.state.camera_lookat_y, min_value=-1.0, max_value=1.0,
                                                             callback=self._set_var, user_data="camera_lookat_y", width=compact_slider_w, tag="ui_camera_lookat_y")
                                        dpg.add_slider_float(label="LookAt Z", default_value=self.state.camera_lookat_z, min_value=-1.0, max_value=1.0,
                                                             callback=self._set_var, user_data="camera_lookat_z", width=compact_slider_w, tag="ui_camera_lookat_z")

                                with dpg.tree_node(label="Plot Channels", default_open=False):
                                    with dpg.group(horizontal=True):
                                        dpg.add_button(label="Show all", callback=self._preset_torque_all, width=88)
                                        dpg.add_button(label="Hide all", callback=self._preset_torque_none, width=88)
                                        dpg.add_button(label="Left only", callback=self._preset_torque_left, width=88)
                                        dpg.add_button(label="Right only", callback=self._preset_torque_right, width=88)
                                    with dpg.child_window(height=100, autosize_x=True, border=True, horizontal_scrollbar=False):
                                        dpg.add_group(tag=self.torque_selector_group_tag)

                                with dpg.tree_node(label="Plot View", default_open=False):
                                    dpg.add_slider_float(label="Time Window (s)", default_value=self.state.plot_time_window, tag="ui_plot_time_window",
                                                         min_value=1.0, max_value=30.0,
                                                         callback=self._set_var, user_data="plot_time_window", width=compact_slider_w)
                                    dpg.add_slider_float(label="Auto Y Padding", default_value=float(getattr(self.state, "plot_auto_pad_ratio", 0.10)), tag="ui_plot_auto_pad_ratio",
                                                         min_value=0.00, max_value=0.60,
                                                         format="%.2f",
                                                         callback=self._set_var, user_data="plot_auto_pad_ratio", width=compact_slider_w)
                                    dpg.add_checkbox(label="∞ Full History", default_value=self.state.plot_full_history,
                                                     callback=self._set_var, user_data="plot_full_history", tag="ui_plot_full_history")

                                    with dpg.tree_node(label="Force Axis", default_open=False):
                                        dpg.add_checkbox(label="Auto Y", default_value=self.state.force_auto_ylim,
                                                         callback=self._set_var, user_data="force_auto_ylim", tag="ui_force_auto_ylim")
                                        with dpg.group(horizontal=True):
                                            dpg.add_input_float(label="Y Min", default_value=self.state.force_y_min,
                                                                callback=self._set_var, user_data="force_y_min", width=150, tag="ui_force_y_min")
                                            dpg.add_input_float(label="Y Max", default_value=self.state.force_y_max,
                                                                callback=self._set_var, user_data="force_y_max", width=150, tag="ui_force_y_max")

                                    with dpg.tree_node(label="ADC Axis", default_open=False):
                                        dpg.add_checkbox(label="Auto Y", default_value=self.state.adc_auto_ylim,
                                                         callback=self._set_var, user_data="adc_auto_ylim", tag="ui_adc_auto_ylim")
                                        with dpg.group(horizontal=True):
                                            dpg.add_input_float(label="Y Min", default_value=self.state.adc_y_min,
                                                                callback=self._set_var, user_data="adc_y_min", width=150, tag="ui_adc_y_min")
                                            dpg.add_input_float(label="Y Max", default_value=self.state.adc_y_max,
                                                                callback=self._set_var, user_data="adc_y_max", width=150, tag="ui_adc_y_max")

                                    with dpg.tree_node(label="Torque Axis", default_open=False):
                                        dpg.add_checkbox(label="Auto Y", default_value=self.state.torque_auto_ylim,
                                                         callback=self._set_var, user_data="torque_auto_ylim", tag="ui_torque_auto_ylim")
                                        with dpg.group(horizontal=True):
                                            dpg.add_input_float(label="Y Min", default_value=self.state.torque_y_min,
                                                                callback=self._set_var, user_data="torque_y_min", width=150, tag="ui_torque_y_min")
                                            dpg.add_input_float(label="Y Max", default_value=self.state.torque_y_max,
                                                                callback=self._set_var, user_data="torque_y_max", width=150, tag="ui_torque_y_max")

                                    with dpg.tree_node(label="Diag Axis", default_open=False):
                                        dpg.add_checkbox(label="Auto Y", default_value=self.state.diag_auto_ylim,
                                                         callback=self._set_var, user_data="diag_auto_ylim", tag="ui_diag_auto_ylim")
                                        with dpg.group(horizontal=True):
                                            dpg.add_input_float(label="Y Min", default_value=self.state.diag_y_min,
                                                                callback=self._set_var, user_data="diag_y_min", width=150, tag="ui_diag_y_min")
                                            dpg.add_input_float(label="Y Max", default_value=self.state.diag_y_max,
                                                                callback=self._set_var, user_data="diag_y_max", width=150, tag="ui_diag_y_max")

                                with dpg.tree_node(label="Plot Layout", default_open=False):
                                    dpg.add_combo(
                                        ["all", "control", "sensors", "force", "position", "validation"],
                                        default_value=str(getattr(self.state, "plot_layout_preset", "all") or "all"),
                                        label="Layout Preset",
                                        callback=self._set_plot_layout_preset,
                                        width=compact_combo_w,
                                        tag="ui_plot_layout_preset",
                                    )
                                    with dpg.group(horizontal=True):
                                        dpg.add_checkbox(label="Force Plot", default_value=self.state.show_force_plot,
                                                         callback=self._toggle_plot_item, user_data="show_force_plot", tag="ui_show_force_plot")
                                        dpg.add_checkbox(label="ADC Plot", default_value=self.state.show_adc_plot,
                                                         callback=self._toggle_plot_item, user_data="show_adc_plot", tag="ui_show_adc_plot")
                                    with dpg.group(horizontal=True):
                                        dpg.add_checkbox(label="Torque Plot", default_value=self.state.show_torque_plot,
                                                         callback=self._toggle_plot_item, user_data="show_torque_plot", tag="ui_show_torque_plot")
                                        dpg.add_checkbox(label="Diag Plot", default_value=self.state.show_diag_plot,
                                                         callback=self._toggle_plot_item, user_data="show_diag_plot", tag="ui_show_diag_plot")

                            with dpg.tree_node(label="Debug", default_open=False):
                                dpg.add_text("mode: -", tag="ui_dbg_mode")
                                dpg.add_text("controller: -", tag="ui_dbg_ctrl")
                                dpg.add_text("scenario: -", tag="ui_dbg_scenario")
                                dpg.add_text("target/filtered/rawAgg/rawPeak: -", tag="ui_dbg_force")
                                dpg.add_text("tactile channels/force: -", tag="ui_dbg_force_lr")
                                dpg.add_text("grip cmd: -", tag="ui_dbg_cmd")
                                dpg.add_text("position target: -", tag="ui_dbg_pos")
                                dpg.add_text("active torque channels: -", tag="ui_dbg_channels")
                                dpg.add_text("detected profile: -", tag="ui_dbg_profile")
                                dpg.add_text("camera profile: -", tag="ui_dbg_camera")
                                dpg.add_text("control plugin: -", tag="ui_dbg_plugin")
                                dpg.add_text("joint offsets", color=(220, 220, 220, 255))
                                dpg.add_text("-", tag="ui_dbg_offsets")

                with dpg.child_window(border=False, autosize_x=True, height=-1, tag=self.right_panel_tag):
                    with dpg.group(horizontal=True):
                        with dpg.plot(label="Force Tracking", height=400, width=540, tag="plot_force_tracking", show=self.state.show_force_plot):
                            dpg.add_plot_legend()
                            dpg.add_plot_axis(dpg.mvXAxis, label="Time (s)", tag="x_axis_f")
                            dpg.add_plot_axis(dpg.mvYAxis, label="Force (N)", tag="y_axis_f")
                            dpg.set_axis_limits("y_axis_f", self.state.force_y_min, self.state.force_y_max)
                            dpg.add_line_series([], [], label="Target", parent="y_axis_f", tag="s_target")
                            dpg.add_line_series([], [], label="Controller Input (Filtered Aggregate)", parent="y_axis_f", tag="s_force_filt")
                            dpg.add_line_series([], [], label="Tip Aggregate (Raw)", parent="y_axis_f", tag="s_force_raw_agg")
                            dpg.add_line_series([], [], label="Tip Peak (Raw Max)", parent="y_axis_f", tag="s_force_raw_peak")
                            dpg.add_line_series([], [], label="Ideal Aggregate (Raw MuJoCo)", parent="y_axis_f", tag="s_force_ideal")
                            
                        with dpg.plot(label="Raw Sensors (ADC)", height=400, width=540, tag="plot_adc", show=self.state.show_adc_plot):
                            dpg.add_plot_legend()
                            dpg.add_plot_axis(dpg.mvXAxis, label="Time (s)", tag="x_axis_a")
                            dpg.add_plot_axis(dpg.mvYAxis, label="Sensor ADC", tag="y_axis_a")
                            dpg.set_axis_limits("y_axis_a", self.state.adc_y_min, self.state.adc_y_max)

                    dpg.add_spacer(height=6)

                    with dpg.group(horizontal=True):
                        with dpg.plot(label="Joint Torques", height=400, width=540, tag="plot_torque", show=self.state.show_torque_plot):
                            dpg.add_plot_legend()
                            dpg.add_plot_axis(dpg.mvXAxis, label="Time (s)", tag="x_axis_t")
                            dpg.add_plot_axis(dpg.mvYAxis, label="Torque (Nm)", tag="y_axis_t")
                            dpg.set_axis_limits("y_axis_t", self.state.torque_y_min, self.state.torque_y_max)

                        with dpg.plot(label="Controller Diagnostics", height=400, width=540, tag="plot_diag", show=self.state.show_diag_plot):
                            dpg.add_plot_legend()
                            dpg.add_plot_axis(dpg.mvXAxis, label="Time (s)", tag="x_axis_diag")
                            dpg.add_plot_axis(dpg.mvYAxis, label="Cmd / Error", tag="y_axis_diag")
                            dpg.set_axis_limits("y_axis_diag", -0.7, 0.7)
                            dpg.add_line_series([], [], label="Error", parent="y_axis_diag", tag="s_err")
                            dpg.add_line_series([], [], label="Total Output", parent="y_axis_diag", tag="s_tot")
                            dpg.add_line_series([], [], label="P / dU", parent="y_axis_diag", tag="s_p")
                            dpg.add_line_series([], [], label="I / d_est", parent="y_axis_diag", tag="s_i")
                            dpg.add_line_series([], [], label="D Component", parent="y_axis_diag", tag="s_d")

    def _finalize_build(self):
        dpg.show_viewport()
        self._apply_responsive_layout(force=True)
        self._refresh_xml_control_schema(self.state.xml_file, reset_values=False)
        self._sync_sensor_config_controls(self.state.xml_file, reset_values=False)
        self._update_pid_slider_bounds(self.state.xml_file)
        self._refresh_setup_recipe_list()
        self._sync_xml_secondary_controls()
        self._set_plot_layout(str(getattr(self.state, "plot_layout_preset", "all")))
        self._sync_controller_ui_visibility()

    def build(self):
        dpg.create_context()
        dpg.create_viewport(title='OPT Control Tuning Dashboard', width=1600, height=900)
        dpg.setup_dearpygui()
        compact_slider_w = 220
        compact_combo_w = 220
        compact_action_btn_w = 170

        self._build_global_theme()
        self._build_texture_registry()
        self._build_dashboard_window(compact_slider_w, compact_combo_w, compact_action_btn_w)
        self._finalize_build()

    def run(self):
        while dpg.is_dearpygui_running():
            try:
                t_arr = None
                mode = "run"
                with self.state.lock:
                    t_arr = list(self.state.plot_data["time"])
                    mode = str(getattr(self.state, "mode", "run"))
                    
                    # 1. Update Video Stream safely
                    if self.state.frame_ready and self.state.frame_buffer is not None:
                        dpg.set_value(self.tex_tag, self.state.frame_buffer)
                        self.state.frame_ready = False
                        
                    # 2. Capture snapshot of plot states for this UI loop 
                    if len(t_arr) >= 2:
                        forces = {
                            "tgt": list(self.state.plot_data["target_force"]),
                            "filt": list(self.state.plot_data["force_filtered"]),
                            "raw_agg": list(self.state.plot_data["force_raw_aggregate"]),
                            "raw_peak": list(self.state.plot_data["force_raw_peak"]),
                            "ideal": list(self.state.plot_data["force_ideal"]),
                        }
                        tactile_channels = list(getattr(self.state, "tactile_channels", []))
                        tactile_data = {k: list(v) for k, v in getattr(self.state, "tactile_data", {}).items() if k in tactile_channels}
                        tactile_force_data = {k: list(v) for k, v in getattr(self.state, "tactile_force_data", {}).items() if k in tactile_channels}
                        torque_channels = list(getattr(self.state, "torque_channels", []))
                        torque_data = {k: list(v) for k, v in getattr(self.state, "torque_data", {}).items() if k in torque_channels}
                        debug_info = dict(getattr(self.state, "debug_info", {}))
                        plot_cfg = {
                            "time_window": float(getattr(self.state, "plot_time_window", 6.0)),
                            "full_history": bool(getattr(self.state, "plot_full_history", False)),
                            "auto_pad_ratio": float(getattr(self.state, "plot_auto_pad_ratio", 0.10)),
                            "force_auto": bool(getattr(self.state, "force_auto_ylim", True)),
                            "force_min": float(getattr(self.state, "force_y_min", -1.0)),
                            "force_max": float(getattr(self.state, "force_y_max", 6.0)),
                            "adc_auto": bool(getattr(self.state, "adc_auto_ylim", True)),
                            "adc_min": float(getattr(self.state, "adc_y_min", 0.0)),
                            "adc_max": float(getattr(self.state, "adc_y_max", 4500.0)),
                            "torque_auto": bool(getattr(self.state, "torque_auto_ylim", True)),
                            "torque_min": float(getattr(self.state, "torque_y_min", -1.0)),
                            "torque_max": float(getattr(self.state, "torque_y_max", 1.0)),
                            "diag_auto": bool(getattr(self.state, "diag_auto_ylim", True)),
                            "diag_min": float(getattr(self.state, "diag_y_min", -0.7)),
                            "diag_max": float(getattr(self.state, "diag_y_max", 0.7)),
                        }
                        diag = {
                            "err": list(self.state.plot_data["ctrl_error"]), "tot": list(self.state.plot_data["ctrl_total"]),
                            "p": list(self.state.plot_data["ctrl_p"]), "i": list(self.state.plot_data["ctrl_i"]), "d": list(self.state.plot_data["ctrl_d"])
                        }

                self._sync_live_force_target_slider()
                self._sync_pause_button_label()
                
                # Apply UI graph node updates fully outside of the state lock so DPG engine unblocks quickly
                should_update_plots = False
                if t_arr and len(t_arr) >= 2:
                    last_t = float(t_arr[-1])
                    if mode == "run":
                        should_update_plots = True
                    elif (self._last_plotted_t is None) or (abs(last_t - float(self._last_plotted_t)) > 1e-12):
                        should_update_plots = True

                if should_update_plots:
                    last_t = t_arr[-1]
                    x_min, x_max = self._compute_x_limits(last_t, plot_cfg)

                    force_values = forces["tgt"] + forces["filt"] + forces["raw_agg"] + forces["raw_peak"] + forces["ideal"]
                    force_lo, force_hi = self._compute_ylim(
                        force_values,
                        plot_cfg["force_auto"],
                        plot_cfg["force_min"],
                        plot_cfg["force_max"],
                        pad_ratio=plot_cfg["auto_pad_ratio"],
                    )
                    dpg.set_axis_limits("y_axis_f", force_lo, force_hi)
                    
                    dpg.set_axis_limits("x_axis_f", x_min, x_max)
                    dpg.set_value("s_target", [t_arr, forces["tgt"]])
                    dpg.set_value("s_force_filt", [t_arr, forces["filt"]])
                    dpg.set_value("s_force_raw_agg", [t_arr, forces["raw_agg"]])
                    dpg.set_value("s_force_raw_peak", [t_arr, forces["raw_peak"]])
                    dpg.set_value("s_force_ideal", [t_arr, forces["ideal"]])

                    self._ensure_dynamic_adc_series(tactile_channels)
                    adc_values = []
                    for channel in tactile_channels:
                        adc_values += tactile_data.get(channel, [])
                    adc_lo, adc_hi = self._compute_ylim(
                        adc_values,
                        plot_cfg["adc_auto"],
                        plot_cfg["adc_min"],
                        plot_cfg["adc_max"],
                        pad_ratio=plot_cfg["auto_pad_ratio"],
                    )
                    dpg.set_axis_limits("y_axis_a", adc_lo, adc_hi)
                    
                    dpg.set_axis_limits("x_axis_a", x_min, x_max)
                    for channel in tactile_channels:
                        tag = self.dynamic_adc_tags.get(channel)
                        if tag is None:
                            continue
                        vals = tactile_data.get(channel, [])
                        tx, ty = self._aligned_xy(t_arr, vals)
                        dpg.set_value(tag, [tx, ty])

                    torque_values = []
                    for channel in torque_channels:
                        if self.torque_channel_visibility.get(channel, True):
                            torque_values += torque_data.get(channel, [])
                    torque_lo, torque_hi = self._compute_ylim(
                        torque_values,
                        plot_cfg["torque_auto"],
                        plot_cfg["torque_min"],
                        plot_cfg["torque_max"],
                        pad_ratio=plot_cfg["auto_pad_ratio"],
                    )
                    if torque_hi <= torque_lo:
                        torque_hi = torque_lo + 1e-3
                    dpg.set_axis_limits("y_axis_t", torque_lo, torque_hi)
                    
                    dpg.set_axis_limits("x_axis_t", x_min, x_max)

                    self._ensure_dynamic_torque_series(torque_channels)
                    self._sync_torque_channel_controls(torque_channels)
                    for channel in torque_channels:
                        tag = self.dynamic_torque_tags.get(channel)
                        if tag is None:
                            continue
                        dpg.configure_item(tag, show=self.torque_channel_visibility.get(channel, True))
                        vals = torque_data.get(channel, [])
                        tx, ty = self._aligned_xy(t_arr, vals)
                        dpg.set_value(tag, [tx, ty])
                    
                    with self.state.lock:
                        curr_type = self.state.controller_type
                    self._set_diag_series_labels(curr_type)
                    
                    dpg.set_axis_limits("x_axis_diag", x_min, x_max)
                    diag_values = diag["err"] + diag["tot"] + diag["p"] + diag["i"] + diag["d"]
                    diag_lo, diag_hi = self._compute_ylim(
                        diag_values,
                        plot_cfg["diag_auto"],
                        plot_cfg["diag_min"],
                        plot_cfg["diag_max"],
                        pad_ratio=plot_cfg["auto_pad_ratio"],
                    )
                    dpg.set_axis_limits("y_axis_diag", diag_lo, diag_hi)
                    dpg.set_value("s_err", [t_arr, diag["err"]])
                    dpg.set_value("s_tot", [t_arr, diag["tot"]])
                    dpg.set_value("s_p", [t_arr, diag["p"]])
                    dpg.set_value("s_i", [t_arr, diag["i"]])
                    dpg.set_value("s_d", [t_arr, diag["d"]])

                    if debug_info:
                        self._update_debug_panel(debug_info)

                    self._last_plotted_t = float(last_t)

                self._poll_camera_orbit()
                self._apply_responsive_layout()

                dpg.render_dearpygui_frame()
                if mode == "pause":
                    time.sleep(0.01)
            except Exception as e:
                # Silently catch update issues to prevent rendering crashes
                print("GUI Thread non-fatal Exception:", e)
                
        dpg.destroy_context()
