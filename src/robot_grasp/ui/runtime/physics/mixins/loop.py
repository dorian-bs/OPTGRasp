"""Main physics-loop helpers for rendering, scenario sync, and telemetry.

Role in runtime architecture:
    Provides reusable loop-stage helpers used by the physics thread to keep
    simulation, controller cadence, scenario state, and debug output aligned.
Key collaborators:
    - `robot_grasp.ui.runtime.shared.defaults`
    - `robot_grasp.robotics.sensing.utils.obs_scalar`
    - `robot_grasp.robotics.sensing.utils.torque_scalar`
Invariants and safety constraints:
    - Preserve deterministic scenario synchronization and pause boundaries.
    - Keep frame publishing and SharedState interactions lock-safe.
"""

import math
import time

import numpy as np
import mujoco
from robot_grasp.robotics.sensing.utils import obs_scalar, torque_scalar
import robot_grasp.ui.runtime.shared.defaults as ui_defaults


class PhysicsThreadLoopMixin:
    """Provide rendering, scenario synchronization, and telemetry helpers for the runtime loop."""

    @staticmethod
    def _safe_ratio(numer, denom, default=0.0):
        try:
            denom_f = float(denom)
        except (TypeError, ValueError):
            return float(default)
        if abs(denom_f) <= 1e-9:
            return float(default)
        try:
            numer_f = float(numer)
        except (TypeError, ValueError):
            return float(default)
        return float(numer_f / denom_f)

    @classmethod
    def _runtime_derived_metrics(
        cls,
        optimization_speed_scale,
        effective_sim_rate,
        controller_sampling_rate_hz,
        controller_stride,
        controller_last_dt_s,
        mujoco_sim_dt_s,
        mujoco_control_steps_per_batch,
        runtime_perf_snapshot,
    ):
        requested_sim_rate = float(max(0.0, float(optimization_speed_scale)))
        effective_sim_rate = float(max(0.0, float(effective_sim_rate)))

        speed_efficiency_ratio = float(cls._safe_ratio(effective_sim_rate, requested_sim_rate, default=0.0))
        speed_efficiency_pct = float(100.0 * speed_efficiency_ratio)
        wall_seconds_per_sim_second = float(cls._safe_ratio(1.0, effective_sim_rate, default=0.0))

        controller_sampling_rate_hz = float(max(1e-6, float(controller_sampling_rate_hz)))
        controller_stride = int(max(1, int(controller_stride)))
        controller_requested_period_s = float(1.0 / controller_sampling_rate_hz)
        controller_effective_period_s = float(controller_requested_period_s * float(controller_stride))
        controller_effective_rate_hz = float(1.0 / max(1e-9, controller_effective_period_s))
        controller_effective_rate_ratio = float(
            cls._safe_ratio(controller_effective_rate_hz, controller_sampling_rate_hz, default=0.0)
        )
        controller_update_lag_ratio = float(
            cls._safe_ratio(controller_last_dt_s, controller_effective_period_s, default=0.0)
        )
        controller_dt_abs_error_s = float(abs(float(controller_last_dt_s) - float(controller_effective_period_s)))
        controller_period_error_pct = float(
            100.0 * cls._safe_ratio(controller_dt_abs_error_s, controller_effective_period_s, default=0.0)
        )
        controller_period_quality_pct = float(max(0.0, 100.0 - min(100.0, controller_period_error_pct)))
        controller_updates_per_wall_second_est = float(controller_effective_rate_hz * effective_sim_rate)

        mujoco_sim_dt_s = float(max(1e-9, float(mujoco_sim_dt_s)))
        mujoco_control_steps_per_batch = int(max(1, int(mujoco_control_steps_per_batch)))
        mujoco_batch_dt_s = float(mujoco_sim_dt_s * float(mujoco_control_steps_per_batch))
        mujoco_batches_per_wall_second_est = float(
            cls._safe_ratio(effective_sim_rate, mujoco_batch_dt_s, default=0.0)
        )
        mujoco_substeps_per_wall_second_est = float(
            mujoco_batches_per_wall_second_est * float(mujoco_control_steps_per_batch)
        )

        runtime_perf_snapshot = dict(runtime_perf_snapshot or {})
        loop_rate_hz = float(runtime_perf_snapshot.get("loop_rate_hz", 0.0) or 0.0)
        avg_loop_ms = float(runtime_perf_snapshot.get("avg_loop_ms", 0.0) or 0.0)
        compute_utilization_pct = float(runtime_perf_snapshot.get("compute_utilization_pct", 0.0) or 0.0)
        sleep_share_pct = float(runtime_perf_snapshot.get("sleep_share_pct", 0.0) or 0.0)

        top_stage = "-"
        top_stage_share_pct = 0.0
        stage_share_map = dict(runtime_perf_snapshot.get("stage_share_pct", {}) or {})
        if stage_share_map:
            best_name = None
            best_share = float("-inf")
            for name, share in stage_share_map.items():
                try:
                    share_f = float(share)
                except (TypeError, ValueError):
                    continue
                if share_f > best_share:
                    best_share = share_f
                    best_name = str(name)
            if best_name is not None:
                top_stage = best_name
                top_stage_share_pct = float(max(0.0, best_share))

        return {
            "runtime_requested_sim_seconds_per_wall_second": float(requested_sim_rate),
            "runtime_effective_sim_seconds_per_wall_second": float(effective_sim_rate),
            "runtime_effective_wall_seconds_per_sim_second": float(wall_seconds_per_sim_second),
            "runtime_speed_efficiency_ratio": float(speed_efficiency_ratio),
            "runtime_speed_efficiency_pct": float(speed_efficiency_pct),
            "controller_requested_period_s": float(controller_requested_period_s),
            "controller_effective_period_s": float(controller_effective_period_s),
            "controller_effective_rate_hz": float(controller_effective_rate_hz),
            "controller_effective_rate_ratio": float(controller_effective_rate_ratio),
            "controller_update_lag_ratio": float(controller_update_lag_ratio),
            "controller_dt_abs_error_s": float(controller_dt_abs_error_s),
            "controller_period_error_pct": float(controller_period_error_pct),
            "controller_period_quality_pct": float(controller_period_quality_pct),
            "controller_updates_per_wall_second_est": float(controller_updates_per_wall_second_est),
            "mujoco_batches_per_wall_second_est": float(mujoco_batches_per_wall_second_est),
            "mujoco_substeps_per_wall_second_est": float(mujoco_substeps_per_wall_second_est),
            "runtime_perf_loop_rate_hz": float(loop_rate_hz),
            "runtime_perf_avg_loop_ms": float(avg_loop_ms),
            "runtime_perf_compute_utilization_pct": float(compute_utilization_pct),
            "runtime_perf_sleep_share_pct": float(sleep_share_pct),
            "runtime_perf_top_stage": str(top_stage),
            "runtime_perf_top_stage_share_pct": float(top_stage_share_pct),
        }

    def _scenario_runtime_tuning(self, scenario_id):
        sid = str(scenario_id or ui_defaults.DEFAULT_SCENARIO_ID)
        with self.state.lock:
            tuning_map = getattr(self.state, "scenario_runtime_tuning", {}) or {}
            if isinstance(tuning_map, dict):
                item = tuning_map.get(sid, {})
            else:
                item = {}
            active_end = float(getattr(self.state, "scenario_end_time_s", getattr(ui_defaults, "DEFAULT_SCENARIO_END_TIME_S", 8.0)))
            active_max_force = float(getattr(self.state, "scenario_max_force_n", getattr(ui_defaults, "DEFAULT_SCENARIO_MAX_FORCE_N", 1.0)))
            active_max_disp = float(getattr(
                self.state,
                "scenario_max_displacement_deg",
                getattr(ui_defaults, "DEFAULT_SCENARIO_MAX_DISPLACEMENT_DEG", 30.0),
            ))
        if not isinstance(item, dict):
            item = {}
        max_force = float(item.get("max_force_n", active_max_force))
        max_force = float(max(
            float(getattr(ui_defaults, "SCENARIO_MAX_FORCE_MIN_N", 0.05)),
            min(
                float(getattr(ui_defaults, "SCENARIO_MAX_FORCE_MAX_N", 25.0)),
                max_force,
            ),
        ))

        raw_end = item.get("end_time_s", active_end)
        end_time = float(max(
            float(getattr(ui_defaults, "SCENARIO_END_TIME_MIN_S", 0.25)),
            min(
                float(getattr(ui_defaults, "SCENARIO_END_TIME_MAX_S", 60.0)),
                float(raw_end),
            ),
        ))

        max_disp = float(item.get("max_displacement_deg", active_max_disp))
        max_disp = float(max(
            float(getattr(ui_defaults, "SCENARIO_MAX_DISPLACEMENT_MIN_DEG", 0.0)),
            min(
                float(getattr(ui_defaults, "SCENARIO_MAX_DISPLACEMENT_MAX_DEG", 90.0)),
                max_disp,
            ),
        ))

        return {
            "end_time_s": end_time,
            "max_force_n": max_force,
            "max_displacement_deg": max_disp,
        }

    def capture_frame(self):
        """Render one frame and publish it into shared UI frame buffers."""

        if self.renderer is None:
            return
        try:
            with self.state.lock:
                camera_mode = getattr(self.state, "camera_mode", ui_defaults.DEFAULT_CAMERA_MODE)
                camera_id = int(getattr(self.state, "camera_id", ui_defaults.DEFAULT_CAMERA_ID))
                azimuth = float(getattr(self.state, "camera_azimuth", ui_defaults.DEFAULT_CAMERA_AZIMUTH))
                elevation = float(getattr(self.state, "camera_elevation", ui_defaults.DEFAULT_CAMERA_ELEVATION))
                distance = float(getattr(self.state, "camera_distance", ui_defaults.DEFAULT_CAMERA_DISTANCE))
                lookat_x = float(getattr(self.state, "camera_lookat_x", ui_defaults.DEFAULT_CAMERA_LOOKAT_X))
                lookat_y = float(getattr(self.state, "camera_lookat_y", ui_defaults.DEFAULT_CAMERA_LOOKAT_Y))
                lookat_z = float(getattr(self.state, "camera_lookat_z", ui_defaults.DEFAULT_CAMERA_LOOKAT_Z))

            if self.free_camera is None:
                self.free_camera = mujoco.MjvCamera()
                mujoco.mjv_defaultCamera(self.free_camera)

            self.free_camera.azimuth = azimuth
            self.free_camera.elevation = elevation
            self.free_camera.distance = max(0.01, distance)
            self.free_camera.lookat[:] = np.array([lookat_x, lookat_y, lookat_z], dtype=np.float64)

            use_fixed = False
            if camera_mode == "fixed":
                use_fixed = self.env.model.ncam > 0
            elif camera_mode == "free":
                use_fixed = False
            else:
                use_fixed = self.env.model.ncam > 0

            if use_fixed:
                max_cam = max(0, self.env.model.ncam - 1)
                cam_id = max(0, min(max_cam, int(camera_id)))
                self.renderer.update_scene(self.env.data, camera=cam_id)
            else:
                self.renderer.update_scene(self.env.data, camera=self.free_camera)

            pixels = self.renderer.render()  # (H, W, 3) uint8

            # DearPyGui dynamics textures expect RGBA float32 from 0.0 to 1.0
            rgba = np.ones((self.state.render_h, self.state.render_w, 4), dtype=np.float32)
            rgba[:, :, :3] = pixels / 255.0
            flat = rgba.flatten()

            with self.state.lock:
                self.state.frame_buffer = flat
                self.state.frame_ready = True

        except (AttributeError, RuntimeError, TypeError, ValueError):
            # Only print occasionally to not flood console
            pass

    def _wait_for_xml_selection(self):
        while True:
            with self.state.lock:
                if self.state.xml_file:
                    return
            time.sleep(0.1)

    def _loop_state_snapshot(self):
        with self.state.lock:
            return {
                "mode": self.state.mode,
                "reset_flag": self.state.reset_flag,
                "controller_type": self.state.controller_type,
                "scenario_id": getattr(self.state, "scenario_id", ui_defaults.DEFAULT_SCENARIO_ID),
                "xml_rel_path": self.state.xml_file,
            }

    def _camera_signature(self):
        with self.state.lock:
            return (
                str(getattr(self.state, "camera_mode", "free")),
                int(getattr(self.state, "camera_id", 0)),
                round(float(getattr(self.state, "camera_azimuth", 0.0)), 4),
                round(float(getattr(self.state, "camera_elevation", 0.0)), 4),
                round(float(getattr(self.state, "camera_distance", 0.0)), 4),
                round(float(getattr(self.state, "camera_lookat_x", 0.0)), 4),
                round(float(getattr(self.state, "camera_lookat_y", 0.0)), 4),
                round(float(getattr(self.state, "camera_lookat_z", 0.0)), 4),
            )

    def _refresh_paused_frame_if_needed(self):
        now = time.time()
        cam_sig = self._camera_signature()
        camera_changed = (cam_sig != self._paused_last_camera_sig)
        periodic_refresh_due = (now - self._paused_last_render_ts) >= 0.12
        if camera_changed or periodic_refresh_due:
            self.capture_frame()
            self._paused_last_render_ts = now
            self._paused_last_camera_sig = cam_sig
        time.sleep(0.03)

    def _sync_scenario_if_needed(self, scenario_id, xml_rel_path):
        if scenario_id != self._active_scenario_id:
            self.scenario_player.configure(
                scenario_id=scenario_id,
                xml_rel_path=xml_rel_path,
                nu=self.env.model.nu,
            )
            self._active_scenario_id = self.scenario_player.scenario_id
            self._scenario_settle_started_at = None
            self._cached_scenario_tuning = None
        self._refresh_position_player_tuning()

    def _refresh_position_player_tuning(self):
        """Push current tuning (max displacement, duration) into the scenario player.

        Cheap when the active scenario is not a position trajectory; for
        position trajectories it ensures live UI edits to the displacement and
        duration sliders take effect on the next sample.
        """

        if not getattr(self.scenario_player, "is_position_trajectory", lambda: False)():
            return
        sid = str(getattr(self.scenario_player, "scenario_id", ui_defaults.DEFAULT_SCENARIO_ID))
        tuning = self._scenario_runtime_tuning(sid)
        self.scenario_player.set_position_runtime(
            max_displacement_deg=float(tuning.get("max_displacement_deg", 0.0)),
            duration_s=float(tuning.get("end_time_s", 1.0)),
        )

    def _scenario_should_pause(self, scenario_t_max, target, smart_force, peak_force):
        with self.state.lock:
            control_mode = str(getattr(self.state, "control_mode", ui_defaults.DEFAULT_CONTROL_MODE) or ui_defaults.DEFAULT_CONTROL_MODE)
            optimization_running = bool(getattr(self.state, "optimization_running", False))
            optimization_preview_done = bool(getattr(self.state, "optimization_preview_done", False))

        # During optimization, only pause when a completed preview requests a
        # boundary hold while background workers continue evaluation.
        if optimization_running:
            if not optimization_preview_done:
                self._scenario_settle_started_at = None
                return False
            if (scenario_t_max is None) or (float(self.sys_time) >= float(scenario_t_max)):
                self._scenario_settle_started_at = None
                return True
            self._scenario_settle_started_at = None
            return False

        tuning = self._scenario_runtime_tuning(getattr(self, "_active_scenario_id", ui_defaults.DEFAULT_SCENARIO_ID))
        scenario_end_time = tuning.get("end_time_s", None)

        is_manual_controller_mode = (control_mode == str(ui_defaults.DEFAULT_CONTROL_MODE))
        if is_manual_controller_mode and scenario_end_time is not None:
            cutoff_time = float(max(0.0, scenario_end_time - float(getattr(ui_defaults, "DEFAULT_SCENARIO_CUTOFF_PAUSE_OFFSET_S", 0.05))))
            if float(self.sys_time) >= cutoff_time:
                self._scenario_settle_started_at = None
                return True

        if scenario_t_max is None:
            self._scenario_settle_started_at = None
            return False

        stop_time = float(scenario_t_max) + float(max(0.0, self.scenario_stop_tail_s))
        if float(self.sys_time) <= stop_time:
            self._scenario_settle_started_at = None
            return False

        target_near_zero = abs(float(target)) <= float(self.scenario_settle_target_eps)
        measured_peak = max(abs(float(smart_force)), abs(float(peak_force)))
        measured_near_zero = measured_peak <= float(self.scenario_settle_force_eps)

        if target_near_zero and measured_near_zero:
            if self._scenario_settle_started_at is None:
                self._scenario_settle_started_at = float(self.sys_time)
            return (float(self.sys_time) - float(self._scenario_settle_started_at)) >= float(self.scenario_settle_hold_s)

        self._scenario_settle_started_at = None
        return False

    def _sync_target_force_from_scenario(self):
        """Sync scenario-authored target force using explicit signed clamp semantics."""
        scenario = getattr(self.scenario_player, "scenario", None)
        if scenario is None:
            return

        t_force = getattr(scenario, "target_force_times", None)
        v_force = getattr(scenario, "target_force_values", None)
        if t_force is None or v_force is None:
            return
        if len(t_force) == 0 or len(v_force) == 0:
            return

        desired_target = float(np.interp(self.sys_time, t_force, v_force))

        sid = getattr(self.scenario_player, "scenario_id", ui_defaults.DEFAULT_SCENARIO_ID)
        cache = getattr(self, "_cached_scenario_tuning", None)
        if cache is not None and cache[0] == sid:
            scenario_max_force = cache[1]
        else:
            scenario_max_force = float(
                self._scenario_runtime_tuning(sid).get(
                    "max_force_n", getattr(ui_defaults, "DEFAULT_SCENARIO_MAX_FORCE_N", 1.0)
                )
            )
            self._cached_scenario_tuning = (sid, scenario_max_force)

        base_peak = float(np.max(np.abs(v_force))) if len(v_force) else 0.0
        if base_peak > 1e-9:
            desired_target = float(desired_target * (scenario_max_force / base_peak))

        desired_target = float(ui_defaults.clamp_scenario_target_force(desired_target, scenario_max_force))

        with self.state.lock:
            control_mode = str(getattr(self.state, "control_mode", ui_defaults.DEFAULT_CONTROL_MODE) or ui_defaults.DEFAULT_CONTROL_MODE)
            if control_mode != ui_defaults.DEFAULT_CONTROL_MODE:
                return
            self.state.target_force = desired_target

    def _scenario_max_time(self):
        scenario = getattr(self.scenario_player, "scenario", None)
        scenario_id = str(getattr(self.scenario_player, "scenario_id", ui_defaults.DEFAULT_SCENARIO_ID))
        tuning = self._scenario_runtime_tuning(scenario_id)
        configured_end_time = tuning.get("end_time_s", None)

        if scenario is None:
            return configured_end_time

        max_candidates = []
        times = getattr(scenario, "times", None)
        if times is not None and len(times) > 0:
            max_candidates.append(float(times[-1]))
        t_force = getattr(scenario, "target_force_times", None)
        if t_force is not None and len(t_force) > 0:
            max_candidates.append(float(t_force[-1]))

        if not max_candidates:
            return configured_end_time
        scenario_nominal = float(max(max_candidates))
        if configured_end_time is None:
            return scenario_nominal
        return float(configured_end_time)

    def _append_plot_and_debug(
        self,
        obs,
        target,
        smart_force,
        raw_smart_force,
        raw_ideal_force,
        raw_peak_force,
        grip_cmd,
        control_cfg,
        joint_offset_named,
        tactile_adc_map,
        tactile_force_map,
        tactile_ideal_force_map,
        sensor_signal_summaries,
        force_loc_samples,
        force_location_radius,
        force_location_geom_radius,
        force_location_geom_length,
        force_location_complex_channels,
        headless_optimization=False,
    ):
        """Append runtime traces and publish a UI-consumable debug snapshot.

        When headless_optimization is True, skips the full debug dict construction
        and controller lock reads. Only the sample queue is populated (needed for
        fitness evaluation). debug_info on SharedState is NOT updated in this path.
        """
        ctrl_type = control_cfg["control_type"]
        control_mode = control_cfg["control_mode"]

        # --- Headless optimization fast path ---
        # Skip controller lock reads, state reads, and debug dict construction.
        # Only populate the sample queue for fitness evaluation.
        if headless_optimization:
            ctrl_lock = getattr(self, "_controller_lock", None)
            if ctrl_lock is not None:
                with ctrl_lock:
                    ctrl_ref = self.ctrl
                    ctrl_last_error = float(getattr(ctrl_ref, "last_error", 0.0)) if ctrl_ref is not None else 0.0
                    ctrl_last_output = float(getattr(ctrl_ref, "last_output", 0.0)) if ctrl_ref is not None else 0.0
                    ctrl_last_p = float(getattr(ctrl_ref, "last_p", 0.0)) if ctrl_ref is not None else 0.0
                    ctrl_last_i = float(getattr(ctrl_ref, "last_i", 0.0)) if ctrl_ref is not None else 0.0
                    ctrl_last_d = float(getattr(ctrl_ref, "last_d", 0.0)) if ctrl_ref is not None else 0.0
            else:
                ctrl_ref = self.ctrl
                ctrl_last_error = float(getattr(ctrl_ref, "last_error", 0.0)) if ctrl_ref is not None else 0.0
                ctrl_last_output = float(getattr(ctrl_ref, "last_output", 0.0)) if ctrl_ref is not None else 0.0
                ctrl_last_p = float(getattr(ctrl_ref, "last_p", 0.0)) if ctrl_ref is not None else 0.0
                ctrl_last_i = float(getattr(ctrl_ref, "last_i", 0.0)) if ctrl_ref is not None else 0.0
                ctrl_last_d = float(getattr(ctrl_ref, "last_d", 0.0)) if ctrl_ref is not None else 0.0

            sample_payload = {
                "time": float(self.sys_time),
                "target_force": float(target),
                "smart_force": float(smart_force),
                "raw_smart_force": float(raw_smart_force),
                "raw_peak_force": float(raw_peak_force),
                "raw_ideal_force": float(raw_ideal_force),
                "force_loc_samples": [],
                "tactile_raw_map": {},
                "tactile_noisy_map": {str(k): float(v) for k, v in dict(tactile_adc_map or {}).items()},
                "tactile_force_map": {str(k): float(v) for k, v in dict(tactile_force_map or {}).items()},
                "torque_map": {},
                "ctrl_error": float(ctrl_last_error),
                "ctrl_total": float(ctrl_last_output),
                "ctrl_p": float(ctrl_last_p),
                "ctrl_i": float(ctrl_last_i),
                "ctrl_d": float(ctrl_last_d),
            }
            # --- Headless runtime_perf and derived metrics ---
            # Profiler scripts and the sample queue evaluator consume
            # debug_info["runtime_perf"] and derived metrics even in headless
            # mode.  Computing them here is a single dict copy plus a
            # classmethod call — negligible cost.
            runtime_perf_snapshot = dict(getattr(self, "_runtime_perf_snapshot", {}) or {})

            with self.state.lock:
                headless_speed_scale = float(
                    getattr(self.state, "optimization_speed_scale", ui_defaults.DEFAULT_OPTIMIZATION_RUNTIME_SPEED_SCALE)
                )
            perf_sim_rate = float(runtime_perf_snapshot.get("sim_seconds_per_wall_second", 0.0) or 0.0)
            headless_effective_sim_rate = float(perf_sim_rate if perf_sim_rate > 0.0 else max(0.0, headless_speed_scale))

            headless_controller_rate_hz = float(getattr(self, "controller_rate_hz", 50.0))
            headless_controller_stride = int(max(1, int(getattr(self, "_controller_update_stride_current", 1))))
            headless_controller_last_dt_s = float(getattr(self, "_controller_last_dt_s", 1.0 / max(1e-3, headless_controller_rate_hz)))
            headless_mujoco_sim_dt_s = float(getattr(self, "sim_dt", 0.002))
            headless_mujoco_steps = int(max(1, int(getattr(self, "control_steps", 1))))

            runtime_health = self._runtime_derived_metrics(
                optimization_speed_scale=headless_speed_scale,
                effective_sim_rate=headless_effective_sim_rate,
                controller_sampling_rate_hz=headless_controller_rate_hz,
                controller_stride=headless_controller_stride,
                controller_last_dt_s=headless_controller_last_dt_s,
                mujoco_sim_dt_s=headless_mujoco_sim_dt_s,
                mujoco_control_steps_per_batch=headless_mujoco_steps,
                runtime_perf_snapshot=runtime_perf_snapshot,
            )

            headless_debug_payload = {
                "sim_time_s": float(self.sys_time),
                "target_force": float(target),
                "smart_force": float(smart_force),
                "ideal_force": float(raw_ideal_force),
                "grip_cmd": float(grip_cmd),
            }
            headless_debug_payload.update(runtime_health)
            if runtime_perf_snapshot:
                headless_debug_payload["runtime_perf"] = dict(runtime_perf_snapshot)

            with self.state.lock:
                runtime_queue = getattr(self.state, "runtime_sample_queue", None)
                if runtime_queue is not None:
                    queue_maxlen = getattr(runtime_queue, "maxlen", None)
                    if (queue_maxlen is not None) and (len(runtime_queue) >= int(queue_maxlen)):
                        self.state.runtime_sample_drop_count = int(getattr(self.state, "runtime_sample_drop_count", 0)) + 1
                    runtime_queue.append(sample_payload)
                    self.state.runtime_sample_seq = int(getattr(self.state, "runtime_sample_seq", 0)) + 1
                # Workers with headless_no_render=True use the polling evaluator
                # (_evaluate_candidate_polling), which reads debug_info["sim_time_s"]
                # to track scenario progress. Without this update the polling loop
                # never sees time advancing and runs until wall_deadline, creating
                # a visible freeze gap after scenario end.
                self.state.runtime_perf_snapshot = dict(runtime_perf_snapshot)
                self.state.debug_info = headless_debug_payload
                self.state.optimization_debug_update_seq = int(getattr(self.state, "optimization_debug_update_seq", 0)) + 1
                debug_event = getattr(self.state, "optimization_debug_update_event", None)
            if debug_event is not None:
                try:
                    debug_event.set()
                except Exception:  # safety-net: debug event may be torn down between checks
                    pass
            return

        # --- Full telemetry path (UI mode or non-headless optimization) ---
        force_command_mode = str(
            ui_defaults.canonical_force_command_mode(
                control_cfg.get("force_command_mode", ui_defaults.DEFAULT_FORCE_COMMAND_MODE)
            )
        )
        position_target = control_cfg["position_target"]

        ctrl_lock = getattr(self, "_controller_lock", None)
        if ctrl_lock is not None:
            with ctrl_lock:
                ctrl_ref = self.ctrl
                ctrl_last_error = float(getattr(ctrl_ref, "last_error", 0.0)) if ctrl_ref is not None else 0.0
                ctrl_last_output = float(getattr(ctrl_ref, "last_output", 0.0)) if ctrl_ref is not None else 0.0
                ctrl_last_p = float(getattr(ctrl_ref, "last_p", 0.0)) if ctrl_ref is not None else 0.0
                ctrl_last_i = float(getattr(ctrl_ref, "last_i", 0.0)) if ctrl_ref is not None else 0.0
                ctrl_last_d = float(getattr(ctrl_ref, "last_d", 0.0)) if ctrl_ref is not None else 0.0
                mpc_ctrl_ref = ctrl_ref
        else:
            ctrl_ref = self.ctrl
            ctrl_last_error = float(getattr(ctrl_ref, "last_error", 0.0)) if ctrl_ref is not None else 0.0
            ctrl_last_output = float(getattr(ctrl_ref, "last_output", 0.0)) if ctrl_ref is not None else 0.0
            ctrl_last_p = float(getattr(ctrl_ref, "last_p", 0.0)) if ctrl_ref is not None else 0.0
            ctrl_last_i = float(getattr(ctrl_ref, "last_i", 0.0)) if ctrl_ref is not None else 0.0
            ctrl_last_d = float(getattr(ctrl_ref, "last_d", 0.0)) if ctrl_ref is not None else 0.0
            mpc_ctrl_ref = ctrl_ref

        with self.state.lock:
            tactile_channels = list(getattr(self.state, "tactile_channels", []))
            torque_channels = list(getattr(self.state, "torque_channels", []))
            mpc_h_state = int(getattr(self.state, "mpc_horizon", ui_defaults.DEFAULT_MPC_HORIZON))
            mpc_q_state = float(getattr(self.state, "mpc_q", ui_defaults.DEFAULT_MPC_Q))
            mpc_r_state = float(getattr(self.state, "mpc_r", ui_defaults.DEFAULT_MPC_R))
            mpc_lf_state = float(getattr(self.state, "mpc_lf", ui_defaults.DEFAULT_MPC_LF))
            mpc_ld_state = float(getattr(self.state, "mpc_ld", ui_defaults.DEFAULT_MPC_LD))
            optimization_running = bool(getattr(self.state, "optimization_running", False))
            headless_no_render = bool(getattr(self.state, "headless_no_render", False))
            optimization_speed_scale = float(
                getattr(self.state, "optimization_speed_scale", ui_defaults.DEFAULT_OPTIMIZATION_RUNTIME_SPEED_SCALE)
            )
            optimization_render_decouple = bool(
                getattr(
                    self.state,
                    "optimization_render_decouple",
                    getattr(ui_defaults, "DEFAULT_OPTIMIZATION_RENDER_DECOUPLE", True),
                )
            )
            optimization_render_max_fps = float(
                getattr(
                    self.state,
                    "optimization_render_max_fps",
                    getattr(ui_defaults, "DEFAULT_OPTIMIZATION_RENDER_MAX_FPS", 20.0),
                )
            )
            optimization_publish_stride = int(max(1, int(getattr(self, "_optimization_publish_stride_current", 1))))
            sensor_sign_mode = str(
                getattr(self.state, "sensor_sign_mode", ui_defaults.DEFAULT_SENSOR_SIGN_MODE_FALLBACK)
            )

        queue_enabled = not (headless_no_render and optimization_running)
        controller_stride = int(max(1, int(getattr(self, "_controller_update_stride_current", 1))))
        controller_sampling_rate_hz = float(getattr(self, "controller_rate_hz", 50.0))
        controller_effective_rate_hz = float(controller_sampling_rate_hz / float(controller_stride))
        controller_effective_period_s = float(1.0 / max(1e-9, controller_effective_rate_hz))
        controller_last_dt_s = float(
            getattr(self, "_controller_last_dt_s", 1.0 / max(1e-9, controller_effective_rate_hz))
        )
        controller_dt_abs_error_s = float(
            abs(float(controller_last_dt_s) - float(controller_effective_period_s))
        )
        controller_dt_error_pct = float(
            (100.0 * float(controller_dt_abs_error_s)) / max(1e-9, float(controller_effective_period_s))
        )
        controller_dt_error_ema_abs_s = float(getattr(self, "_controller_dt_error_ema_abs_s", controller_dt_abs_error_s))
        controller_dt_error_max_s = float(getattr(self, "_controller_dt_error_max_s", controller_dt_abs_error_s))
        mujoco_sim_dt_s = float(getattr(self, "sim_dt", 0.002))
        mujoco_control_steps_per_batch = int(max(1, int(getattr(self, "control_steps", 1))))
        mujoco_batch_dt_s = float(float(mujoco_control_steps_per_batch) * mujoco_sim_dt_s)

        force_loc_samples_payload = []
        if isinstance(force_loc_samples, list):
            for entry in force_loc_samples:
                if not isinstance(entry, dict):
                    continue
                try:
                    force_loc_samples_payload.append({
                        "channel": str(entry.get("channel", "")),
                        "x": float(entry.get("x", 0.0)),
                        "y": float(entry.get("y", 0.0)),
                        "force": float(entry.get("force", 0.0)),
                        "ideal_force": float(entry.get("ideal_force", 0.0)),
                        "depth": float(entry.get("depth", 0.0)),
                    })
                except (TypeError, ValueError):
                    continue

        tactile_raw_map = {}
        torque_map = {}
        if queue_enabled:
            for channel in tactile_channels:
                val = obs_scalar(obs, channel)
                tactile_raw_map[str(channel)] = float(0.0 if val is None else val)

            for channel in torque_channels:
                val = torque_scalar(obs, channel)
                if val is None:
                    val = obs_scalar(obs, channel)
                if val is None:
                    torque_val = 0.0
                else:
                    torque_val = float(val) * float(self.sensor_force_signs.get(channel, 1.0))
                torque_map[str(channel)] = float(torque_val)

        mpc_h_active = None
        mpc_q_active = None
        mpc_r_active = None
        mpc_lf_active = None
        mpc_ld_active = None
        mpc_q_solver = None
        mpc_r_solver = None
        if str(ctrl_type) == "MPC":
            try:
                mpc_h_active = int(getattr(mpc_ctrl_ref, "N", mpc_h_state))
            except (TypeError, ValueError):
                mpc_h_active = None
            try:
                mpc_q_active = float(getattr(mpc_ctrl_ref, "Q", mpc_q_state))
            except (TypeError, ValueError):
                mpc_q_active = None
            try:
                mpc_r_active = float(getattr(mpc_ctrl_ref, "R", mpc_r_state))
            except (TypeError, ValueError):
                mpc_r_active = None
            try:
                mpc_lf_active = float(getattr(mpc_ctrl_ref, "L_f", mpc_lf_state))
            except (TypeError, ValueError):
                mpc_lf_active = None
            try:
                mpc_ld_active = float(getattr(mpc_ctrl_ref, "L_d", mpc_ld_state))
            except (TypeError, ValueError):
                mpc_ld_active = None
            try:
                mpc_q_solver = float(mpc_ctrl_ref.opti.value(mpc_ctrl_ref.q_p))
            except (AttributeError, RuntimeError, TypeError, ValueError):
                mpc_q_solver = None
            try:
                mpc_r_solver = float(mpc_ctrl_ref.opti.value(mpc_ctrl_ref.r_p))
            except (AttributeError, RuntimeError, TypeError, ValueError):
                mpc_r_solver = None

        runtime_perf_snapshot = dict(getattr(self, "_runtime_perf_snapshot", {}) or {})
        if optimization_running:
            now_wall = float(time.perf_counter())
            prev_wall = getattr(self, "_opt_tp_prev_wall_s", None)
            prev_sim = getattr(self, "_opt_tp_prev_sim_s", None)
            ema_tp = getattr(self, "_opt_tp_ema_sim_per_wall", None)
            if prev_wall is not None and prev_sim is not None:
                d_wall = max(1e-9, float(now_wall - prev_wall))
                d_sim = max(0.0, float(self.sys_time - float(prev_sim)))
                instant_tp = float(d_sim / d_wall)
                if ema_tp is None:
                    ema_tp = instant_tp
                else:
                    ema_tp = float((0.8 * float(ema_tp)) + (0.2 * instant_tp))
            self._opt_tp_prev_wall_s = float(now_wall)
            self._opt_tp_prev_sim_s = float(self.sys_time)
            self._opt_tp_ema_sim_per_wall = ema_tp
            perf_tp = float(runtime_perf_snapshot.get("sim_seconds_per_wall_second", 0.0) or 0.0)
            if perf_tp > 0.0:
                effective_sim_rate = float(perf_tp)
            elif ema_tp is not None and ema_tp > 0.0:
                effective_sim_rate = float(ema_tp)
            else:
                effective_sim_rate = float(max(0.0, float(optimization_speed_scale)))
        else:
            self._opt_tp_prev_wall_s = None
            self._opt_tp_prev_sim_s = None
            self._opt_tp_ema_sim_per_wall = None
            effective_sim_rate = 0.0

        runtime_health = self._runtime_derived_metrics(
            optimization_speed_scale=optimization_speed_scale,
            effective_sim_rate=effective_sim_rate,
            controller_sampling_rate_hz=controller_sampling_rate_hz,
            controller_stride=controller_stride,
            controller_last_dt_s=controller_last_dt_s,
            mujoco_sim_dt_s=mujoco_sim_dt_s,
            mujoco_control_steps_per_batch=mujoco_control_steps_per_batch,
            runtime_perf_snapshot=runtime_perf_snapshot,
        )
        sample_payload = None
        if queue_enabled:
            sample_payload = {
                "time": float(self.sys_time),
                "target_force": float(target),
                "smart_force": float(smart_force),
                "raw_smart_force": float(raw_smart_force),
                "raw_peak_force": float(raw_peak_force),
                "raw_ideal_force": float(raw_ideal_force),
                "force_loc_samples": list(force_loc_samples_payload),
                "tactile_raw_map": {str(k): float(v) for k, v in tactile_raw_map.items()},
                "tactile_noisy_map": {str(k): float(v) for k, v in dict(tactile_adc_map or {}).items()},
                "tactile_force_map": {str(k): float(v) for k, v in dict(tactile_force_map or {}).items()},
                "torque_map": {str(k): float(v) for k, v in torque_map.items()},
                "ctrl_error": float(ctrl_last_error),
                "ctrl_total": float(ctrl_last_output),
                "ctrl_p": float(ctrl_last_p),
                "ctrl_i": float(ctrl_last_i),
                "ctrl_d": float(ctrl_last_d),
            }

        build_debug = bool(getattr(self, "_build_debug_dict", True))
        if build_debug:
            debug_payload = {
                "mode": str(control_mode),
                "sim_time_s": float(self.sys_time),
                "force_command_mode": str(force_command_mode),
                "scenario_target_force_sign_contract": str(getattr(ui_defaults, "SCENARIO_TARGET_FORCE_SIGN_CONTRACT", "signed_symmetric")),
                "controller": str(ctrl_type),
                "target_force": float(target),
                "smart_force": float(smart_force),
                "raw_force_aggregate": float(raw_smart_force),
                "raw_force_peak": float(raw_peak_force),
                "ideal_force": float(raw_ideal_force),
                "controller_input_filter_enabled": bool(getattr(self, "_smart_force_filter_enabled", True)),
                "controller_input_filter_method": str(getattr(self, "_smart_force_filter_method", "lpf")),
                "controller_input_filter_alpha": float(getattr(self, "_smart_force_alpha", 0.2)),
                "controller_input_filter_beta": float(getattr(self, "_smart_force_beta", 0.10)),
                "controller_input_filter_gamma": float(getattr(self, "_smart_force_gamma", 0.01)),
                "controller_sampling_rate_hz": float(controller_sampling_rate_hz),
                "controller_update_stride": int(controller_stride),
                "controller_effective_rate_hz": float(controller_effective_rate_hz),
                "controller_last_dt_s": float(controller_last_dt_s),
                "controller_dt_abs_error_s": float(controller_dt_abs_error_s),
                "controller_dt_error_pct": float(controller_dt_error_pct),
                "controller_dt_error_ema_abs_s": float(controller_dt_error_ema_abs_s),
                "controller_dt_error_max_s": float(controller_dt_error_max_s),
                "physics_loop_rate_hz": float(1.0 / max(1e-9, mujoco_batch_dt_s)),
                "mujoco_sim_dt_s": float(mujoco_sim_dt_s),
                "mujoco_control_steps_per_batch": int(mujoco_control_steps_per_batch),
                "mujoco_batch_dt_s": float(mujoco_batch_dt_s),
                "open_loop_feedback_force": float(self._direct_open_loop_feedback_force),
                "open_loop_target_met": bool(self._direct_open_loop_target_met),
                "effective_force_output_limit": float(self._effective_force_output_limit_value),
                "grip_cmd": float(grip_cmd),
                "position_target": float(position_target),
                "lift_target": float(control_cfg.get("lift_target", 0.0)),
                "lift_cmd": float(self.lift_cmd_state if self.lift_cmd_state is not None else 0.0),
                "lift_cmd_vel": float(self.lift_cmd_vel),
                "lift_zero_offset": float(self.lift_zero_offset),
                "gripper_force_sign": float(self.gripper_force_sign),
                "tactile_force_sign": float(self.tactile_force_sign),
                "sensor_sign_mode": str(sensor_sign_mode),
                "gripper_topology": str(type(self.gripper_topology).__name__),
                "scenario_id": str(self._active_scenario_id),
                "active_tactile_channels": list(tactile_channels),
                "tactile_adc_map": {k: float(v) for k, v in sorted((tactile_adc_map or {}).items())},
                "tactile_force_map": {k: float(v) for k, v in sorted((tactile_force_map or {}).items())},
                "tactile_ideal_force_map": {k: float(v) for k, v in sorted((tactile_ideal_force_map or {}).items())},
                "force_loc_samples": list(force_loc_samples_payload),
                "force_location_radius": float(max(0.0, force_location_radius)),
                "force_location_geom_radius": float(max(0.0, force_location_geom_radius)),
                "force_location_geom_length": float(max(0.0, force_location_geom_length)),
                "force_location_complex_channels": int(max(0, force_location_complex_channels)),
                "force_location_has_estimate": bool(len(force_loc_samples_payload) > 0),
                "sensor_signal_summaries": {
                    str(k): {
                        "dim": int(v.get("dim", 0)),
                        "l2": float(v.get("l2", 0.0)),
                        "mean": float(v.get("mean", 0.0)),
                        "max_abs": float(v.get("max_abs", 0.0)),
                    }
                    for k, v in sorted((sensor_signal_summaries or {}).items())
                    if isinstance(v, dict)
                },
                "active_torque_channels": list(torque_channels),
                "joint_offsets": dict(joint_offset_named),
                # Compatibility summary (from `profile_detection_report` in init_env).
                "compat_profile": str(self.compatibility_info.get("detected_profile_id") or "none"),
                "compat_profile_resolved": bool(self.compatibility_info.get("profile_resolved", False)),
                "compat_camera_profile": str(self.compatibility_info.get("camera_profile") or "workspace_default"),
                "compat_fallback_defaults": bool(self.compatibility_info.get("using_fallback_defaults", True)),
                "control_plugin_id": str(self.plugin_info.get("plugin_id") or "generic"),
                "control_plugin_generic": bool(self.plugin_info.get("plugin_is_generic", True)),
                "control_plugin_profile_match": bool(self.plugin_info.get("plugin_profile_match", False)),
                "mpc_horizon_state": int(mpc_h_state),
                "mpc_horizon_active": mpc_h_active,
                "mpc_q_state": float(mpc_q_state),
                "mpc_r_state": float(mpc_r_state),
                "mpc_q_active": mpc_q_active,
                "mpc_r_active": mpc_r_active,
                "mpc_q_solver": mpc_q_solver,
                "mpc_r_solver": mpc_r_solver,
                "mpc_lf_state": float(mpc_lf_state),
                "mpc_ld_state": float(mpc_ld_state),
                "mpc_lf_active": mpc_lf_active,
                "mpc_ld_active": mpc_ld_active,
                "optimization_running": bool(optimization_running),
                "optimization_speed_scale": float(optimization_speed_scale),
                "optimization_render_decouple": bool(optimization_render_decouple),
                "optimization_render_max_fps": float(optimization_render_max_fps),
                "optimization_publish_stride": int(optimization_publish_stride),
                "optimization_effective_sim_rate": float(effective_sim_rate),
                "optimization_speed_efficiency": float(
                    effective_sim_rate / max(1e-9, float(optimization_speed_scale))
                ),
            }
            debug_payload.update(runtime_health)
            if runtime_perf_snapshot:
                debug_payload["runtime_perf"] = dict(runtime_perf_snapshot)
        else:
            # Minimal payload for profiling and runtime health even when full
            # debug dict is disabled.
            debug_payload = {
                "sim_time_s": float(self.sys_time),
                "controller_update_stride": int(controller_stride),
                "controller_effective_rate_hz": float(controller_effective_rate_hz),
                "controller_last_dt_s": float(controller_last_dt_s),
                "controller_period_error_pct": float(controller_dt_error_pct),
                "optimization_running": bool(optimization_running),
                "optimization_speed_scale": float(optimization_speed_scale),
                "optimization_effective_sim_rate": float(effective_sim_rate),
                "optimization_speed_efficiency": float(
                    effective_sim_rate / max(1e-9, float(optimization_speed_scale))
                ),
                "mujoco_sim_dt_s": float(mujoco_sim_dt_s),
                "mujoco_control_steps_per_batch": int(mujoco_control_steps_per_batch),
                "mujoco_batch_dt_s": float(mujoco_batch_dt_s),
            }
            debug_payload.update(runtime_health)
            if runtime_perf_snapshot:
                debug_payload["runtime_perf"] = dict(runtime_perf_snapshot)

        debug_event = None
        with self.state.lock:
            runtime_queue = getattr(self.state, "runtime_sample_queue", None)
            if (sample_payload is not None) and (runtime_queue is not None):
                queue_maxlen = getattr(runtime_queue, "maxlen", None)
                if (queue_maxlen is not None) and (len(runtime_queue) >= int(queue_maxlen)):
                    self.state.runtime_sample_drop_count = int(getattr(self.state, "runtime_sample_drop_count", 0)) + 1
                runtime_queue.append(sample_payload)
                self.state.runtime_sample_seq = int(getattr(self.state, "runtime_sample_seq", 0)) + 1

            self.state.runtime_perf_snapshot = dict(runtime_perf_snapshot)
            if debug_payload is not None:
                self.state.debug_info = debug_payload
            # Publish kinematic telemetry when available
            kinematic_data = obs.get("__kinematics__") if isinstance(obs, dict) else None
            if isinstance(kinematic_data, dict):
                self.state.kinematic_snapshot = {
                    "joint_velocities": kinematic_data.get("joint_velocities"),
                    "fingertip_accelerations": kinematic_data.get("fingertip_accelerations"),
                    "gripper_closing_velocity": float(kinematic_data.get("gripper_closing_velocity", 0.0)),
                    "object_velocity": kinematic_data.get("object_velocity"),
                }
            self.state.optimization_debug_update_seq = int(getattr(self.state, "optimization_debug_update_seq", 0)) + 1
            debug_event = getattr(self.state, "optimization_debug_update_event", None)

        if debug_event is not None:
            try:
                debug_event.set()
            except Exception:  # safety-net: debug event may be torn down between checks
                pass
