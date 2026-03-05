import numpy as np
import dearpygui.dearpygui as dpg


class UIPlottingMixin:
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
        self._sync_plot_legend_visibility()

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

        for tag in self.dynamic_force_tags.values():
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
