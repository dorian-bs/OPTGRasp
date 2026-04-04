"""Regression and contract coverage for tests.test_dashboard_mixin_characterization.

Role in runtime architecture:
    Verifies deterministic behavior and regression contracts for runtime-critical modules.
Key collaborators:
    - `robot_grasp.ui.dashboard.interaction.controls.UIControlsMixin`
    - `robot_grasp.ui.dashboard.analysis.persistence.UIPersistenceMixin`
    - `robot_grasp.ui.dashboard.analysis.plotting.UIPlottingMixin`
    - `robot_grasp.ui.runtime.shared.defaults`
Invariants and safety constraints:
    - Tests should encode deterministic and realism-critical contracts as explicit assertions.
    - Avoid brittle checks that depend on nondeterministic ordering or timing side effects.
"""

import threading
import unittest
from types import SimpleNamespace

from robot_grasp.ui.dashboard.interaction.controls import UIControlsMixin
from robot_grasp.ui.dashboard.analysis.persistence import UIPersistenceMixin
from robot_grasp.ui.dashboard.analysis.plotting import UIPlottingMixin
import robot_grasp.ui.runtime.shared.defaults as ui_defaults


class _DummyControls(UIControlsMixin):
    def __init__(self):
        self.state = SimpleNamespace(lock=threading.RLock())
        self._position_target_bounds = (-0.2, 0.2)


class _DummyPlotting(UIPlottingMixin):
    def __init__(self, assignments):
        self.state = SimpleNamespace(
            lock=threading.RLock(),
            plot_slot_assignments=dict(assignments),
        )


class _DummyPersistenceState:
    def __init__(self):
        self.lock = threading.RLock()
        self.xml_file = "pincer/two_finger/pincer_lifting.xml"
        self.gravity_scale = 0.95
        self.scenario_id = "manual_hold"
        self.active_profile = "default_config.json"
        self.control_mode = ui_defaults.DEFAULT_CONTROL_MODE
        self.force_command_mode = ui_defaults.DEFAULT_FORCE_COMMAND_MODE
        self.sensor_sign_mode = ui_defaults.DEFAULT_SENSOR_SIGN_MODE_FALLBACK
        self.controller_sampling_rate_hz = 75.0
        self.sensor_saturation_limits_enabled = bool(ui_defaults.DEFAULT_SENSOR_SATURATION_LIMITS_ENABLED)
        self.controller_input_filter_enabled = bool(ui_defaults.DEFAULT_CONTROLLER_INPUT_FILTER_ENABLED)
        self.controller_input_filter_method = "abg"
        self.controller_input_filter_alpha = 0.61
        self.controller_input_filter_beta = 0.23
        self.controller_input_filter_gamma = 0.19
        self.camera_azimuth = 45.0
        self.camera_elevation = -30.0
        self.camera_distance = 0.75
        self.camera_lookat_x = 0.1
        self.camera_lookat_y = 0.2
        self.camera_lookat_z = 0.3
        self.plot_time_window = 8.0
        self.plot_full_history = False
        self.plot_show_legends = True
        self.plot_auto_pad_ratio = 0.1
        self.show_force_plot = True
        self.show_adc_plot = True
        self.show_torque_plot = True
        self.show_diag_plot = True
        self.show_force_location_plot = False

    def sensor_preferences_payload(self):
        """Return a representative sensor-preferences payload for persistence tests."""

        return {
            "sensor_noise_master_enabled": True,
            "sensor_noise_components": {
                "white": {"enabled": True, "scale": 0.1},
                "pink": {"enabled": False, "scale": 0.0},
                "quantization": {"enabled": False, "scale": 0.0},
                "impulse": {"enabled": False, "scale": 0.0},
            },
            "object_noise_scale": 0.02,
            "grasped_object_material_preset": "balanced",
            "sensor_model_overrides": {
                "tactile_left_tip": {"model": "N1", "channel": 0},
            },
            "sensor_sync_all_tips": True,
            "scenario_end_time_s": 7.5,
            "scenario_max_force_n": 1.5,
            "scenario_runtime_tuning": {
                "manual_hold": {"end_time_s": 12.0, "max_force_n": 2.0},
            },
        }

    def plot_preferences_payload(self):
        """Return a representative plot-preferences payload for persistence tests."""

        return {
            "plot_curve_visibility": {"s_target": True},
            "plot_slot_assignments": {
                "slot_1": "force",
                "slot_2": "adc",
                "slot_3": "torque",
                "slot_4": "diag",
            },
        }


class _DummyPersistence(UIPersistenceMixin):
    def __init__(self):
        self.state = _DummyPersistenceState()


