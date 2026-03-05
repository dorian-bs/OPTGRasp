import time

import dearpygui.dearpygui as dpg


class UIRuntimeMixin:
    def run(self):
        while dpg.is_dearpygui_running():
            try:
                t_arr = None
                mode = "run"
                with self.state.lock:
                    t_arr = list(self.state.plot_data["time"])
                    mode = str(getattr(self.state, "mode", "run"))

                    if self.state.frame_ready and self.state.frame_buffer is not None:
                        dpg.set_value(self.tex_tag, self.state.frame_buffer)
                        self.state.frame_ready = False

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
                print("GUI Thread non-fatal Exception:", e)

        dpg.destroy_context()
