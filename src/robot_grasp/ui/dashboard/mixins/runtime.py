import logging
import time

import dearpygui.dearpygui as dpg
from robot_grasp.ui.runtime.shared import defaults as ui_defaults

logger = logging.getLogger(__name__)


class UIRuntimeMixin:
    @staticmethod
    def _set_series_visibility(tag, show):
        if dpg.does_item_exist(tag):
            dpg.configure_item(tag, show=bool(show))

    def _values_in_view(self, t_values, y_values, x_min, x_max):
        tx, ty = self._aligned_xy(t_values, y_values)
        if not tx:
            return []
        return [
            float(y)
            for t, y in zip(tx, ty)
            if (float(t) >= float(x_min)) and (float(t) <= float(x_max))
        ]

    @staticmethod
    def _anchor_zero_ylim(lo, hi):
        lo = float(min(float(lo), 0.0))
        hi = float(max(float(hi), 0.0))
        if hi <= lo:
            hi = lo + 1e-3
        return lo, hi

    def run(self):
        while dpg.is_dearpygui_running():
            try:
                t_arr = []
                mode = ui_defaults.DEFAULT_MODE
                forces = {"tgt": [], "filt": [], "raw_agg": [], "raw_peak": [], "ideal": []}
                tactile_channels = []
                tactile_data = {}
                torque_channels = []
                torque_data = {}
                debug_info = {}
                plot_cfg = {
                    "time_window": ui_defaults.DEFAULT_PLOT_TIME_WINDOW,
                    "full_history": ui_defaults.DEFAULT_PLOT_FULL_HISTORY,
                    "auto_pad_ratio": ui_defaults.DEFAULT_PLOT_AUTO_PAD_RATIO,
                    "force_auto": ui_defaults.DEFAULT_FORCE_AUTO_YLIM,
                    "force_min": ui_defaults.DEFAULT_FORCE_Y_MIN,
                    "force_max": ui_defaults.DEFAULT_FORCE_Y_MAX,
                    "adc_auto": ui_defaults.DEFAULT_ADC_AUTO_YLIM,
                    "adc_min": ui_defaults.DEFAULT_ADC_Y_MIN,
                    "adc_max": ui_defaults.DEFAULT_ADC_Y_MAX,
                    "torque_auto": ui_defaults.DEFAULT_TORQUE_AUTO_YLIM,
                    "torque_min": ui_defaults.DEFAULT_TORQUE_Y_MIN,
                    "torque_max": ui_defaults.DEFAULT_TORQUE_Y_MAX,
                    "diag_auto": ui_defaults.DEFAULT_DIAG_AUTO_YLIM,
                    "diag_min": ui_defaults.DEFAULT_DIAG_Y_MIN,
                    "diag_max": ui_defaults.DEFAULT_DIAG_Y_MAX,
                }
                diag = {"err": [], "tot": [], "p": [], "i": [], "d": []}

                with self.state.lock:
                    t_arr = list(self.state.plot_data["time"])
                    mode = str(getattr(self.state, "mode", ui_defaults.DEFAULT_MODE))

                    if self.state.frame_ready and self.state.frame_buffer is not None:
                        dpg.set_value(self.tex_tag, self.state.frame_buffer)
                        self.state.frame_ready = False

                    forces = {
                        "tgt": list(self.state.plot_data["target_force"]),
                        "filt": list(self.state.plot_data["force_filtered"]),
                        "raw_agg": list(self.state.plot_data["force_raw_aggregate"]),
                        "raw_peak": list(self.state.plot_data["force_raw_peak"]),
                        "ideal": list(self.state.plot_data["force_ideal"]),
                    }
                    tactile_channels = list(getattr(self.state, "tactile_channels", []))
                    tactile_data = {k: list(v) for k, v in getattr(self.state, "tactile_data", {}).items() if k in tactile_channels}
                    torque_channels = list(getattr(self.state, "torque_channels", []))
                    torque_data = {k: list(v) for k, v in getattr(self.state, "torque_data", {}).items() if k in torque_channels}
                    debug_info = dict(getattr(self.state, "debug_info", {}))
                    plot_cfg = {
                        "time_window": float(getattr(self.state, "plot_time_window", ui_defaults.DEFAULT_PLOT_TIME_WINDOW)),
                        "full_history": bool(getattr(self.state, "plot_full_history", ui_defaults.DEFAULT_PLOT_FULL_HISTORY)),
                        "auto_pad_ratio": float(getattr(self.state, "plot_auto_pad_ratio", ui_defaults.DEFAULT_PLOT_AUTO_PAD_RATIO)),
                        "force_auto": bool(getattr(self.state, "force_auto_ylim", ui_defaults.DEFAULT_FORCE_AUTO_YLIM)),
                        "force_min": float(getattr(self.state, "force_y_min", ui_defaults.DEFAULT_FORCE_Y_MIN)),
                        "force_max": float(getattr(self.state, "force_y_max", ui_defaults.DEFAULT_FORCE_Y_MAX)),
                        "adc_auto": bool(getattr(self.state, "adc_auto_ylim", ui_defaults.DEFAULT_ADC_AUTO_YLIM)),
                        "adc_min": float(getattr(self.state, "adc_y_min", ui_defaults.DEFAULT_ADC_Y_MIN)),
                        "adc_max": float(getattr(self.state, "adc_y_max", ui_defaults.DEFAULT_ADC_Y_MAX)),
                        "torque_auto": bool(getattr(self.state, "torque_auto_ylim", ui_defaults.DEFAULT_TORQUE_AUTO_YLIM)),
                        "torque_min": float(getattr(self.state, "torque_y_min", ui_defaults.DEFAULT_TORQUE_Y_MIN)),
                        "torque_max": float(getattr(self.state, "torque_y_max", ui_defaults.DEFAULT_TORQUE_Y_MAX)),
                        "diag_auto": bool(getattr(self.state, "diag_auto_ylim", ui_defaults.DEFAULT_DIAG_AUTO_YLIM)),
                        "diag_min": float(getattr(self.state, "diag_y_min", ui_defaults.DEFAULT_DIAG_Y_MIN)),
                        "diag_max": float(getattr(self.state, "diag_y_max", ui_defaults.DEFAULT_DIAG_Y_MAX)),
                    }
                    diag = {
                        "err": list(self.state.plot_data["ctrl_error"]),
                        "tot": list(self.state.plot_data["ctrl_total"]),
                        "p": list(self.state.plot_data["ctrl_p"]),
                        "i": list(self.state.plot_data["ctrl_i"]),
                        "d": list(self.state.plot_data["ctrl_d"]),
                    }

                self._sync_live_force_target_slider()
                self._sync_pause_button_label()

                prev_snapshot = self.previous_run_snapshot if bool(getattr(self, "show_previous_run_overlay", False)) else None
                prev_t = []
                prev_forces = {"tgt": [], "filt": [], "raw_agg": [], "raw_peak": [], "ideal": []}
                prev_diag = {"err": [], "tot": [], "p": [], "i": [], "d": []}
                prev_adc_mean = []
                prev_torque_mean = []
                has_prev = False
                if isinstance(prev_snapshot, dict):
                    prev_t = list(prev_snapshot.get("time", []))
                    has_prev = len(prev_t) >= 2
                    if has_prev:
                        prev_forces = dict(prev_snapshot.get("forces", {}) or prev_forces)
                        prev_diag = dict(prev_snapshot.get("diag", {}) or prev_diag)
                        prev_adc_mean = list(prev_snapshot.get("adc_mean", []))
                        prev_torque_mean = list(prev_snapshot.get("torque_mean", []))

                has_current = len(t_arr) >= 2

                should_update_plots = False
                if has_current:
                    last_t = float(t_arr[-1])
                    if mode == "run":
                        should_update_plots = True
                    elif (self._last_plotted_t is None) or (abs(last_t - float(self._last_plotted_t)) > 1e-12):
                        should_update_plots = True
                elif has_prev:
                    should_update_plots = True

                if should_update_plots:
                    curr_last_t = float(t_arr[-1]) if has_current else 0.0
                    prev_last_t = float(prev_t[-1]) if has_prev else 0.0
                    last_t = max(curr_last_t, prev_last_t)
                    x_min, x_max = self._compute_x_limits(last_t, plot_cfg)

                    force_values = []
                    for key in ("tgt", "filt", "raw_agg", "raw_peak", "ideal"):
                        force_values += self._values_in_view(t_arr, forces.get(key, []), x_min, x_max)
                    if has_prev:
                        for key in ("tgt", "filt", "raw_agg", "raw_peak", "ideal"):
                            force_values += self._values_in_view(prev_t, list(prev_forces.get(key, [])), x_min, x_max)
                    force_lo, force_hi = self._compute_ylim(
                        force_values,
                        plot_cfg["force_auto"],
                        plot_cfg["force_min"],
                        plot_cfg["force_max"],
                        pad_ratio=plot_cfg["auto_pad_ratio"],
                    )
                    if plot_cfg["force_auto"]:
                        force_lo, force_hi = self._anchor_zero_ylim(force_lo, force_hi)
                    dpg.set_axis_limits("y_axis_f", force_lo, force_hi)

                    dpg.set_axis_limits("x_axis_f", x_min, x_max)
                    dpg.set_value("s_target", [t_arr, forces["tgt"]])
                    dpg.set_value("s_force_filt", [t_arr, forces["filt"]])
                    dpg.set_value("s_force_raw_agg", [t_arr, forces["raw_agg"]])
                    dpg.set_value("s_force_raw_peak", [t_arr, forces["raw_peak"]])
                    dpg.set_value("s_force_ideal", [t_arr, forces["ideal"]])
                    for tag, vals in (
                        ("s_prev_target", list(prev_forces.get("tgt", []))),
                        ("s_prev_force_filt", list(prev_forces.get("filt", []))),
                        ("s_prev_force_raw_agg", list(prev_forces.get("raw_agg", []))),
                        ("s_prev_force_raw_peak", list(prev_forces.get("raw_peak", []))),
                        ("s_prev_force_ideal", list(prev_forces.get("ideal", []))),
                    ):
                        self._set_series_visibility(tag, has_prev)
                        if dpg.does_item_exist(tag):
                            dpg.set_value(tag, [prev_t, vals] if has_prev else [[], []])

                    self._ensure_dynamic_adc_series(tactile_channels)
                    adc_values = []
                    for channel in tactile_channels:
                        adc_values += self._values_in_view(t_arr, tactile_data.get(channel, []), x_min, x_max)
                    if has_prev:
                        adc_values += self._values_in_view(prev_t, prev_adc_mean, x_min, x_max)
                    adc_lo, adc_hi = self._compute_ylim(
                        adc_values,
                        plot_cfg["adc_auto"],
                        plot_cfg["adc_min"],
                        plot_cfg["adc_max"],
                        pad_ratio=plot_cfg["auto_pad_ratio"],
                    )
                    if plot_cfg["adc_auto"]:
                        adc_floor = float(plot_cfg["adc_min"])
                        adc_lo = float(min(float(adc_lo), adc_floor))
                        if adc_hi <= adc_lo:
                            adc_hi = adc_lo + 1e-3
                    dpg.set_axis_limits("y_axis_a", adc_lo, adc_hi)

                    dpg.set_axis_limits("x_axis_a", x_min, x_max)
                    for channel in tactile_channels:
                        tag = self.dynamic_adc_tags.get(channel)
                        if tag is None:
                            continue
                        vals = tactile_data.get(channel, [])
                        tx, ty = self._aligned_xy(t_arr, vals)
                        dpg.set_value(tag, [tx, ty])
                    self._set_series_visibility("s_prev_adc_mean", has_prev)
                    if dpg.does_item_exist("s_prev_adc_mean"):
                        dpg.set_value("s_prev_adc_mean", [prev_t, prev_adc_mean] if has_prev else [[], []])

                    torque_values = []
                    for channel in torque_channels:
                        if self.torque_channel_visibility.get(channel, True):
                            torque_values += self._values_in_view(t_arr, torque_data.get(channel, []), x_min, x_max)
                    if has_prev:
                        torque_values += self._values_in_view(prev_t, prev_torque_mean, x_min, x_max)
                    torque_lo, torque_hi = self._compute_ylim(
                        torque_values,
                        plot_cfg["torque_auto"],
                        plot_cfg["torque_min"],
                        plot_cfg["torque_max"],
                        pad_ratio=plot_cfg["auto_pad_ratio"],
                    )
                    if plot_cfg["torque_auto"]:
                        torque_lo, torque_hi = self._anchor_zero_ylim(torque_lo, torque_hi)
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
                    self._set_series_visibility("s_prev_torque_mean", has_prev)
                    if dpg.does_item_exist("s_prev_torque_mean"):
                        dpg.set_value("s_prev_torque_mean", [prev_t, prev_torque_mean] if has_prev else [[], []])

                    with self.state.lock:
                        curr_type = self.state.controller_type
                    self._set_diag_series_labels(curr_type)

                    dpg.set_axis_limits("x_axis_diag", x_min, x_max)
                    diag_values = []
                    for key in ("err", "tot", "p", "i", "d"):
                        diag_values += self._values_in_view(t_arr, diag.get(key, []), x_min, x_max)
                    if has_prev:
                        for key in ("err", "tot", "p", "i", "d"):
                            diag_values += self._values_in_view(prev_t, list(prev_diag.get(key, [])), x_min, x_max)
                    diag_lo, diag_hi = self._compute_ylim(
                        diag_values,
                        plot_cfg["diag_auto"],
                        plot_cfg["diag_min"],
                        plot_cfg["diag_max"],
                        pad_ratio=plot_cfg["auto_pad_ratio"],
                    )
                    if plot_cfg["diag_auto"]:
                        diag_lo, diag_hi = self._anchor_zero_ylim(diag_lo, diag_hi)
                    dpg.set_axis_limits("y_axis_diag", diag_lo, diag_hi)
                    dpg.set_value("s_err", [t_arr, diag["err"]])
                    dpg.set_value("s_tot", [t_arr, diag["tot"]])
                    dpg.set_value("s_p", [t_arr, diag["p"]])
                    dpg.set_value("s_i", [t_arr, diag["i"]])
                    dpg.set_value("s_d", [t_arr, diag["d"]])
                    for tag, vals in (
                        ("s_prev_err", list(prev_diag.get("err", []))),
                        ("s_prev_tot", list(prev_diag.get("tot", []))),
                        ("s_prev_p", list(prev_diag.get("p", []))),
                        ("s_prev_i", list(prev_diag.get("i", []))),
                        ("s_prev_d", list(prev_diag.get("d", []))),
                    ):
                        self._set_series_visibility(tag, has_prev)
                        if dpg.does_item_exist(tag):
                            dpg.set_value(tag, [prev_t, vals] if has_prev else [[], []])

                    if debug_info:
                        self._update_debug_panel(debug_info)

                    self._last_plotted_t = float(last_t)

                self._poll_camera_orbit()
                self._apply_responsive_layout()

                dpg.render_dearpygui_frame()
                if mode == "pause":
                    time.sleep(0.01)
            except Exception as e:
                logger.warning("GUI thread non-fatal exception: %s", e, exc_info=True)

        dpg.destroy_context()
