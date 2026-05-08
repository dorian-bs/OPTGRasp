"""Regression and contract coverage for the R1/D1/H1 sensor families.

Role in runtime architecture:
    Verify forward-model physics, factory routing, saturation toggling, and
    reset semantics for the piezoresistive (R1), piezoelectric (D1), and
    Hall-effect (H1) sensor models.
Key collaborators:
    - ``robot_grasp.robotics.sensing.factory.build_sensor_processor``
    - ``robot_grasp.robotics.sensing.models.HallEffectSensor``
    - ``robot_grasp.robotics.sensing.models.PiezoelectricSensor``
    - ``robot_grasp.robotics.sensing.models.PiezoresistiveSensor``
Invariants and safety constraints:
    - Each forward model must respect its physical monotonicity / dynamics
      contract documented in ``docs/design/sensor-modeling.md``.
    - Saturation must clamp outputs only when ``saturate_limits`` is True.
    - ``reset`` must restore the state required for repeatable read sequences.
"""


from __future__ import annotations

import math
import tempfile
import unittest
from pathlib import Path

import numpy as np

from robot_grasp.robotics.sensing.factory import (
    build_sensor_processor,
    infer_default_sensor_context,
)
from robot_grasp.robotics.sensing.models import (
    HallEffectSensor,
    PiezoelectricSensor,
    PiezoresistiveSensor,
)


class TestPiezoresistiveSensorR1(unittest.TestCase):
    """Validate the R1 piezoresistive sensor's forward and inverse paths."""

    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.tmpdir.name)

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def test_factory_routes_r1(self) -> None:
        """The factory builds a PiezoresistiveSensor when the model is R1."""
        sensor, cfg, ctx = build_sensor_processor("probe", "R1", self.data_dir)
        self.assertIsInstance(sensor, PiezoresistiveSensor)
        self.assertEqual(cfg["model"], "R1")
        self.assertTrue(ctx["is_electrical"])

    def test_voltage_increases_with_force(self) -> None:
        """R1 divider voltage is monotone non-decreasing in applied force."""
        sensor = PiezoresistiveSensor()
        forces = np.linspace(0.0, 5.0, 11)
        voltages = [sensor.read(float(f)) for f in forces]
        for prev, curr in zip(voltages, voltages[1:]):
            self.assertLessEqual(prev, curr + 1e-9)

    def test_round_trip_force_inversion(self) -> None:
        """infer_force recovers the applied force within tolerance."""
        sensor = PiezoresistiveSensor(noise_v_rms=0.0)
        for f in (0.5, 1.0, 2.5):
            v = sensor.read(f)
            f_est = sensor.infer_force(v)
            self.assertAlmostEqual(f, f_est, places=6)

    def test_zero_force_returns_no_load_voltage(self) -> None:
        """At F=0 the divider voltage equals V_cc * R_fixed / (R_fixed + R0)."""
        sensor = PiezoresistiveSensor()
        v0 = sensor.read(0.0)
        expected = sensor.v_cc_v * sensor.r_fixed_ohms / (sensor.r_fixed_ohms + sensor.r0_ohms)
        self.assertAlmostEqual(v0, expected, places=9)

    def test_saturation_clamps_voltage(self) -> None:
        """When saturate_limits is True the output respects max_voltage_v."""
        sensor = PiezoresistiveSensor(max_voltage_v=2.0)
        v = sensor.read(1.0e6)
        self.assertLessEqual(v, 2.0 + 1e-9)

    def test_hysteresis_loop_produces_unloading_lag(self) -> None:
        """Unloading voltage at the same force is no greater than loading."""
        sensor = PiezoresistiveSensor(hysteresis_fraction=0.2)
        v_load = sensor.read(2.0)
        _ = sensor.read(3.0)  # peak load
        v_unload = sensor.read(2.0)
        self.assertLessEqual(v_unload, v_load + 1e-12)

    def test_unloading_branch_inverse_tracks_high_static_force(self) -> None:
        sensor = PiezoresistiveSensor(hysteresis_fraction=0.2, noise_v_rms=0.0)
        _ = sensor.read(3.6)
        for f in (3.5, 3.25, 3.0, 2.75, 2.5):
            v = sensor.read(f)
            f_est = sensor.infer_force(v)
            self.assertAlmostEqual(f, f_est, places=6)

    def test_reset_restores_no_load_state(self) -> None:
        """After reset the previous-force state and last voltage match unloaded."""
        sensor = PiezoresistiveSensor()
        sensor.read(4.0)
        sensor.reset()
        self.assertEqual(sensor._prev_force, 0.0)
        self.assertAlmostEqual(sensor._last_effective_alpha, sensor.alpha)
        self.assertAlmostEqual(sensor._last_voltage, sensor._divider_voltage(0.0, sensor.alpha))


