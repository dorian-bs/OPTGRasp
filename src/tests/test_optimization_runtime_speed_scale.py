import unittest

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


if __name__ == "__main__":
    unittest.main()
