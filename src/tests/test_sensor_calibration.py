"""Calibration module coverage for material-to-MuJoCo conversion and sensor model inference.

Role in runtime architecture:
    Verifies deterministic behavior of contact impedance calibration, sensor
    model stem extraction, family inference, and material profile resolution.
Key collaborators:
    - ``robot_grasp.robotics.sensing.calibration``
    - ``robot_grasp.robotics.sensing.constants``
Invariants and safety constraints:
    - Calibration outputs must remain within physically motivated MuJoCo bounds.
    - Tests encode these bounds as explicit numeric assertions.
"""

import unittest

from robot_grasp.robotics.sensing.calibration import (
    _piecewise_linear,
    canonical_sensor_model_name,
    canonical_tip_body_type,
    canonical_tip_material_profile,
    default_processor_for_model,
    default_sensor_config_entry,
    default_tip_material_profile_for_family,
    export_defaults,
    infer_sensor_family,
    sensor_model_stem,
    solref_solimp_from_material,
    tip_contact_params_for_material_profile,
    tip_material_profile_params,
)
from robot_grasp.robotics.sensing.constants import (
    DEFAULT_SENSOR_MODEL,
    DEFAULT_TIP_BODY_TYPE,
    DEFAULT_TIP_MATERIAL_PROFILE,
    TIP_MATERIAL_PROFILE_FORCE_TRACKING,
    TIP_MATERIAL_PROFILE_PASSIVE_STRUCTURAL,
    TIP_MATERIAL_PROFILE_SOFT_BIOMIMETIC,
)


class TestPiecewiseLinear(unittest.TestCase):
    """Validate piecewise-linear interpolation used by calibration curves."""

    def test_single_point_returns_y(self):
        """Return y-value of the single calibration point."""
        self.assertAlmostEqual(_piecewise_linear([(5.0, 3.0)], 10.0), 3.0)

    def test_below_range_clamps_to_first(self):
        """Clamp to first y-value when x is below the curve range."""
        pts = [(1.0, 10.0), (3.0, 30.0)]
        self.assertAlmostEqual(_piecewise_linear(pts, 0.0), 10.0)

    def test_above_range_clamps_to_last(self):
        """Clamp to last y-value when x is above the curve range."""
        pts = [(1.0, 10.0), (3.0, 30.0)]
        self.assertAlmostEqual(_piecewise_linear(pts, 5.0), 30.0)

    def test_midpoint_interpolation(self):
        """Interpolate linearly at the midpoint between two curve knots."""
        pts = [(0.0, 0.0), (1.0, 10.0)]
        self.assertAlmostEqual(_piecewise_linear(pts, 0.5), 5.0)

    def test_exact_knot_returns_knot_value(self):
        """Return exact knot y-value when x matches a knot x."""
        pts = [(0.0, 0.0), (0.5, 5.0), (1.0, 10.0)]
        self.assertAlmostEqual(_piecewise_linear(pts, 0.5), 5.0)

    def test_empty_curve_raises(self):
        """Raise ValueError for an empty calibration curve."""
        with self.assertRaises(ValueError):
            _piecewise_linear([], 0.5)

    def test_unsorted_points_are_handled(self):
        """Handle unsorted curve points by sorting internally."""
        pts = [(1.0, 10.0), (0.0, 0.0)]
        self.assertAlmostEqual(_piecewise_linear(pts, 0.5), 5.0)


class TestSensorModelStem(unittest.TestCase):
    """Validate sensor model stem normalization and prefix stripping."""

    def test_strips_path_and_extension(self):
        """Strip directory path and file extension from model name."""
        self.assertEqual(sensor_model_stem("path/to/sensor_N1.xml"), "N1")

    def test_strips_sensor_prefix(self):
        """Strip 'sensor_' prefix from model name."""
        self.assertEqual(sensor_model_stem("sensor_A2"), "A2")

    def test_empty_input(self):
        """Return empty string for empty model name."""
        self.assertEqual(sensor_model_stem(""), "")

    def test_none_input(self):
        """Return empty string for None model name."""
        self.assertEqual(sensor_model_stem(None), "")

    def test_plain_model_name(self):
        """Return the model name unchanged when no path or prefix."""
        self.assertEqual(sensor_model_stem("P1"), "P1")


class TestInferSensorFamily(unittest.TestCase):
    """Validate sensor family inference from model name strings."""

    def test_ideal_model(self):
        """Infer IDEAL family from the default sensor model name."""
        self.assertEqual(infer_sensor_family("ideal"), "IDEAL")

    def test_n1_model(self):
        """Infer N1 family from 'N1_custom' model string."""
        self.assertEqual(infer_sensor_family("N1_custom"), "N1")

    def test_a2_with_path(self):
        """Infer A2 family from path-prefixed model name."""
        self.assertEqual(infer_sensor_family("models/sensor_A2_v2.xml"), "A2")

    def test_empty_returns_empty(self):
        """Return empty string for empty model name."""
        self.assertEqual(infer_sensor_family(""), "")


