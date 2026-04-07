"""Regression and contract coverage for tests.test_ui_sensor_override_updates.

Role in runtime architecture:
    Verifies deterministic behavior and regression contracts for runtime-critical modules.
Key collaborators:
    - `robot_grasp.ui.dashboard.interaction.controls.UIControlsMixin`
    - `robot_grasp.ui.runtime.shared.defaults`
Invariants and safety constraints:
    - Tests should encode deterministic and realism-critical contracts as explicit assertions.
    - Avoid brittle checks that depend on nondeterministic ordering or timing side effects.
"""

import unittest

from robot_grasp.ui.dashboard.interaction.controls import UIControlsMixin
import robot_grasp.ui.runtime.shared.defaults as ui_defaults

from _test_helpers import DummyState


class _SensorDummyState(DummyState):
    """DummyState subclass with sensor-specific overrides and noise components."""

    def __init__(self, **kwargs):
        defaults = dict(
            xml_file="pincer/two_finger/pincer_lifting.xml",
            sensor_sync_all_tips=True,
            sensor_model_overrides={
                "tactile_left_tip": {"model": "N1", "channel": 0, "tip_material_profile": "force_tracking"},
                "tactile_right_tip": {"model": "N1", "channel": 0, "tip_material_profile": "force_tracking"},
            },
            sensor_noise_master_enabled=False,
            sensor_noise_type=ui_defaults.DEFAULT_SENSOR_NOISE_TYPE,
            sensor_noise_scale=ui_defaults.DEFAULT_SENSOR_NOISE_SCALE,
            save_sensor_preferences_calls=0,
        )
        defaults.update(kwargs)
        super().__init__(**defaults)
        for key in ui_defaults.SENSOR_NOISE_COMPONENT_KEYS:
            if not hasattr(self, f"sensor_noise_{key}_enabled"):
                setattr(self, f"sensor_noise_{key}_enabled", False)
            if not hasattr(self, f"sensor_noise_{key}_scale"):
                setattr(self, f"sensor_noise_{key}_scale", float(ui_defaults.SENSOR_NOISE_COMPONENT_DEFAULT_SCALE.get(key, 0.0)))

    def _primary_sensor_noise_component(self):
        """Return single-noise summary derived from component settings."""
        selected_type = str(ui_defaults.DEFAULT_SENSOR_NOISE_TYPE)
        selected_scale = float(ui_defaults.DEFAULT_SENSOR_NOISE_SCALE)
        for key in ui_defaults.SENSOR_NOISE_COMPONENT_KEYS:
            enabled = bool(getattr(self, f"sensor_noise_{key}_enabled", False))
            try:
                scale = float(getattr(self, f"sensor_noise_{key}_scale", 0.0))
            except (TypeError, ValueError):
                scale = 0.0
            if enabled and scale > selected_scale:
                selected_type = str(key)
                selected_scale = float(scale)
        return selected_type, float(selected_scale)

    def save_sensor_preferences(self):
        """Record and acknowledge sensor-preference persistence requests."""
        self.save_sensor_preferences_calls += 1
        return True


class _DummyControls(UIControlsMixin):
    def __init__(self, state):
        self.state = state
        self.sensor_row_tags = {}
        self.sync_calls = 0
        self.reset_calls = 0
        self.ui_values = {}

    def _sync_sensor_config_controls(self, xml_rel_path=None, reset_values=False):
        self.sync_calls += 1

    def _request_full_env_reset(self, preserve_camera=True):
        self.reset_calls += 1

    def _set_ui_value_if_exists(self, tag, value):
        self.ui_values[str(tag)] = value


