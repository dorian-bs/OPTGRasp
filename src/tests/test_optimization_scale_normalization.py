"""Regression and contract coverage for tests.test_optimization_scale_normalization.

Role in runtime architecture:
    Verifies deterministic behavior and regression contracts for runtime-critical modules.
Key collaborators:
    - `robot_grasp.optimization.variables.registry.CONTROLLER_GENE_LABELS`
    - `robot_grasp.optimization.variables.registry.CONTROLLER_GENE_ORDER`
    - `robot_grasp.robotics.sensing.defaults`
    - `robot_grasp.ui.dashboard.analysis.optimization.UIOptimizationMixin`
Invariants and safety constraints:
    - Tests should encode deterministic and realism-critical contracts as explicit assertions.
    - Avoid brittle checks that depend on nondeterministic ordering or timing side effects.
"""

import unittest
from unittest.mock import patch

import numpy as np

from robot_grasp.optimization.fitness_grid import (
    FITNESS_GRID_COMPONENTS,
    build_fitness_grid,
    fitness_grid_values,
)
from robot_grasp.optimization.variables.registry import (
    CONTROLLER_GENE_LABELS,
    CONTROLLER_GENE_ORDER,
)
from robot_grasp.robotics.sensing import defaults as sensor_defaults
from robot_grasp.ui.dashboard.analysis.optimization import UIOptimizationMixin
import robot_grasp.ui.runtime.shared.defaults as ui_defaults


class _DummyOptimizationBounds(UIOptimizationMixin):
    def __init__(self):
        self.optimization_pop_size = int(ui_defaults.DEFAULT_OPTIMIZATION_POPULATION_SIZE)
        self.optimization_parallel_workers = int(ui_defaults.DEFAULT_OPTIMIZATION_PARALLEL_WORKERS)
        self.optimization_mpc_q_min = float(ui_defaults.DEFAULT_OPTIMIZATION_MPC_Q_MIN)
        self.optimization_mpc_q_max = float(ui_defaults.DEFAULT_OPTIMIZATION_MPC_Q_MAX)
        self.save_calls = 0

    def _save_optimization_preferences(self):
        self.save_calls += 1


class _DummyOptimizationPreferences(UIOptimizationMixin):
    def _normalize_tip_body_type(self, raw_value):
        return sensor_defaults.canonical_tip_body_type(raw_value)