class TestCanonicalSensorModelName(unittest.TestCase):
    """Validate canonical sensor model name resolution."""

    def test_ideal_stays_ideal(self):
        """Canonicalize 'ideal' to the default sensor model constant."""
        self.assertEqual(canonical_sensor_model_name("ideal"), DEFAULT_SENSOR_MODEL)

    def test_known_family_uppercased(self):
        """Canonicalize known family stems to uppercase."""
        self.assertEqual(canonical_sensor_model_name("sensor_N1.xml"), "N1")
        self.assertEqual(canonical_sensor_model_name("sensor_A2.xml"), "A2")
        self.assertEqual(canonical_sensor_model_name("sensor_P1.xml"), "P1")

    def test_empty_returns_default(self):
        """Return default model name for empty input."""
        self.assertEqual(canonical_sensor_model_name(""), DEFAULT_SENSOR_MODEL)


class TestDefaultProcessorForModel(unittest.TestCase):
    """Validate processor resolution for sensor model names."""

    def test_ideal_returns_ideal(self):
        """Return 'ideal' processor for the ideal model."""
        self.assertEqual(default_processor_for_model("ideal"), DEFAULT_SENSOR_MODEL)

    def test_n1_returns_analytical(self):
        """Return 'analytical' processor for N1 model."""
        self.assertEqual(default_processor_for_model("N1"), "analytical")

    def test_a2_returns_surrogate(self):
        """Return 'surrogate' processor for A2 model."""
        self.assertEqual(default_processor_for_model("A2"), "surrogate")

    def test_p1_returns_passive(self):
        """Return 'passive' processor for P1 model."""
        self.assertEqual(default_processor_for_model("P1"), "passive")

    def test_unknown_returns_auto(self):
        """Return 'auto' for unknown model names."""
        self.assertEqual(default_processor_for_model("XYZ_custom"), "auto")


class TestCanonicalTipMaterialProfile(unittest.TestCase):
    """Validate material profile alias canonicalization."""

    def test_empty_returns_default(self):
        """Return default profile for empty string."""
        self.assertEqual(canonical_tip_material_profile(""), DEFAULT_TIP_MATERIAL_PROFILE)

    def test_none_returns_default(self):
        """Return default profile for None input."""
        self.assertEqual(canonical_tip_material_profile(None), DEFAULT_TIP_MATERIAL_PROFILE)

    def test_known_alias_n1(self):
        """Resolve 'n1' alias to force_tracking profile."""
        self.assertEqual(canonical_tip_material_profile("n1"), TIP_MATERIAL_PROFILE_FORCE_TRACKING)

    def test_known_alias_a2(self):
        """Resolve 'a2' alias to soft_biomimetic profile."""
        self.assertEqual(canonical_tip_material_profile("a2"), TIP_MATERIAL_PROFILE_SOFT_BIOMIMETIC)

    def test_unknown_alias_returns_default(self):
        """Return default profile for unrecognized alias."""
        self.assertEqual(canonical_tip_material_profile("unknown_alias"), DEFAULT_TIP_MATERIAL_PROFILE)


class TestCanonicalTipBodyType(unittest.TestCase):
    """Validate tip body type alias resolution."""

    def test_empty_returns_default(self):
        """Return default body type for empty string."""
        self.assertEqual(canonical_tip_body_type(""), DEFAULT_TIP_BODY_TYPE)

    def test_flexcomp_alias(self):
        """Resolve 'flexcomp' alias to canonical flexcomp type."""
        self.assertEqual(canonical_tip_body_type("flexcomp"), "flexcomp")

    def test_basic_soft_alias(self):
        """Resolve 'basic_soft' alias to canonical basic_soft type."""
        self.assertEqual(canonical_tip_body_type("basic_soft"), "basic_soft")

    def test_unknown_returns_default(self):
        """Return default body type for unknown alias."""
        self.assertEqual(canonical_tip_body_type("rigid_mesh"), DEFAULT_TIP_BODY_TYPE)


