"""Actuator control inference coverage for MuJoCo model and raw XML extraction.

Role in runtime architecture:
    Verifies deterministic behavior of actuator control inference used during
    environment setup to populate UI control widgets and runtime control specs.
Key collaborators:
    - ``robot_grasp.robotics.control.inference.actuator_controls``
    - ``robot_grasp.config.xml.parser`` (mocked for XML fallback path)
Invariants and safety constraints:
    - Inference must produce deterministic results for fixed model and XML inputs.
    - Tests mock MuJoCo model compilation and XML parsing to avoid requiring
      real model files.
"""

import unittest
import xml.etree.ElementTree as ET
from unittest import mock

from robot_grasp.robotics.control.inference.actuator_controls import (
    _default_from_bounds,
    _is_lift_name,
    _parse_ctrlrange,
    _spec_from_row,
    infer_runtime_actuator_controls,
    infer_xml_actuator_controls,
)


class TestParseCtrlrange(unittest.TestCase):
    """Validate ctrlrange string parsing into float tuples."""

    def test_valid_range(self):
        """Parse a standard 'lo hi' control range string."""
        result = _parse_ctrlrange("-1.0 1.0")
        self.assertEqual(result, (-1.0, 1.0))

    def test_swapped_range_corrected(self):
        """Swap lo and hi when hi < lo."""
        result = _parse_ctrlrange("5.0 -5.0")
        self.assertEqual(result, (-5.0, 5.0))

    def test_empty_string_returns_none(self):
        """Return None for empty ctrlrange string."""
        self.assertIsNone(_parse_ctrlrange(""))

    def test_none_input_returns_none(self):
        """Return None for None ctrlrange input."""
        self.assertIsNone(_parse_ctrlrange(None))

    def test_single_value_returns_none(self):
        """Return None when only one value is provided."""
        self.assertIsNone(_parse_ctrlrange("1.0"))

    def test_non_numeric_returns_none(self):
        """Return None when values are not numeric."""
        self.assertIsNone(_parse_ctrlrange("abc def"))

    def test_extra_values_ignored(self):
        """Parse first two values and ignore extras."""
        result = _parse_ctrlrange("-2.0 2.0 99.0")
        self.assertEqual(result, (-2.0, 2.0))


class TestDefaultFromBounds(unittest.TestCase):
    """Validate default value computation from control bounds."""

    def test_zero_in_range(self):
        """Return 0.0 when zero is within the bounds."""
        self.assertEqual(_default_from_bounds(-1.0, 1.0), 0.0)

    def test_positive_only_range(self):
        """Return midpoint when both bounds are positive."""
        self.assertAlmostEqual(_default_from_bounds(2.0, 4.0), 3.0)

    def test_negative_only_range(self):
        """Return midpoint when both bounds are negative."""
        self.assertAlmostEqual(_default_from_bounds(-4.0, -2.0), -3.0)

    def test_zero_at_lower_bound(self):
        """Return 0.0 when lower bound is exactly zero."""
        self.assertEqual(_default_from_bounds(0.0, 5.0), 0.0)


class TestIsLiftName(unittest.TestCase):
    """Validate lift actuator detection from name and joint strings."""

    def test_lift_in_name(self):
        """Detect 'lift' in actuator name."""
        self.assertTrue(_is_lift_name("lift_motor", ""))

    def test_z_in_joint(self):
        """Detect 'z' in joint name."""
        self.assertTrue(_is_lift_name("motor_1", "z_joint"))

    def test_height_in_name(self):
        """Detect 'height' in actuator name."""
        self.assertTrue(_is_lift_name("height_ctrl", ""))

    def test_elev_in_name(self):
        """Detect 'elev' in actuator name."""
        self.assertTrue(_is_lift_name("elev_motor", "joint_a"))

    def test_non_lift_name(self):
        """Return False for names without lift-related tokens."""
        self.assertFalse(_is_lift_name("left_finger", "finger_joint"))


class TestSpecFromRow(unittest.TestCase):
    """Validate actuator spec dict construction."""

    def test_basic_spec(self):
        """Construct spec dict with correct keys and types."""
        spec = _spec_from_row("left_j1", "position", "joint_j1", -1.0, 1.0)
        self.assertEqual(spec["actuator_name"], "left_j1")
        self.assertEqual(spec["actuator_type"], "position")
        self.assertEqual(spec["joint_name"], "joint_j1")
        self.assertAlmostEqual(spec["min_value"], -1.0)
        self.assertAlmostEqual(spec["max_value"], 1.0)
        self.assertAlmostEqual(spec["default_value"], 0.0)
        self.assertFalse(spec["is_lift"])

    def test_lift_actuator_detected(self):
        """Mark actuator as lift when name contains 'lift'."""
        spec = _spec_from_row("lift_motor", "position", "z_joint", 0.0, 0.5)
        self.assertTrue(spec["is_lift"])


