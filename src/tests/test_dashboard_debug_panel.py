"""Regression and contract coverage for tests.test_dashboard_debug_panel.

Role in runtime architecture:
    Verifies deterministic behavior and regression contracts for runtime-critical modules.
Key collaborators:
    - `robot_grasp.ui.dashboard.analysis.plotting.UIPlottingMixin`
Invariants and safety constraints:
    - Tests should encode deterministic and realism-critical contracts as explicit assertions.
    - Avoid brittle checks that depend on nondeterministic ordering or timing side effects.
"""

import unittest

from robot_grasp.ui.dashboard.analysis.plotting import UIPlottingMixin


class TestDashboardDebugPanel(unittest.TestCase):
    """Validate debug panel group row generation and runtime quality metric display."""
    def test_group_rows_include_runtime_quality_metrics(self):
        """Validate group rows include runtime quality metrics."""
        grouped = UIPlottingMixin._build_debug_panel_group_rows(
            {
                "mode": "run",
                "controller": "MPC",
                "scenario_id": "manual_hold",
                "sim_time_s": 3.25,
                "optimization_running": True,
                "optimization_fidelity_profile": "faithful",
                "optimization_speed_scale": 4.0,
                "runtime_requested_sim_seconds_per_wall_second": 4.0,
                "runtime_effective_sim_seconds_per_wall_second": 3.6,
                "runtime_speed_efficiency_pct": 90.0,
                "runtime_effective_wall_seconds_per_sim_second": 0.278,
                "mujoco_batches_per_wall_second_est": 60.0,
                "mujoco_substeps_per_wall_second_est": 12000.0,
                "controller_effective_rate_hz": 50.0,
                "controller_sampling_rate_hz": 50.0,
                "controller_update_stride": 1,
                "controller_update_lag_ratio": 1.01,
                "controller_period_error_pct": 0.7,
                "controller_period_quality_pct": 99.3,
            },
            refresh_hz=4.0,
        )

        self.assertIn("debug_refresh_hz: 4.0", grouped["overview"])
        self.assertIn("fidelity_profile: faithful", grouped["runtime"])
        self.assertIn("throughput_target_sim_s_per_wall_s: 4.00", grouped["runtime"])
        self.assertIn("controller_period_quality_pct: 99.3", grouped["runtime"])

    def test_group_rows_separate_force_and_control_metrics(self):
        """Validate group rows separate force and control metrics."""
        grouped = UIPlottingMixin._build_debug_panel_group_rows(
            {
                "mode": "run",
                "controller": "MPC",
                "target_force": 1.2,
                "mpc_horizon_state": 12,
                "mpc_horizon_active": 10,
            },
            refresh_hz=2.0,
        )

        self.assertTrue(any(str(row).startswith("target_force_n:") for row in grouped["force_sensors"]))
        self.assertTrue(any(str(row).startswith("mpc_horizon_state:") for row in grouped["control"]))
        self.assertFalse(any(str(row).startswith("target_force_n:") for row in grouped["control"]))

    def test_group_rows_pid_control_is_compact(self):
        """Validate group rows pid control is compact."""
        grouped = UIPlottingMixin._build_debug_panel_group_rows(
            {
                "mode": "run",
                "controller": "PID",
                "scenario_id": "manual_hold",
            },
            refresh_hz=2.0,
        )

        control_rows = list(grouped["control"])
        self.assertIn("controller_mode_detail: PID controller active", control_rows)
        self.assertFalse(any(str(row).startswith("mpc_horizon_state") for row in control_rows))

    def test_group_rows_emit_one_offset_per_row(self):
        """Validate group rows emit one offset per row."""
        grouped = UIPlottingMixin._build_debug_panel_group_rows(
            {
                "joint_offsets": {
                    "j1": 0.001,
                    "j2": -0.002,
                    "j3": 0.003,
                    "j4": 0.004,
                }
            },
            refresh_hz=1.0,
        )

        offset_rows = list(grouped["offsets"])
        self.assertIn("offset_j1: +0.00100", offset_rows)
        self.assertIn("offset_j4: +0.00400", offset_rows)
        self.assertGreaterEqual(sum(1 for row in offset_rows if str(row).startswith("offset_")), 4)


if __name__ == "__main__":
    unittest.main()