class TestUISensorOverrideUpdates(unittest.TestCase):
    """Validate sensor model, material profile, and noise override propagation through synced tips."""
    def test_sync_toggle_refreshes_sensor_controls_immediately(self):
        """Validate sync toggle refreshes sensor controls immediately."""
        ui = _DummyControls(_SensorDummyState())

        ui._apply_var_side_effects("sensor_sync_all_tips", True)

        self.assertEqual(ui.state.save_sensor_preferences_calls, 1)
        self.assertEqual(ui.sync_calls, 1)
        self.assertEqual(ui.reset_calls, 0)

    def test_sync_group_helpers_return_one_representative_per_type(self):
        """Validate sync group helpers return one representative per type."""
        sensor_names = [
            "tactile_left_tip",
            "tactile_right_tip",
            "tactile_palm_tip",
        ]

        reps = _DummyControls._sensor_sync_representatives(sensor_names)

        self.assertEqual(reps, ["tactile_left_tip", "tactile_palm_tip"])

    def test_same_family_selection_skips_persistence_and_reset(self):
        """Validate same family selection skips persistence and reset."""
        ui = _DummyControls(_SensorDummyState())

        ui._set_sensor_model_override(None, "N1", "tactile_left_tip")

        self.assertEqual(ui.state.save_sensor_preferences_calls, 0)
        self.assertEqual(ui.sync_calls, 0)
        self.assertEqual(ui.reset_calls, 0)

    def test_family_change_updates_synced_tips_once(self):
        """Validate family change updates synced tips once."""
        ui = _DummyControls(_SensorDummyState())

        ui._set_sensor_model_override(None, "A2", "tactile_left_tip")

        self.assertEqual(ui.state.save_sensor_preferences_calls, 1)
        self.assertEqual(ui.sync_calls, 1)
        self.assertEqual(ui.reset_calls, 1)
        self.assertEqual(str(ui.state.sensor_model_overrides["tactile_left_tip"].get("model")), "A2")
        self.assertEqual(str(ui.state.sensor_model_overrides["tactile_right_tip"].get("model")), "A2")
        self.assertEqual(
            str(ui.state.sensor_model_overrides["tactile_left_tip"].get("tip_material_profile")),
            "soft_biomimetic",
        )
        self.assertEqual(
            str(ui.state.sensor_model_overrides["tactile_right_tip"].get("tip_material_profile")),
            "soft_biomimetic",
        )

    def test_same_material_profile_selection_skips_persistence_and_reset(self):
        """Validate same material profile selection skips persistence and reset."""
        ui = _DummyControls(_SensorDummyState())

        ui._set_sensor_tip_profile_override(None, "force_tracking", "tactile_left_tip")

        self.assertEqual(ui.state.save_sensor_preferences_calls, 0)
        self.assertEqual(ui.sync_calls, 0)
        self.assertEqual(ui.reset_calls, 0)

    def test_material_profile_change_updates_synced_tips_once(self):
        """Validate material profile change updates synced tips once."""
        ui = _DummyControls(_SensorDummyState())

        ui._set_sensor_tip_profile_override(None, "human_touch", "tactile_left_tip")

        self.assertEqual(ui.state.save_sensor_preferences_calls, 1)
        self.assertEqual(ui.sync_calls, 1)
        self.assertEqual(ui.reset_calls, 1)
        self.assertEqual(str(ui.state.sensor_model_overrides["tactile_left_tip"].get("tip_material_profile")), "human_touch")
        self.assertEqual(str(ui.state.sensor_model_overrides["tactile_right_tip"].get("tip_material_profile")), "human_touch")

    def test_same_tip_backend_selection_skips_persistence_and_reset(self):
        """Validate same tip backend selection skips persistence and reset."""
        ui = _DummyControls(_SensorDummyState())

        ui._set_sensor_tip_body_override(None, "flexcomp", "tactile_left_tip")

        self.assertEqual(ui.state.save_sensor_preferences_calls, 0)
        self.assertEqual(ui.sync_calls, 0)
        self.assertEqual(ui.reset_calls, 0)

    def test_tip_backend_change_updates_synced_tips_once(self):
        """Validate tip backend change updates synced tips once."""
        ui = _DummyControls(_SensorDummyState())

        ui._set_sensor_tip_body_override(None, "basic_soft", "tactile_left_tip")

        self.assertEqual(ui.state.save_sensor_preferences_calls, 1)
        self.assertEqual(ui.sync_calls, 1)
        self.assertEqual(ui.reset_calls, 1)
        self.assertEqual(str(ui.state.sensor_model_overrides["tactile_left_tip"].get("tip_body")), "basic_soft")
        self.assertEqual(str(ui.state.sensor_model_overrides["tactile_right_tip"].get("tip_body")), "basic_soft")

    def test_sync_updates_only_within_same_sensor_type_group(self):
        """Validate sync updates only within same sensor type group."""
        ui = _DummyControls(_SensorDummyState())
        ui.state.sensor_model_overrides["tactile_palm_tip"] = {
            "model": "P1",
            "channel": 0,
            "tip_material_profile": "force_tracking",
        }

        ui._set_sensor_model_override(None, "A2", "tactile_left_tip")

        self.assertEqual(str(ui.state.sensor_model_overrides["tactile_left_tip"].get("model")), "A2")
        self.assertEqual(str(ui.state.sensor_model_overrides["tactile_right_tip"].get("model")), "A2")
        self.assertEqual(str(ui.state.sensor_model_overrides["tactile_palm_tip"].get("model")), "P1")

    def test_material_slider_change_updates_synced_tips_once(self):
        """Validate material slider change updates synced tips once."""
        ui = _DummyControls(_SensorDummyState())

        ui._set_sensor_tip_material_scalar(None, 42000.0, ("tactile_left_tip", "young"))

        self.assertEqual(ui.state.save_sensor_preferences_calls, 1)
        self.assertEqual(ui.sync_calls, 1)
        self.assertEqual(ui.reset_calls, 1)
        self.assertEqual(float(ui.state.sensor_model_overrides["tactile_left_tip"].get("young")), 42000.0)
        self.assertEqual(float(ui.state.sensor_model_overrides["tactile_right_tip"].get("young")), 42000.0)
        self.assertEqual(str(ui.state.sensor_model_overrides["tactile_left_tip"].get("tip_material_profile_mode")), "custom")
        self.assertEqual(str(ui.state.sensor_model_overrides["tactile_right_tip"].get("tip_material_profile_mode")), "custom")

    def test_master_noise_toggle_updates_only_global_gate(self):
        """Validate master noise toggle updates only global gate."""
        ui = _DummyControls(_SensorDummyState())
        with ui.state.lock:
            ui.state.sensor_noise_white_enabled = True
            ui.state.sensor_noise_pink_enabled = False

        ui._set_all_sensor_noise_components_enabled(app_data=True)

        self.assertTrue(bool(ui.state.sensor_noise_master_enabled))
        self.assertTrue(bool(ui.ui_values.get("ui_noise_all_enabled", False)))
        self.assertTrue(bool(ui.state.sensor_noise_white_enabled))
        self.assertFalse(bool(ui.state.sensor_noise_pink_enabled))

        ui._set_all_sensor_noise_components_enabled(app_data=False)

        self.assertFalse(bool(ui.state.sensor_noise_master_enabled))
        self.assertFalse(bool(ui.ui_values.get("ui_noise_all_enabled", True)))
        self.assertTrue(bool(ui.state.sensor_noise_white_enabled))
        self.assertFalse(bool(ui.state.sensor_noise_pink_enabled))
        self.assertEqual(ui.state.save_sensor_preferences_calls, 2)

    def test_individual_noise_toggle_does_not_enable_master_checkbox(self):
        """Validate individual noise toggle does not enable master checkbox."""
        ui = _DummyControls(_SensorDummyState())

        with ui.state.lock:
            ui.state.sensor_noise_master_enabled = False
            ui.state.sensor_noise_white_enabled = False

        ui._apply_var_side_effects("sensor_noise_white_enabled", True)
        self.assertFalse(bool(ui.ui_values.get("ui_noise_all_enabled", True)))


if __name__ == "__main__":
    unittest.main()
