import unittest
import collections
import threading
import time

from robot_grasp.ui.dashboard.mixins.optimization import UIOptimizationMixin
from robot_grasp.ui.runtime.physics.thread import PhysicsThread


class TestOptimizationRuntimeSpeedScale(unittest.TestCase):
    def test_eval_poll_sleep_scales_with_speed(self):
        slow = UIOptimizationMixin._optimization_eval_poll_sleep_s(1.0)
        fast = UIOptimizationMixin._optimization_eval_poll_sleep_s(30.0)

        self.assertAlmostEqual(slow, 0.05, places=6)
        self.assertLess(fast, 0.005)
        self.assertGreaterEqual(fast, 0.0005)

    def test_runtime_loop_sleep_scales_with_speed(self):
        slow = PhysicsThread._runtime_loop_sleep_s(1.0)
        fast = PhysicsThread._runtime_loop_sleep_s(30.0)

        self.assertAlmostEqual(slow, 0.005, places=6)
        self.assertLess(fast, 0.001)
        self.assertGreaterEqual(fast, 0.0002)

    def test_segment_wall_timeout_continues_to_scale_above_ten(self):
        t_10 = UIOptimizationMixin._optimization_segment_wall_timeout_s(1.0, 10.0)
        t_30 = UIOptimizationMixin._optimization_segment_wall_timeout_s(1.0, 30.0)

        self.assertLess(t_30, t_10)
        self.assertGreaterEqual(t_30, 0.4)

    def test_publish_stride_increases_for_high_speed(self):
        s_1 = PhysicsThread._optimization_publish_stride(1.0)
        s_10 = PhysicsThread._optimization_publish_stride(10.0)
        s_30 = PhysicsThread._optimization_publish_stride(30.0)

        self.assertEqual(s_1, 1)
        self.assertGreaterEqual(s_10, 2)
        self.assertGreater(s_30, s_10)

    def test_diagnostics_gating_for_high_speed(self):
        self.assertTrue(PhysicsThread._optimization_diagnostics_enabled(1.0))
        self.assertTrue(PhysicsThread._optimization_diagnostics_enabled(4.0))
        self.assertFalse(PhysicsThread._optimization_diagnostics_enabled(8.0))

    def test_wait_for_runtime_reset_uses_event_signal(self):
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

    def test_worker_reset_clears_optimization_events(self):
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
