"""Sensor tip geometry helper coverage for surface projection and dimensional extraction.

Role in runtime architecture:
    Verifies deterministic behavior of sensor geometry utilities used by
    contact analysis and observation pipelines.
Key collaborators:
    - ``robot_grasp.robotics.sensing.geometry``
    - ``robot_grasp.robotics.sensing.defaults`` (default tip dimensions)
Invariants and safety constraints:
    - Tests encode deterministic contracts for coordinate transforms and
      right-tip canonicalization.
    - Avoid brittle checks that depend on nondeterministic ordering.
"""

import math
import unittest

import numpy as np

from robot_grasp.robotics.sensing import defaults as sensor_defaults
from robot_grasp.robotics.sensing.geometry import (
    is_right_tip_sensor,
    sensor_surface_half_length_m,
    sensor_tip_length_m,
    sensor_tip_radius_m,
    surface_projection_xy,
)


class TestIsRightTipSensor(unittest.TestCase):
    """Validate right-tip detection from sensor name tokens."""

    def test_explicit_right_token(self):
        """Detect 'right' token in hyphenated sensor name."""
        self.assertTrue(is_right_tip_sensor("tactile-right-tip"))

    def test_explicit_r_token(self):
        """Detect single 'r' token as right-side indicator."""
        self.assertTrue(is_right_tip_sensor("touch_r_tip"))

    def test_left_sensor_is_not_right(self):
        """Return False for a left-side sensor name."""
        self.assertFalse(is_right_tip_sensor("tactile_left_tip"))

    def test_empty_string(self):
        """Return False for empty sensor name."""
        self.assertFalse(is_right_tip_sensor(""))

    def test_none_input(self):
        """Return False when sensor name is None."""
        self.assertFalse(is_right_tip_sensor(None))

    def test_uppercase_right(self):
        """Detect 'RIGHT' in uppercase sensor name."""
        self.assertTrue(is_right_tip_sensor("TACTILE_RIGHT_TIP"))

    def test_no_side_indicator(self):
        """Return False when no side token is present."""
        self.assertFalse(is_right_tip_sensor("tactile_front_tip"))

    def test_r_prefix_only_with_separator(self):
        """Detect 'r' as standalone token preceded by separator."""
        self.assertTrue(is_right_tip_sensor("sensor_r"))


class TestSurfaceProjectionXY(unittest.TestCase):
    """Validate cylindrical + hemispherical surface unwrap of 3-D contact points."""

    def test_none_input_returns_none(self):
        """Return None when local_xyz is None."""
        result = surface_projection_xy(
            "left_tip", None, tip_radius_m=0.01, surface_half_length_m=0.03
        )
        self.assertIsNone(result)

    def test_origin_contact_on_left_tip(self):
        """Return near-zero projection for contact at the coordinate origin."""
        result = surface_projection_xy(
            "left_tip", [0.01, 0.0, 0.0], tip_radius_m=0.01, surface_half_length_m=0.03
        )
        self.assertIsNotNone(result)
        self.assertAlmostEqual(result[0], 0.0, places=6)
        self.assertAlmostEqual(result[1], 0.0, places=6)

    def test_cylindrical_section_z_within_half_length(self):
        """Return clipped z as y_surface when z is within the cylindrical region."""
        z_val = 0.01
        result = surface_projection_xy(
            "left_tip", [0.01, 0.0, z_val], tip_radius_m=0.01, surface_half_length_m=0.03
        )
        self.assertIsNotNone(result)
        self.assertAlmostEqual(result[1], z_val, places=6)

    def test_hemispherical_cap_positive_z(self):
        """Return y_surface beyond half-length for upper hemispherical cap."""
        half_len = 0.02
        z_val = half_len + 0.005
        result = surface_projection_xy(
            "left_tip", [0.01, 0.0, z_val], tip_radius_m=0.01, surface_half_length_m=half_len
        )
        self.assertIsNotNone(result)
        self.assertGreater(result[1], half_len)

    def test_hemispherical_cap_negative_z(self):
        """Return y_surface below negative half-length for lower hemispherical cap."""
        half_len = 0.02
        z_val = -half_len - 0.005
        result = surface_projection_xy(
            "left_tip", [0.01, 0.0, z_val], tip_radius_m=0.01, surface_half_length_m=half_len
        )
        self.assertIsNotNone(result)
        self.assertLess(result[1], -half_len)

    def test_right_tip_mirrors_xy(self):
        """Verify right-tip canonicalization mirrors x and y before projection."""
        left_result = surface_projection_xy(
            "left_tip", [0.005, 0.005, 0.0], tip_radius_m=0.01, surface_half_length_m=0.03
        )
        right_result = surface_projection_xy(
            "right_tip", [-0.005, -0.005, 0.0], tip_radius_m=0.01, surface_half_length_m=0.03
        )
        self.assertIsNotNone(left_result)
        self.assertIsNotNone(right_result)
        self.assertAlmostEqual(left_result[0], right_result[0], places=6)
        self.assertAlmostEqual(left_result[1], right_result[1], places=6)

    def test_invalid_array_returns_none(self):
        """Return None for non-reshapeable input."""
        result = surface_projection_xy(
            "left_tip", [1.0, 2.0], tip_radius_m=0.01, surface_half_length_m=0.03
        )
        self.assertIsNone(result)

    def test_returns_list_of_two_floats(self):
        """Verify output is a two-element list of floats."""
        result = surface_projection_xy(
            "left_tip", [0.005, 0.005, 0.01], tip_radius_m=0.01, surface_half_length_m=0.03
        )
        self.assertIsInstance(result, list)
        self.assertEqual(len(result), 2)
        self.assertIsInstance(result[0], float)
        self.assertIsInstance(result[1], float)