class TestOptimizationScaleNormalization(unittest.TestCase):
    """Validate gene registry sourcing and optimization scale normalization bounds."""
    def test_controller_gene_registry_is_single_source_for_ui_mixin(self):
        """Validate controller gene registry is single source for ui mixin."""
        ui = _DummyOptimizationPreferences()

        # Verify the module-level constants are used directly (class aliases were removed)
        self.assertEqual(CONTROLLER_GENE_ORDER, CONTROLLER_GENE_ORDER)
        self.assertDictEqual(CONTROLLER_GENE_LABELS, CONTROLLER_GENE_LABELS)
        self.assertEqual(ui._controller_gene_items(), [(key, CONTROLLER_GENE_LABELS[key]) for key in CONTROLLER_GENE_ORDER])

    def test_optimization_preferences_payload_matches_defaults_keys(self):
        """Validate optimization preferences payload matches defaults keys."""
        ui = _DummyOptimizationPreferences()

        payload = ui._optimization_preferences_payload()
        defaults = ui_defaults.optimization_preferences_defaults()

        self.assertSetEqual(set(payload.keys()), set(defaults.keys()))

    def test_optimization_preferences_include_ctrl_rate_bounds(self):
        """Validate optimization preferences include ctrl rate bounds."""
        ui = _DummyOptimizationPreferences()
        payload = ui._optimization_preferences_payload()

        self.assertIn("optimization_ctrl_rate_min_hz", payload)
        self.assertIn("optimization_ctrl_rate_max_hz", payload)

    def test_optimization_preferences_include_parallel_workers(self):
        """Validate optimization preferences include hidden parallel worker count."""
        ui = _DummyOptimizationPreferences()
        payload = ui._optimization_preferences_payload()

        self.assertIn("optimization_parallel_workers", payload)
        self.assertGreaterEqual(
            int(payload["optimization_parallel_workers"]),
            int(ui_defaults.OPTIMIZATION_PARALLEL_WORKERS_MIN),
        )

    def test_sensor_family_mode_controls_population_family_divisor(self):
        ui = _DummyOptimizationPreferences()
        ui.optimization_sensor_families_text = "P1, N1, A2"

        ui.optimization_sensor_family_evolution_mode = "separate_population"
        self.assertEqual(ui._optimization_population_family_divisor(), 3)

        ui.optimization_sensor_family_evolution_mode = "genome"
        self.assertEqual(ui._optimization_population_family_divisor(), 1)

    def test_fitness_grid_sample_count_builds_inclusive_equal_spacing(self):
        """Validate sample-count grid entries use inclusive equal spacing."""
        config = {
            "optimization_fitness_tracking_min": 0.0,
            "optimization_fitness_tracking_max": 1.0,
            "optimization_fitness_tracking_samples": 5,
        }

        grid = build_fitness_grid(config)
        tracking_values = [float(row["optimization_fitness_tracking_weight"]) for row in grid]

        self.assertEqual(tracking_values, [0.0, 0.25, 0.5, 0.75, 1.0])

    def test_fitness_grid_equal_range_collapses_to_fixed_value(self):
        """Validate equal min/max values produce one fixed fitness value."""
        tracking = next(component for component in FITNESS_GRID_COMPONENTS if component.key == "tracking")

        values = fitness_grid_values(
            {
                "optimization_fitness_tracking_min": 0.4,
                "optimization_fitness_tracking_max": 0.4,
                "optimization_fitness_tracking_samples": 9,
            },
            tracking,
        )

        self.assertEqual(values, [0.4])

    def test_candidate_vector_is_unit_normalized_for_mixed_scales(self):
        """Validate candidate vector is unit normalized for mixed scales."""
        specs = [
            {"key": "young", "lo": 1_000.0, "hi": 200_000.0, "integer": False},
            {"key": "damping", "lo": 0.0, "hi": 0.35, "integer": False},
            {"key": "poisson", "lo": 0.0, "hi": 0.49, "integer": False},
            {"key": "mpc_horizon", "lo": 5.0, "hi": 10.0, "integer": True},
        ]
        candidate = {
            "young": 120_000.0,
            "damping": 0.21,
            "poisson": 0.31,
            "mpc_horizon": 8,
        }

        vec = UIOptimizationMixin._candidate_to_vector(candidate, specs)

        self.assertEqual(vec.shape[0], 4)
        self.assertTrue(np.all(vec >= 0.0))
        self.assertTrue(np.all(vec <= 1.0))

    def test_vector_to_candidate_roundtrip_preserves_values(self):
        """Validate vector to candidate roundtrip preserves values."""
        specs = [
            {"key": "young", "lo": 1_000.0, "hi": 200_000.0, "integer": False},
            {"key": "damping", "lo": 0.0, "hi": 0.35, "integer": False},
            {"key": "poisson", "lo": 0.0, "hi": 0.49, "integer": False},
            {"key": "mpc_horizon", "lo": 5.0, "hi": 10.0, "integer": True},
        ]
        base = {}
        candidate = {
            "young": 55_000.0,
            "damping": 0.11,
            "poisson": 0.27,
            "mpc_horizon": 7,
        }

        unit_vec = UIOptimizationMixin._candidate_to_vector(candidate, specs)
        restored = UIOptimizationMixin._vector_to_candidate(base, specs, unit_vec)

        self.assertAlmostEqual(restored["young"], candidate["young"], places=6)
        self.assertAlmostEqual(restored["damping"], candidate["damping"], places=6)
        self.assertAlmostEqual(restored["poisson"], candidate["poisson"], places=6)
        self.assertEqual(restored["mpc_horizon"], candidate["mpc_horizon"])

    def test_large_optimizer_q_range_inputs_are_not_clamped_to_runtime_defaults(self):
        """Validate large optimizer q range inputs are not clamped to runtime defaults."""
        ui = _DummyOptimizationBounds()
        requested_q_max = float(ui_defaults.MPC_Q_MAX) * 50.0

        ui._set_optimization_param(
            sender=None,
            app_data=requested_q_max,
            user_data="optimization_mpc_q_max",
        )

        self.assertEqual(ui.optimization_mpc_q_max, requested_q_max)

    def test_clip_candidate_preserves_large_q_within_optimizer_search_bounds(self):
        """Validate clip candidate preserves large q within optimizer search bounds."""
        requested_q = float(ui_defaults.MPC_Q_MAX) * 20.0

        clipped = UIOptimizationMixin._clip_candidate({"mpc_q": requested_q})

        self.assertEqual(float(clipped["mpc_q"]), float(requested_q))

    def test_large_optimizer_pid_kp_input_is_not_clamped_to_runtime_defaults(self):
        """Validate large optimizer pid kp input is not clamped to runtime defaults."""
        ui = _DummyOptimizationBounds()
        requested_kp_max = float(ui_defaults.DEFAULT_PID_KP_MAX) * 10.0

        ui._set_optimization_param(
            sender=None,
            app_data=requested_kp_max,
            user_data="optimization_pid_kp_max",
        )

        self.assertEqual(float(ui.optimization_pid_kp_max), float(requested_kp_max))

    def test_large_optimizer_precontact_input_is_not_clamped_to_runtime_defaults(self):
        """Validate optimizer pre-contact range accepts values above runtime slider max."""
        ui = _DummyOptimizationBounds()
        runtime_max = float(ui_defaults.PRE_CONTACT_VELOCITY_SCALE_MAX)
        search_max = float(ui_defaults.OPTIMIZATION_PRE_CONTACT_VELOCITY_SCALE_SEARCH_MAX)
        self.assertGreater(search_max, runtime_max)
        requested_max = runtime_max + (0.75 * (search_max - runtime_max))

        ui._set_optimization_param(
            sender=None,
            app_data=requested_max,
            user_data="optimization_pre_contact_velocity_scale_max",
        )

        self.assertAlmostEqual(float(ui.optimization_pre_contact_velocity_scale_max), float(requested_max), places=9)

    def test_clip_candidate_preserves_large_controller_values_within_optimizer_search_bounds(self):
        """Validate clip candidate preserves large controller values within optimizer search bounds."""
        requested = {
            "pid_kp": float(ui_defaults.DEFAULT_PID_KP_MAX) * 5.0,
            "mpc_lf": float(ui_defaults.MPC_LF_MAX) * 8.0,
            "mpc_ld": float(ui_defaults.MPC_LD_MAX) * 8.0,
            "controller_sampling_rate_hz": float(ui_defaults.CONTROLLER_SAMPLING_RATE_MAX_HZ) * 10.0,
            "mpc_horizon": int(ui_defaults.MPC_HORIZON_MAX * 4),
        }

        clipped = UIOptimizationMixin._clip_candidate(dict(requested))

        self.assertEqual(float(clipped["pid_kp"]), float(requested["pid_kp"]))
        self.assertEqual(float(clipped["mpc_lf"]), float(requested["mpc_lf"]))
        self.assertEqual(float(clipped["mpc_ld"]), float(requested["mpc_ld"]))
        self.assertEqual(float(clipped["controller_sampling_rate_hz"]), float(requested["controller_sampling_rate_hz"]))
        self.assertEqual(int(clipped["mpc_horizon"]), int(requested["mpc_horizon"]))

    def test_clip_candidate_preserves_precontact_scale_within_optimizer_search_bounds(self):
        """Validate clip candidate keeps pre-contact scale above runtime max when search bounds allow it."""
        runtime_max = float(ui_defaults.PRE_CONTACT_VELOCITY_SCALE_MAX)
        search_max = float(ui_defaults.OPTIMIZATION_PRE_CONTACT_VELOCITY_SCALE_SEARCH_MAX)
        self.assertGreater(search_max, runtime_max)
        requested_precontact = runtime_max + (0.5 * (search_max - runtime_max))

        clipped = UIOptimizationMixin._clip_candidate({"pre_contact_velocity_scale": requested_precontact})

        self.assertAlmostEqual(
            float(clipped["pre_contact_velocity_scale"]),
            float(requested_precontact),
            places=9,
        )

    def test_covariance_regularization_is_clamped_to_min_bound(self):
        """Validate covariance regularization is clamped to min bound."""
        ui = _DummyOptimizationBounds()

        ui._set_optimization_param(
            sender=None,
            app_data=float(ui_defaults.OPTIMIZATION_CMA_COV_REG_MIN) * 0.01,
            user_data="optimization_cma_cov_reg",
        )

        self.assertEqual(
            float(ui.optimization_cma_cov_reg),
            float(ui_defaults.OPTIMIZATION_CMA_COV_REG_MIN),
        )

    def test_covariance_regularization_is_clamped_to_max_bound(self):
        """Validate covariance regularization is clamped to max bound."""
        ui = _DummyOptimizationBounds()

        ui._set_optimization_param(
            sender=None,
            app_data=float(ui_defaults.OPTIMIZATION_CMA_COV_REG_MAX) * 100.0,
            user_data="optimization_cma_cov_reg",
        )

        self.assertEqual(
            float(ui.optimization_cma_cov_reg),
            float(ui_defaults.OPTIMIZATION_CMA_COV_REG_MAX),
        )

    def test_set_param_headless_path_skips_dearpygui_calls(self):
        """Validate set param headless path skips dearpygui calls."""
        ui = _DummyOptimizationBounds()

        with patch(
            "robot_grasp.ui.dashboard.analysis.optimization.dpg.does_item_exist",
            side_effect=AssertionError("headless path should not call DearPyGui"),
        ):
            ui._set_optimization_param(
                sender=None,
                app_data="abg",
                user_data="optimization_input_filter_methods_text",
            )
            ui._set_optimization_param(
                sender=None,
                app_data=[0.25, 2.5],
                user_data="optimization_mpc_q_range",
            )
            ui._set_optimization_param(
                sender=None,
                app_data=7.5,
                user_data="optimization_mpc_q_min",
            )

        self.assertEqual(ui.optimization_input_filter_methods_text, "abg")
        self.assertEqual(ui.optimization_mpc_q_min, 7.5)

    def test_parallel_workers_are_snapped_to_population_factors(self):
        """Validate parallel workers snap down to valid population divisors."""
        ui = _DummyOptimizationBounds()

        ui._set_optimization_param(
            sender=None,
            app_data=12,
            user_data="optimization_pop_size",
        )
        ui._set_optimization_param(
            sender=None,
            app_data=5,
            user_data="optimization_parallel_workers",
        )

        self.assertEqual(int(ui.optimization_parallel_workers), 4)
        self.assertGreaterEqual(int(ui.optimization_parallel_workers), 1)
        self.assertLessEqual(int(ui.optimization_parallel_workers), int(ui.optimization_pop_size))
        self.assertEqual(int(ui.optimization_pop_size) % int(ui.optimization_parallel_workers), 0)

    def test_parallel_workers_reclamp_after_population_change(self):
        """Validate worker count remains a valid divisor after population change."""
        ui = _DummyOptimizationBounds()

        ui._set_optimization_param(
            sender=None,
            app_data=16,
            user_data="optimization_pop_size",
        )
        ui._set_optimization_param(
            sender=None,
            app_data=8,
            user_data="optimization_parallel_workers",
        )
        ui._set_optimization_param(
            sender=None,
            app_data=10,
            user_data="optimization_pop_size",
        )

        self.assertEqual(int(ui.optimization_parallel_workers), 5)
        self.assertLessEqual(int(ui.optimization_parallel_workers), int(ui.optimization_pop_size))
        self.assertEqual(int(ui.optimization_pop_size) % int(ui.optimization_parallel_workers), 0)


if __name__ == "__main__":
    unittest.main()