class TestPiezoelectricSensorD1(unittest.TestCase):
    """Validate the D1 piezoelectric sensor's high-pass dynamics."""

    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.tmpdir.name)

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def test_factory_routes_d1(self) -> None:
        """The factory builds a PiezoelectricSensor when the model is D1."""
        sensor, cfg, ctx = build_sensor_processor("probe", "D1", self.data_dir)
        self.assertIsInstance(sensor, PiezoelectricSensor)
        self.assertEqual(cfg["model"], "D1")
        self.assertTrue(ctx["is_electrical"])

    def test_static_force_decays_to_zero(self) -> None:
        """A held constant force produces an exponentially decaying voltage."""
        sensor = PiezoelectricSensor(d33_pcn=25.0, c_s_nf=1.5, r_i_gohm=0.1)
        # Step load.
        v0 = sensor.read(1.0, dt=1e-3)
        # Hold for many tau; output should decay.
        for _ in range(2000):
            v_hold = sensor.read(1.0, dt=1e-3)
        self.assertLess(abs(v_hold), 0.1 * abs(v0) + 1e-6)

    def test_step_voltage_matches_sensitivity(self) -> None:
        """A 1 N step from rest produces approximately d33*n/C_s volts (pre-decay)."""
        sensor = PiezoelectricSensor(d33_pcn=25.0, c_s_nf=1.5, r_i_gohm=10.0)
        v = sensor.read(1.0, dt=1e-6)  # tiny dt -> negligible decay
        expected = sensor.sensitivity_v_per_n  # d33*n/C_s
        self.assertAlmostEqual(v, expected, places=4)

    def test_zero_dt_holds_voltage(self) -> None:
        """When dt is None or zero the previous voltage is held verbatim."""
        sensor = PiezoelectricSensor()
        sensor.read(1.0, dt=1e-3)
        v_before = sensor._voltage_v
        v_after = sensor.read(2.0, dt=None)
        self.assertEqual(v_before, v_after)

    def test_no_input_yields_zero_voltage(self) -> None:
        """A fresh sensor reading 0 N at any dt stays at 0 V."""
        sensor = PiezoelectricSensor()
        for _ in range(10):
            v = sensor.read(0.0, dt=1e-3)
            self.assertAlmostEqual(v, 0.0, places=12)

    def test_infer_force_returns_leaky_integral(self) -> None:
        """infer_force returns the running leaky integral, never NaN."""
        sensor = PiezoelectricSensor(integrator_leak_tau_s=0.05)
        for _ in range(100):
            sensor.read(2.0, dt=1e-3)
        f_est = sensor.infer_force(sensor._voltage_v)
        self.assertTrue(math.isfinite(f_est))
        self.assertGreater(f_est, 0.0)

    def test_infer_force_uses_supplied_measurement_voltage(self) -> None:
        sensor = PiezoelectricSensor(noise_v_rms=0.0)
        clean_voltage = sensor.read(1.0, dt=1e-3)
        clean_estimate = sensor.infer_force(clean_voltage)

        noisy_estimate = sensor.infer_force(clean_voltage + 0.05)

        self.assertGreater(noisy_estimate, clean_estimate + 1.0)

    def test_repeated_infer_force_does_not_double_integrate_same_step(self) -> None:
        sensor = PiezoelectricSensor(noise_v_rms=0.0)
        noisy_voltage = sensor.read(1.0, dt=1e-3) + 0.05

        first_estimate = sensor.infer_force(noisy_voltage)
        second_estimate = sensor.infer_force(noisy_voltage)

        self.assertAlmostEqual(first_estimate, second_estimate, places=12)

    def test_reset_clears_state(self) -> None:
        """After reset the voltage, integrator, and previous force are cleared."""
        sensor = PiezoelectricSensor()
        sensor.read(3.0, dt=1e-3)
        sensor.reset()
        self.assertEqual(sensor._voltage_v, 0.0)
        self.assertEqual(sensor._integrated_force_n, 0.0)
        self.assertEqual(sensor._prev_force_n, 0.0)


