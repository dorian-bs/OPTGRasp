"""Runtime module for robot_grasp.ui.dashboard.interaction.runtime.

Role in runtime architecture:
    Implements dashboard interaction, layout, persistence, and visualization adapters.
Key collaborators:
    - `robot_grasp.config.paths.ASSETS_DIR`
    - `robot_grasp.config.scenarios.default_camera_for_xml`
    - `robot_grasp.config.scenarios.default_scenario_for_xml`
    - `robot_grasp.config.scenarios.scenario_id_to_label`
Invariants and safety constraints:
    - Preserve lock-safe SharedState access boundaries between UI and physics threads.
    - Keep runtime state transitions explicit and deterministic across reset/start/stop operations.
"""

import bisect
import collections
import logging
import re
import threading
import time

import dearpygui.dearpygui as dpg
import numpy as np
from robot_grasp.config.paths import ASSETS_DIR
from robot_grasp.config.runtime_logging import log_event
from robot_grasp.robotics.robots.profiles import default_camera_for_xml, default_scenario_for_xml
from robot_grasp.config.scenarios import scenario_id_to_label
from robot_grasp.robotics.robots.profiles import default_controller_profile_for_xml
from robot_grasp.ui.runtime.shared.camera import apply_camera_config_to_state
import robot_grasp.ui.runtime.shared.defaults as ui_defaults

# Maximum history length for per-channel force-location buffers (NaN-padded for trail breaks).
PLOT_FORCE_LOC_HISTORY_MAX = 4096

logger = logging.getLogger(__name__)