class TestSensorTipRadiusM(unittest.TestCase):
    """Validate tip radius extraction from config dicts with fallback defaults."""

    def test_fallback_for_non_dict(self):
        """Return default half-diameter when config is not a dict."""
        expected = 0.5 * float(sensor_defaults.DEFAULT_TIP_DIAMETER_M)
        self.assertAlmostEqual(sensor_tip_radius_m(None), expected, places=8)

    def test_explicit_tip_radius_in_params(self):
        """Extract tip_radius_m from nested config params."""
        config = {"tip_xml": {"params": {"tip_radius_m": 0.015}}}
        self.assertAlmostEqual(sensor_tip_radius_m(config), 0.015, places=8)

    def test_tip_diameter_fallback(self):
        """Derive radius from tip_diameter_m when radius key is absent."""
        config = {"tip_xml": {"params": {"tip_diameter_m": 0.030}}}
        self.assertAlmostEqual(sensor_tip_radius_m(config), 0.015, places=8)

    def test_zero_radius_uses_default(self):
        """Fall back to default when tip_radius_m is zero (non-positive)."""
        config = {"tip_xml": {"params": {"tip_radius_m": 0.0}}}
        expected = 0.5 * float(sensor_defaults.DEFAULT_TIP_DIAMETER_M)
        self.assertAlmostEqual(sensor_tip_radius_m(config), expected, places=8)

    def test_invalid_radius_string_uses_default(self):
        """Fall back to default when radius is a non-numeric string."""
        config = {"tip_xml": {"params": {"tip_radius_m": "bad"}}}
        expected = 0.5 * float(sensor_defaults.DEFAULT_TIP_DIAMETER_M)
        self.assertAlmostEqual(sensor_tip_radius_m(config), expected, places=8)

    def test_empty_config_uses_default(self):
        """Fall back to default for empty dict config."""
        expected = 0.5 * float(sensor_defaults.DEFAULT_TIP_DIAMETER_M)
        self.assertAlmostEqual(sensor_tip_radius_m({}), expected, places=8)


class TestSensorTipLengthM(unittest.TestCase):
    """Validate tip length extraction from config dicts with fallback defaults."""

    def test_fallback_for_non_dict(self):
        """Return default tip length when config is not a dict."""
        expected = float(sensor_defaults.DEFAULT_TIP_LENGTH_M)
        self.assertAlmostEqual(sensor_tip_length_m("not_a_dict"), expected, places=8)

    def test_explicit_tip_length_in_params(self):
        """Extract tip_length_m from nested config params."""
        config = {"tip_xml": {"params": {"tip_length_m": 0.08}}}
        self.assertAlmostEqual(sensor_tip_length_m(config), 0.08, places=8)

    def test_zero_length_uses_default(self):
        """Fall back to default when tip_length_m is zero."""
        config = {"tip_xml": {"params": {"tip_length_m": 0.0}}}
        expected = float(sensor_defaults.DEFAULT_TIP_LENGTH_M)
        self.assertAlmostEqual(sensor_tip_length_m(config), expected, places=8)


class TestSensorSurfaceHalfLengthM(unittest.TestCase):
    """Validate surface half-length computation with center/site override and fallback."""

    def test_explicit_center_and_site_z(self):
        """Compute half-length from tip_center_z and touch_site_z difference."""
        config = {"tip_xml": {"params": {"tip_center_z": 0.05, "touch_site_z": 0.02}}}
        result = sensor_surface_half_length_m(config)
        self.assertAlmostEqual(result, 0.03, places=8)

    def test_fallback_to_half_tip_length(self):
        """Fall back to half of sensor_tip_length_m when z params are absent."""
        config = {"tip_xml": {"params": {"tip_length_m": 0.06}}}
        result = sensor_surface_half_length_m(config)
        self.assertAlmostEqual(result, 0.03, places=8)

    def test_explicit_fallback_tip_length(self):
        """Use _tip_length_fallback parameter when provided."""
        result = sensor_surface_half_length_m({}, _tip_length_fallback=0.10)
        self.assertAlmostEqual(result, 0.05, places=8)

    def test_non_dict_config(self):
        """Fall back to default half tip length for non-dict config."""
        result = sensor_surface_half_length_m(None)
        expected = 0.5 * float(sensor_defaults.DEFAULT_TIP_LENGTH_M)
        self.assertAlmostEqual(result, expected, places=8)


if __name__ == "__main__":
    unittest.main()
