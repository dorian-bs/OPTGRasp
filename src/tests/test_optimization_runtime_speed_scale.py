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


if __name__ == "__main__":
    unittest.main()