class TestHallEffectSensorH1(unittest.TestCase):
    """Validate the H1 Hall-effect sensor's dipole physics and graceful fallback."""

    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.tmpdir.name)

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def test_factory_routes_h1(self) -> None:
        """The factory builds a HallEffectSensor when the model is H1."""
        sensor, cfg, ctx = build_sensor_processor("probe", "H1", self.data_dir)
        self.assertIsInstance(sensor, HallEffectSensor)
        self.assertEqual(cfg["model"], "H1")
        self.assertTrue(ctx["is_electrical"])

    def test_signal_vector_has_three_axes(self) -> None:
        """signal_vector returns the (Vx, Vy, Vz) Hall voltages."""
        sensor = HallEffectSensor()
        sensor.read(1.0, context={"compression_depth_m": 0.001, "contact_xy": [1.0, -1.0]})
        vec = sensor.signal_vector()
        self.assertEqual(vec.shape, (3,))

    def test_field_decreases_with_distance(self) -> None:
        """Larger compression -> magnet pushed away -> |Bz| should decrease.

        Compression is derived from the applied force (k_elast model); the
        ``compression_depth_m`` context entry is intentionally ignored to avoid
        mixing the MuJoCo penetration depth with the sensor's own stiffness.
        """
        sensor = HallEffectSensor(saturate_limits=False, max_voltage_v=None, min_voltage_v=None)
        v_close = sensor.read(0.0, context={"contact_xy": [0.0, 0.0]})
        sensor.reset()
        v_far = sensor.read(1.0, context={"contact_xy": [0.0, 0.0]})
        self.assertGreater(abs(v_close), abs(v_far))

    def test_axial_round_trip(self) -> None:
        """Axial (x=y=0) reading round-trips through infer_force within tolerance."""
        sensor = HallEffectSensor(saturate_limits=False)
        applied_n = 0.5
        v = sensor.read(applied_n, context={"contact_xy": [0.0, 0.0]})
        f_est = sensor.infer_force(v)
        self.assertAlmostEqual(applied_n, f_est, places=4)

    def test_missing_contact_xy_falls_back_to_axial(self) -> None:
        """Without contact_xy in context the reading collapses to single-axis Bz."""
        sensor = HallEffectSensor()
        v_with = sensor.read(1.0, context={"compression_depth_m": 0.001, "contact_xy": [0.0, 0.0]})
        sensor.reset()
        v_without = sensor.read(1.0, context={"compression_depth_m": 0.001})
        self.assertAlmostEqual(v_with, v_without, places=9)

    def test_saturation_clamps_voltage(self) -> None:
        """Saturation enforces the max_voltage_v ceiling on the scalar output."""
        sensor = HallEffectSensor(max_voltage_v=1.0, min_voltage_v=-1.0)
        v = sensor.read(0.0, context={"compression_depth_m": 0.0, "contact_xy": [0.0, 0.0]})
        self.assertLessEqual(v, 1.0 + 1e-9)
        self.assertGreaterEqual(v, -1.0 - 1e-9)

    def test_reset_clears_field_and_voltage(self) -> None:
        """After reset the cached field and voltage vectors are zero."""
        sensor = HallEffectSensor()
        sensor.read(1.0, context={"compression_depth_m": 0.001, "contact_xy": [0.0, 0.0]})
        sensor.reset()
        self.assertTrue(np.allclose(sensor._last_field_t, 0.0))
        self.assertTrue(np.allclose(sensor._last_voltage_v, 0.0))


class TestSensorPackagePublicSurface(unittest.TestCase):
    """Guard the canonical import surface of robot_grasp.robotics.sensing.models."""

    def test_legacy_symbols_still_importable(self) -> None:
        """Phase-0 split must keep all pre-existing public names importable."""
        from robot_grasp.robotics.sensing import models as sensor_models

        for name in (
            "BaseSensor",
            "IdealSensor",
            "PassiveMechanicalSensor",
            "AnalyticalPneumaticSensor",
            "SurrogateSensor",
        ):
            self.assertTrue(hasattr(sensor_models, name), f"missing legacy export: {name}")

    def test_new_sensor_symbols_exported(self) -> None:
        """R1/D1/H1 model classes are exported from the models package."""
        from robot_grasp.robotics.sensing import models as sensor_models

        for name in ("PiezoresistiveSensor", "PiezoelectricSensor", "HallEffectSensor"):
            self.assertTrue(hasattr(sensor_models, name), f"missing new export: {name}")


class TestSensorContextDefaults(unittest.TestCase):
    """Default sensor context dict reflects the new family taxonomy."""

    def test_resistive_context_marks_electrical(self) -> None:
        """R1 default context has is_electrical=True and benchmark_mode=resistive."""
        ctx = infer_default_sensor_context("R1")
        self.assertTrue(ctx["is_electrical"])
        self.assertEqual(ctx["benchmark_mode"], "resistive")

    def test_piezoelectric_context_marks_electrical(self) -> None:
        """D1 default context has is_electrical=True and benchmark_mode=piezoelectric."""
        ctx = infer_default_sensor_context("D1")
        self.assertTrue(ctx["is_electrical"])
        self.assertEqual(ctx["benchmark_mode"], "piezoelectric")

    def test_hall_context_marks_electrical(self) -> None:
        """H1 default context has is_electrical=True and benchmark_mode=hall."""
        ctx = infer_default_sensor_context("H1")
        self.assertTrue(ctx["is_electrical"])
        self.assertEqual(ctx["benchmark_mode"], "hall")


if __name__ == "__main__":
    unittest.main()
