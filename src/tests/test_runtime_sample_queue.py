"""Regression and contract coverage for tests.test_runtime_sample_queue.

Role in runtime architecture:
    Verifies deterministic behavior and regression contracts for runtime-critical modules.
Key collaborators:
    - `robot_grasp.ui.dashboard.interaction.runtime.UIRuntimeMixin`
Invariants and safety constraints:
    - Tests should encode deterministic and realism-critical contracts as explicit assertions.
    - Avoid brittle checks that depend on nondeterministic ordering or timing side effects.
"""

import collections
import threading
import unittest
from types import SimpleNamespace

from robot_grasp.ui.dashboard.interaction.runtime import UIRuntimeMixin


class _RuntimeQueueDummy(UIRuntimeMixin):
    def __init__(self):
        self.state = SimpleNamespace(
            lock=threading.Lock(),
            tactile_channels=["tactile_left_tip"],
            torque_channels=["torque_left_j1"],
            plot_data={
                key: collections.deque(maxlen=20)
                for key in [
                    "time",
                    "target_force",
                    "meas_force",
                    "force_filtered",
                    "force_raw_aggregate",
                    "force_raw_peak",
                    "force_ideal",
                    "force_loc_est_x",
                    "force_loc_est_y",
                    "force_loc_ideal_x",
                    "force_loc_ideal_y",
                    "ctrl_error",
                    "ctrl_total",
                    "ctrl_p",
                    "ctrl_i",
                    "ctrl_d",
                ]
            },
            tactile_data={"tactile_left_tip": collections.deque(maxlen=20)},
            tactile_data_noisy={"tactile_left_tip": collections.deque(maxlen=20)},
            tactile_force_data={"tactile_left_tip": collections.deque(maxlen=20)},
            torque_data={"torque_left_j1": collections.deque(maxlen=20)},
            runtime_sample_queue=collections.deque(maxlen=20),
        )

    @staticmethod
    def _plot_refresh_hz():
        return 20.0


class TestRuntimeSampleQueue(unittest.TestCase):
    """Validate sample queue draining and plot data materialization from runtime samples."""
    def test_drain_queue_materializes_plot_and_channel_data(self):
        """Validate drain queue materializes plot and channel data."""
        ui = _RuntimeQueueDummy()
        ui.state.runtime_sample_queue.append(
            {
                "time": 1.25,
                "target_force": 2.0,
                "smart_force": 1.8,
                "raw_smart_force": 1.7,
                "raw_peak_force": 2.1,
                "raw_ideal_force": 1.9,
                "force_loc_est_xy": [0.2, 0.3],
                "force_loc_ideal_xy": [0.1, 0.4],
                "tactile_raw_map": {"tactile_left_tip": 123.0},
                "tactile_noisy_map": {"tactile_left_tip": 126.0},
                "tactile_force_map": {"tactile_left_tip": 1.8},
                "torque_map": {"torque_left_j1": -0.12},
                "ctrl_error": 0.2,
                "ctrl_total": 0.45,
                "ctrl_p": 0.4,
                "ctrl_i": 0.03,
                "ctrl_d": 0.02,
            }
        )

        with ui.state.lock:
            drained = ui._drain_runtime_sample_queue_locked()

        self.assertEqual(drained, 1)
        self.assertEqual(len(ui.state.runtime_sample_queue), 0)
        self.assertAlmostEqual(ui.state.plot_data["time"][-1], 1.25)
        self.assertAlmostEqual(ui.state.plot_data["target_force"][-1], 2.0)
        self.assertAlmostEqual(ui.state.plot_data["force_filtered"][-1], 1.8)
        self.assertAlmostEqual(ui.state.plot_data["ctrl_total"][-1], 0.45)
        self.assertAlmostEqual(ui.state.tactile_data["tactile_left_tip"][-1], 123.0)
        self.assertAlmostEqual(ui.state.tactile_data_noisy["tactile_left_tip"][-1], 126.0)
        self.assertAlmostEqual(ui.state.tactile_force_data["tactile_left_tip"][-1], 1.8)
        self.assertAlmostEqual(ui.state.torque_data["torque_left_j1"][-1], -0.12)

    def test_drain_queue_uses_zero_defaults_for_missing_channel_values(self):
        """Validate drain queue uses zero defaults for missing channel values."""
        ui = _RuntimeQueueDummy()
        ui.state.runtime_sample_queue.append({"time": 0.5, "target_force": 0.7, "smart_force": 0.6})

        with ui.state.lock:
            drained = ui._drain_runtime_sample_queue_locked()

        self.assertEqual(drained, 1)
        self.assertAlmostEqual(ui.state.tactile_data["tactile_left_tip"][-1], 0.0)
        self.assertAlmostEqual(ui.state.tactile_data_noisy["tactile_left_tip"][-1], 0.0)
        self.assertAlmostEqual(ui.state.tactile_force_data["tactile_left_tip"][-1], 0.0)
        self.assertAlmostEqual(ui.state.torque_data["torque_left_j1"][-1], 0.0)

    def test_drain_queue_preserves_signed_target_force_values(self):
        """Validate queue drain preserves signed target-force samples for release traces."""
        ui = _RuntimeQueueDummy()
        ui.state.runtime_sample_queue.append(
            {
                "time": 0.75,
                "target_force": -0.6,
                "smart_force": 0.05,
            }
        )

        with ui.state.lock:
            drained = ui._drain_runtime_sample_queue_locked()

        self.assertEqual(drained, 1)
        self.assertAlmostEqual(ui.state.plot_data["target_force"][-1], -0.6)

    def test_plot_refresh_requires_new_sample_in_run_mode(self):
        """Validate plot refresh in run mode requires both new data and period elapse."""
        ui = _RuntimeQueueDummy()

        self.assertTrue(ui._should_refresh_plot_series(mode="run", runtime_sample_seq=1, now_wall_s=10.0))

        ui._mark_plot_series_refresh(runtime_sample_seq=1, now_wall_s=10.0)
        self.assertFalse(ui._should_refresh_plot_series(mode="run", runtime_sample_seq=1, now_wall_s=10.1))
        self.assertFalse(ui._should_refresh_plot_series(mode="run", runtime_sample_seq=2, now_wall_s=10.02))
        self.assertTrue(ui._should_refresh_plot_series(mode="run", runtime_sample_seq=2, now_wall_s=10.06))

    def test_plot_refresh_allows_pause_periodic_refresh(self):
        """Validate pause mode allows periodic refresh even without new samples."""
        ui = _RuntimeQueueDummy()

        ui._mark_plot_series_refresh(runtime_sample_seq=3, now_wall_s=5.0)
        self.assertFalse(ui._should_refresh_plot_series(mode="pause", runtime_sample_seq=3, now_wall_s=5.3))
        self.assertTrue(ui._should_refresh_plot_series(mode="pause", runtime_sample_seq=3, now_wall_s=5.6))


if __name__ == "__main__":
    unittest.main()