class TestDashboardMixinCharacterization(unittest.TestCase):
    """Implement TestDashboardMixinCharacterization behavior."""
    def test_controls_normalize_callback_value_clamps_numeric_fields(self):
        """Validate controls normalize callback value clamps numeric fields."""
        ui = _DummyControls()

        end_time = ui._normalize_callback_value("scenario_end_time_s", -2.0)
        max_force = ui._normalize_callback_value("scenario_max_force_n", 999.0)
        target = ui._normalize_callback_value("position_target", 1.5)
        object_noise = ui._normalize_callback_value("object_noise_scale", -1.0)
        pre_contact_hi = ui._normalize_callback_value("pre_contact_velocity_scale", 999.0)
        pre_contact_lo = ui._normalize_callback_value("pre_contact_velocity_scale", -1.0)

        self.assertGreaterEqual(float(end_time), float(getattr(ui_defaults, "SCENARIO_END_TIME_MIN_S", 0.25)))
        self.assertLessEqual(float(max_force), float(getattr(ui_defaults, "SCENARIO_MAX_FORCE_MAX_N", 25.0)))
        self.assertEqual(float(target), 0.2)
        self.assertGreaterEqual(float(object_noise), float(getattr(ui_defaults, "OBJECT_NOISE_SCALE_MIN", 0.0)))
        self.assertLessEqual(float(pre_contact_hi), float(getattr(ui_defaults, "PRE_CONTACT_VELOCITY_SCALE_MAX", 2.0)))
        self.assertGreaterEqual(float(pre_contact_lo), float(getattr(ui_defaults, "PRE_CONTACT_VELOCITY_SCALE_MIN", 0.05)))

    def test_controls_normalize_callback_value_canonicalizes_filter_method(self):
        """Validate controls normalize callback value canonicalizes filter method."""
        ui = _DummyControls()

        method = ui._normalize_callback_value("controller_input_filter_method", "ABG")

        self.assertEqual(str(method), "abg")

    def test_controls_normalize_callback_value_canonicalizes_robust_filter_alias(self):
        """Validate controls normalize callback value canonicalizes robust filter alias."""
        ui = _DummyControls()

        method = ui._normalize_callback_value("controller_input_filter_method", "cma_safe")

        self.assertEqual(str(method), "robust_lpf")

    def test_plotting_normalized_plot_slots_stay_unique_and_valid(self):
        """Validate plotting normalized plot slots stay unique and valid."""
        ui = _DummyPlotting(
            {
                "slot_1": "force",
                "slot_2": "force",
                "slot_3": "unknown_plot",
                "slot_4": "force",
            }
        )

        assignments = ui._normalized_plot_slot_assignments()

        self.assertEqual(set(assignments.keys()), set(ui_defaults.PLOT_SLOT_KEYS))
        self.assertEqual(len(set(assignments.values())), len(ui_defaults.PLOT_SLOT_KEYS))
        for value in assignments.values():
            self.assertIn(value, ui._plot_selection_items())

    def test_persistence_build_setup_recipe_payload_keeps_schema(self):
        """Validate persistence build setup recipe payload keeps schema."""
        ui = _DummyPersistence()

        payload = ui._build_setup_recipe_payload(compact_autosave=False)

        self.assertEqual(int(payload.get("schema_version", -1)), 1)
        pieces = dict(payload.get("pieces", {}) or {})
        self.assertIn("xml_map", pieces)
        self.assertIn("scenario", pieces)
        self.assertIn("controller_profile", pieces)
        self.assertIn("control", pieces)
        self.assertIn("sensor_models", pieces)
        self.assertIn("plot_defaults", pieces)

        sensor_models = dict(pieces.get("sensor_models", {}) or {})
        self.assertEqual(str(sensor_models.get("controller_input_filter_method", "")), "abg")
        self.assertAlmostEqual(float(sensor_models.get("controller_input_filter_alpha", 0.0)), 0.61)
        self.assertAlmostEqual(float(sensor_models.get("controller_input_filter_beta", 0.0)), 0.23)
        self.assertAlmostEqual(float(sensor_models.get("controller_input_filter_gamma", 0.0)), 0.19)

    def test_persistence_build_compact_autosave_payload_keeps_schema_v2(self):
        """Validate persistence build compact autosave payload keeps schema v2."""
        ui = _DummyPersistence()

        payload = ui._build_setup_recipe_payload(compact_autosave=True)

        self.assertEqual(int(payload.get("schema_version", -1)), 2)
        self.assertTrue(bool(payload.get("use_live_preferences", False)))
        pieces = dict(payload.get("pieces", {}) or {})
        self.assertIn("xml_map", pieces)
        self.assertIn("scenario", pieces)
        self.assertIn("controller_profile", pieces)


if __name__ == "__main__":
    unittest.main()
