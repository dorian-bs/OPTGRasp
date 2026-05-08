"""Coverage for the per-channel force-location publication path.

Role in runtime architecture:
    Verifies the contract between the physics-side per-channel scatter samples and the
    UI drain that materializes per-channel buffers in SharedState.
Key collaborators:
    - `robot_grasp.ui.runtime.physics.mixins.sensor.SensorMixin._build_per_channel_force_loc_samples`
    - `robot_grasp.ui.dashboard.interaction.runtime.UIRuntimeMixin._drain_runtime_sample_queue_locked`
Invariants and safety constraints:
    - Opposite-side contacts must produce two distinct UI points (no centroid cancellation).
    - Channels absent in a step receive a NaN entry to break trail continuity.
"""

import collections
import threading
import unittest
from types import SimpleNamespace

import numpy as np

from robot_grasp.ui.dashboard.interaction.runtime import UIRuntimeMixin
from robot_grasp.ui.runtime.physics.mixins.sensor import PhysicsThreadSensorMixin


class _UIDummy(UIRuntimeMixin):
    def __init__(self):
        self.state = SimpleNamespace(
            lock=threading.Lock(),
            tactile_channels=[],
            torque_channels=[],
            plot_data={
                key: collections.deque(maxlen=20)
                for key in [
                    "time", "target_force", "meas_force",
                    "force_filtered", "force_raw_aggregate", "force_raw_peak", "force_ideal",
                    "ctrl_error", "ctrl_total", "ctrl_p", "ctrl_i", "ctrl_d",
                ]
            },
            plot_data_force_loc_channels={},
            tactile_data={},
            tactile_data_noisy={},
            tactile_force_data={},
            torque_data={},
            runtime_sample_queue=collections.deque(maxlen=20),
        )


class TestForceLocationPublication(unittest.TestCase):
    """Validate per-channel force-location publication preserves opposite-side manifolds."""

    def test_per_channel_samples_preserve_opposite_side_points(self):
        """Validate two channels on opposite sides produce two distinct points (no origin collapse)."""
        samples = PhysicsThreadSensorMixin._build_per_channel_force_loc_samples(
            contact_xy_by_channel={
                "tactile_left_tip": (0.005, 0.0),
                "tactile_right_tip": (-0.005, 0.0),
            },
            force_map={"tactile_left_tip": 2.0, "tactile_right_tip": 1.8},
            ideal_force_map={"tactile_left_tip": 2.0, "tactile_right_tip": 1.8},
            depth_map={"tactile_left_tip": 0.0012, "tactile_right_tip": 0.0009},
        )
        self.assertEqual(len(samples), 2)
        xs = sorted(float(s["x"]) for s in samples)
        self.assertAlmostEqual(xs[0], -0.005)
        self.assertAlmostEqual(xs[1], 0.005)
        for entry in samples:
            self.assertGreater(entry["force"], 0.0)

    def test_drain_materializes_per_channel_buffers(self):
        """Validate the drain pipeline writes per-channel x/y buffers into SharedState."""
        ui = _UIDummy()
        ui.state.runtime_sample_queue.append({
            "time": 1.0,
            "force_loc_samples": [
                {"channel": "tactile_left_tip", "x": 0.005, "y": 0.001, "force": 2.0,
                 "ideal_force": 2.0, "depth": 0.0012},
                {"channel": "tactile_right_tip", "x": -0.005, "y": 0.001, "force": 1.8,
                 "ideal_force": 1.8, "depth": 0.0009},
            ],
        })

        with ui.state.lock:
            drained = ui._drain_runtime_sample_queue_locked()

        self.assertEqual(drained, 1)
        channels = ui.state.plot_data_force_loc_channels
        self.assertIn("tactile_left_tip", channels)
        self.assertIn("tactile_right_tip", channels)
        self.assertAlmostEqual(channels["tactile_left_tip"]["x"][-1], 0.005)
        self.assertAlmostEqual(channels["tactile_right_tip"]["x"][-1], -0.005)
        self.assertAlmostEqual(channels["tactile_left_tip"]["force"][-1], 2.0)

    def test_absent_channel_appends_nan_to_break_trail(self):
        """Validate channels with no contact this step receive NaN entries (break trail continuity)."""
        ui = _UIDummy()
        ui.state.runtime_sample_queue.append({
            "time": 1.0,
            "force_loc_samples": [
                {"channel": "tactile_left_tip", "x": 0.005, "y": 0.001, "force": 2.0,
                 "ideal_force": 2.0, "depth": 0.0012},
            ],
        })
        ui.state.runtime_sample_queue.append({
            "time": 1.05,
            "force_loc_samples": [
                {"channel": "tactile_right_tip", "x": -0.005, "y": 0.001, "force": 1.8,
                 "ideal_force": 1.8, "depth": 0.0009},
            ],
        })

        with ui.state.lock:
            drained = ui._drain_runtime_sample_queue_locked()

        self.assertEqual(drained, 2)
        left = ui.state.plot_data_force_loc_channels["tactile_left_tip"]
        # First step: real value. Second step (left absent): NaN to break trail.
        self.assertAlmostEqual(left["x"][0], 0.005)
        self.assertTrue(np.isnan(left["x"][-1]))


if __name__ == "__main__":
    unittest.main()
