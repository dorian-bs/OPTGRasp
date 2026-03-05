"""Unit tests for design-space contract validation."""

import unittest

from robot_grasp.design_space.contracts import (
    DesignConstraints,
    DesignManifest,
    DesignSpaceContract,
    MorphologyParameter,
    SensorParameter,
    validate_manifest,
)


def _make_contract(**overrides):
    """Build a standard test contract with optional overrides."""
    defaults = dict(
        morphology=(
            MorphologyParameter(name="finger_length", lower=0.02, upper=0.10, units="m"),
            MorphologyParameter(name="finger_width", lower=0.005, upper=0.03, units="m"),
        ),
        sensing=(
            SensorParameter(name="tip_sensor", options=("N1", "G1", "Z1")),
            SensorParameter(name="base_sensor", options=("ideal", "N1")),
        ),
        constraints=DesignConstraints(max_sensor_channels=4),
    )
    defaults.update(overrides)
    return DesignSpaceContract(**defaults)


def _make_manifest(**overrides):
    """Build a valid manifest with optional overrides."""
    defaults = dict(
        design_id="test_001",
        robot_xml="pincer_5d.xml",
        morphology_values={"finger_length": 0.05, "finger_width": 0.01},
        sensor_choices={"tip_sensor": "N1", "base_sensor": "ideal"},
    )
    defaults.update(overrides)
    return DesignManifest(**defaults)


class TestValidateManifestValid(unittest.TestCase):
    """Valid manifests should produce no errors."""

    def test_valid_manifest_returns_empty_list(self):
        errors = validate_manifest(_make_manifest(), _make_contract())
        self.assertEqual(errors, [])

    def test_valid_at_boundary_values(self):
        manifest = _make_manifest(morphology_values={"finger_length": 0.02, "finger_width": 0.03})
        errors = validate_manifest(manifest, _make_contract())
        self.assertEqual(errors, [])

    def test_valid_with_all_sensor_options(self):
        for option in ("N1", "G1", "Z1"):
            manifest = _make_manifest(sensor_choices={"tip_sensor": option, "base_sensor": "ideal"})
            errors = validate_manifest(manifest, _make_contract())
            self.assertEqual(errors, [], f"Failed for option={option}")


class TestValidateManifestMorphology(unittest.TestCase):
    """Morphology parameter validation."""

    def test_out_of_bounds_low(self):
        manifest = _make_manifest(morphology_values={"finger_length": 0.01, "finger_width": 0.01})
        errors = validate_manifest(manifest, _make_contract())
        self.assertEqual(len(errors), 1)
        self.assertIn("out of bounds", errors[0])
        self.assertIn("finger_length", errors[0])

    def test_out_of_bounds_high(self):
        manifest = _make_manifest(morphology_values={"finger_length": 0.05, "finger_width": 0.05})
        errors = validate_manifest(manifest, _make_contract())
        self.assertEqual(len(errors), 1)
        self.assertIn("finger_width", errors[0])

    def test_unknown_parameter(self):
        manifest = _make_manifest(morphology_values={"finger_length": 0.05, "unknown_param": 1.0})
        errors = validate_manifest(manifest, _make_contract())
        self.assertEqual(len(errors), 1)
        self.assertIn("unknown morphology parameter", errors[0])

    def test_multiple_errors(self):
        manifest = _make_manifest(
            morphology_values={"finger_length": 999.0, "finger_width": -1.0}
        )
        errors = validate_manifest(manifest, _make_contract())
        self.assertEqual(len(errors), 2)


class TestValidateManifestSensing(unittest.TestCase):
    """Sensor parameter validation."""

    def test_invalid_sensor_option(self):
        manifest = _make_manifest(sensor_choices={"tip_sensor": "INVALID", "base_sensor": "ideal"})
        errors = validate_manifest(manifest, _make_contract())
        self.assertEqual(len(errors), 1)
        self.assertIn("invalid sensor option", errors[0])

    def test_unknown_sensor_parameter(self):
        manifest = _make_manifest(
            sensor_choices={"tip_sensor": "N1", "base_sensor": "ideal", "mystery": "X"}
        )
        errors = validate_manifest(manifest, _make_contract())
        self.assertEqual(len(errors), 1)
        self.assertIn("unknown sensor parameter", errors[0])


class TestValidateManifestConstraints(unittest.TestCase):
    """Global constraint validation."""

    def test_channel_budget_exceeded(self):
        contract = _make_contract(constraints=DesignConstraints(max_sensor_channels=1))
        manifest = _make_manifest(sensor_choices={"tip_sensor": "N1", "base_sensor": "ideal"})
        errors = validate_manifest(manifest, contract)
        self.assertEqual(len(errors), 1)
        self.assertIn("sensor channel budget exceeded", errors[0])

    def test_channel_budget_not_set(self):
        contract = _make_contract(constraints=DesignConstraints(max_sensor_channels=None))
        manifest = _make_manifest(
            sensor_choices={"tip_sensor": "N1", "base_sensor": "ideal"}
        )
        errors = validate_manifest(manifest, contract)
        self.assertEqual(errors, [])

    def test_empty_manifest_valid_against_empty_contract(self):
        contract = DesignSpaceContract()
        manifest = DesignManifest(
            design_id="empty", robot_xml="empty.xml",
            morphology_values={}, sensor_choices={},
        )
        errors = validate_manifest(manifest, contract)
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
