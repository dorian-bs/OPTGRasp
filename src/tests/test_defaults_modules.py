"""Regression and contract coverage for tests.test_defaults_modules.

Role in runtime architecture:
    Verifies deterministic behavior and regression contracts for runtime-critical modules.
Key collaborators:
    - `robot_grasp.robotics.control.defaults`
    - `robot_grasp.robotics.sensing.defaults`
    - `robot_grasp.ui.runtime.shared.defaults`
Invariants and safety constraints:
    - Tests should encode deterministic and realism-critical contracts as explicit assertions.
    - Avoid brittle checks that depend on nondeterministic ordering or timing side effects.
"""

import unittest

import pytest

from robot_grasp.robotics.control import defaults as control_defaults
from robot_grasp.robotics.sensing import defaults as sensor_defaults
import robot_grasp.ui.runtime.shared.defaults as ui_defaults


class TestControlDefaultsModule(unittest.TestCase):
    """Validate exported control defaults structure and startup bias values."""
    def test_export_defaults_contains_expected_sections(self):
        """Validate export defaults contains expected sections."""
        exported = control_defaults.export_defaults()
        self.assertIn("catalog", exported)
        self.assertIn("pid", exported)
        self.assertIn("mpc", exported)
        self.assertEqual(
            exported["catalog"]["default_controller_type"],
            control_defaults.DEFAULT_CONTROLLER_TYPE,
        )

    # test_default_tuning_for_controller moved to standalone parametrized function

    def test_default_target_force_is_negative_open_bias(self):
        """Default target force should bias startup to open gripper state."""
        self.assertAlmostEqual(float(control_defaults.DEFAULT_TARGET_FORCE), 0.0, places=6)


class TestSensingDefaultsModule(unittest.TestCase):
    """Validate exported sensing defaults structure and per-family material profiles."""
    def test_export_defaults_contains_expected_sections(self):
        """Validate export defaults contains expected sections."""
        exported = sensor_defaults.export_defaults()
        self.assertIn("sensor_model", exported)
        self.assertIn("tip_geometry", exported)
        self.assertIn("tip_material_profiles", exported)

    def test_default_tip_material_profile_for_family(self):
        """Validate default tip material profile for family."""
        profile = sensor_defaults.default_tip_material_profile_for_family("N1")
        self.assertEqual(
            profile,
            sensor_defaults.TIP_MATERIAL_PROFILE_FORCE_TRACKING,
        )


class TestUiDefaultsModule(unittest.TestCase):
    """Validate exported UI defaults structure, immutability, and cross-module consistency."""
    def test_export_defaults_contains_expected_sections(self):
        """Validate export defaults contains expected sections."""
        exported = ui_defaults.export_defaults()
        self.assertIn("runtime", exported)
        self.assertIn("control", exported)
        self.assertIn("plot", exported)
        self.assertIn("optimization", exported)

    # test_default_sampling_rate_for_controller and test_default_input_filter_alpha_for_controller
    # moved to standalone parametrized functions

    def test_export_defaults_is_copy(self):
        """Validate export defaults is copy."""
        exported = ui_defaults.export_defaults()
        exported["runtime"]["mode"] = "mutated"
        self.assertEqual(ui_defaults.RUNTIME_DEFAULTS["mode"], ui_defaults.DEFAULT_MODE)

    def test_ui_target_force_default_matches_control_default(self):
        """UI target-force default should stay aligned with control defaults."""
        self.assertAlmostEqual(
            float(ui_defaults.DEFAULT_TARGET_FORCE),
            float(control_defaults.DEFAULT_TARGET_FORCE),
            places=6,
        )


if __name__ == "__main__":
    unittest.main()


# --- Standalone parametrized tests (extracted from TestCase for pytest.mark.parametrize support) ---


@pytest.mark.parametrize("controller_type,expected_keys", [
    ("pid", {"kp", "ki", "kd"}),
    ("MPC", {"q", "r", "lf", "ld", "horizon"}),
])
def test_default_tuning_for_controller(controller_type, expected_keys):
    """Validate default tuning for controller."""
    tuning = control_defaults.default_tuning_for_controller(controller_type)
    assert set(tuning.keys()) == expected_keys


@pytest.mark.parametrize("controller_type,expected_attr", [
    ("PID", "DEFAULT_PID_CONTROLLER_SAMPLING_RATE_HZ"),
    ("MPC", "DEFAULT_MPC_CONTROLLER_SAMPLING_RATE_HZ"),
])
def test_default_sampling_rate_for_controller(controller_type, expected_attr):
    """Validate default sampling rate for controller type."""
    assert ui_defaults.default_sampling_rate_for_controller(controller_type) == getattr(
        ui_defaults, expected_attr
    )


@pytest.mark.parametrize("controller_type,expected_attr", [
    ("PID", "DEFAULT_PID_CONTROLLER_INPUT_FILTER_ALPHA"),
    ("MPC", "DEFAULT_MPC_CONTROLLER_INPUT_FILTER_ALPHA"),
])
def test_default_input_filter_alpha_for_controller(controller_type, expected_attr):
    """Validate default input filter alpha for controller type."""
    assert ui_defaults.default_input_filter_alpha_for_controller(
        controller_type
    ) == getattr(ui_defaults, expected_attr)
