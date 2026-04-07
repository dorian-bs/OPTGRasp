"""Regression and contract coverage for tests.test_sensor_presets.

Role in runtime architecture:
    Verifies deterministic behavior and regression contracts for runtime-critical modules.
Key collaborators:
    - `robot_grasp.robotics.sensing.defaults`
    - `robot_grasp.robotics.sensing.presets.auto_sensor_overrides_for_xml`
    - `robot_grasp.robotics.sensing.presets.recommended_model_for_sensor`
Invariants and safety constraints:
    - Tests should encode deterministic and realism-critical contracts as explicit assertions.
    - Avoid brittle checks that depend on nondeterministic ordering or timing side effects.
"""

import unittest
from types import SimpleNamespace
from unittest import mock

import pytest

from robot_grasp.robotics.sensing import defaults as sensor_defaults
from robot_grasp.robotics.sensing.presets import (
    auto_sensor_overrides_for_xml,
    recommended_model_for_sensor,
    sensor_preset_for_model,
)
from robot_grasp.robotics.sensing.utils import list_sensor_model_options


class TestSensorPresets(unittest.TestCase):
    """Validate sensor preset resolution, family defaults, and auto-override generation."""
    # test_sensor_model_stem, test_infer_sensor_family, test_canonical_sensor_model_name,
    # test_default_processor_for_model, test_canonical_tip_material_profile moved to
    # standalone parametrized functions below.

    def test_default_tip_material_profile_for_a2_family(self):
        """Validate default_tip_material_profile_for_family returns correct profile for A2."""
        self.assertEqual(
            sensor_defaults.default_tip_material_profile_for_family("A2"),
            sensor_defaults.TIP_MATERIAL_PROFILE_SOFT_BIOMIMETIC,
        )

    def test_model_options_include_phase1_families(self):
        """Validate model options include phase1 families."""
        options = list_sensor_model_options()
        self.assertIn("ideal", options)
        self.assertIn("P1", options)
        self.assertIn("N1", options)
        self.assertIn("A2", options)

    def test_sensor_preset_returns_phase1_n1_defaults(self):
        """Validate sensor preset returns phase1 n1 defaults."""
        cfg = sensor_preset_for_model("N1", sensor_name="tactile_left_tip")
        self.assertEqual(cfg.get("model"), "N1")
        self.assertEqual(cfg.get("processor"), "analytical")
        self.assertEqual(int(cfg.get("channel", -1)), 0)
        self.assertEqual(str(cfg.get("tip_body")), sensor_defaults.DEFAULT_TIP_BODY_TYPE)
        self.assertIn("analytical", cfg)
        tip_params = cfg.get("tip_xml", {}).get("params", {})
        self.assertEqual(
            str(tip_params.get("tip_material_profile")),
            sensor_defaults.default_tip_material_profile_for_family("N1"),
        )

    def test_sensor_preset_returns_phase1_a2_defaults(self):
        """Validate sensor preset returns phase1 a2 defaults."""
        cfg = sensor_preset_for_model("A2", sensor_name="tactile_left_tip")
        self.assertEqual(cfg.get("model"), "A2")
        self.assertEqual(cfg.get("processor"), "surrogate")
        self.assertEqual(str(cfg.get("tip_body")), sensor_defaults.DEFAULT_TIP_BODY_TYPE)
        self.assertIn("surrogate", cfg)
        tip_params = cfg.get("tip_xml", {}).get("params", {})
        self.assertEqual(
            str(tip_params.get("tip_material_profile")),
            sensor_defaults.default_tip_material_profile_for_family("A2"),
        )

    def test_sensor_preset_returns_ideal_tip_backend_defaults(self):
        """Validate sensor preset returns ideal tip backend defaults."""
        cfg = sensor_preset_for_model("ideal", sensor_name="tactile_left_tip")
        self.assertEqual(cfg.get("model"), "ideal")
        self.assertEqual(cfg.get("processor"), "ideal")
        self.assertEqual(str(cfg.get("tip_body")), sensor_defaults.DEFAULT_TIP_BODY_TYPE)
        tip_params = cfg.get("tip_xml", {}).get("params", {})
        self.assertEqual(
            str(tip_params.get("tip_material_profile")),
            sensor_defaults.default_tip_material_profile_for_family("ideal"),
        )

    def test_legacy_variant_names_are_no_longer_supported(self):
        """Validate legacy variant names are no longer supported."""
        n1_cfg = sensor_preset_for_model("N1_bent", sensor_name="tactile_left_tip")
        a2_cfg = sensor_preset_for_model("A2_straight", sensor_name="tactile_left_tip")
        self.assertEqual(n1_cfg.get("model"), "ideal")
        self.assertEqual(a2_cfg.get("model"), "ideal")

    def test_recommended_model_is_n1_for_tactile(self):
        """Validate recommended model is n1 for tactile."""
        self.assertEqual(
            recommended_model_for_sensor("tactile_left_tip"),
            "N1",
        )

    def test_auto_overrides_map_tactile_channels_to_n1(self):
        """Validate auto overrides map tactile channels to n1."""
        layout = SimpleNamespace(
            tactile_channels=["tactile_left_tip", "tactile_right_tip"],
            torque_left=[],
            torque_right=[],
            torque_channels=[],
        )

        with mock.patch("robot_grasp.robotics.sensing.presets.infer_sensor_layout", return_value=layout):
            overrides = auto_sensor_overrides_for_xml(
                xml_rel_path="pincer/pincer_hanging.xml",
                available_sensors=["tactile_left_tip", "tactile_right_tip"],
            )

        self.assertIn("tactile_left_tip", overrides)
        self.assertIn("tactile_right_tip", overrides)
        self.assertEqual(str(overrides["tactile_left_tip"].get("model")), "N1")
        self.assertEqual(str(overrides["tactile_right_tip"].get("model")), "N1")