class TestInferXmlActuatorControls(unittest.TestCase):
    """Validate actuator control inference from raw XML."""

    def _make_xml_root(self, actuator_xml: str) -> ET.Element:
        """Build an XML root element with an actuator block."""
        return ET.fromstring(f"<mujoco>{actuator_xml}</mujoco>")

    def test_basic_position_actuator(self):
        """Infer single position actuator from XML."""
        root = self._make_xml_root(
            '<actuator><position name="left_j1" joint="j1" ctrlrange="-1.0 1.0"/></actuator>'
        )
        with mock.patch(
            "robot_grasp.robotics.control.inference.actuator_controls.parse_xml_root",
            return_value=root,
        ):
            specs = infer_xml_actuator_controls("dummy.xml")

        self.assertEqual(len(specs), 1)
        self.assertEqual(specs[0]["actuator_name"], "left_j1")
        self.assertEqual(specs[0]["actuator_type"], "position")
        self.assertAlmostEqual(specs[0]["min_value"], -1.0)
        self.assertAlmostEqual(specs[0]["max_value"], 1.0)

    def test_missing_ctrlrange_uses_default(self):
        """Fall back to (-1.0, 1.0) when ctrlrange attribute is absent."""
        root = self._make_xml_root(
            '<actuator><motor name="grip" joint="grip_joint"/></actuator>'
        )
        with mock.patch(
            "robot_grasp.robotics.control.inference.actuator_controls.parse_xml_root",
            return_value=root,
        ):
            specs = infer_xml_actuator_controls("dummy.xml")

        self.assertEqual(len(specs), 1)
        self.assertAlmostEqual(specs[0]["min_value"], -1.0)
        self.assertAlmostEqual(specs[0]["max_value"], 1.0)

    def test_no_actuator_block_returns_empty(self):
        """Return empty list when XML has no actuator block."""
        root = ET.fromstring("<mujoco><worldbody/></mujoco>")
        with mock.patch(
            "robot_grasp.robotics.control.inference.actuator_controls.parse_xml_root",
            return_value=root,
        ):
            specs = infer_xml_actuator_controls("dummy.xml")

        self.assertEqual(specs, [])

    def test_xml_root_none_returns_empty(self):
        """Return empty list when XML root cannot be parsed."""
        with mock.patch(
            "robot_grasp.robotics.control.inference.actuator_controls.parse_xml_root",
            return_value=None,
        ):
            specs = infer_xml_actuator_controls("missing.xml")

        self.assertEqual(specs, [])

    def test_multiple_actuators(self):
        """Infer multiple actuators from XML with correct ordering."""
        root = self._make_xml_root(
            '<actuator>'
            '<position name="left_j1" joint="lj1" ctrlrange="0 1"/>'
            '<position name="right_j1" joint="rj1" ctrlrange="0 1"/>'
            '</actuator>'
        )
        with mock.patch(
            "robot_grasp.robotics.control.inference.actuator_controls.parse_xml_root",
            return_value=root,
        ):
            specs = infer_xml_actuator_controls("dummy.xml")

        self.assertEqual(len(specs), 2)
        self.assertEqual(specs[0]["actuator_name"], "left_j1")
        self.assertEqual(specs[1]["actuator_name"], "right_j1")

    def test_lift_actuator_identified_in_xml(self):
        """Mark lift actuator when name contains 'lift'."""
        root = self._make_xml_root(
            '<actuator><position name="lift_motor" joint="lift_joint" ctrlrange="0 0.5"/></actuator>'
        )
        with mock.patch(
            "robot_grasp.robotics.control.inference.actuator_controls.parse_xml_root",
            return_value=root,
        ):
            specs = infer_xml_actuator_controls("dummy.xml")

        self.assertTrue(specs[0]["is_lift"])


class TestInferRuntimeActuatorControls(unittest.TestCase):
    """Validate model-first XML-fallback strategy for actuator control inference."""

    def test_falls_back_to_xml_on_model_failure(self):
        """Fall back to XML inference when model compilation fails."""
        root = ET.fromstring(
            '<mujoco><actuator>'
            '<position name="xml_act" joint="j1" ctrlrange="-2 2"/>'
            '</actuator></mujoco>'
        )
        with mock.patch(
            "robot_grasp.robotics.control.inference.actuator_controls.mujoco"
        ) as mock_mj, mock.patch(
            "robot_grasp.robotics.control.inference.actuator_controls.parse_xml_root",
            return_value=root,
        ):
            mock_mj.MjModel.from_xml_path.side_effect = RuntimeError("compile failed")
            specs = infer_runtime_actuator_controls("dummy.xml")

        self.assertEqual(len(specs), 1)
        self.assertEqual(specs[0]["actuator_name"], "xml_act")


if __name__ == "__main__":
    unittest.main()
