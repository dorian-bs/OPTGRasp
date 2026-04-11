"""Runtime module for robot_grasp.ui.runtime.physics.thread.

Role in runtime architecture:
    Coordinates physics-thread lifecycle, sensing, control cadence, and telemetry publishing.
Key collaborators:
    - `robot_grasp.config.scenarios.ScenarioPlayer`
    - `robot_grasp.robotics.robots.control_plugins.resolve_robot_control_plugin`
    - `robot_grasp.robotics.robots.profiles.infer_sensor_layout`
    - `robot_grasp.ui.runtime.physics.mixins.actuation.PhysicsThreadActuationMixin`
Invariants and safety constraints:
    - Preserve lock-safe SharedState access boundaries between UI and physics threads.
    - Keep runtime state transitions explicit and deterministic across reset/start/stop operations.
"""


import time
import threading
import numpy as np

from robot_grasp.config.scenarios import ScenarioPlayer
from robot_grasp.robotics.robots.control_plugins import resolve_robot_control_plugin
from robot_grasp.robotics.robots.profiles import infer_sensor_layout
from robot_grasp.ui.runtime.physics.mixins.actuation import PhysicsThreadActuationMixin
from robot_grasp.ui.runtime.physics.mixins.bootstrap import PhysicsThreadBootstrapMixin
from robot_grasp.ui.runtime.physics.mixins.control_lifecycle import PhysicsThreadControlLifecycleMixin
from robot_grasp.ui.runtime.physics.mixins.env import PhysicsThreadEnvMixin
from robot_grasp.ui.runtime.physics.mixins.loop import PhysicsThreadLoopMixin
from robot_grasp.ui.runtime.physics.mixins.sensor import PhysicsThreadSensorMixin
import robot_grasp.ui.runtime.shared.defaults as ui_defaults


