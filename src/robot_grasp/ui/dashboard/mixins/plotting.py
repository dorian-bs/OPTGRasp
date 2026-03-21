import numpy as np
import dearpygui.dearpygui as dpg


class UIPlottingMixin:
    _PLOT_CURVE_SPECS = {
        "force": [
            ("s_target", "Target"),
            ("s_force_filt", "Controller Input (Filtered Aggregate)"),
            ("s_force_raw_agg", "Tip Aggregate (Raw)"),
            ("s_force_raw_peak", "Tip Peak (Raw Max)"),
            ("s_force_ideal", "Ideal Aggregate (Raw MuJoCo)"),
        ],
        "adc": [],
        "torque": [],
        "diag": [
            ("s_err", "Error"),
            ("s_tot", "Total Output"),
            ("s_p", "P / dU"),
            ("s_i", "I / d_est"),
            ("s_d", "D Component"),
        ],
    }

    _PLOT_SECTION_VISIBILITY = (
        ("ui_curve_section_force", "show_force_plot"),
        ("ui_curve_section_adc", "show_adc_plot"),
        ("ui_curve_section_torque", "show_torque_plot"),
        ("ui_curve_section_diag", "show_diag_plot"),
    )

    _ADC_DYNAMIC_GROUP_TAG = "ui_curve_group_adc_dynamic"
    _TORQUE_DYNAMIC_GROUP_TAG = "ui_curve_group_torque_dynamic"

    def _static_curves_for_plot(self, plot_key):
        return list(self._PLOT_CURVE_SPECS.get(str(plot_key), []))

    def _curve_checkbox_tag(self, series_tag):
        return f"ui_curve_vis_{self._safe_tag(series_tag)}"

    def _curve_default_visible(self, series_tag, fallback=True):
        with self.state.lock:
            vis_map = dict(getattr(self.state, "plot_curve_visibility", {}) or {})
        return bool(vis_map.get(str(series_tag), bool(fallback)))

    def _remember_curve_label(self, series_tag, fallback_label=""):
        if not isinstance(series_tag, str) or not series_tag:
            return
        current = ""
        if dpg.does_item_exist(series_tag):
            try:
                current = str(dpg.get_item_label(series_tag) or "")
            except Exception:
                current = ""
        if current:
            self.plot_curve_labels[series_tag] = current
            return
        if series_tag in self.plot_curve_labels:
            return
        if fallback_label:
            self.plot_curve_labels[series_tag] = str(fallback_label)

    def _curve_label_for_tag(self, series_tag):
        if series_tag in self.plot_curve_labels:
            return str(self.plot_curve_labels[series_tag])

        for curves in self._PLOT_CURVE_SPECS.values():
            for tag, label in curves:
                if tag == series_tag:
                    return str(label)

        if dpg.does_item_exist(series_tag):
            try:
                current = str(dpg.get_item_label(series_tag) or "")
            except Exception:
                current = ""
            if current:
                return current
        return str(series_tag)

    def _set_curve_visibility_state(self, series_tag, visible, persist=False):
        with self.state.lock:
            vis_map = dict(getattr(self.state, "plot_curve_visibility", {}) or {})
            vis_map[str(series_tag)] = bool(visible)
            self.state.plot_curve_visibility = vis_map

        torque_channel = self._torque_channel_for_series_tag(series_tag)
        if torque_channel:
            self.torque_channel_visibility[torque_channel] = bool(visible)
            chk_tag = self.dynamic_torque_checks.get(torque_channel)
            if chk_tag and dpg.does_item_exist(chk_tag):
                dpg.set_value(chk_tag, bool(visible))

        if persist:
            self.state.save_plot_preferences()

    @staticmethod
    def _series_is_shown(series_tag, fallback=True):
        if not dpg.does_item_exist(series_tag):
            return bool(fallback)
        try:
            cfg = dict(dpg.get_item_configuration(series_tag) or {})
        except Exception:
            return bool(fallback)
        return bool(cfg.get("show", bool(fallback)))

    def _sync_curve_visibility_from_plot_items(self):
        static_tags = []
        for curves in self._PLOT_CURVE_SPECS.values():
            static_tags.extend([tag for tag, _ in curves])

        tracked_series_tags = [
            *static_tags,
            *list(self.dynamic_adc_tags.values()),
            *list(self.dynamic_torque_tags.values()),
        ]

        for series_tag in tracked_series_tags:
            if not dpg.does_item_exist(series_tag):
                continue
            visible = self._series_is_shown(series_tag, fallback=self._curve_default_visible(series_tag, fallback=True))
            self._set_curve_visibility_state(series_tag, visible, persist=False)

            chk_tag = self._curve_checkbox_tag(series_tag)
            if dpg.does_item_exist(chk_tag):
                dpg.set_value(chk_tag, bool(visible))

    def _torque_channel_for_series_tag(self, series_tag):
        for channel, tag in self.dynamic_torque_tags.items():
            if tag == str(series_tag):
                return channel
        return None

    def _apply_curve_visibility_to_series(self, series_tag):
        if not dpg.does_item_exist(series_tag):
            return

        self._remember_curve_label(series_tag)
        visible = self._curve_default_visible(series_tag, fallback=True)
        label = self._curve_label_for_tag(series_tag)

        dpg.configure_item(series_tag, show=bool(visible))
        dpg.set_item_label(series_tag, label if visible else "")

        chk_tag = self._curve_checkbox_tag(series_tag)
        if dpg.does_item_exist(chk_tag):
            dpg.set_value(chk_tag, bool(visible))

    def _sync_plot_curve_visibility(self):
        static_tags = []
        for curves in self._PLOT_CURVE_SPECS.values():
            static_tags.extend([tag for tag, _ in curves])

        for series_tag in static_tags:
            self._apply_curve_visibility_to_series(series_tag)

        for series_tag in list(self.dynamic_adc_tags.values()):
            self._apply_curve_visibility_to_series(series_tag)

        for series_tag in list(self.dynamic_torque_tags.values()):
            self._apply_curve_visibility_to_series(series_tag)

    def _toggle_plot_curve_visibility(self, sender, app_data, user_data):
        series_tag = str(user_data or "").strip()
        if not series_tag:
            return
        visible = bool(app_data)
        self._set_curve_visibility_state(series_tag, visible, persist=True)
        self._apply_curve_visibility_to_series(series_tag)

    def _sync_plotted_curve_section_visibility(self):
        for section_tag, state_attr in self._PLOT_SECTION_VISIBILITY:
            visible = bool(getattr(self.state, state_attr, True))
            if dpg.does_item_exist(section_tag):
                dpg.configure_item(section_tag, show=visible)

    def _sync_dynamic_adc_curve_controls(self, channel_names):
        parent_tag = self._ADC_DYNAMIC_GROUP_TAG
        if not dpg.does_item_exist(parent_tag):
            return

        active = set(channel_names)
        for channel in list(self.dynamic_adc_curve_checks.keys()):
            if channel in active:
                continue
            chk_tag = self.dynamic_adc_curve_checks.pop(channel)
            if dpg.does_item_exist(chk_tag):
                dpg.delete_item(chk_tag)

        for channel in channel_names:
            series_tag = self.dynamic_adc_tags.get(channel)
            if not series_tag:
                continue
            self._remember_curve_label(series_tag, fallback_label=channel)

            chk_tag = self.dynamic_adc_curve_checks.get(channel)
            if chk_tag is None or (not dpg.does_item_exist(chk_tag)):
                chk_tag = self._curve_checkbox_tag(series_tag)
                self.dynamic_adc_curve_checks[channel] = chk_tag
                dpg.add_checkbox(
                    label=channel,
                    default_value=self._curve_default_visible(series_tag, fallback=True),
                    callback=self._toggle_plot_curve_visibility,
                    user_data=series_tag,
                    parent=parent_tag,
                    tag=chk_tag,
                )
            else:
                dpg.set_value(chk_tag, self._curve_default_visible(series_tag, fallback=True))

    def _sync_dynamic_torque_curve_controls(self, channel_names):
        parent_tag = self._TORQUE_DYNAMIC_GROUP_TAG
        if not dpg.does_item_exist(parent_tag):
            return

        active = set(channel_names)
        for channel in list(self.dynamic_torque_curve_checks.keys()):
            if channel in active:
                continue
            chk_tag = self.dynamic_torque_curve_checks.pop(channel)
            if dpg.does_item_exist(chk_tag):
                dpg.delete_item(chk_tag)

        for channel in channel_names:
            series_tag = self.dynamic_torque_tags.get(channel)
            if not series_tag:
                continue
            self._remember_curve_label(series_tag, fallback_label=channel)

            chk_tag = self.dynamic_torque_curve_checks.get(channel)
            if chk_tag is None or (not dpg.does_item_exist(chk_tag)):
                chk_tag = self._curve_checkbox_tag(series_tag)
                self.dynamic_torque_curve_checks[channel] = chk_tag
                dpg.add_checkbox(
                    label=channel,
                    default_value=self._curve_default_visible(series_tag, fallback=True),
                    callback=self._toggle_plot_curve_visibility,
                    user_data=series_tag,
                    parent=parent_tag,
                    tag=chk_tag,
                )
            else:
                dpg.set_value(chk_tag, self._curve_default_visible(series_tag, fallback=True))

    def _active_tactile_sensor_families(self):
        with self.state.lock:
            overrides = dict(getattr(self.state, "sensor_model_overrides", {}) or {})

        families = set()
        for sensor_name, cfg in overrides.items():
            if (not isinstance(sensor_name, str)) or (not isinstance(cfg, dict)):
                continue
            if not self._is_tactile_tip_sensor_name(sensor_name):
                continue
            model_name = str(cfg.get("model", "ideal") or "ideal")
            families.add(self._sensor_model_family(model_name))
        return families

    def _sensor_measurement_labels(self):
        families = self._active_tactile_sensor_families()
        if not families:
            return "Raw Sensors", "Sensor Reading (a.u.)", "Prev Mean Reading"

        if families.issubset({"IDEAL", "P1"}):
            return "Raw Sensors (Force Proxy)", "Sensor Reading (N)", "Prev Mean Reading"
        if families == {"N1"}:
            return "Raw Sensors (Voltage)", "Sensor Voltage (V)", "Prev Mean Voltage"
        if families == {"A2"}:
            return "Raw Sensors (Signal)", "Sensor Signal (a.u.)", "Prev Mean Signal"
        return "Raw Sensors (Mixed Units)", "Sensor Reading (mixed units)", "Prev Mean Reading"

    def _sync_sensor_measurement_axis_labels(self):
        plot_label, axis_label, prev_label = self._sensor_measurement_labels()
        if dpg.does_item_exist("plot_adc"):
            dpg.set_item_label("plot_adc", plot_label)
        if dpg.does_item_exist("y_axis_a"):
            dpg.set_item_label("y_axis_a", axis_label)
        if dpg.does_item_exist("s_prev_adc_mean"):
            dpg.set_item_label("s_prev_adc_mean", prev_label)

    def _ensure_dynamic_torque_series(self, channel_names):
        for channel in channel_names:
            if channel in self.dynamic_torque_tags:
                continue
            tag = f"s_trq_dyn_{self._safe_tag(channel)}"
            if not dpg.does_item_exist(tag):
                dpg.add_line_series([], [], label=channel, parent="y_axis_t", tag=tag)
            self.dynamic_torque_tags[channel] = tag
            self.torque_channel_visibility.setdefault(channel, self._curve_default_visible(tag, fallback=True))
            self._remember_curve_label(tag, fallback_label=channel)
            self._apply_curve_visibility_to_series(tag)
        self._sync_dynamic_torque_curve_controls(channel_names)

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
            self._remember_curve_label(tag, fallback_label=channel)
            self._apply_curve_visibility_to_series(tag)

        self._sync_dynamic_adc_curve_controls(channel_names)

    def _toggle_torque_channel(self, sender, app_data, user_data):
        channel = user_data
        visible = bool(app_data)
        self.torque_channel_visibility[channel] = visible
        series_tag = self.dynamic_torque_tags.get(channel)
        if series_tag:
            self._set_curve_visibility_state(series_tag, visible, persist=True)
            self._apply_curve_visibility_to_series(series_tag)

    def _sync_torque_channel_controls(self, channel_names):
        if not dpg.does_item_exist(self.torque_selector_group_tag):
            self.dynamic_torque_checks.clear()
            return

        active = set(channel_names)

        for channel in list(self.dynamic_torque_tags.keys()):
            if channel not in active:
                series_tag = self.dynamic_torque_tags.pop(channel)
                if dpg.does_item_exist(series_tag):
                    dpg.delete_item(series_tag)

        for channel in list(self.dynamic_torque_checks.keys()):
            if channel not in active:
                chk_tag = self.dynamic_torque_checks.pop(channel)
                if dpg.does_item_exist(chk_tag):
                    dpg.delete_item(chk_tag)
                self.torque_channel_visibility.pop(channel, None)

        for channel in channel_names:
            series_tag = self.dynamic_torque_tags.get(channel)
            default_vis = self.torque_channel_visibility.get(channel, True)
            if series_tag:
                default_vis = self._curve_default_visible(series_tag, fallback=default_vis)
                self.torque_channel_visibility[channel] = default_vis
            if channel in self.dynamic_torque_checks:
                chk_tag = self.dynamic_torque_checks[channel]
                if dpg.does_item_exist(chk_tag):
                    dpg.set_value(chk_tag, default_vis)
                continue

            chk_tag = f"ui_chk_trq_{self._safe_tag(channel)}"
            self.dynamic_torque_checks[channel] = chk_tag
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
            if series_tag:
                self._set_curve_visibility_state(series_tag, visible, persist=True)
                self._apply_curve_visibility_to_series(series_tag)

            chk_tag = self.dynamic_torque_checks.get(channel)
            if chk_tag and dpg.does_item_exist(chk_tag):
                dpg.set_value(chk_tag, visible)

    def _set_torque_visibility_preset(self, sender=None, app_data=None, user_data=None):
        mode = str(user_data or "all").strip().lower()
        self._apply_torque_visibility_preset(mode)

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
        self._sync_plot_legend_visibility()
        self._sync_plotted_curve_section_visibility()
        self._sync_plot_curve_visibility()

    def _sync_plot_legend_visibility(self):
        show_legends = bool(getattr(self.state, "plot_show_legends", True))
        for legend_tag in ("legend_force", "legend_adc", "legend_torque", "legend_diag"):
            if dpg.does_item_exist(legend_tag):
                dpg.configure_item(legend_tag, show=show_legends)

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
        def _fmt_or_dash(value, fmt):
            if value is None:
                return "-"
            try:
                return format(float(value), fmt)
            except (TypeError, ValueError):
                return "-"

        mode_val = debug_info.get("mode", "-")
        ctrl_val = debug_info.get("controller", "-")
        scen_val = debug_info.get("scenario_id", "-")
        tgt = debug_info.get("target_force", 0.0)
        smart = debug_info.get("smart_force", 0.0)
        raw_agg = debug_info.get("raw_force_aggregate", 0.0)
        raw_peak = debug_info.get("raw_force_peak", 0.0)
        ideal = debug_info.get("ideal_force", 0.0)
        tactile_force_map = debug_info.get("tactile_force_map", {})
        signal_summaries = debug_info.get("sensor_signal_summaries", {})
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
        mpc_h_state = debug_info.get("mpc_horizon_state", None)
        mpc_h_active = debug_info.get("mpc_horizon_active", None)
        mpc_q_state = debug_info.get("mpc_q_state", None)
        mpc_q_active = debug_info.get("mpc_q_active", None)
        mpc_q_solver = debug_info.get("mpc_q_solver", None)
        mpc_r_state = debug_info.get("mpc_r_state", None)
        mpc_r_active = debug_info.get("mpc_r_active", None)
        mpc_r_solver = debug_info.get("mpc_r_solver", None)
        mpc_lf_state = debug_info.get("mpc_lf_state", None)
        mpc_lf_active = debug_info.get("mpc_lf_active", None)
        mpc_ld_state = debug_info.get("mpc_ld_state", None)
        mpc_ld_active = debug_info.get("mpc_ld_active", None)

        dpg.set_value("ui_dbg_mode", f"mode: {mode_val}")
        dpg.set_value("ui_dbg_ctrl", f"controller: {ctrl_val}")
        if str(ctrl_val) == "MPC":
            h_state_txt = "-"
            h_active_txt = "-"
            try:
                h_state_txt = str(int(mpc_h_state))
            except (TypeError, ValueError):
                pass
            try:
                h_active_txt = str(int(mpc_h_active))
            except (TypeError, ValueError):
                pass
            dpg.set_value(
                "ui_dbg_mpc",
                (
                    "mpc N/Q/R state-active-solver: "
                    f"N {h_state_txt}/{h_active_txt} | "
                    f"Q {_fmt_or_dash(mpc_q_state, '.4g')}/{_fmt_or_dash(mpc_q_active, '.4g')}/{_fmt_or_dash(mpc_q_solver, '.4g')} | "
                    f"R {_fmt_or_dash(mpc_r_state, '.6g')}/{_fmt_or_dash(mpc_r_active, '.6g')}/{_fmt_or_dash(mpc_r_solver, '.6g')}"
                ),
            )
            dpg.set_value(
                "ui_dbg_mpc_observer",
                (
                    "mpc Lf/Ld state-active: "
                    f"Lf {_fmt_or_dash(mpc_lf_state, '.3f')}/{_fmt_or_dash(mpc_lf_active, '.3f')} | "
                    f"Ld {_fmt_or_dash(mpc_ld_state, '.4f')}/{_fmt_or_dash(mpc_ld_active, '.4f')}"
                ),
            )
        else:
            dpg.set_value("ui_dbg_mpc", "mpc N/Q/R state-active-solver: -")
            dpg.set_value("ui_dbg_mpc_observer", "mpc Lf/Ld state-active: -")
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
        if isinstance(signal_summaries, dict) and signal_summaries:
            preview_items = []
            for key, val in list(sorted(signal_summaries.items()))[:2]:
                if not isinstance(val, dict):
                    continue
                preview_items.append(f"{key}[dim={int(val.get('dim', 0))}, l2={float(val.get('l2', 0.0)):.3f}]")
            preview_text = ", ".join(preview_items) if preview_items else "-"
            dpg.set_value(
                "ui_dbg_channels",
                f"active torque channels: {len(channels)} | signal vectors: {len(signal_summaries)} ({preview_text})",
            )
        else:
            dpg.set_value("ui_dbg_channels", f"active torque channels: {len(channels)} | signal vectors: 0")
        dpg.set_value("ui_dbg_profile", f"detected profile: {compat_profile} (resolved={compat_resolved})")
        dpg.set_value("ui_dbg_camera", f"camera profile: {compat_camera} (fallback_defaults={compat_fallback})")
        dpg.set_value("ui_dbg_plugin", f"control plugin: {plugin_id} (generic={plugin_generic}, profile_match={plugin_profile_match})")

        if offsets:
            lines = [f"{k}: {v:+.5f}" for k, v in offsets.items()]
            dpg.set_value("ui_dbg_offsets", "\n".join(lines))
        else:
            dpg.set_value("ui_dbg_offsets", "-")

    def _clear_plot_series(self):
        empty_xy = [[], []]
        for tag in (
            "s_target",
            "s_force_filt",
            "s_force_raw_agg",
            "s_force_raw_peak",
            "s_force_ideal",
            "s_prev_target",
            "s_prev_force_filt",
            "s_prev_force_raw_agg",
            "s_prev_force_raw_peak",
            "s_prev_force_ideal",
            "s_err",
            "s_tot",
            "s_p",
            "s_i",
            "s_d",
            "s_prev_err",
            "s_prev_tot",
            "s_prev_p",
            "s_prev_i",
            "s_prev_d",
            "s_prev_adc_mean",
            "s_prev_torque_mean",
        ):
            if dpg.does_item_exist(tag):
                dpg.set_value(tag, empty_xy)

        for tag in self.dynamic_torque_tags.values():
            if dpg.does_item_exist(tag):
                dpg.set_value(tag, empty_xy)

        for tag in self.dynamic_adc_tags.values():
            if dpg.does_item_exist(tag):
                dpg.set_value(tag, empty_xy)

        self._last_plotted_t = None

    @staticmethod
    def _mean_series_by_time(channel_data):
        if not isinstance(channel_data, dict) or not channel_data:
            return []

        series = [list(values) for values in channel_data.values() if isinstance(values, list) and values]
        if not series:
            return []

        n = min(len(values) for values in series)
        if n <= 0:
            return []

        arr = np.array([values[-n:] for values in series], dtype=np.float64)
        return list(np.mean(arr, axis=0))

    def _capture_previous_run_snapshot(self):
        with self.state.lock:
            prev_t = list(self.state.plot_data.get("time", []))
            if len(prev_t) < 2:
                return

            snapshot = {
                "time": prev_t,
                "forces": {
                    "tgt": list(self.state.plot_data.get("target_force", [])),
                    "filt": list(self.state.plot_data.get("force_filtered", [])),
                    "raw_agg": list(self.state.plot_data.get("force_raw_aggregate", [])),
                    "raw_peak": list(self.state.plot_data.get("force_raw_peak", [])),
                    "ideal": list(self.state.plot_data.get("force_ideal", [])),
                },
                "diag": {
                    "err": list(self.state.plot_data.get("ctrl_error", [])),
                    "tot": list(self.state.plot_data.get("ctrl_total", [])),
                    "p": list(self.state.plot_data.get("ctrl_p", [])),
                    "i": list(self.state.plot_data.get("ctrl_i", [])),
                    "d": list(self.state.plot_data.get("ctrl_d", [])),
                },
                "adc": {
                    key: list(values)
                    for key, values in dict(getattr(self.state, "tactile_data", {}) or {}).items()
                },
                "torque": {
                    key: list(values)
                    for key, values in dict(getattr(self.state, "torque_data", {}) or {}).items()
                },
            }

        snapshot["adc_mean"] = self._mean_series_by_time(snapshot["adc"])
        snapshot["torque_mean"] = self._mean_series_by_time(snapshot["torque"])
        self.previous_run_snapshot = snapshot

    def _toggle_previous_run_overlay(self, sender=None, app_data=None, user_data=None):
        if bool(getattr(self, "_suppress_prev_overlay_callback", False)):
            return

        prev_tags = (
            "s_prev_target",
            "s_prev_force_filt",
            "s_prev_force_raw_agg",
            "s_prev_force_raw_peak",
            "s_prev_force_ideal",
            "s_prev_adc_mean",
            "s_prev_torque_mean",
            "s_prev_err",
            "s_prev_tot",
            "s_prev_p",
            "s_prev_i",
            "s_prev_d",
        )
        requested_show = bool(app_data) if isinstance(app_data, bool) else (not bool(getattr(self, "show_previous_run_overlay", False)))
        has_snapshot = isinstance(self.previous_run_snapshot, dict) and len(self.previous_run_snapshot.get("time", [])) >= 2
        self.show_previous_run_overlay = bool(requested_show)
        if (not self.show_previous_run_overlay) or (not has_snapshot):
            for tag in prev_tags:
                if dpg.does_item_exist(tag):
                    dpg.configure_item(tag, show=False)
                    dpg.set_value(tag, [[], []])
        self._last_plotted_t = None
        self._sync_plot_curve_visibility()