class TestMaterialToContactCalibration(unittest.TestCase):
    """Validate material-to-contact parameter calibration monotonicity and physical bounds."""
    def test_solref_time_is_monotonic_with_stiffness(self):
        """Validate solref time is monotonic with stiffness."""
        baseline = dict(
            damping=0.09,
            poisson=0.35,
            tip_diameter_m=0.025,
            timestep_s=0.002,
            effective_mass_kg=0.012,
        )
        low_solref, low_solimp = sensor_defaults.solref_solimp_from_material(young=1.2e4, **baseline)
        high_solref, high_solimp = sensor_defaults.solref_solimp_from_material(young=8.0e4, **baseline)

        low_time = float(str(low_solref).split()[0])
        high_time = float(str(high_solref).split()[0])
        low_a = float(str(low_solimp).split()[0])
        high_a = float(str(high_solimp).split()[0])
        low_c = float(str(low_solimp).split()[2])
        high_c = float(str(high_solimp).split()[2])

        self.assertLess(high_time, low_time)
        self.assertGreater(high_a, low_a)
        self.assertLess(high_c, low_c)

    def test_conversion_changes_with_timestep_and_geometry(self):
        """Validate conversion changes with timestep and geometry."""
        material = dict(young=2.4e4, damping=0.08, poisson=0.35)

        ref_solref, ref_solimp = sensor_defaults.solref_solimp_from_material(
            **material,
            tip_diameter_m=0.025,
            timestep_s=0.002,
            effective_mass_kg=0.012,
        )
        slower_solref, slower_solimp = sensor_defaults.solref_solimp_from_material(
            **material,
            tip_diameter_m=0.025,
            timestep_s=0.004,
            effective_mass_kg=0.012,
        )
        larger_tip_solref, larger_tip_solimp = sensor_defaults.solref_solimp_from_material(
            **material,
            tip_diameter_m=0.03,
            timestep_s=0.002,
            effective_mass_kg=0.012,
        )

        self.assertNotEqual(ref_solref, slower_solref)
        self.assertNotEqual(ref_solimp, slower_solimp)
        self.assertNotEqual(ref_solref, larger_tip_solref)
        self.assertNotEqual(ref_solimp, larger_tip_solimp)

    def test_default_output_stays_within_expected_calibration_envelope(self):
        """Validate default output stays within expected calibration envelope."""
        solref, solimp = sensor_defaults.solref_solimp_from_material(
            young=5.0e4,
            damping=0.08,
            poisson=0.35,
        )
        time_s, damping_ratio = (float(tok) for tok in str(solref).split())
        a, b, c, d, _power = (float(tok) for tok in str(solimp).split())

        self.assertGreaterEqual(time_s, 0.012)
        self.assertLessEqual(time_s, 0.050)
        self.assertGreaterEqual(damping_ratio, 0.62)
        self.assertLessEqual(damping_ratio, 1.45)
        self.assertGreaterEqual(a, 0.76)
        self.assertLessEqual(a, 0.96)
        self.assertGreaterEqual(b, 0.9)
        self.assertLessEqual(b, 0.99)
        self.assertGreaterEqual(c, 0.0012)
        self.assertLessEqual(c, 0.0059)
        self.assertGreaterEqual(d, 0.4)
        self.assertLessEqual(d, 0.82)


if __name__ == "__main__":
    unittest.main()


# --- Standalone parametrized tests (extracted from TestSensorPresets for pytest.mark.parametrize support) ---


@pytest.mark.parametrize("input_name,expected_stem", [
    ("sensor_N1.mat", "N1"),
    ("models/sensor_A2.npz", "A2"),
])
def test_sensor_model_stem(input_name, expected_stem):
    """Validate sensor_model_stem extracts correct stem."""
    assert sensor_defaults.sensor_model_stem(input_name) == expected_stem


@pytest.mark.parametrize("input_name,expected_family", [
    ("ideal", "IDEAL"),
    ("N1_variant", "N1"),
])
def test_infer_sensor_family(input_name, expected_family):
    """Validate infer_sensor_family returns correct family."""
    assert sensor_defaults.infer_sensor_family(input_name) == expected_family


@pytest.mark.parametrize("input_name,expected_canonical", [
    ("sensor_P1.xml", "P1"),
    ("N1_straight", "N1_straight"),
    ("", "ideal"),
])
def test_canonical_sensor_model_name(input_name, expected_canonical):
    """Validate canonical_sensor_model_name returns correct name."""
    assert sensor_defaults.canonical_sensor_model_name(input_name) == expected_canonical


@pytest.mark.parametrize("model,expected_processor", [
    ("ideal", "ideal"),
    ("N1", "analytical"),
    ("N1_straight", "auto"),
])
def test_default_processor_for_model(model, expected_processor):
    """Validate default_processor_for_model returns correct processor."""
    assert sensor_defaults.default_processor_for_model(model) == expected_processor


@pytest.mark.parametrize("profile_input,expected_profile", [
    ("p1", "passive_structural"),
    ("human_touch", "human_touch"),
])
def test_canonical_tip_material_profile(profile_input, expected_profile):
    """Validate canonical_tip_material_profile returns correct profile."""
    assert sensor_defaults.canonical_tip_material_profile(profile_input) == expected_profile