class PhysicsThread(
    PhysicsThreadBootstrapMixin,
    PhysicsThreadControlLifecycleMixin,
    PhysicsThreadActuationMixin,
    PhysicsThreadEnvMixin,
    PhysicsThreadSensorMixin,
    PhysicsThreadLoopMixin,
    threading.Thread,
):
    """Owns the real-time runtime loop used by the UI.

    Why compatibility metadata is stored here:
    - `init_env()` evaluates the selected XML with `profile_detection_report`.
    - The result is cached in `self.compatibility_info` for this runtime session.
    - A small subset is mirrored to `state.debug_info` each control tick so the
        Debug panel can display profile/fallback status immediately.

    This avoids repeated XML/profile parsing in UI code and keeps diagnostics
    tied to the exact environment instance currently running.
    """

    def __init__(self, state):
        super().__init__(daemon=True)
        self.state = state
        
        self.controller_rate_hz = float(getattr(self.state, "controller_sampling_rate_hz", ui_defaults.DEFAULT_CONTROLLER_SAMPLING_RATE_HZ))
        self.sim_dt = 0.002
        self.control_steps = int(max(1, round((1.0 / max(1e-3, self.controller_rate_hz)) / self.sim_dt)))
        self.control_rate = float(1.0 / max(1e-9, float(self.control_steps) * float(self.sim_dt)))
        self._optimization_step_credit = 0.0
        self._prev_speed_scale = None
        self._optimization_pace_anchor_wall_s = None
        self._optimization_pace_anchor_sim_s = None
        self._optimization_pace_scale = None
        self._controller_lock = threading.Lock()
        self._controller_data_lock = threading.Lock()
        self._controller_thread = None
        self._controller_latest_cmd = 0.0
        self._controller_latest_cfg = {
            "target_force": float(getattr(self.state, "target_force", ui_defaults.DEFAULT_TARGET_FORCE)),
            "control_type": str(getattr(self.state, "controller_type", ui_defaults.DEFAULT_CONTROLLER_TYPE)),
            "control_mode": str(getattr(self.state, "control_mode", ui_defaults.DEFAULT_CONTROL_MODE)),
            "force_command_mode": str(getattr(self.state, "force_command_mode", ui_defaults.DEFAULT_FORCE_COMMAND_MODE)),
            "position_target": float(getattr(self.state, "position_target", ui_defaults.DEFAULT_POSITION_TARGET)),
            "lift_target": float(getattr(self.state, "lift_target", ui_defaults.DEFAULT_LIFT_TARGET)),
            "xml_control_values": dict(getattr(self.state, "xml_control_values", {}) or {}),
            "prox_weight": float(getattr(self.state, "topology_prox_weight", ui_defaults.DEFAULT_TOPOLOGY_PROX_WEIGHT)),
            "dist_weight": float(getattr(self.state, "topology_dist_weight", ui_defaults.DEFAULT_TOPOLOGY_DIST_WEIGHT)),
            "balance_gain": float(getattr(self.state, "topology_balance_gain", ui_defaults.DEFAULT_TOPOLOGY_BALANCE_GAIN)),
            "cross_gain": float(getattr(self.state, "topology_cross_coupling", ui_defaults.DEFAULT_TOPOLOGY_CROSS_COUPLING)),
            "controller_sampling_rate_hz": float(getattr(self.state, "controller_sampling_rate_hz", ui_defaults.DEFAULT_CONTROLLER_SAMPLING_RATE_HZ)),
        }
        self._controller_measurement = {
            "smart_force": 0.0,
            "ideal_force": 0.0,
        }
        self._controller_last_dt_s = float(max(1e-3, 1.0 / max(1e-3, self.controller_rate_hz)))
        self._controller_dt_abs_error_s = 0.0
        self._controller_dt_error_pct = 0.0
        self._controller_dt_error_ema_abs_s = 0.0
        self._controller_dt_error_max_s = 0.0
        self._controller_update_stride_current = 1
        self._controller_batch_step_accum = 0.0
        self._controller_schedule_signature = None
        self._controller_fidelity_profile_current = str(
            ui_defaults.canonical_optimization_fidelity_profile(
                getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FIDELITY_PROFILE", "faithful")
            )
        )
        self._optimization_control_cfg_cache = None
        self._stop_event = threading.Event()

        self.env = None
        self.renderer = None
        self.free_camera = None
        self.scenario_player = ScenarioPlayer()
        self._active_scenario_id = None
        
        self.ctrl = None
        self.gripper_topology = None
        
        # We rely on this basic configuration mapping that we previously established
        self.test_config = {
            "tactile_left_tip":  {"model": "N1", "channel": 0},
            "tactile_right_tip": {"model": "N1", "channel": 0},
            "torque_left_j1":    {"model": "ideal"},
            "torque_left_j2":    {"model": "ideal"},
            "torque_right_j1":   {"model": "ideal"},
            "torque_right_j2":   {"model": "ideal"}
        }
        self.active_sensor_config = {}
        self.active_sensor_names = []
        self.sys_time = 0.0
        self.lift_zero_offset = 0.0
        self.lift_actuator_idx = None
        self.gripper_actuator_idx = None
        self.additional_gripper_indices = []
        self.additional_gripper_dirs = []
        self.lift_cmd_state = None
        self.lift_cmd_vel = 0.0
        self.lift_ctrl_min = -np.inf
        self.lift_ctrl_max = np.inf
        self.lift_max_vel = 0.06
        self.lift_max_acc = 0.35
        self.gripper_force_sign = 1.0
        self.tactile_force_sign = 1.0
        self.sensor_force_signs = {}
        self.sensor_layout = infer_sensor_layout("", [])
        # Snapshot of how the current XML was interpreted by profile detection.
        # This is refreshed on each env load/reset in `init_env`.
        self.compatibility_info = {}
        self.plugin_info = {}
        self.control_plugin = resolve_robot_control_plugin("")
        self._last_xml_rel_path = None
        self._paused_last_render_ts = 0.0
        self._paused_last_camera_sig = None
        self._optimization_last_render_wall_s = 0.0
        self.actuator_name_to_idx = {}
        self.actuator_ctrl_bounds = {}
        self.scenario_stop_tail_s = 1.0
        self.scenario_settle_target_eps = 0.03
        self.scenario_settle_force_eps = 0.05
        self.scenario_settle_hold_s = 0.30
        self._scenario_settle_started_at = None
        self.post_reset_warmup_s = 0.08
        self._post_reset_warmup_remaining = 0
        self._latest_tactile_force_map = {}
        self._smart_force_filter_enabled = bool(ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ENABLED)
        self._smart_force_filter_method = str(
            ui_defaults.canonical_input_filter_method(
                getattr(self.state, "controller_input_filter_method", ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_METHOD)
            )
        )
        self._smart_force_alpha = float(ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ALPHA)
        self._smart_force_beta = float(getattr(ui_defaults, "DEFAULT_CONTROLLER_INPUT_FILTER_BETA", 0.10))
        self._smart_force_gamma = float(getattr(ui_defaults, "DEFAULT_CONTROLLER_INPUT_FILTER_GAMMA", 0.01))
        self._noise_rng = np.random.default_rng()
        self._sensor_noise_states = {}
        self._sensor_noise_brown = {}
        self._sensor_noise_nominal_dt_s = float(max(1e-6, self.control_steps * self.sim_dt))
        self._sensor_noise_sample_dt_s = float(self._sensor_noise_nominal_dt_s)
        self._optimization_publish_stride_current = 1
        self._opt_tp_prev_wall_s = None
        self._opt_tp_prev_sim_s = None
        self._opt_tp_ema_sim_per_wall = None
        self._noise_mode = "full"
        self._build_debug_dict = True
        self._runtime_perf_window_loops = ui_defaults.RUNTIME_PERF_WINDOW_LOOPS
        self._runtime_perf_loop_count = 0
        self._runtime_perf_loop_time_s = 0.0
        self._runtime_perf_stage_time_s = {}
        self._runtime_perf_window_wall_s = float(time.perf_counter())
        self._runtime_perf_window_sim_s = 0.0
        self._runtime_perf_snapshot = {}
        self._manual_telemetry_last_wall_s = 0.0
        self._reset_force_filter_state()
        self._reset_direct_open_loop_state()

    def _reset_runtime_perf_window(self):
        """Reset rolling runtime performance accumulators and throughput anchors."""

        self._runtime_perf_loop_count = 0
        self._runtime_perf_loop_time_s = 0.0
        self._runtime_perf_stage_time_s = {}
        self._runtime_perf_window_wall_s = float(time.perf_counter())
        self._runtime_perf_window_sim_s = float(self.sys_time)
        self._runtime_perf_snapshot = {}

        self._opt_tp_prev_wall_s = None
        self._opt_tp_prev_sim_s = None
        self._opt_tp_ema_sim_per_wall = None

        self._optimization_pace_anchor_wall_s = None
        self._optimization_pace_anchor_sim_s = None
        self._optimization_pace_scale = None
        self._manual_telemetry_last_wall_s = 0.0

        self._controller_dt_error_ema_abs_s = 0.0
        self._controller_dt_error_max_s = 0.0

    def _reset_controller_step_scheduler(self):
        """Reset fractional controller-step scheduler state."""

        self._controller_batch_step_accum = 0.0
        self._controller_schedule_signature = None

    def _reset_force_filter_state(self):
        self._smart_force_filtered = 0.0
        self._smart_force_velocity = 0.0
        self._smart_force_acceleration = 0.0
        self._smart_force_filter_initialized = False
        self._smart_force_filter_method_active = ""

    def _reset_direct_open_loop_state(self):
        self._direct_open_loop_output = 0.0
        self._direct_open_loop_target_met = False
        self._direct_open_loop_feedback_force = 0.0
        self._effective_force_output_limit_value = 0.0

    def _record_runtime_perf(self, stage_times, loop_dt_s):
        """Aggregate per-loop timing and periodically publish a compact snapshot."""

        loop_dt = float(max(0.0, loop_dt_s))
        self._runtime_perf_loop_count += 1
        self._runtime_perf_loop_time_s += loop_dt

        for stage_name, stage_dt in dict(stage_times or {}).items():
            key = str(stage_name)
            if not key:
                continue
            acc = float(self._runtime_perf_stage_time_s.get(key, 0.0))
            self._runtime_perf_stage_time_s[key] = acc + float(max(0.0, stage_dt))

        now_wall = float(time.perf_counter())
        wall_elapsed_s = float(max(1e-9, now_wall - float(self._runtime_perf_window_wall_s)))
        if self._runtime_perf_loop_count < int(self._runtime_perf_window_loops) and wall_elapsed_s < ui_defaults.RUNTIME_PERF_WINDOW_WALL_TIMEOUT_S:
            return

        loop_count_f = float(max(1, self._runtime_perf_loop_count))
        total_loop_s = float(max(1e-9, self._runtime_perf_loop_time_s))
        sim_elapsed_s = float(max(0.0, float(self.sys_time) - float(self._runtime_perf_window_sim_s)))

        with self.state.lock:
            runtime_queue = getattr(self.state, "runtime_sample_queue", None)
            queue_backlog = int(len(runtime_queue)) if runtime_queue is not None else 0
            sample_drop_count = int(getattr(self.state, "runtime_sample_drop_count", 0))

        stage_avg_ms = {
            key: float((1000.0 * float(val)) / loop_count_f)
            for key, val in sorted(self._runtime_perf_stage_time_s.items())
        }
        stage_share_pct = {
            key: float((100.0 * float(val)) / total_loop_s)
            for key, val in sorted(self._runtime_perf_stage_time_s.items())
        }
        sim_per_wall = float(sim_elapsed_s / wall_elapsed_s)
        wall_per_sim = float((wall_elapsed_s / sim_elapsed_s) if sim_elapsed_s > 1e-9 else 0.0)

        sleep_stage_s = float(max(0.0, self._runtime_perf_stage_time_s.get("sleep", 0.0)))
        pace_stage_s = float(max(0.0, self._runtime_perf_stage_time_s.get("optimization_pace", 0.0)))
        idle_stage_s = float(sleep_stage_s + pace_stage_s)
        non_sleep_stage_s = float(max(0.0, total_loop_s - idle_stage_s))
        compute_utilization_pct = float((100.0 * non_sleep_stage_s) / wall_elapsed_s)
        sleep_share_pct = float((100.0 * idle_stage_s) / total_loop_s)
        stage_accounted_pct = float(sum(float(v) for v in stage_share_pct.values()))

        top_stage_name = "-"
        top_stage_share_pct = 0.0
        if stage_share_pct:
            top_stage_name, top_stage_share_pct = max(stage_share_pct.items(), key=lambda item: float(item[1]))
            top_stage_name = str(top_stage_name)
            top_stage_share_pct = float(max(0.0, float(top_stage_share_pct)))

        self._runtime_perf_snapshot = {
            "window_wall_s": float(wall_elapsed_s),
            "window_loops": int(self._runtime_perf_loop_count),
            "loop_rate_hz": float(loop_count_f / wall_elapsed_s),
            "avg_loop_ms": float((1000.0 * total_loop_s) / loop_count_f),
            "sim_seconds_per_wall_second": float(sim_per_wall),
            "wall_seconds_per_sim_second": float(wall_per_sim),
            "realtime_factor": float(sim_per_wall),
            "compute_utilization_pct": float(compute_utilization_pct),
            "sleep_share_pct": float(sleep_share_pct),
            "stage_accounted_pct": float(stage_accounted_pct),
            "top_stage": str(top_stage_name),
            "top_stage_share_pct": float(top_stage_share_pct),
            "stage_avg_ms": stage_avg_ms,
            "stage_share_pct": stage_share_pct,
            "sample_queue_backlog": int(queue_backlog),
            "sample_queue_drop_count": int(sample_drop_count),
        }

        self._runtime_perf_loop_count = 0
        self._runtime_perf_loop_time_s = 0.0
        self._runtime_perf_stage_time_s = {}
        self._runtime_perf_window_wall_s = now_wall
        self._runtime_perf_window_sim_s = float(self.sys_time)

    def _sync_scenario_runtime_state(self, loop_state):
        self._sync_scenario_if_needed(loop_state["scenario_id"], loop_state["xml_rel_path"])

    @staticmethod
    def _optimization_diagnostics_enabled(speed_scale: float) -> bool:
        """Keep full diagnostics at low speed, reduce overhead at high speed."""

        return max(1.0, speed_scale) <= ui_defaults.OPTIMIZATION_DIAGNOSTICS_GATE_MAX_SCALE

    def _control_snapshot(self, control_cfg):
        with self.state.lock:
            target = float(getattr(self.state, "target_force", control_cfg.get("target_force", 0.0)))
        control_mode = str(control_cfg.get("control_mode", ui_defaults.DEFAULT_CONTROL_MODE) or ui_defaults.DEFAULT_CONTROL_MODE)
        xml_control_values = dict(control_cfg.get("xml_control_values", {}) or {})
        controller_override_active = control_mode in ui_defaults.CONTROL_MODES
        return target, control_mode, xml_control_values, controller_override_active

    def _collect_force_observation_bundle(self):
        with self.state.lock:
            optimization_running = bool(getattr(self.state, "optimization_running", False))
            speed_scale = float(getattr(self.state, "optimization_speed_scale", ui_defaults.DEFAULT_OPTIMIZATION_RUNTIME_SPEED_SCALE))

        use_fast = (
            optimization_running
            and self.env is not None
            and getattr(self.env, "_all_sensors_ideal", lambda: False)()
        )
        if use_fast:
            obs = self.env._get_observations_fast()
        else:
            obs = self.env._get_observations() if (self.env is not None) else {}
        include_diagnostics = (not optimization_running) or self._optimization_diagnostics_enabled(speed_scale)
        (
            smart_force,
            raw_smart_force,
            peak_force,
            tactile_adc_map,
            tactile_force_map,
            raw_ideal_force,
            tactile_ideal_force_map,
            sensor_signal_summaries,
            force_location_est_xy,
            force_location_ideal_xy,
            force_location_radius,
            force_location_geom_radius,
            force_location_geom_length,
            force_location_complex_channels,
        ) = self._compute_force_observation(obs, include_diagnostics=include_diagnostics)

        if self._post_reset_warmup_remaining > 0:
            self._post_reset_warmup_remaining -= 1
            for channel in list(tactile_adc_map.keys()):
                tactile_adc_map[channel] = self._adc_zero_baseline(channel, fallback_adc=tactile_adc_map[channel])
            smart_force = 0.0
            raw_smart_force = 0.0
            raw_ideal_force = 0.0
            peak_force = 0.0
            tactile_force_map = {k: 0.0 for k in tactile_force_map.keys()}
            tactile_ideal_force_map = {k: 0.0 for k in tactile_ideal_force_map.keys()}
            sensor_signal_summaries = {}

        self._latest_tactile_force_map = dict(tactile_force_map)
        return (
            obs,
            smart_force,
            raw_smart_force,
            peak_force,
            tactile_adc_map,
            tactile_force_map,
            raw_ideal_force,
            tactile_ideal_force_map,
            sensor_signal_summaries,
            force_location_est_xy,
            force_location_ideal_xy,
            force_location_radius,
            force_location_geom_radius,
            force_location_geom_length,
            force_location_complex_channels,
        )

    def _build_action_and_offsets(
        self,
        control_cfg,
        control_mode,
        xml_control_values,
        controller_override_active,
        grip_cmd,
    ):
        action = self.scenario_player.sample(self.sys_time)

        if controller_override_active:
            self._neutralize_force_mode_gripper_action(action, control_mode)
        self._apply_lift_command(action, control_cfg)

        if controller_override_active:
            self._apply_position_mode_xml_controls(action, control_mode, xml_control_values)
            joint_offsets = self._apply_gripper_topology_control(action, control_mode, grip_cmd, control_cfg)
        else:
            joint_offsets = {}

        return grip_cmd, action, self._named_joint_offsets(joint_offsets)

    def _publish_controller_measurement(self, smart_force, ideal_force):
        with self._controller_data_lock:
            self._controller_measurement = {
                "smart_force": float(smart_force),
                "ideal_force": float(ideal_force),
            }

    def _controller_snapshot(self):
        with self._controller_data_lock:
            return float(self._controller_latest_cmd), dict(self._controller_latest_cfg)

    def _optimization_speed_scale(self):
        with self.state.lock:
            raw_scale = float(getattr(self.state, "optimization_speed_scale", ui_defaults.DEFAULT_OPTIMIZATION_RUNTIME_SPEED_SCALE))
        return float(np.clip(raw_scale, ui_defaults.OPTIMIZATION_RUNTIME_SPEED_SCALE_MIN, ui_defaults.OPTIMIZATION_RUNTIME_SPEED_SCALE_MAX))

    def _optimization_fidelity_profile(self):
        """Return active optimization runtime fidelity profile token."""

        with self.state.lock:
            raw_profile = str(
                getattr(
                    self.state,
                    "optimization_fidelity_profile",
                    getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FIDELITY_PROFILE", "faithful"),
                )
                or getattr(ui_defaults, "DEFAULT_OPTIMIZATION_FIDELITY_PROFILE", "faithful")
            )
        return str(ui_defaults.canonical_optimization_fidelity_profile(raw_profile))

    def _effective_fidelity_profile(self):
        """Auto-select optimization profile when optimization is running."""

        with self.state.lock:
            optimization_running = bool(getattr(self.state, "optimization_running", False))
        if optimization_running:
            user_profile = str(self._optimization_fidelity_profile())
            if user_profile == "optimization":
                return "optimization"
            return user_profile
        return str(self._optimization_fidelity_profile())

    def _sync_fidelity_flags(self, fidelity_profile):
        """Update noise mode and debug dict flags from active fidelity profile."""

        profile = str(fidelity_profile or "faithful")
        if profile == "optimization":
            self._noise_mode = "lite"
            with self.state.lock:
                optimization_running = bool(getattr(self.state, "optimization_running", False))
            self._build_debug_dict = not optimization_running
        else:
            self._noise_mode = "full"
            self._build_debug_dict = True

    def _reset_optimization_fidelity(self):
        """Restore standard fidelity settings after optimization."""

        self._noise_mode = "full"
        self._build_debug_dict = True

    def _fast_forward_warmup(self, warmup_sim_s):
        """Run physics without controller or metrics for warmup settling.

        Explicitly zeros the control array and re-initializes kinematics before
        stepping to avoid instabilities from stale ctrl values or uninitialized
        constraint states. Uses substep-level stepping with periodic forward
        passes to keep the contact solver stable.
        """

        import mujoco as _mj
        nsteps = int(max(0, round(float(warmup_sim_s) / max(1e-9, float(self.sim_dt)))))
        if nsteps <= 0 or self.env is None:
            return

        # Ensure ctrl array is zeroed before warmup stepping (defensive against
        # race conditions or MuJoCo model-specific initialization quirks).
        self.env.data.ctrl[:] = 0.0

        # Re-run forward kinematics to initialize constraint state cleanly.
        _mj.mj_forward(self.env.model, self.env.data)

        # Step in batches with periodic forward passes to keep contacts stable.
        batch_size = min(10, max(1, nsteps))
        steps_done = 0
        while steps_done < nsteps:
            batch = min(batch_size, nsteps - steps_done)
            for _ in range(batch):
                _mj.mj_step(self.env.model, self.env.data)
            steps_done += batch
            # Periodic forward pass to refresh constraint Jacobians.
            if steps_done < nsteps:
                _mj.mj_forward(self.env.model, self.env.data)

        _mj.mj_forward(self.env.model, self.env.data)
        self.sys_time = float(self.env.data.time)

    def _use_fast_forward_warmup(self):
        """Return True when fast-forward warmup should replace counter-based warmup."""

        profile = str(self._effective_fidelity_profile())
        return profile == "optimization" and self.env is not None

    @staticmethod
    def _runtime_loop_sleep_s(speed_scale: float) -> float:
        """Compute runtime loop sleep while preserving high speed-scale response."""

        scale = max(1e-6, speed_scale)
        return max(ui_defaults.RUNTIME_LOOP_SLEEP_FLOOR_S, ui_defaults.RUNTIME_LOOP_SLEEP_BASE_S / scale)

    @classmethod
    def _runtime_loop_idle_sleep_s(cls, speed_scale, optimization_running, headless_no_render=False):
        """Return optional idle sleep for the runtime loop.

        Headless workers skip all sleep for maximum throughput.  In both
        manual and optimization modes, a small pacing sleep is applied when
        speed_scale > 1 to keep throughput bounded and deterministic.
        """

        if headless_no_render:
            return 0.0
        if speed_scale <= 1.0:
            return 0.0
        return float(cls._runtime_loop_sleep_s(speed_scale))

    def _should_capture_frame(self):
        """Gate render cadence during optimization so simulation can run faster.

        When optimization is running and ``optimization_capture_frames`` is
        False (the default), frame capture is skipped entirely — avoiding both
        ``mjr_render`` and ``mjr_readPixels``.  Setting
        ``optimization_capture_frames = True`` on SharedState re-enables
        capture with the existing rate-limit / decouple logic for debugging.
        """

        with self.state.lock:
            headless_no_render = bool(getattr(self.state, "headless_no_render", False))
            live_preview_enabled = bool(getattr(self.state, "live_preview_enabled", True))
            optimization_running = bool(getattr(self.state, "optimization_running", False))
            optimization_capture_frames = bool(
                getattr(self.state, "optimization_capture_frames", False)
            )
            render_decouple = bool(
                getattr(
                    self.state,
                    "optimization_render_decouple",
                    getattr(ui_defaults, "DEFAULT_OPTIMIZATION_RENDER_DECOUPLE", True),
                )
            )
            render_max_fps = float(
                getattr(
                    self.state,
                    "optimization_render_max_fps",
                    getattr(ui_defaults, "DEFAULT_OPTIMIZATION_RENDER_MAX_FPS", 20.0),
                )
            )
            camera_render_max_fps = float(
                getattr(self.state, "camera_render_max_fps", getattr(ui_defaults, "DEFAULT_CAMERA_RENDER_MAX_FPS", 30.0))
            )

        if headless_no_render or not live_preview_enabled:
            return False

        # In optimization mode, skip frame capture entirely unless the debug
        # override flag ``optimization_capture_frames`` is explicitly set.
        if optimization_running and not optimization_capture_frames:
            return False

        if (not optimization_running) or (not render_decouple):
            cam_fps = float(
                np.clip(
                    camera_render_max_fps,
                    float(getattr(ui_defaults, "CAMERA_RENDER_MAX_FPS_MIN", 1.0)),
                    float(getattr(ui_defaults, "CAMERA_RENDER_MAX_FPS_MAX", 120.0)),
                )
            )
            now_cam = float(time.perf_counter())
            min_cam_period_s = float(1.0 / max(1e-9, cam_fps))
            if (now_cam - float(self._optimization_last_render_wall_s)) < min_cam_period_s:
                return False
            self._optimization_last_render_wall_s = now_cam
            return True

        max_fps = float(
            np.clip(
                render_max_fps,
                float(getattr(ui_defaults, "OPTIMIZATION_RENDER_MAX_FPS_MIN", 1.0)),
                float(getattr(ui_defaults, "OPTIMIZATION_RENDER_MAX_FPS_MAX", 120.0)),
            )
        )
        now = float(time.perf_counter())
        min_render_period_s = float(1.0 / max(1e-9, max_fps))
        if (now - float(self._optimization_last_render_wall_s)) < min_render_period_s:
            return False

        self._optimization_last_render_wall_s = now
        return True

    @staticmethod
    def _optimization_publish_stride(speed_scale: float) -> int:
        """Return debug publish stride to avoid high-scale telemetry bottlenecks."""

        scale = max(1.0, speed_scale)
        return int(max(1, round(scale / ui_defaults.OPTIMIZATION_PUBLISH_STRIDE_DIVISOR)))

    @staticmethod
    def _manual_telemetry_publish_hz():
        """Return manual-mode telemetry publish cadence in wall-clock Hz."""

        hz = float(getattr(ui_defaults, "MANUAL_TELEMETRY_PUBLISH_HZ", 60.0))
        return float(np.clip(hz, 5.0, 240.0))

    def _manual_telemetry_publish_due(self, now_wall_s):
        """Gate manual-mode telemetry publishes to a stable wall-clock cadence."""

        now = float(now_wall_s)
        period_s = float(1.0 / max(1e-9, self._manual_telemetry_publish_hz()))
        last = float(getattr(self, "_manual_telemetry_last_wall_s", 0.0) or 0.0)

        if last <= 0.0:
            self._manual_telemetry_last_wall_s = now
            return True

        elapsed_s = float(max(0.0, now - last))
        if elapsed_s < period_s:
            return False

        periods = int(max(1, np.floor(elapsed_s / period_s)))
        anchor = float(last + (float(periods) * period_s))
        if (now - anchor) > (4.0 * period_s):
            anchor = now
        self._manual_telemetry_last_wall_s = anchor
        return True

    def _controller_period_s(self):
        rate_hz = float(max(1e-3, float(getattr(self, "controller_rate_hz", ui_defaults.DEFAULT_CONTROLLER_SAMPLING_RATE_HZ))))
        return float(1.0 / rate_hz)

    def _refresh_control_batch_steps(self, fidelity_profile=None):
        """Refresh nominal MuJoCo control batch from controller period."""

        period_s = float(self._controller_period_s())

        profile = str(
            ui_defaults.canonical_optimization_fidelity_profile(
                fidelity_profile if fidelity_profile is not None else self._optimization_fidelity_profile()
            )
        )

        effective_period_s = float(max(1e-6, period_s))
        target_steps = float(max(1.0, effective_period_s / max(1e-9, float(self.sim_dt))))
        steps = int(max(1, round(target_steps)))
        batch_dt = float(steps) * float(self.sim_dt)

        self.control_steps = int(steps)
        self.control_rate = float(1.0 / max(1e-9, batch_dt))
        # Keep nominal noise timing anchored to base controller period.
        self._sensor_noise_nominal_dt_s = float(max(1e-6, period_s))
        self._controller_update_stride_current = 1
        self._controller_fidelity_profile_current = str(profile)
        return int(self.control_steps)

    def _next_control_batch_timing(self):
        """Return deterministic next MuJoCo batch timing aligned to control period."""

        period_s = float(self._controller_period_s())
        profile = str(self._optimization_fidelity_profile())
        target_steps = float(max(1.0, period_s / max(1e-9, float(self.sim_dt))))

        schedule_signature = (
            round(target_steps, 12),
        )
        if schedule_signature != self._controller_schedule_signature:
            self._controller_batch_step_accum = 0.0
            self._controller_schedule_signature = schedule_signature

        self._controller_batch_step_accum += float(target_steps)
        nstep = int(np.floor(self._controller_batch_step_accum + 1e-12))
        if nstep < 1:
            nstep = 1
        self._controller_batch_step_accum -= float(nstep)

        sim_batch_dt = float(nstep) * float(self.sim_dt)
        self.control_steps = int(nstep)
        self.control_rate = float(1.0 / max(1e-9, sim_batch_dt))
        self._sensor_noise_nominal_dt_s = float(max(1e-6, period_s))
        self._controller_update_stride_current = 1
        self._controller_fidelity_profile_current = str(profile)

        return int(nstep), float(sim_batch_dt)

    @staticmethod
    def _optimization_pacing_sleep_s(speed_scale: float, sim_elapsed_s: float, wall_elapsed_s: float) -> float:
        """Return extra wall sleep needed to track a requested sim/wall ratio."""

        scale = max(1e-6, speed_scale)
        desired_wall = max(0.0, sim_elapsed_s) / scale
        return max(0.0, desired_wall - max(0.0, wall_elapsed_s))

    def _optimization_runtime_pacing_sleep_s(self, speed_scale):
        with self.state.lock:
            headless_no_render = bool(getattr(self.state, "headless_no_render", False))
        if headless_no_render:
            self._optimization_pace_anchor_wall_s = None
            self._optimization_pace_anchor_sim_s = None
            self._optimization_pace_scale = None
            return 0.0

        scale = float(max(1e-6, float(speed_scale)))
        now_wall = float(time.perf_counter())
        now_sim = float(self.sys_time)

        # If measured throughput is already below requested speed, skip pacing
        # and re-anchor to prevent stale early-window overshoot from throttling.
        runtime_perf = dict(getattr(self, "_runtime_perf_snapshot", {}) or {})
        try:
            measured_sim_rate = float(runtime_perf.get("sim_seconds_per_wall_second", 0.0) or 0.0)
        except (TypeError, ValueError):
            measured_sim_rate = 0.0
        if measured_sim_rate > 0.0 and measured_sim_rate < (0.98 * scale):
            self._optimization_pace_anchor_wall_s = now_wall
            self._optimization_pace_anchor_sim_s = now_sim
            self._optimization_pace_scale = scale
            return 0.0

        anchor_wall = self._optimization_pace_anchor_wall_s
        anchor_sim = self._optimization_pace_anchor_sim_s
        pace_scale = self._optimization_pace_scale
        scale_changed = pace_scale is None or abs(float(scale) - float(pace_scale)) > 1e-9
        if anchor_wall is None or anchor_sim is None or now_sim < float(anchor_sim) - 1e-9 or scale_changed:
            self._optimization_pace_anchor_wall_s = now_wall
            self._optimization_pace_anchor_sim_s = now_sim
            self._optimization_pace_scale = scale
            return 0.0

        sim_elapsed = float(max(0.0, now_sim - float(anchor_sim)))
        wall_elapsed = float(max(0.0, now_wall - float(anchor_wall)))
        return float(self._optimization_pacing_sleep_s(scale, sim_elapsed, wall_elapsed))

    def _apply_optimization_runtime_pacing(self, speed_scale):
        """Sleep just enough to keep optimization runtime close to requested scale.

        Headless workers skip pacing entirely for maximum throughput.
        """

        with self.state.lock:
            headless_no_render = bool(getattr(self.state, "headless_no_render", False))
        if headless_no_render:
            return 0.0

        sleep_s = self._optimization_runtime_pacing_sleep_s(speed_scale)
        sleep_s = min(ui_defaults.OPTIMIZATION_PACING_SLEEP_CAP_S, max(0.0, sleep_s))
        if sleep_s > 1e-6:
            time.sleep(sleep_s)
        return sleep_s

    def _advance_controller_with_sim_time(
        self,
        smart_force: float,
        ideal_force: float,
        sim_dt: float,
    ) -> None:
        """Advance control exactly once using the current simulation-time batch dt."""

        controller_dt = float(max(1e-6, float(sim_dt)))
        period_s = float(self._controller_period_s())

        control_cfg = self.sync_controller_params()
        fidelity_profile = str(self._optimization_fidelity_profile())
        effective_period_s = float(max(1e-6, period_s))

        self._controller_update_stride_current = 1
        self._controller_last_dt_s = float(controller_dt)
        self._controller_fidelity_profile_current = str(fidelity_profile)

        dt_abs_error_s = float(abs(controller_dt - effective_period_s))
        dt_error_pct = float((100.0 * dt_abs_error_s) / max(1e-9, effective_period_s))
        self._controller_dt_abs_error_s = dt_abs_error_s
        self._controller_dt_error_pct = dt_error_pct
        self._controller_dt_error_ema_abs_s = float(
            (0.90 * float(self._controller_dt_error_ema_abs_s)) + (0.10 * dt_abs_error_s)
        )
        self._controller_dt_error_max_s = float(max(float(self._controller_dt_error_max_s), dt_abs_error_s))

        with self._controller_lock:
            if self.ctrl is None:
                grip_cmd = 0.0
            else:
                grip_cmd = self._compute_gripper_commands(
                    control_cfg,
                    measured_force=float(smart_force),
                    ideal_force=float(ideal_force),
                    controller_dt=controller_dt,
                )

        control_cfg_with_timing = dict(control_cfg)
        control_cfg_with_timing["controller_dt_s"] = float(controller_dt)
        control_cfg_with_timing["controller_period_s"] = float(period_s)
        control_cfg_with_timing["controller_update_stride"] = 1
        control_cfg_with_timing["controller_effective_period_s"] = float(effective_period_s)
        control_cfg_with_timing["controller_effective_rate_hz"] = float(1.0 / max(1e-9, effective_period_s))
        control_cfg_with_timing["controller_dt_abs_error_s"] = float(dt_abs_error_s)
        control_cfg_with_timing["controller_dt_error_pct"] = float(dt_error_pct)
        control_cfg_with_timing["optimization_fidelity_profile"] = str(fidelity_profile)

        with self._controller_data_lock:
            self._controller_latest_cmd = float(grip_cmd)
            self._controller_latest_cfg = control_cfg_with_timing

    def _step_env_action(self, action, nstep=None):
        if self.env is None:
            return

        if nstep is None:
            nstep = int(self.control_steps)
        nstep = int(max(1, int(nstep)))
        step_physics = getattr(self.env, "step_physics", None)
        if callable(step_physics):
            step_physics(action=action, nstep=nstep)
            self.sys_time += float(nstep) * float(self.sim_dt)
            return

        for _ in range(nstep):
            self.env.step(action)
            self.sys_time += self.sim_dt

    def _optimization_sim_batches(self):
        scale = float(self._optimization_speed_scale())
        if scale <= 1.0:
            self._optimization_step_credit = 0.0
            return 1

        self._optimization_step_credit += scale
        batches = int(self._optimization_step_credit)
        if batches < 1:
            batches = 1
        batches = min(batches, int(ui_defaults.OPTIMIZATION_SIM_BATCHES_MAX_PER_TICK))
        self._optimization_step_credit -= float(batches)
        return batches

    def _maybe_pause_after_scenario(self, target, smart_force, peak_force):
        scenario_t_max = self._scenario_max_time()
        if not self._scenario_should_pause(
            scenario_t_max=scenario_t_max,
            target=target,
            smart_force=smart_force,
            peak_force=peak_force,
        ):
            return False

        with self.state.lock:
            self.state.mode = "pause"
            self.state.optimization_preview_done = False
        self.capture_frame()
        return True

    def request_stop(self) -> None:
        """Signal the physics loop to exit at its next iteration boundary."""
        self._stop_event.set()

    def run(self):
        """Run the perpetual physics/control/render loop.

        Loop order per tick:
        1) Handle reset/controller changes and pause mode.
        2) Sample observations and compute force estimates.
        3) Build action from scenario + controller/topology overrides.
        4) Step simulation for `control_steps`, render a frame, publish traces.
        5) Auto-pause when scripted scenarios complete and settle.
        """
        self._wait_for_xml_selection()
            
        self.init_env()
        self.init_controllers()
        self._reset_controller_step_scheduler()
        self._reset_runtime_perf_window()
        
        with self.state.lock:
            last_ctrl_type = self.state.controller_type
            
        while not self._stop_event.is_set():
            loop_t0 = time.perf_counter()
            stage_times = {}

            t_stage = time.perf_counter()
            loop_state = self._loop_state_snapshot()
            stage_times["state_snapshot"] = stage_times.get("state_snapshot", 0.0) + (time.perf_counter() - t_stage)
            mode = loop_state["mode"]
            reset_flag = loop_state["reset_flag"]
            curr_ctrl = loop_state["controller_type"]

            t_stage = time.perf_counter()
            mode = self._apply_pending_reset(mode, reset_flag)
            stage_times["reset_apply"] = stage_times.get("reset_apply", 0.0) + (time.perf_counter() - t_stage)

            t_stage = time.perf_counter()
            last_ctrl_type = self._maybe_refresh_controller(curr_ctrl, last_ctrl_type)
            stage_times["controller_refresh"] = stage_times.get("controller_refresh", 0.0) + (time.perf_counter() - t_stage)

            if mode == "pause":
                t_stage = time.perf_counter()
                self._refresh_paused_frame_if_needed()
                stage_times["pause_refresh"] = stage_times.get("pause_refresh", 0.0) + (time.perf_counter() - t_stage)
                self._record_runtime_perf(stage_times, time.perf_counter() - loop_t0)
                continue

            t_stage = time.perf_counter()
            self._sync_scenario_runtime_state(loop_state)
            stage_times["scenario_sync"] = stage_times.get("scenario_sync", 0.0) + (time.perf_counter() - t_stage)

            t_stage = time.perf_counter()
            speed_scale = float(self._optimization_speed_scale())
            if self._prev_speed_scale is not None and abs(speed_scale - self._prev_speed_scale) > 0.01:
                self._reset_runtime_perf_window()
            self._prev_speed_scale = speed_scale
            fidelity_profile = str(self._effective_fidelity_profile())
            self._sync_fidelity_flags(fidelity_profile)
            self._refresh_control_batch_steps(
                fidelity_profile=fidelity_profile,
            )
            sim_batches = self._optimization_sim_batches()
            publish_stride = self._optimization_publish_stride(speed_scale)
            self._optimization_publish_stride_current = int(max(1, publish_stride))
            stage_times["speed_scale"] = stage_times.get("speed_scale", 0.0) + (time.perf_counter() - t_stage)

            obs = {}
            smart_force = 0.0
            raw_smart_force = 0.0
            peak_force = 0.0
            tactile_adc_map = {}
            tactile_force_map = {}
            raw_ideal_force = 0.0
            tactile_ideal_force_map = {}
            sensor_signal_summaries = {}
            force_location_est_xy = (float("nan"), float("nan"))
            force_location_ideal_xy = (float("nan"), float("nan"))
            force_location_radius = 0.0
            force_location_geom_radius = 0.0
            force_location_geom_length = 0.0
            force_location_complex_channels = 0
            joint_offset_named = {}
            target = 0.0
            grip_cmd = 0.0
            control_cfg = {}

            for batch_idx in range(sim_batches):
                t_stage = time.perf_counter()
                self._sync_target_force_from_scenario()
                stage_times["scenario_target_sync"] = stage_times.get("scenario_target_sync", 0.0) + (time.perf_counter() - t_stage)
                nstep, sim_batch_dt = self._next_control_batch_timing()
                self._sensor_noise_sample_dt_s = sim_batch_dt

                t_stage = time.perf_counter()
                (
                    obs,
                    smart_force,
                    raw_smart_force,
                    peak_force,
                    tactile_adc_map,
                    tactile_force_map,
                    raw_ideal_force,
                    tactile_ideal_force_map,
                    sensor_signal_summaries,
                    force_location_est_xy,
                    force_location_ideal_xy,
                    force_location_radius,
                    force_location_geom_radius,
                    force_location_geom_length,
                    force_location_complex_channels,
                ) = self._collect_force_observation_bundle()
                stage_times["observe"] = stage_times.get("observe", 0.0) + (time.perf_counter() - t_stage)

                t_stage = time.perf_counter()
                self._publish_controller_measurement(smart_force=smart_force, ideal_force=raw_ideal_force)
                stage_times["controller_measurement_publish"] = stage_times.get("controller_measurement_publish", 0.0) + (time.perf_counter() - t_stage)

                t_stage = time.perf_counter()
                self._advance_controller_with_sim_time(
                    smart_force=float(smart_force),
                    ideal_force=float(raw_ideal_force),
                    sim_dt=sim_batch_dt,
                )
                stage_times["controller_advance"] = stage_times.get("controller_advance", 0.0) + (time.perf_counter() - t_stage)

                t_stage = time.perf_counter()
                grip_cmd, control_cfg = self._controller_snapshot()
                target, control_mode, xml_control_values, controller_override_active = self._control_snapshot(control_cfg)
                stage_times["controller_snapshot"] = stage_times.get("controller_snapshot", 0.0) + (time.perf_counter() - t_stage)

                t_stage = time.perf_counter()
                _, action, joint_offset_named = self._build_action_and_offsets(
                    control_cfg,
                    control_mode,
                    xml_control_values,
                    controller_override_active,
                    grip_cmd,
                )
                stage_times["action_build"] = stage_times.get("action_build", 0.0) + (time.perf_counter() - t_stage)

                t_stage = time.perf_counter()
                self._step_env_action(action, nstep=nstep)
                stage_times["env_step"] = stage_times.get("env_step", 0.0) + (time.perf_counter() - t_stage)

                with self.state.lock:
                    optimization_running = bool(getattr(self.state, "optimization_running", False))
                    headless_no_render = bool(getattr(self.state, "headless_no_render", False))

                # Event-driven fitness accumulation for optimization evaluation.
                accumulator, eval_reached = self.state.check_eval_target(self.sys_time)
                if accumulator is not None:
                    accumulator.record_step(
                        measured_force=smart_force,
                        target_force=target,
                        controller_output=grip_cmd,
                        ideal_force=raw_ideal_force,
                        controller_compute_ms=stage_times.get("controller_advance", 0.0) * 1000.0,
                        elapsed_sim_time=self.sys_time - (self.state._eval_sim_start or self.sys_time),
                    )
                    if eval_reached:
                        done_event = self.state._eval_done_event
                        if done_event is not None:
                            done_event.set()

                if optimization_running:
                    should_publish = (batch_idx % publish_stride) == 0 or batch_idx == (sim_batches - 1)
                else:
                    should_publish = self._manual_telemetry_publish_due(time.perf_counter())
                if should_publish:
                    t_stage = time.perf_counter()
                    self._append_plot_and_debug(
                        obs=obs,
                        target=target,
                        smart_force=smart_force,
                        raw_smart_force=raw_smart_force,
                        raw_ideal_force=raw_ideal_force,
                        raw_peak_force=peak_force,
                        grip_cmd=grip_cmd,
                        control_cfg=control_cfg,
                        joint_offset_named=joint_offset_named,
                        tactile_adc_map=tactile_adc_map,
                        tactile_force_map=tactile_force_map,
                        tactile_ideal_force_map=tactile_ideal_force_map,
                        sensor_signal_summaries=sensor_signal_summaries,
                        force_location_est_xy=force_location_est_xy,
                        force_location_ideal_xy=force_location_ideal_xy,
                        force_location_radius=force_location_radius,
                        force_location_geom_radius=force_location_geom_radius,
                        force_location_geom_length=force_location_geom_length,
                        force_location_complex_channels=force_location_complex_channels,
                        headless_optimization=bool(optimization_running and headless_no_render),
                    )
                    stage_times["telemetry_publish"] = stage_times.get("telemetry_publish", 0.0) + (time.perf_counter() - t_stage)
                
            if self._should_capture_frame():
                t_stage = time.perf_counter()
                self.capture_frame()
                stage_times["render"] = stage_times.get("render", 0.0) + (time.perf_counter() - t_stage)

            t_stage = time.perf_counter()
            if self._maybe_pause_after_scenario(target=target, smart_force=smart_force, peak_force=peak_force):
                stage_times["scenario_pause_check"] = stage_times.get("scenario_pause_check", 0.0) + (time.perf_counter() - t_stage)
                self._record_runtime_perf(stage_times, time.perf_counter() - loop_t0)
                continue
            stage_times["scenario_pause_check"] = stage_times.get("scenario_pause_check", 0.0) + (time.perf_counter() - t_stage)

            t_stage = time.perf_counter()
            with self.state.lock:
                optimization_running = bool(getattr(self.state, "optimization_running", False))
                headless_no_render = bool(getattr(self.state, "headless_no_render", False))
            speed_scale = float(self._optimization_speed_scale())
            idle_sleep_s = float(self._runtime_loop_idle_sleep_s(speed_scale, optimization_running, headless_no_render=headless_no_render))
            if idle_sleep_s > 1e-6:
                time.sleep(idle_sleep_s)
            stage_times["sleep"] = stage_times.get("sleep", 0.0) + (time.perf_counter() - t_stage)

            t_stage = time.perf_counter()
            self._apply_optimization_runtime_pacing(speed_scale)
            stage_times["optimization_pace"] = stage_times.get("optimization_pace", 0.0) + (time.perf_counter() - t_stage)

            self._record_runtime_perf(stage_times, time.perf_counter() - loop_t0)