class TestSolrefSolimpFromMaterial(unittest.TestCase):
    """Validate MuJoCo contact impedance calibration from material properties."""

    def test_default_material_returns_valid_strings(self):
        """Return space-separated solref and solimp strings for default material."""
        solref, solimp = solref_solimp_from_material(
            young=2.4e4, damping=0.06, poisson=0.35,
        )
        self.assertIsInstance(solref, str)
        self.assertIsInstance(solimp, str)
        solref_parts = solref.split()
        solimp_parts = solimp.split()
        self.assertEqual(len(solref_parts), 2)
        self.assertEqual(len(solimp_parts), 5)

    def test_solref_time_within_bounds(self):
        """Verify solref time component stays within [0.006, 0.060]."""
        solref, _ = solref_solimp_from_material(
            young=2.4e4, damping=0.06, poisson=0.35,
        )
        time_val = float(solref.split()[0])
        self.assertGreaterEqual(time_val, 0.006)
        self.assertLessEqual(time_val, 0.060)

    def test_solref_dampratio_within_bounds(self):
        """Verify solref dampratio component stays within [0.5, 1.45]."""
        solref, _ = solref_solimp_from_material(
            young=2.4e4, damping=0.06, poisson=0.35,
        )
        dampratio = float(solref.split()[1])
        self.assertGreaterEqual(dampratio, 0.5)
        self.assertLessEqual(dampratio, 1.45)

    def test_extreme_stiffness_stays_bounded(self):
        """Verify extreme Young's modulus still produces bounded outputs."""
        solref, solimp = solref_solimp_from_material(
            young=2e5, damping=0.35, poisson=0.49,
        )
        time_val = float(solref.split()[0])
        self.assertGreaterEqual(time_val, 0.006)
        self.assertLessEqual(time_val, 0.060)

    def test_soft_material_stays_bounded(self):
        """Verify very soft material still produces bounded outputs."""
        solref, solimp = solref_solimp_from_material(
            young=1e3, damping=0.0, poisson=0.0,
        )
        time_val = float(solref.split()[0])
        self.assertGreaterEqual(time_val, 0.006)
        self.assertLessEqual(time_val, 0.060)


class TestTipContactParamsForMaterialProfile(unittest.TestCase):
    """Validate MuJoCo contact parameter generation from material profiles."""

    def test_balanced_profile_keys(self):
        """Verify balanced profile produces all expected contact parameter keys."""
        params = tip_contact_params_for_material_profile("balanced")
        self.assertIn("solref", params)
        self.assertIn("solimp", params)
        self.assertIn("friction", params)
        self.assertIn("conaffinity", params)

    def test_returns_string_values(self):
        """Verify all contact parameter values are strings."""
        params = tip_contact_params_for_material_profile("balanced")
        for key, val in params.items():
            self.assertIsInstance(val, str, f"{key} should be a string")


class TestDefaultSensorConfigEntry(unittest.TestCase):
    """Validate normalized sensor config entry construction."""

    def test_default_entry_has_model_and_channel(self):
        """Return entry with model and channel keys."""
        entry = default_sensor_config_entry()
        self.assertIn("model", entry)
        self.assertIn("channel", entry)
        self.assertEqual(entry["channel"], 0)

    def test_include_processor_flag(self):
        """Include processor key when flag is set."""
        entry = default_sensor_config_entry("N1", include_processor=True)
        self.assertIn("processor", entry)
        self.assertEqual(entry["processor"], "analytical")

    def test_custom_channel(self):
        """Respect explicit channel parameter."""
        entry = default_sensor_config_entry(channel=3)
        self.assertEqual(entry["channel"], 3)


class TestExportDefaults(unittest.TestCase):
    """Validate deep-copy export of grouped sensing defaults."""

    def test_returns_dict(self):
        """Return a dict containing known section keys."""
        result = export_defaults()
        self.assertIsInstance(result, dict)
        self.assertIn("sensor_model", result)
        self.assertIn("tip_backend", result)

    def test_deep_copy_independence(self):
        """Verify exported dict is independent from source data."""
        a = export_defaults()
        b = export_defaults()
        a["sensor_model"]["default_sensor_model"] = "MODIFIED"
        self.assertNotEqual(
            b["sensor_model"]["default_sensor_model"], "MODIFIED"
        )


class TestDefaultTipMaterialProfileForFamily(unittest.TestCase):
    """Validate per-family default material profile resolution."""

    def test_n1_family(self):
        """Return force_tracking for N1 family."""
        self.assertEqual(
            default_tip_material_profile_for_family("N1"),
            TIP_MATERIAL_PROFILE_FORCE_TRACKING,
        )

    def test_p1_family(self):
        """Return passive_structural for P1 family."""
        self.assertEqual(
            default_tip_material_profile_for_family("P1"),
            TIP_MATERIAL_PROFILE_PASSIVE_STRUCTURAL,
        )

    def test_unknown_family_returns_default(self):
        """Return default profile for unrecognized family name."""
        result = default_tip_material_profile_for_family("UNKNOWN")
        self.assertEqual(result, DEFAULT_TIP_MATERIAL_PROFILE)


if __name__ == "__main__":
    unittest.main()
