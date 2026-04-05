"""Regression and contract coverage for tests.test_optimization_runtime_speed_scale.

Role in runtime architecture:
    Verifies deterministic behavior and regression contracts for runtime-critical modules.
Key collaborators:
    - `robot_grasp.ui.dashboard.analysis.optimization.UIOptimizationMixin`
    - `robot_grasp.ui.runtime.physics.thread.PhysicsThread`
    - `robot_grasp.ui.runtime.shared.SharedState`
Invariants and safety constraints:
    - Tests should encode deterministic and realism-critical contracts as explicit assertions.
    - Avoid brittle checks that depend on nondeterministic ordering or timing side effects.
"""

import unittest
import collections
import threading
import time

import numpy as np

from robot_grasp.ui.dashboard.analysis.optimization import UIOptimizationMixin
from robot_grasp.ui.runtime.physics.thread import PhysicsThread
from robot_grasp.ui.runtime.shared import SharedState
import robot_grasp.ui.runtime.shared.defaults as ui_defaults


class TestOptimizationRuntimeSpeedScale(unittest.TestCase):
    """Implement TestOptimizationRuntimeSpeedScale behavior."""
    def test_eval_poll_sleep_scales_with_speed(self):
        """Validate eval poll sleep scales with speed."""
        slow = UIOptimizationMixin._optimization_eval_poll_sleep_s(1.0)
        fast = UIOptimizationMixin._optimization_eval_poll_sleep_s(30.0)

        self.assertAlmostEqual(slow, 0.05, places=6)
        self.assertLess(fast, 0.005)
        self.assertGreaterEqual(fast, 0.0005)

    def test_runtime_loop_sleep_scales_with_speed(self):
        """Validate runtime loop sleep scales with speed."""
        slow = PhysicsThread._runtime_loop_sleep_s(1.0)
        fast = PhysicsThread._runtime_loop_sleep_s(30.0)

        self.assertAlmostEqual(slow, 0.005, places=6)
        self.assertLess(fast, 0.001)
        self.assertGreaterEqual(fast, 0.0002)

    def test_runtime_idle_sleep_disabled_in_manual_mode(self):
        """Validate manual mode skips fixed runtime loop sleep."""
        self.assertEqual(PhysicsThread._runtime_loop_idle_sleep_s(1.0, optimization_running=False), 0.0)

    def test_runtime_idle_sleep_preserved_in_optimization_mode(self):
        """Validate optimization mode keeps runtime loop sleep scaling."""
        expected = PhysicsThread._runtime_loop_sleep_s(4.0)
        observed = PhysicsThread._runtime_loop_idle_sleep_s(4.0, optimization_running=True)
        self.assertAlmostEqual(float(observed), float(expected), places=9)

    def test_runtime_idle_sleep_skipped_for_headless_workers(self):
        """Headless workers skip idle sleep for maximum throughput."""
        observed = PhysicsThread._runtime_loop_idle_sleep_s(
            4.0, optimization_running=True, headless_no_render=True,
        )
        self.assertEqual(float(observed), 0.0)

    def test_pacing_skipped_for_headless_workers(self):
        """Headless workers skip optimization pacing sleep entirely."""
        state = SharedState()
        worker = PhysicsThread(state)
        with state.lock:
            state.headless_no_render = True
            state.optimization_running = True
            state.optimization_speed_scale = 4.0
        sleep_s = worker._apply_optimization_runtime_pacing(4.0)
        self.assertEqual(float(sleep_s), 0.0)

    def test_manual_telemetry_publish_cadence_gate(self):
        """Validate manual telemetry publish gate emits on cadence boundaries."""
        state = SharedState()
        worker = PhysicsThread(state)
        period = 1.0 / max(1e-9, float(worker._manual_telemetry_publish_hz()))

        self.assertTrue(worker._manual_telemetry_publish_due(10.0))
        self.assertFalse(worker._manual_telemetry_publish_due(10.0 + (0.5 * period)))
        self.assertTrue(worker._manual_telemetry_publish_due(10.0 + (1.1 * period)))

    def test_manual_telemetry_publish_hz_is_bounded(self):
        """Validate manual telemetry publish Hz remains within safety bounds."""
        hz = float(PhysicsThread._manual_telemetry_publish_hz())
        self.assertGreaterEqual(hz, 5.0)
        self.assertLessEqual(hz, 240.0)

    def test_render_gate_skips_capture_in_headless_mode(self):
        """Validate render gate skips capture in headless mode."""
        state = SharedState()
        worker = PhysicsThread(state)
        with state.lock:
            state.headless_no_render = True
            state.optimization_running = True
        self.assertFalse(worker._should_capture_frame())

    def test_render_gate_respects_optimization_max_fps(self):
        """Validate render gate respects optimization max fps."""
        state = SharedState()
        worker = PhysicsThread(state)
        with state.lock:
            state.headless_no_render = False
            state.optimization_running = True
            state.optimization_render_decouple = True
            state.optimization_render_max_fps = 5.0

        worker._optimization_last_render_wall_s = time.perf_counter()
        self.assertFalse(worker._should_capture_frame())

        worker._optimization_last_render_wall_s = time.perf_counter() - 0.25
        self.assertTrue(worker._should_capture_frame())

    def test_render_gate_allows_full_cadence_when_decouple_disabled(self):
        """Validate render gate allows full cadence when decouple disabled."""
        state = SharedState()
        worker = PhysicsThread(state)
        with state.lock:
            state.headless_no_render = False
            state.optimization_running = True
            state.optimization_render_decouple = False
            state.optimization_render_max_fps = 1.0

        worker._optimization_last_render_wall_s = time.perf_counter()
        self.assertTrue(worker._should_capture_frame())

    def test_refresh_control_batch_steps_tracks_controller_period(self):
        """Validate refresh control batch steps tracks controller period."""
        state = SharedState()
        worker = PhysicsThread(state)
        worker.sim_dt = 0.002

        worker.controller_rate_hz = 75.0
        steps_pid = worker._refresh_control_batch_steps()
        self.assertEqual(int(steps_pid), 7)
        self.assertAlmostEqual(float(worker.control_rate), 1.0 / (7.0 * 0.002), places=6)

        worker.controller_rate_hz = 50.0
        steps_mpc = worker._refresh_control_batch_steps()
        self.assertEqual(int(steps_mpc), 10)
        self.assertAlmostEqual(float(worker.control_rate), 50.0, places=6)

    def test_optimization_pacing_sleep_matches_target_scale(self):
        """Validate optimization pacing sleep matches target scale."""
        sleep_s = PhysicsThread._optimization_pacing_sleep_s(
            speed_scale=2.0,
            sim_elapsed_s=1.0,
            wall_elapsed_s=0.30,
        )
        # At x2 target, 1.0 sim second should consume 0.5 wall second.
        self.assertAlmostEqual(float(sleep_s), 0.20, places=6)

    def test_segment_wall_timeout_continues_to_scale_above_ten(self):
        """Validate segment wall timeout continues to scale above ten."""
        t_10 = UIOptimizationMixin._optimization_segment_wall_timeout_s(1.0, 10.0)
        t_30 = UIOptimizationMixin._optimization_segment_wall_timeout_s(1.0, 30.0)

        self.assertLess(t_30, t_10)
        self.assertGreaterEqual(t_30, 0.4)

    def test_publish_stride_increases_for_high_speed(self):
        """Validate publish stride increases for high speed."""
        s_1 = PhysicsThread._optimization_publish_stride(1.0)
        s_10 = PhysicsThread._optimization_publish_stride(10.0)
        s_30 = PhysicsThread._optimization_publish_stride(30.0)

        self.assertEqual(s_1, 1)
        self.assertGreaterEqual(s_10, 2)
        self.assertGreater(s_30, s_10)

    def test_mpc_controller_stride_respects_fidelity_profile(self):
        """Validate mpc controller stride respects fidelity profile."""
        faithful_15 = PhysicsThread._optimization_controller_stride(15.0, "MPC", fidelity_profile="faithful")
        balanced_15 = PhysicsThread._optimization_controller_stride(15.0, "MPC", fidelity_profile="balanced")
        throughput_15 = PhysicsThread._optimization_controller_stride(15.0, "MPC", fidelity_profile="throughput")

        self.assertEqual(faithful_15, 1)
        self.assertGreaterEqual(balanced_15, 1)
        self.assertGreaterEqual(throughput_15, balanced_15)
        self.assertEqual(PhysicsThread._optimization_controller_stride(15.0, "PID", fidelity_profile="throughput"), 1)

    def test_fractional_control_scheduler_tracks_requested_period(self):
        """Validate fractional control scheduler tracks requested period."""
        state = SharedState()
        worker = PhysicsThread(state)
        worker.sim_dt = 0.002
        worker.controller_rate_hz = 75.0
        worker._reset_controller_step_scheduler()

        steps = []
        dts = []
        for _ in range(240):
            nstep, sim_batch_dt, _effective_period_s, _stride, _profile = worker._next_control_batch_timing(
                speed_scale=1.0,
                control_type="PID",
            )
            steps.append(int(nstep))
            dts.append(float(sim_batch_dt))

        self.assertTrue(all(step in {6, 7} for step in steps))
        self.assertAlmostEqual(float(np.mean(dts)), 1.0 / 75.0, places=4)

    def test_sensor_noise_timing_scales_with_true_sim_batch_dt(self):
        """Validate sensor noise timing scales with true sim batch dt."""
        state = SharedState()
        worker = PhysicsThread(state)
        worker.sim_dt = 0.002
        worker.controller_rate_hz = 50.0
        worker._reset_controller_step_scheduler()

        with state.lock:
            state.optimization_fidelity_profile = "throughput"

        nstep, sim_batch_dt, _effective_period_s, _stride, _profile = worker._next_control_batch_timing(
            speed_scale=15.0,
            control_type="MPC",
        )
        worker._sensor_noise_sample_dt_s = float(sim_batch_dt)
        timing = worker._sensor_noise_timing()

        self.assertEqual(int(nstep), 40)
        self.assertAlmostEqual(float(sim_batch_dt), 0.08, places=6)
        self.assertAlmostEqual(float(timing["dt_nominal"]), 1.0 / 50.0, places=6)
        self.assertAlmostEqual(float(timing["dt_eff"]), 0.08, places=6)
        self.assertAlmostEqual(float(timing["dt_ratio"]), 4.0, places=6)

    def test_white_noise_std_scales_with_sim_dt_ratio(self):
        """Validate white-noise standard deviation scales with sim dt ratio."""
        state = SharedState()
        worker = PhysicsThread(state)
        worker.sim_dt = 0.002
        worker.controller_rate_hz = 50.0

        components = {
            "white": {"enabled": True, "scale": 1.0},
            "pink": {"enabled": False, "scale": 0.0},
            "quantization": {"enabled": False, "scale": 0.0},
            "impulse": {"enabled": False, "scale": 0.0},
        }
        scalar = 5.0

        with state.lock:
            state.optimization_fidelity_profile = "faithful"
        worker._reset_controller_step_scheduler()
        _nstep, base_dt, _eff, _stride, _profile = worker._next_control_batch_timing(
            speed_scale=1.0,
            control_type="MPC",
        )
        worker._sensor_noise_sample_dt_s = float(base_dt)
        base_timing = worker._sensor_noise_timing()

        with state.lock:
            state.optimization_fidelity_profile = "throughput"
        worker._reset_controller_step_scheduler()
        _nstep, fast_dt, _eff, _stride, _profile = worker._next_control_batch_timing(
            speed_scale=15.0,
            control_type="MPC",
        )
        worker._sensor_noise_sample_dt_s = float(fast_dt)
        fast_timing = worker._sensor_noise_timing()

        worker._noise_rng = np.random.default_rng(7)
        base_samples = np.asarray(
            [
                worker._apply_sensor_measurement_noise(
                    "tactile_left_tip",
                    scalar,
                    components=components,
                    timing=base_timing,
                )
                for _ in range(2048)
            ],
            dtype=np.float64,
        )
        worker._noise_rng = np.random.default_rng(7)
        fast_samples = np.asarray(
            [
                worker._apply_sensor_measurement_noise(
                    "tactile_left_tip",
                    scalar,
                    components=components,
                    timing=fast_timing,
                )
                for _ in range(2048)
            ],
            dtype=np.float64,
        )

        base_std = float(np.std(base_samples - scalar))
        fast_std = float(np.std(fast_samples - scalar))
        self.assertGreater(base_std, 0.0)
        self.assertAlmostEqual(float(fast_std / base_std), 2.0, places=6)

    def test_diagnostics_gating_for_high_speed(self):
        """Validate diagnostics gating for high speed."""
        self.assertTrue(PhysicsThread._optimization_diagnostics_enabled(1.0))
        self.assertTrue(PhysicsThread._optimization_diagnostics_enabled(4.0))
        self.assertFalse(PhysicsThread._optimization_diagnostics_enabled(8.0))

    def test_runtime_derived_metrics_report_throughput_and_stride_quality(self):
        """Validate runtime derived metrics report throughput and stride quality."""
        metrics = PhysicsThread._runtime_derived_metrics(
            optimization_speed_scale=8.0,
            effective_sim_rate=6.4,
            controller_sampling_rate_hz=50.0,
            controller_stride=2,
            controller_last_dt_s=0.04,
            mujoco_sim_dt_s=0.002,
            mujoco_control_steps_per_batch=10,
            runtime_perf_snapshot={
                "loop_rate_hz": 120.0,
                "avg_loop_ms": 8.0,
                "compute_utilization_pct": 72.0,
                "sleep_share_pct": 16.0,
                "stage_share_pct": {
                    "controller_advance": 45.0,
                    "observe": 30.0,
                    "sleep": 16.0,
                },
            },
        )

        self.assertAlmostEqual(metrics["runtime_requested_sim_seconds_per_wall_second"], 8.0, places=6)
        self.assertAlmostEqual(metrics["runtime_effective_sim_seconds_per_wall_second"], 6.4, places=6)
        self.assertAlmostEqual(metrics["runtime_speed_efficiency_ratio"], 0.8, places=6)
        self.assertAlmostEqual(metrics["runtime_speed_efficiency_pct"], 80.0, places=6)
        self.assertAlmostEqual(metrics["runtime_effective_wall_seconds_per_sim_second"], 1.0 / 6.4, places=6)

        self.assertAlmostEqual(metrics["controller_requested_period_s"], 0.02, places=6)
        self.assertAlmostEqual(metrics["controller_effective_period_s"], 0.04, places=6)
        self.assertAlmostEqual(metrics["controller_effective_rate_hz"], 25.0, places=6)
        self.assertAlmostEqual(metrics["controller_effective_rate_ratio"], 0.5, places=6)
        self.assertAlmostEqual(metrics["controller_update_lag_ratio"], 1.0, places=6)
        self.assertAlmostEqual(metrics["controller_dt_abs_error_s"], 0.0, places=6)
        self.assertAlmostEqual(metrics["controller_period_error_pct"], 0.0, places=6)
        self.assertAlmostEqual(metrics["controller_period_quality_pct"], 100.0, places=6)
        self.assertAlmostEqual(metrics["controller_updates_per_wall_second_est"], 160.0, places=6)

        self.assertAlmostEqual(metrics["mujoco_batches_per_wall_second_est"], 320.0, places=6)
        self.assertAlmostEqual(metrics["mujoco_substeps_per_wall_second_est"], 3200.0, places=6)
        self.assertEqual(metrics["runtime_perf_top_stage"], "controller_advance")
        self.assertAlmostEqual(metrics["runtime_perf_top_stage_share_pct"], 45.0, places=6)

    def test_runtime_perf_snapshot_exposes_utilization_and_top_stage(self):
        """Validate runtime perf snapshot exposes utilization and top stage."""
        state = SharedState()
        worker = PhysicsThread(state)
        worker._runtime_perf_window_loops = 1
        worker._runtime_perf_window_wall_s = time.perf_counter() - 1.2
        worker._runtime_perf_window_sim_s = 0.0
        worker.sys_time = 0.8

        worker._record_runtime_perf(
            stage_times={
                "controller_advance": 0.04,
                "observe": 0.03,
                "sleep": 0.09,
            },
            loop_dt_s=0.16,
        )

        snap = dict(worker._runtime_perf_snapshot or {})
        self.assertIn("compute_utilization_pct", snap)
        self.assertIn("sleep_share_pct", snap)
        self.assertIn("top_stage", snap)
        self.assertIn("top_stage_share_pct", snap)
        self.assertIn("wall_seconds_per_sim_second", snap)
        self.assertIn("realtime_factor", snap)

        self.assertEqual(str(snap.get("top_stage", "")), "sleep")
        self.assertGreater(float(snap.get("top_stage_share_pct", 0.0)), 50.0)
        self.assertGreater(float(snap.get("compute_utilization_pct", 0.0)), 0.0)
        self.assertGreater(float(snap.get("sleep_share_pct", 0.0)), 0.0)

    def test_wait_for_runtime_reset_uses_event_signal(self):
        """Validate wait for runtime reset uses event signal."""
        class _DummyState:
            def __init__(self):
                self.lock = threading.Lock()
                self.reset_flag = True
                self.optimization_stop_requested = False
                self.optimization_runtime_reset_event = threading.Event()

        class _Dummy(UIOptimizationMixin):
            def __init__(self):
                self.state = _DummyState()

        dummy = _Dummy()

        def _release_reset():
            time.sleep(0.03)
            with dummy.state.lock:
                dummy.state.reset_flag = False
            dummy.state.optimization_runtime_reset_event.set()

        t = threading.Thread(target=_release_reset, daemon=True)
        t.start()
        self.assertTrue(dummy._wait_for_optimization_runtime_reset(timeout_s=0.5))

    def test_wait_for_runtime_reset_stops_when_requested(self):
        """Validate wait for runtime reset stops when requested."""
        class _DummyState:
            def __init__(self):
                self.lock = threading.Lock()
                self.reset_flag = True
                self.optimization_stop_requested = True
                self.optimization_runtime_reset_event = threading.Event()

        class _Dummy(UIOptimizationMixin):
            def __init__(self):
                self.state = _DummyState()

        dummy = _Dummy()
        self.assertFalse(dummy._wait_for_optimization_runtime_reset(timeout_s=0.2))

    def test_wait_for_runtime_reset_stops_when_external_event_set(self):
        """Validate wait for reset exits when external stop event is asserted."""

        class _DummyState:
            def __init__(self):
                self.lock = threading.Lock()
                self.reset_flag = True
                self.optimization_stop_requested = False
                self.optimization_runtime_reset_event = threading.Event()

        class _Dummy(UIOptimizationMixin):
            def __init__(self):
                self.state = _DummyState()
                self._optimization_stop_event = threading.Event()

        dummy = _Dummy()
        dummy._optimization_stop_event.set()

        self.assertFalse(dummy._wait_for_optimization_runtime_reset(timeout_s=0.2))
        with dummy.state.lock:
            self.assertTrue(dummy.state.optimization_stop_requested)

    def test_stop_optimization_sets_worker_stop_event(self):
        """Validate stop callback signals worker stop event immediately."""

        class _DummyState:
            def __init__(self):
                self.lock = threading.Lock()
                self.optimization_stop_requested = False
                self.optimization_status = "running"
                self.optimization_speed_scale = 8.0

        class _Dummy(UIOptimizationMixin):
            def __init__(self):
                self.state = _DummyState()
                self.optimization_headless_process = None
                self.optimization_headless_processes = []
                self._optimization_stop_event = threading.Event()

        dummy = _Dummy()
        dummy._stop_optimization()

        self.assertTrue(dummy._optimization_stop_event.is_set())
        with dummy.state.lock:
            self.assertTrue(dummy.state.optimization_stop_requested)
            self.assertEqual(dummy.state.optimization_status, "stopping — applying best solution")
            self.assertEqual(
                float(dummy.state.optimization_speed_scale),
                float(ui_defaults.DEFAULT_OPTIMIZATION_RUNTIME_SPEED_SCALE),
            )

    def test_worker_reset_clears_optimization_events(self):
        """Validate worker reset clears optimization events."""
        class _DummyState:
            def __init__(self):
                self.lock = threading.Lock()
                self.plot_data = {"time": collections.deque([1.0], maxlen=10)}
                self.torque_data = {"torque": collections.deque([2.0], maxlen=10)}
                self.tactile_data = {"tip": collections.deque([3.0], maxlen=10)}
                self.runtime_sample_queue = collections.deque([{"time": 0.1}], maxlen=10)
                self.runtime_sample_seq = 7
                self.runtime_sample_drop_count = 3
                self.debug_info = {"sim_time_s": 1.23}
                self.mode = "pause"
                self.preserve_camera_on_reset = False
                self.reset_flag = False
                self.optimization_runtime_reset_event = threading.Event()
                self.optimization_runtime_reset_event.set()
                self.optimization_debug_update_event = threading.Event()
                self.optimization_debug_update_event.set()

        class _Dummy(UIOptimizationMixin):
            def __init__(self):
                self.state = _DummyState()

        dummy = _Dummy()
        dummy._request_worker_reset()

        self.assertTrue(dummy.state.reset_flag)
        self.assertEqual(dummy.state.mode, "run")
        self.assertFalse(dummy.state.optimization_runtime_reset_event.is_set())
        self.assertFalse(dummy.state.optimization_debug_update_event.is_set())
        self.assertEqual(len(dummy.state.plot_data["time"]), 0)
        self.assertEqual(len(dummy.state.torque_data["torque"]), 0)
        self.assertEqual(len(dummy.state.tactile_data["tip"]), 0)
        self.assertEqual(len(dummy.state.runtime_sample_queue), 0)
        self.assertEqual(dummy.state.runtime_sample_seq, 0)
        self.assertEqual(dummy.state.runtime_sample_drop_count, 0)


if __name__ == "__main__":
    unittest.main()