class UIRuntimeMixin:
    """Provide the main UI render loop, plot refresh, runtime sample queue, and optimization UI updates.

    This mixin drives the DearPyGui render frame loop, drains the runtime sample queue to
    update plot data, and synchronizes camera/optimization panels on each frame.
    """
    _PLOT_AXIS_KEYS = ("force", "adc", "torque", "diag")

    @staticmethod
    def discover_xmls() -> list[str]:
        """Discover user-selectable XML assets under the project assets directory."""

        xmls: list[str] = []
        for xml_path in ASSETS_DIR.rglob("*.xml"):
            rel_path = xml_path.relative_to(ASSETS_DIR).as_posix()
            if rel_path.startswith("mujoco_menagerie/") \
               or rel_path.startswith('pincer/more_finger') \
               or rel_path.startswith('pincer/unused') \
               or rel_path.startswith('robotiq_2f85') \
               or rel_path.startswith('validation'):
                continue
            xmls.append(rel_path)
        xmls.sort()
        return xmls

    @staticmethod
    def _safe_tag(name: str) -> str:
        """Return a DearPyGui-safe tag by replacing non-alphanumeric chars with underscores."""
        return re.sub(r"[^a-zA-Z0-9_]", "_", name)

    @staticmethod
    def _aligned_xy(t_arr: list, y_arr: list) -> tuple[list, list]:
        """Return time and value arrays trimmed to equal length from the tail."""
        n = min(len(t_arr), len(y_arr))
        if n <= 0:
            return [], []
        if (len(t_arr) == n) and (len(y_arr) == n):
            return t_arr, y_arr
        return t_arr[-n:], y_arr[-n:]

    @staticmethod
    def _overlay_time_axis(time_values: list | None, full_history: bool) -> list[float]:
        """Return time axis values, optionally shifted to start at zero for rolling window mode."""
        t_vals = [float(t) for t in list(time_values or [])]
        if (not t_vals) or bool(full_history):
            return t_vals
        t0 = float(t_vals[0])
        return [float(t - t0) for t in t_vals]

    @staticmethod
    def _set_ui_value_if_exists(tag: str, value: object) -> None:
        """Set a DearPyGui item value if the item exists."""
        if dpg.does_item_exist(tag):
            dpg.set_value(tag, value)

    @staticmethod
    def _set_ui_visibility_if_exists(tag: str, show: bool) -> None:
        """Show or hide a DearPyGui item if it exists."""
        if dpg.does_item_exist(tag):
            dpg.configure_item(tag, show=bool(show))

    @staticmethod
    def _item_is_shown(tag: str) -> bool:
        """Return True if the DearPyGui item exists and is shown."""
        if not dpg.does_item_exist(tag):
            return False
        try:
            return bool(dpg.is_item_shown(tag))
        except Exception:  # safety-net: DPG tag may have been destroyed mid-query
            return True

    def _plot_surfaces_visible(self) -> bool:
        """Return True if any plot widget is currently visible to the user."""
        plot_tags = (
            "plot_force_tracking",
            "plot_adc",
            "plot_torque",
            "plot_diag",
            "plot_force_location",
            "plot_optimization",
            "plot_optimization_evolution",
            "plot_optimization_star",
        )
        any_exists = False
        for tag in plot_tags:
            if not dpg.does_item_exist(tag):
                continue
            any_exists = True
            if self._item_is_shown(tag):
                return True
        return not any_exists

    def _plot_refresh_hz(self) -> float:
        """Return the target plot refresh rate based on visibility."""
        if self._plot_surfaces_visible():
            hz = float(getattr(ui_defaults, "PLOT_REFRESH_VISIBLE_HZ", 30.0))
        else:
            hz = float(getattr(ui_defaults, "PLOT_REFRESH_HIDDEN_HZ", 8.0))
        return max(1.0, hz)

    def _should_refresh_plot_series(self, mode: str, runtime_sample_seq: int, now_wall_s: float | None = None) -> bool:
        """Return True if plot series should be refreshed this frame based on timing and sample changes."""
        now = float(time.perf_counter() if now_wall_s is None else now_wall_s)
        min_period_s = float(1.0 / self._plot_refresh_hz())

        last_refresh = float(getattr(self, "_plot_last_refresh_wall_s", 0.0) or 0.0)
        seq_now = int(runtime_sample_seq)
        seq_prev = int(getattr(self, "_plot_last_sample_seq", -1))
        sample_changed = seq_now != seq_prev

        if str(mode) != "run":
            return bool(sample_changed or ((now - last_refresh) >= 0.5))

        if not sample_changed:
            return False
        return bool((now - last_refresh) >= min_period_s)

    def _mark_plot_series_refresh(self, runtime_sample_seq: int, now_wall_s: float | None = None) -> None:
        """Record that plot series were refreshed at the current sequence and wall time."""
        self._plot_last_sample_seq = int(runtime_sample_seq)
        self._plot_last_refresh_wall_s = float(time.perf_counter() if now_wall_s is None else now_wall_s)

    def _optimization_ui_refresh_hz(self) -> float:
        """Return the target optimization UI refresh rate based on whether optimization is running."""
        with self.state.lock:
            optimization_running = bool(getattr(self.state, "optimization_running", False))

        if optimization_running:
            hz = float(getattr(ui_defaults, "OPTIMIZATION_UI_REFRESH_RUNNING_HZ", 8.0))
        else:
            hz = float(getattr(ui_defaults, "OPTIMIZATION_UI_REFRESH_IDLE_HZ", 2.0))
        return max(0.5, hz)

    def _should_refresh_optimization_ui(self, now_wall_s: float | None = None) -> bool:
        """Return True if the optimization UI should be refreshed this frame."""
        now = float(time.perf_counter() if now_wall_s is None else now_wall_s)
        min_period_s = float(1.0 / self._optimization_ui_refresh_hz())
        last_refresh = float(getattr(self, "_optimization_ui_last_refresh_wall_s", 0.0) or 0.0)
        if (now - last_refresh) < min_period_s:
            return False
        self._optimization_ui_last_refresh_wall_s = now
        return True

    @staticmethod
    def _compute_ylim(
        values: list, auto_mode: bool, manual_min: float, manual_max: float, pad_ratio: float = 0.1
    ) -> tuple[float, float]:
        """Compute y-axis limits with optional auto-scaling and padding."""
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

        top_headroom = max(0.05, span * 0.05)
        hi += top_headroom
        return lo, hi

    @staticmethod
    def _compute_x_limits(last_t: float, plot_cfg: dict) -> tuple[float, float]:
        """Compute x-axis limits based on last time value and plot configuration."""
        if plot_cfg["full_history"]:
            x_pad = max(0.2, min(1.5, 0.02 * max(1.0, last_t)))
            return 0.0, last_t + x_pad

        t_window = max(1.0, plot_cfg["time_window"])
        x_pad = min(1.0, 0.08 * t_window)
        return max(0.0, last_t - t_window), last_t + x_pad

    def _apply_default_camera_config(self, camera_cfg: dict) -> None:
        """Apply camera configuration from robot profile to SharedState."""
        apply_camera_config_to_state(
            self.state,
            camera_cfg,
            allow_height_fallback=True,
        )

    def _load_linked_profile_for_xml(self, selected_xml: str) -> None:
        """Load the controller profile linked to the selected XML if it exists in saved configs."""
        linked_profile = default_controller_profile_for_xml(selected_xml)
        if not linked_profile:
            return
        saved = self.state.get_saved_configs()
        if linked_profile in saved:
            self._load_controller(None, linked_profile)
            if dpg.does_item_exist("ui_config_combo"):
                dpg.set_value("ui_config_combo", linked_profile)

    def _handle_xml_file_change(self, selected_xml: str) -> None:
        """Handle selection of a new XML file by updating state and triggering reset."""
        with self.state.lock:
            prev_sensor_overrides = {
                str(name): dict(cfg)
                for name, cfg in dict(getattr(self.state, "sensor_model_overrides", {}) or {}).items()
                if isinstance(name, str) and isinstance(cfg, dict)
            }
            prev_sync_all_tips = bool(getattr(self.state, "sensor_sync_all_tips", ui_defaults.DEFAULT_SENSOR_SYNC_ALL_TIPS))

        self.state.set_last_used_xml(selected_xml)
        self._refresh_xml_control_schema(selected_xml, reset_values=True)
        self._sync_sensor_config_controls(selected_xml, reset_values=False)
        self._update_pid_slider_bounds(selected_xml)

        default_scenario = default_scenario_for_xml(selected_xml)
        camera_cfg = default_camera_for_xml(selected_xml)
        with self.state.lock:
            self.state.preserve_camera_on_reset = False
            self.state.scenario_id = default_scenario
        if hasattr(self, "_set_active_scenario_runtime_tuning"):
            self._set_active_scenario_runtime_tuning(default_scenario)
        if hasattr(self, "_sync_scenario_runtime_tuning_ui"):
            self._sync_scenario_runtime_tuning_ui()
        self._apply_default_camera_config(camera_cfg)

        if dpg.does_item_exist("ui_scenario_combo"):
            dpg.set_value("ui_scenario_combo", scenario_id_to_label(default_scenario))
        self._sync_camera_controls()
        self._load_linked_profile_for_xml(selected_xml)

        with self.state.lock:
            self.state.sensor_model_overrides = prev_sensor_overrides
            self.state.sensor_sync_all_tips = prev_sync_all_tips
        self._sync_sensor_config_controls(selected_xml, reset_values=False)
        self._set_ui_value_if_exists("ui_sensor_sync_all_tips", prev_sync_all_tips)
        self.state.save_sensor_preferences()

        self._trigger_reset()

    def _request_sim_reset(self, preserve_camera: bool = True) -> None:
        """Set the reset flag on SharedState and clear the optimization reset event."""
        with self.state.lock:
            self.state.preserve_camera_on_reset = bool(preserve_camera)
            self.state.reset_flag = True
        reset_event = getattr(self.state, "optimization_runtime_reset_event", None)
        if isinstance(reset_event, threading.Event):
            reset_event.clear()

    def _clear_runtime_traces(self, capture_previous_run: bool = False) -> None:
        """Clear all plot data buffers and optionally capture a snapshot of the previous run."""
        if capture_previous_run and (not bool(getattr(self, "pin_previous_run_mode", False))):
            self._capture_previous_run_snapshot()

        with self.state.lock:
            for deque_buf in self.state.plot_data.values():
                deque_buf.clear()
            for deque_buf in getattr(self.state, "torque_data", {}).values():
                deque_buf.clear()
            for deque_buf in getattr(self.state, "tactile_data", {}).values():
                deque_buf.clear()
            for deque_buf in getattr(self.state, "tactile_data_noisy", {}).values():
                deque_buf.clear()
            for deque_buf in getattr(self.state, "tactile_force_data", {}).values():
                deque_buf.clear()
            runtime_queue = getattr(self.state, "runtime_sample_queue", None)
            if runtime_queue is not None:
                runtime_queue.clear()
                self.state.runtime_sample_seq = 0
                self.state.runtime_sample_drop_count = 0
            tf_queue = getattr(self.state, "target_force_full_queue", None)
            if tf_queue is not None:
                tf_queue.clear()
            tf_time_buf = getattr(self.state, "plot_data_target_force_full_time", None)
            if tf_time_buf is not None:
                tf_time_buf.clear()
            tf_val_buf = getattr(self.state, "plot_data_target_force_full_value", None)
            if tf_val_buf is not None:
                tf_val_buf.clear()
            self.state.debug_info = {}
            self.state.mode = "run"

        self._clear_plot_series()

    def _drain_runtime_sample_queue_locked(self) -> int:
        """Drain all samples from the runtime queue into plot data buffers. Return count drained."""
        queue = getattr(self.state, "runtime_sample_queue", None)
        if queue is None:
            return 0

        def _to_float(value, default=0.0):
            try:
                return float(value)
            except (TypeError, ValueError):
                return float(default)

        drained = 0
        tactile_channels = list(getattr(self.state, "tactile_channels", []))
        torque_channels = list(getattr(self.state, "torque_channels", []))
        plot_data = self.state.plot_data
        time_buf = plot_data["time"]
        target_force_buf = plot_data["target_force"]
        measured_force_buf = plot_data["meas_force"]
        filtered_force_buf = plot_data["force_filtered"]
        raw_aggregate_force_buf = plot_data["force_raw_aggregate"]
        raw_peak_force_buf = plot_data["force_raw_peak"]
        ideal_force_buf = plot_data["force_ideal"]
        ctrl_error_buf = plot_data["ctrl_error"]
        ctrl_total_buf = plot_data["ctrl_total"]
        ctrl_p_buf = plot_data["ctrl_p"]
        ctrl_i_buf = plot_data["ctrl_i"]
        ctrl_d_buf = plot_data["ctrl_d"]

        tactile_data = dict(getattr(self.state, "tactile_data", {}) or {})
        tactile_data_noisy = dict(getattr(self.state, "tactile_data_noisy", {}) or {})
        tactile_force_data = dict(getattr(self.state, "tactile_force_data", {}) or {})
        torque_data = dict(getattr(self.state, "torque_data", {}) or {})

        force_loc_channels = getattr(self.state, "plot_data_force_loc_channels", None)
        if force_loc_channels is None:
            force_loc_channels = {}
            self.state.plot_data_force_loc_channels = force_loc_channels

        def _ensure_channel_buffers(channel_name: str) -> dict:
            buffers = force_loc_channels.get(channel_name)
            if buffers is None:
                buffers = {
                    "x": collections.deque(maxlen=PLOT_FORCE_LOC_HISTORY_MAX),
                    "y": collections.deque(maxlen=PLOT_FORCE_LOC_HISTORY_MAX),
                    "force": collections.deque(maxlen=PLOT_FORCE_LOC_HISTORY_MAX),
                    "ideal_force": collections.deque(maxlen=PLOT_FORCE_LOC_HISTORY_MAX),
                    "depth": collections.deque(maxlen=PLOT_FORCE_LOC_HISTORY_MAX),
                }
                force_loc_channels[channel_name] = buffers
            return buffers

        while queue:
            sample = queue.popleft()
            if not isinstance(sample, dict):
                continue

            t_now = _to_float(sample.get("time", 0.0), 0.0)
            target_force = _to_float(sample.get("target_force", 0.0), 0.0)
            smart_force = _to_float(sample.get("smart_force", 0.0), 0.0)
            raw_smart_force = _to_float(sample.get("raw_smart_force", 0.0), 0.0)
            raw_peak_force = _to_float(sample.get("raw_peak_force", 0.0), 0.0)
            raw_ideal_force = _to_float(sample.get("raw_ideal_force", 0.0), 0.0)

            est_xy_samples = sample.get("force_loc_samples", []) or []

            tactile_raw_map = dict(sample.get("tactile_raw_map", {}) or {})
            tactile_noisy_map = dict(sample.get("tactile_noisy_map", {}) or {})
            tactile_force_map = dict(sample.get("tactile_force_map", {}) or {})
            torque_map = dict(sample.get("torque_map", {}) or {})

            time_buf.append(t_now)
            target_force_buf.append(target_force)
            measured_force_buf.append(smart_force)
            filtered_force_buf.append(smart_force)
            raw_aggregate_force_buf.append(raw_smart_force)
            raw_peak_force_buf.append(raw_peak_force)
            ideal_force_buf.append(raw_ideal_force)
            seen_channels: set[str] = set()
            for entry in est_xy_samples:
                if not isinstance(entry, dict):
                    continue
                channel_name = str(entry.get("channel") or "").strip()
                if not channel_name:
                    continue
                buffers = _ensure_channel_buffers(channel_name)
                buffers["x"].append(_to_float(entry.get("x"), float("nan")))
                buffers["y"].append(_to_float(entry.get("y"), float("nan")))
                buffers["force"].append(_to_float(entry.get("force"), float("nan")))
                buffers["ideal_force"].append(_to_float(entry.get("ideal_force"), float("nan")))
                buffers["depth"].append(_to_float(entry.get("depth"), float("nan")))
                seen_channels.add(channel_name)
            for channel_name, buffers in force_loc_channels.items():
                if channel_name in seen_channels:
                    continue
                # NaN entry breaks trail continuity for channels with no contact this step.
                buffers["x"].append(float("nan"))
                buffers["y"].append(float("nan"))
                buffers["force"].append(float("nan"))
                buffers["ideal_force"].append(float("nan"))
                buffers["depth"].append(float("nan"))
            ctrl_error_buf.append(_to_float(sample.get("ctrl_error", 0.0), 0.0))
            ctrl_total_buf.append(_to_float(sample.get("ctrl_total", 0.0), 0.0))
            ctrl_p_buf.append(_to_float(sample.get("ctrl_p", 0.0), 0.0))
            ctrl_i_buf.append(_to_float(sample.get("ctrl_i", 0.0), 0.0))
            ctrl_d_buf.append(_to_float(sample.get("ctrl_d", 0.0), 0.0))

            for channel in tactile_channels:
                raw_buf = tactile_data.get(channel)
                if raw_buf is not None:
                    raw_buf.append(_to_float(tactile_raw_map.get(channel, 0.0), 0.0))
                noisy_buf = tactile_data_noisy.get(channel)
                if noisy_buf is not None:
                    noisy_buf.append(_to_float(tactile_noisy_map.get(channel, 0.0), 0.0))
                force_buf = tactile_force_data.get(channel)
                if force_buf is not None:
                    force_buf.append(_to_float(tactile_force_map.get(channel, 0.0), 0.0))

            for channel in torque_channels:
                torque_buf = torque_data.get(channel)
                if torque_buf is not None:
                    torque_buf.append(_to_float(torque_map.get(channel, 0.0), 0.0))

            drained += 1

        # Drain full-resolution target force queue into dedicated buffers.
        tf_queue = getattr(self.state, "target_force_full_queue", None)
        if tf_queue is not None:
            tf_time_buf = self.state.plot_data_target_force_full_time
            tf_val_buf = self.state.plot_data_target_force_full_value
            while tf_queue:
                t_val, f_val = tf_queue.popleft()
                tf_time_buf.append(t_val)
                tf_val_buf.append(f_val)

        return drained

    def _request_full_env_reset(self, preserve_camera: bool = True) -> None:
        """Clear traces, request simulation reset, and update pause button label."""
        self._clear_runtime_traces(capture_previous_run=True)
        self._request_sim_reset(preserve_camera=preserve_camera)
        if dpg.does_item_exist("ui_btn_pause"):
            dpg.set_item_label("ui_btn_pause", "Pause Sim")

    def _values_in_view(self, t_values: list, y_values: list, x_min: float, x_max: float) -> list[float]:
        """Return y-values whose corresponding time falls within the x-axis window."""
        tx, ty = self._aligned_xy(t_values, y_values)
        if not tx:
            return []

        x_lo = float(x_min)
        x_hi = float(x_max)
        left = int(bisect.bisect_left(tx, x_lo))
        right = int(bisect.bisect_right(tx, x_hi))
        if right <= left:
            return []
        return [float(y) for y in ty[left:right]]

    @staticmethod
    def _anchor_zero_ylim(lo: float, hi: float) -> tuple[float, float]:
        """Expand y-limits to include zero, ensuring hi > lo."""
        lo = float(min(float(lo), 0.0))
        hi = float(max(float(hi), 0.0))
        if hi <= lo:
            hi = lo + 1e-3
        return lo, hi

    def _series_is_visible(self, series_tag: str, fallback: bool = True) -> bool:
        """Return True if the plot series is currently configured as visible."""
        if (not isinstance(series_tag, str)) or (not series_tag):
            return bool(fallback)
        if dpg.does_item_exist(series_tag):
            try:
                cfg = dict(dpg.get_item_configuration(series_tag) or {})
                return bool(cfg.get("show", bool(fallback)))
            except Exception:  # safety-net: DPG configuration query may race with item destruction
                pass
        return bool(self._curve_default_visible(series_tag, fallback=fallback))

    def _paired_previous_curve_visible(self, current_series_tag: str, has_previous_data: bool, fallback: bool = True) -> bool:
        """Return True if the previous-run overlay curve should be shown based on current curve visibility."""
        return bool(has_previous_data and self._series_is_visible(current_series_tag, fallback=fallback))

    @classmethod
    def _default_plot_cfg(cls) -> dict:
        """Return the default plot configuration dictionary."""
        cfg = {
            "time_window": float(ui_defaults.DEFAULT_PLOT_TIME_WINDOW),
            "full_history": bool(ui_defaults.DEFAULT_PLOT_FULL_HISTORY),
            "auto_pad_ratio": float(ui_defaults.DEFAULT_PLOT_AUTO_PAD_RATIO),
        }
        for axis_key in cls._PLOT_AXIS_KEYS:
            upper = axis_key.upper()
            cfg[f"{axis_key}_auto"] = bool(getattr(ui_defaults, f"DEFAULT_{upper}_AUTO_YLIM"))
            cfg[f"{axis_key}_min"] = float(getattr(ui_defaults, f"DEFAULT_{upper}_Y_MIN"))
            cfg[f"{axis_key}_max"] = float(getattr(ui_defaults, f"DEFAULT_{upper}_Y_MAX"))
        return cfg

    def _plot_cfg_from_state(self) -> dict:
        """Build plot configuration dictionary from current SharedState values."""
        cfg = {
            "time_window": float(getattr(self.state, "plot_time_window", ui_defaults.DEFAULT_PLOT_TIME_WINDOW)),
            "full_history": bool(getattr(self.state, "plot_full_history", ui_defaults.DEFAULT_PLOT_FULL_HISTORY)),
            "auto_pad_ratio": float(getattr(self.state, "plot_auto_pad_ratio", ui_defaults.DEFAULT_PLOT_AUTO_PAD_RATIO)),
        }
        for axis_key in self._PLOT_AXIS_KEYS:
            upper = axis_key.upper()
            cfg[f"{axis_key}_auto"] = bool(getattr(self.state, f"{axis_key}_auto_ylim", getattr(ui_defaults, f"DEFAULT_{upper}_AUTO_YLIM")))
            cfg[f"{axis_key}_min"] = float(getattr(self.state, f"{axis_key}_y_min", getattr(ui_defaults, f"DEFAULT_{upper}_Y_MIN")))
            cfg[f"{axis_key}_max"] = float(getattr(self.state, f"{axis_key}_y_max", getattr(ui_defaults, f"DEFAULT_{upper}_Y_MAX")))
        return cfg

    def run(self) -> None:
        """Start the DearPyGui event loop and update plots each frame."""
        try:
            while dpg.is_dearpygui_running():
                t_arr = []
                mode = ui_defaults.DEFAULT_MODE
                forces = {"tgt": [], "filt": [], "raw_agg": [], "raw_peak": [], "ideal": []}
                force_location = {}
                tactile_channels = []
                tactile_data = {}
                tactile_data_noisy = {}
                torque_channels = []
                torque_data = {}
                debug_info = {}
                plot_cfg = self._default_plot_cfg()
                diag = {"err": [], "tot": [], "p": [], "i": [], "d": []}
                runtime_sample_seq = 0
                frame_payload = None
                refresh_wall_s = time.perf_counter()

                with self.state.lock:
                    self._drain_runtime_sample_queue_locked()
                    mode = str(getattr(self.state, "mode", ui_defaults.DEFAULT_MODE))
                    runtime_sample_seq = int(getattr(self.state, "runtime_sample_seq", 0))
                    live_preview_on = bool(getattr(self.state, "live_preview_enabled", True))

                    if live_preview_on and self.state.frame_ready and self.state.frame_buffer is not None:
                        frame_payload = self.state.frame_buffer
                        self.state.frame_ready = False

                    debug_info = dict(getattr(self.state, "debug_info", {}))
                    plot_cfg = self._plot_cfg_from_state()

                if frame_payload is not None:
                    dpg.set_value(self.tex_tag, frame_payload)
                self._sync_camera_panel_visibility(live_preview_on)

                self._sync_pause_button_label()

                should_snapshot_plots = self._should_refresh_plot_series(
                    mode=mode,
                    runtime_sample_seq=runtime_sample_seq,
                    now_wall_s=refresh_wall_s,
                )

                if should_snapshot_plots:
                    with self.state.lock:
                        t_arr = list(self.state.plot_data["time"])
                        forces = {
                            "tgt": list(self.state.plot_data["target_force"]),
                            "filt": list(self.state.plot_data["force_filtered"]),
                            "raw_agg": list(self.state.plot_data["force_raw_aggregate"]),
                            "raw_peak": list(self.state.plot_data["force_raw_peak"]),
                            "ideal": list(self.state.plot_data["force_ideal"]),
                        }
                        # Full-resolution target force (no publish-stride decimation).
                        target_full_t = list(self.state.plot_data_target_force_full_time)
                        target_full_v = list(self.state.plot_data_target_force_full_value)
                        force_location = {
                            channel_name: {
                                "x": list(buffers.get("x", [])),
                                "y": list(buffers.get("y", [])),
                                "force": list(buffers.get("force", [])),
                                "ideal_force": list(buffers.get("ideal_force", [])),
                                "depth": list(buffers.get("depth", [])),
                            }
                            for channel_name, buffers in (getattr(self.state, "plot_data_force_loc_channels", {}) or {}).items()
                        }
                        force_loc_axis_x = tuple(getattr(self.state, "force_location_axis_x_lim", (-0.02, 0.02)))
                        force_loc_axis_y = tuple(getattr(self.state, "force_location_axis_y_lim", (-0.02, 0.02)))
                        tactile_channels = list(getattr(self.state, "tactile_channels", []))
                        tactile_data = {
                            k: list(v)
                            for k, v in getattr(self.state, "tactile_data", {}).items()
                            if k in tactile_channels
                        }
                        tactile_data_noisy = {
                            k: list(v)
                            for k, v in getattr(self.state, "tactile_data_noisy", {}).items()
                            if k in tactile_channels
                        }
                        torque_channels = list(getattr(self.state, "torque_channels", []))
                        torque_data = {
                            k: list(v)
                            for k, v in getattr(self.state, "torque_data", {}).items()
                            if k in torque_channels
                        }
                        diag = {
                            "err": list(self.state.plot_data["ctrl_error"]),
                            "tot": list(self.state.plot_data["ctrl_total"]),
                            "p": list(self.state.plot_data["ctrl_p"]),
                            "i": list(self.state.plot_data["ctrl_i"]),
                            "d": list(self.state.plot_data["ctrl_d"]),
                        }

                    prev_snapshot = self.previous_run_snapshot if bool(getattr(self, "show_previous_run_overlay", False)) else None
                    prev_t = []
                    prev_t_plot = []
                    prev_forces = {"tgt": [], "filt": [], "raw_agg": [], "raw_peak": [], "ideal": []}
                    prev_diag = {"err": [], "tot": [], "p": [], "i": [], "d": []}
                    prev_adc_mean = []
                    prev_torque_mean = []
                    prev_target_full_t: list[float] = []
                    prev_target_full_v: list[float] = []
                    has_prev = False
                    if isinstance(prev_snapshot, dict):
                        prev_t = list(prev_snapshot.get("time", []))
                        has_prev = len(prev_t) >= 2
                        if has_prev:
                            prev_t_plot = self._overlay_time_axis(prev_t, plot_cfg.get("full_history", False))
                            prev_forces = dict(prev_snapshot.get("forces", {}) or prev_forces)
                            prev_diag = dict(prev_snapshot.get("diag", {}) or prev_diag)
                            prev_adc_mean = list(prev_snapshot.get("adc_mean", []))
                            prev_torque_mean = list(prev_snapshot.get("torque_mean", []))
                            prev_target_full_t = list(prev_snapshot.get("target_force_full_time", []))
                            prev_target_full_v = list(prev_snapshot.get("target_force_full_value", []))

                    has_current = len(t_arr) >= 2

                    should_update_plots = False
                    if has_current:
                        should_update_plots = True
                    elif has_prev:
                        should_update_plots = True

                    if should_update_plots:
                        self._sync_curve_visibility_from_plot_items()

                        curr_last_t = float(t_arr[-1]) if has_current else 0.0
                        prev_last_t = float(prev_t_plot[-1]) if has_prev else 0.0
                        if plot_cfg.get("full_history", False):
                            last_t = max(curr_last_t, prev_last_t)
                        else:
                            last_t = curr_last_t if has_current else prev_last_t
                        x_min, x_max = self._compute_x_limits(last_t, plot_cfg)

                        force_values = []
                        force_series_tags = {
                            "tgt": "s_target",
                            "filt": "s_force_filt",
                            "raw_agg": "s_force_raw_agg",
                            "raw_peak": "s_force_raw_peak",
                            "ideal": "s_force_ideal",
                        }
                        for key, series_tag in force_series_tags.items():
                            if self._series_is_visible(series_tag, fallback=True):
                                if key == "tgt" and target_full_t:
                                    force_values += self._values_in_view(target_full_t, target_full_v, x_min, x_max)
                                else:
                                    force_values += self._values_in_view(t_arr, forces.get(key, []), x_min, x_max)
                        if has_prev:
                            prev_force_series_tags = {
                                "tgt": "s_prev_target",
                                "filt": "s_prev_force_filt",
                                "raw_agg": "s_prev_force_raw_agg",
                                "raw_peak": "s_prev_force_raw_peak",
                                "ideal": "s_prev_force_ideal",
                            }
                            for key, prev_series_tag in prev_force_series_tags.items():
                                current_series_tag = force_series_tags.get(key)
                                if self._paired_previous_curve_visible(current_series_tag, has_prev, fallback=True):
                                    if key == "tgt" and prev_target_full_t:
                                        prev_tgt_t_plot = self._overlay_time_axis(prev_target_full_t, plot_cfg.get("full_history", False))
                                        force_values += self._values_in_view(prev_tgt_t_plot, prev_target_full_v, x_min, x_max)
                                    else:
                                        force_values += self._values_in_view(prev_t_plot, list(prev_forces.get(key, [])), x_min, x_max)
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
                        dpg.set_value("s_target", [target_full_t, target_full_v] if target_full_t else [t_arr, forces["tgt"]])
                        dpg.set_value("s_force_filt", [t_arr, forces["filt"]])
                        dpg.set_value("s_force_raw_agg", [t_arr, forces["raw_agg"]])
                        dpg.set_value("s_force_raw_peak", [t_arr, forces["raw_peak"]])
                        dpg.set_value("s_force_ideal", [t_arr, forces["ideal"]])
                        for current_tag, prev_tag, vals, prev_t_series in (
                            ("s_target", "s_prev_target", list(prev_forces.get("tgt", [])), prev_t_plot),
                            ("s_force_filt", "s_prev_force_filt", list(prev_forces.get("filt", [])), prev_t_plot),
                            ("s_force_raw_agg", "s_prev_force_raw_agg", list(prev_forces.get("raw_agg", [])), prev_t_plot),
                            ("s_force_raw_peak", "s_prev_force_raw_peak", list(prev_forces.get("raw_peak", [])), prev_t_plot),
                            ("s_force_ideal", "s_prev_force_ideal", list(prev_forces.get("ideal", [])), prev_t_plot),
                        ):
                            # Use full-resolution target for previous-run overlay when available.
                            if current_tag == "s_target" and prev_target_full_t:
                                prev_t_series = self._overlay_time_axis(prev_target_full_t, plot_cfg.get("full_history", False))
                                vals = prev_target_full_v
                            show_prev_series = self._paired_previous_curve_visible(current_tag, has_prev, fallback=True)
                            self._set_ui_visibility_if_exists(prev_tag, show_prev_series)
                            if dpg.does_item_exist(prev_tag):
                                dpg.set_value(prev_tag, [prev_t_series, vals] if show_prev_series else [[], []])

                        self._ensure_dynamic_adc_series(tactile_channels)
                        self._sync_curve_visibility_from_plot_items()
                        adc_values = []
                        for channel in tactile_channels:
                            tag = self.dynamic_adc_tags.get(channel)
                            if (tag is None) or (not self._series_is_visible(tag, fallback=True)):
                                continue
                            adc_values += self._values_in_view(t_arr, tactile_data.get(channel, []), x_min, x_max)
                            noisy_tag = getattr(self, "dynamic_adc_noisy_tags", {}).get(channel)
                            if noisy_tag and self._series_is_visible(noisy_tag, fallback=True):
                                adc_values += self._values_in_view(t_arr, tactile_data_noisy.get(channel, []), x_min, x_max)
                        if has_prev and self._series_is_visible("s_prev_adc_mean", fallback=False):
                            adc_values += self._values_in_view(prev_t_plot, prev_adc_mean, x_min, x_max)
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
                            noisy_tag = getattr(self, "dynamic_adc_noisy_tags", {}).get(channel)
                            if noisy_tag and dpg.does_item_exist(noisy_tag):
                                noisy_vals = tactile_data_noisy.get(channel, [])
                                ntx, nty = self._aligned_xy(t_arr, noisy_vals)
                                dpg.set_value(noisy_tag, [ntx, nty])
                        self._set_ui_visibility_if_exists("s_prev_adc_mean", has_prev)
                        if dpg.does_item_exist("s_prev_adc_mean"):
                            dpg.set_value("s_prev_adc_mean", [prev_t_plot, prev_adc_mean] if has_prev else [[], []])

                        self._ensure_dynamic_torque_series(torque_channels)
                        self._sync_torque_channel_controls(torque_channels)
                        self._sync_curve_visibility_from_plot_items()

                        torque_values = []
                        for channel in torque_channels:
                            tag = self.dynamic_torque_tags.get(channel)
                            if (tag is None) or (not self._series_is_visible(tag, fallback=self.torque_channel_visibility.get(channel, True))):
                                continue
                            torque_values += self._values_in_view(t_arr, torque_data.get(channel, []), x_min, x_max)
                        if has_prev and self._series_is_visible("s_prev_torque_mean", fallback=False):
                            torque_values += self._values_in_view(prev_t_plot, prev_torque_mean, x_min, x_max)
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

                        for channel in torque_channels:
                            tag = self.dynamic_torque_tags.get(channel)
                            if tag is None:
                                continue
                            dpg.configure_item(tag, show=self.torque_channel_visibility.get(channel, True))
                            vals = torque_data.get(channel, [])
                            tx, ty = self._aligned_xy(t_arr, vals)
                            dpg.set_value(tag, [tx, ty])
                        self._set_ui_visibility_if_exists("s_prev_torque_mean", has_prev)
                        if dpg.does_item_exist("s_prev_torque_mean"):
                            dpg.set_value("s_prev_torque_mean", [prev_t_plot, prev_torque_mean] if has_prev else [[], []])

                        with self.state.lock:
                            curr_type = self.state.controller_type
                        self._set_diag_series_labels(curr_type)

                        dpg.set_axis_limits("x_axis_diag", x_min, x_max)
                        diag_values = []
                        diag_series_tags = {
                            "err": "s_err",
                            "tot": "s_tot",
                            "p": "s_p",
                            "i": "s_i",
                            "d": "s_d",
                        }
                        for key, series_tag in diag_series_tags.items():
                            if self._series_is_visible(series_tag, fallback=True):
                                diag_values += self._values_in_view(t_arr, diag.get(key, []), x_min, x_max)
                        if has_prev:
                            prev_diag_series_tags = {
                                "err": "s_prev_err",
                                "tot": "s_prev_tot",
                                "p": "s_prev_p",
                                "i": "s_prev_i",
                                "d": "s_prev_d",
                            }
                            for key, prev_series_tag in prev_diag_series_tags.items():
                                current_series_tag = diag_series_tags.get(key)
                                if self._paired_previous_curve_visible(current_series_tag, has_prev, fallback=True):
                                    diag_values += self._values_in_view(prev_t_plot, list(prev_diag.get(key, [])), x_min, x_max)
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
                        for current_tag, prev_tag, vals in (
                            ("s_err", "s_prev_err", list(prev_diag.get("err", []))),
                            ("s_tot", "s_prev_tot", list(prev_diag.get("tot", []))),
                            ("s_p", "s_prev_p", list(prev_diag.get("p", []))),
                            ("s_i", "s_prev_i", list(prev_diag.get("i", []))),
                            ("s_d", "s_prev_d", list(prev_diag.get("d", []))),
                        ):
                            show_prev_series = self._paired_previous_curve_visible(current_tag, has_prev, fallback=True)
                            self._set_ui_visibility_if_exists(prev_tag, show_prev_series)
                            if dpg.does_item_exist(prev_tag):
                                dpg.set_value(prev_tag, [prev_t_plot, vals] if show_prev_series else [[], []])

                        active_force_loc_channels = list(force_location.keys())
                        self._ensure_dynamic_force_loc_series(active_force_loc_channels)

                        all_x: list[float] = []
                        all_y: list[float] = []
                        for channel_name, channel_data in force_location.items():
                            cx = channel_data.get("x", [])
                            cy = channel_data.get("y", [])
                            for x, y in zip(cx, cy):
                                fx = float(x)
                                fy = float(y)
                                if np.isfinite(fx) and np.isfinite(fy):
                                    all_x.append(fx)
                                    all_y.append(fy)

                        geom_radius = 0.0
                        geom_length = 0.0
                        try:
                            geom_radius = float(dict(debug_info or {}).get("force_location_geom_radius", 0.0))
                        except (TypeError, ValueError):
                            geom_radius = 0.0
                        try:
                            geom_length = float(dict(debug_info or {}).get("force_location_geom_length", 0.0))
                        except (TypeError, ValueError):
                            geom_length = 0.0

                        base_radius = max(0.004, geom_radius)
                        base_length = max(0.01, geom_length)
                        half_width = float(np.pi * base_radius)
                        y_cyl_min = -0.5 * base_length
                        y_cyl_max = 0.5 * base_length
                        y_cap_span = base_radius
                        y_cap_min = y_cyl_min - y_cap_span
                        y_cap_max = y_cyl_max + y_cap_span

                        x_domain = [half_width] + [abs(v) for v in all_x]
                        x_bound = max(0.01, float(max(x_domain) * 1.2))

                        y_lo = min([y_cap_min] + all_y) if all_y else y_cap_min
                        y_hi = max([y_cap_max] + all_y) if all_y else y_cap_max
                        y_pad = max(0.005, 0.12 * float(max(1e-6, y_hi - y_lo)))
                        y_min_bound = float(y_lo - y_pad)
                        y_max_bound = float(y_hi + y_pad)

                        # Match sensing projection with rounded hemispherical caps.
                        cap_samples = 64
                        t_vals = np.linspace(0.0, 1.0, cap_samples)
                        w_vals = [float(np.sqrt(max(0.0, 1.0 - (t * t)))) for t in t_vals]

                        bot_right_x = [float(half_width * w) for w in w_vals]
                        bot_right_y = [float(y_cyl_min - (base_radius * t)) for t in t_vals]
                        bot_left_x = [float(-half_width * w) for w in reversed(w_vals)]
                        bot_left_y = [float(y_cyl_min - (base_radius * t)) for t in reversed(t_vals)]

                        top_left_x = [float(-half_width * w) for w in w_vals]
                        top_left_y = [float(y_cyl_max + (base_radius * t)) for t in t_vals]
                        top_right_x = [float(half_width * w) for w in reversed(w_vals)]
                        top_right_y = [float(y_cyl_max + (base_radius * t)) for t in reversed(t_vals)]

                        geom_x = [
                            *bot_right_x,
                            *bot_left_x[1:],
                            -half_width,
                            *top_left_x[1:],
                            *top_right_x[1:],
                            half_width,
                            bot_right_x[0],
                        ]
                        geom_y = [
                            *bot_right_y,
                            *bot_left_y[1:],
                            y_cyl_max,
                            *top_left_y[1:],
                            *top_right_y[1:],
                            y_cyl_min,
                            bot_right_y[0],
                        ]

                        if dpg.does_item_exist("x_axis_force_loc") and dpg.does_item_exist("y_axis_force_loc"):
                            dpg.set_axis_limits("x_axis_force_loc", -x_bound, x_bound)
                            dpg.set_axis_limits("y_axis_force_loc", y_min_bound, y_max_bound)
                        if dpg.does_item_exist("s_force_loc_geom"):
                            dpg.set_value("s_force_loc_geom", [geom_x, geom_y])

                        for channel_name in active_force_loc_channels:
                            channel_data = force_location.get(channel_name, {})
                            cx = list(channel_data.get("x", []))
                            cy = list(channel_data.get("y", []))
                            trail_pairs = [
                                (float(x), float(y))
                                for x, y in zip(cx, cy)
                                if np.isfinite(float(x)) and np.isfinite(float(y))
                            ]
                            trail_x = [p[0] for p in trail_pairs]
                            trail_y = [p[1] for p in trail_pairs]
                            scatter_tag = self.dynamic_force_loc_tags.get(channel_name)
                            trail_tag = self.dynamic_force_loc_trail_tags.get(channel_name)
                            if scatter_tag and dpg.does_item_exist(scatter_tag):
                                dpg.set_value(
                                    scatter_tag,
                                    [[trail_x[-1]], [trail_y[-1]]] if trail_x else [[], []],
                                )
                            if trail_tag and dpg.does_item_exist(trail_tag):
                                dpg.set_value(trail_tag, [trail_x, trail_y])

                        self._sync_plot_curve_visibility()
                        self._last_plotted_t = float(last_t)

                    self._mark_plot_series_refresh(runtime_sample_seq, now_wall_s=refresh_wall_s)

                if debug_info and self._should_refresh_debug_panel():
                    self._update_debug_panel(debug_info)

                if self._should_refresh_optimization_ui(now_wall_s=refresh_wall_s):
                    self._update_optimization_plot_series()
                    self._sync_optimization_evolution_plot_series()
                    self._sync_optimization_star_plot_series()
                    self._sync_optimization_runtime_feedback()
                self._poll_camera_orbit()
                self._apply_responsive_layout()

                dpg.render_dearpygui_frame()
                ui_fps = float(getattr(self.state, "ui_target_fps", 60.0))
                if ui_fps < 120.0:
                    time.sleep(max(0.0, 1.0 / max(1.0, ui_fps) - 0.001))
                elif mode == "pause":
                    time.sleep(0.01)
        except KeyboardInterrupt:
            # Allow terminal Ctrl+C to stop the UI without a traceback.
            logger.info("GUI loop interrupted by user (Ctrl+C), shutting down.")
        except Exception as e:  # safety-net: GUI thread must surface, not crash
            log_event(logger, logging.WARNING, "gui_thread_exception", "GUI thread non-fatal exception: %s" % e)
        finally:
            try:
                if hasattr(self, "_terminate_headless_optimizations"):
                    self._terminate_headless_optimizations(wait_s=1.0)
                self.state.save_plot_preferences()
                self.state.save_sensor_preferences()
                if hasattr(self, "_save_setup_recipe_on_exit"):
                    self._save_setup_recipe_on_exit()
            except Exception:  # safety-net: shutdown persistence must not block exit
                pass
            try:
                dpg.destroy_context()
            except Exception:  # safety-net: DPG context teardown is best-effort
                pass
