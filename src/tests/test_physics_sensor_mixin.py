"""Unit tests for physics sensor mixin noise pipeline and force filtering.

Role in runtime architecture:
    Verifies deterministic behavior of noise injection, surrogate force
    estimation, tactile aggregation, and alpha-beta-gamma force filtering
    from the sensor mixin module.
Key collaborators:
    - ``robot_grasp.ui.runtime.physics.mixins.sensor.PhysicsThreadSensorMixin``
Invariants and safety constraints:
    - Noise pipeline must not produce NaN or infinite values.
    - Force filtering must remain bounded and converge.
    - Surrogate force estimation must handle edge cases gracefully.
"""

import math
import threading
import unittest
from types import SimpleNamespace

import numpy as np

from robot_grasp.robotics.sensing.models import PiezoelectricSensor
from robot_grasp.ui.runtime.physics.mixins.sensor import PhysicsThreadSensorMixin
from tests._test_helpers import DummyState
import robot_grasp.ui.runtime.shared.defaults as ui_defaults


class _SensorHarness(PhysicsThreadSensorMixin):
    """Minimal test harness that wires up attributes required by the mixin."""

    def __init__(self, **overrides):
        self.state = DummyState(
            lock=threading.Lock(),
            target_force=ui_defaults.DEFAULT_TARGET_FORCE,
            scenario_max_force_n=float(
                getattr(ui_defaults, "DEFAULT_SCENARIO_MAX_FORCE_N", 1.0)
            ),
        )
        self.control_rate = 50.0
        self._noise_rng = np.random.default_rng(42)
        self._sensor_noise_states = {}
        self._smart_force_velocity = 0.0
        self._smart_force_acceleration = 0.0
        self._smart_force_filter_initialized = False
        self._smart_force_filter_method_active = ""
        self._smart_force_filter_enabled = True
        self._smart_force_filter_method = "lpf"
        self._smart_force_alpha = 0.2
        self._smart_force_beta = 0.10
        self._smart_force_gamma = 0.01
        self.controller_rate_hz = 50.0
        self._controller_last_dt_s = 0.02
        self.active_sensor_config = {}
        self._surrogate_channels = frozenset()
        self._complex_channels = frozenset()

        self.sensor_noise_master_enabled = False
        for key in ("white", "pink", "quantization", "impulse"):
            setattr(self, f"sensor_noise_{key}_enabled", False)
            setattr(self, f"sensor_noise_{key}_scale", 0.0)

        for key, value in overrides.items():
            setattr(self, key, value)


# ---- Static / standalone method tests ----


class TestSurrogateForceFromNoisyReading(unittest.TestCase):
    """Validate surrogate force estimation edge cases."""

    def test_clean_zero_returns_ideal(self):
        """Validate zero clean reading returns ideal force unchanged."""
        result = PhysicsThreadSensorMixin._surrogate_force_from_noisy_reading(
            0.0, 0.5, 2.0,
        )
        self.assertAlmostEqual(result, 2.0)

    def test_equal_clean_and_noisy_returns_ideal(self):
        """Validate identical readings return the ideal force."""
        result = PhysicsThreadSensorMixin._surrogate_force_from_noisy_reading(
            1.0, 1.0, 3.0,
        )
        self.assertAlmostEqual(result, 3.0)

    def test_ratio_scales_ideal_force(self):
        """Validate noisy/clean ratio scales the ideal force."""
        result = PhysicsThreadSensorMixin._surrogate_force_from_noisy_reading(
            2.0, 4.0, 5.0,
        )
        self.assertAlmostEqual(result, 10.0)

    def test_ratio_clamp_prevents_extreme_values(self):
        """Validate ratio is clamped to [-3, 3]."""
        result = PhysicsThreadSensorMixin._surrogate_force_from_noisy_reading(
            0.001, 100.0, 1.0,
        )
        self.assertAlmostEqual(result, 3.0)

    def test_none_input_returns_none(self):
        """Validate non-numeric input returns None."""
        result = PhysicsThreadSensorMixin._surrogate_force_from_noisy_reading(
            None, 1.0, 1.0,
        )
        self.assertIsNone(result)


class TestAggregateTactileForce(unittest.TestCase):
    """Validate tactile force aggregation."""

    def test_empty_returns_zero(self):
        """Validate empty list returns zero force."""
        result = PhysicsThreadSensorMixin._aggregate_tactile_force([])
        self.assertAlmostEqual(result, 0.0)

    def test_single_positive_returns_value(self):
        """Validate single positive value returns that value."""
        result = PhysicsThreadSensorMixin._aggregate_tactile_force([2.5])
        self.assertAlmostEqual(result, 2.5)

    def test_negative_values_clamped_to_zero(self):
        """Validate negative force values are clamped to zero before averaging."""
        result = PhysicsThreadSensorMixin._aggregate_tactile_force([-1.0, 2.0])
        self.assertAlmostEqual(result, 1.0)

    def test_multiple_positives_averaged(self):
        """Validate multiple positive values are averaged."""
        result = PhysicsThreadSensorMixin._aggregate_tactile_force([1.0, 3.0, 5.0])
        self.assertAlmostEqual(result, 3.0)


# ---- Noise pipeline tests ----


class TestSensorNoiseTiming(unittest.TestCase):
    """Validate noise timing parameter computation."""

    def test_default_timing_ratio_is_unity(self):
        """Validate default timing produces dt_ratio of 1.0."""
        harness = _SensorHarness()
        timing = harness._sensor_noise_timing()
        self.assertAlmostEqual(timing["dt_ratio"], 1.0, places=3)
        self.assertAlmostEqual(timing["sqrt_dt_ratio"], 1.0, places=3)
        self.assertGreater(timing["dt_eff"], 0.0)
        self.assertGreater(timing["dt_nominal"], 0.0)

    def test_custom_sample_dt_changes_ratio(self):
        """Validate custom sample dt changes the ratio proportionally."""
        harness = _SensorHarness()
        nominal = 1.0 / harness.control_rate
        harness._sensor_noise_sample_dt_s = 2.0 * nominal
        timing = harness._sensor_noise_timing()
        self.assertAlmostEqual(timing["dt_ratio"], 2.0, places=3)


class TestApplySensorMeasurementNoise(unittest.TestCase):
    """Validate full noise pipeline injects bounded noise."""

    def test_no_components_enabled_returns_input(self):
        """Validate disabled noise returns input unchanged."""
        harness = _SensorHarness()
        components = {
            "white": {"enabled": False, "scale": 0.5},
            "pink": {"enabled": False, "scale": 0.5},
            "quantization": {"enabled": False, "scale": 0.5},
            "impulse": {"enabled": False, "scale": 0.5},
        }
        timing = harness._sensor_noise_timing()
        result = harness._apply_sensor_measurement_noise(
            "ch0", 5.0, components=components, timing=timing,
        )
        self.assertAlmostEqual(result, 5.0)

    def test_white_noise_changes_value(self):
        """Validate white noise alters the signal."""
        harness = _SensorHarness()
        components = {
            "white": {"enabled": True, "scale": 1.0},
            "pink": {"enabled": False, "scale": 0.0},
            "quantization": {"enabled": False, "scale": 0.0},
            "impulse": {"enabled": False, "scale": 0.0},
        }
        timing = harness._sensor_noise_timing()
        values = [
            harness._apply_sensor_measurement_noise(
                "ch0", 5.0, components=components, timing=timing,
            )
            for _ in range(50)
        ]
        self.assertTrue(any(abs(v - 5.0) > 1e-6 for v in values))
        for v in values:
            self.assertTrue(math.isfinite(v))

    def test_all_components_enabled_produces_finite_output(self):
        """Validate all noise components produce finite output."""
        harness = _SensorHarness()
        components = {
            "white": {"enabled": True, "scale": 0.5},
            "pink": {"enabled": True, "scale": 0.5},
            "quantization": {"enabled": True, "scale": 0.5},
            "impulse": {"enabled": True, "scale": 0.5},
        }
        timing = harness._sensor_noise_timing()
        for _ in range(100):
            result = harness._apply_sensor_measurement_noise(
                "ch0", 3.0, components=components, timing=timing,
            )
            self.assertTrue(math.isfinite(result))


class TestApplySensorNoiseLite(unittest.TestCase):
    """Validate the lite (white-only) noise path."""

    def test_lite_disabled_returns_input(self):
        """Validate disabled lite noise returns input unchanged."""
        harness = _SensorHarness()
        components = {"white": {"enabled": False, "scale": 0.5}}
        result = harness._apply_sensor_noise_lite("ch0", 4.0, components=components)
        self.assertAlmostEqual(result, 4.0)

    def test_lite_enabled_alters_value(self):
        """Validate enabled lite noise alters the value."""
        harness = _SensorHarness()
        components = {"white": {"enabled": True, "scale": 1.0}}
        values = [
            harness._apply_sensor_noise_lite("ch0", 4.0, components=components)
            for _ in range(50)
        ]
        self.assertTrue(any(abs(v - 4.0) > 1e-6 for v in values))


class TestComputeForceObservation(unittest.TestCase):
    """Validate force observation uses measurement-driven sensor inversion."""

    def test_d1_force_map_uses_noisy_runtime_voltage(self) -> None:
        harness = _SensorHarness()
        sensor = PiezoelectricSensor(noise_v_rms=0.0)
        clean_voltage = sensor.read(1.0, dt=1e-3)
        clean_estimate = sensor.infer_force(clean_voltage)

        channel = "tactile_left_tip"
        harness.sensor_layout = SimpleNamespace(tactile_channels=[channel])
        harness.env = SimpleNamespace(sensor_processors={channel: sensor})
        harness.sensor_force_signs = {}
        harness.tactile_force_sign = 1.0
        harness.active_sensor_config = {channel: {"model": "D1"}}
        harness._apply_sensor_measurement_noise = (
            lambda _channel, scalar, components=None, timing=None: scalar + 0.05
        )

        result = harness._compute_force_observation(
            {channel: clean_voltage, "__ideal_forces__": {channel: 1.0}},
            include_diagnostics=False,
        )
        tactile_adc = result[3]
        tactile_force = result[4]

        self.assertAlmostEqual(tactile_adc[channel], clean_voltage + 0.05)
        self.assertGreater(tactile_force[channel], clean_estimate + 1.0)


# ---- Force filtering tests ----


class TestControllerFilterForceContext(unittest.TestCase):
    """Validate force filtering context computation."""

    def test_context_returns_expected_keys(self):
        """Validate context dict contains all required keys."""
        harness = _SensorHarness()
        ctx = harness._controller_filter_force_context(raw=1.0, peak=1.0, x_prev=0.5)
        for key in ("force_ref", "force_cap", "innovation_scale", "zero_force_eps"):
            self.assertIn(key, ctx)
            self.assertTrue(math.isfinite(ctx[key]))

    def test_force_cap_exceeds_force_ref(self):
        """Validate force_cap is always larger than force_ref."""
        harness = _SensorHarness()
        ctx = harness._controller_filter_force_context(raw=2.0, peak=3.0, x_prev=1.5)
        self.assertGreater(ctx["force_cap"], ctx["force_ref"])

    def test_zero_inputs_still_produce_positive_bounds(self):
        """Validate zero raw/peak/prev still yield positive bounds."""
        harness = _SensorHarness()
        ctx = harness._controller_filter_force_context(raw=0.0, peak=0.0, x_prev=0.0)
        self.assertGreater(ctx["force_ref"], 0.0)
        self.assertGreater(ctx["force_cap"], 0.0)


class TestStabilizeSmartForce(unittest.TestCase):
    """Validate runtime force stabilization filter."""

    def test_lpf_first_call_returns_raw(self):
        """Validate first LPF call returns the raw value (initialization)."""
        harness = _SensorHarness()
        harness._smart_force_filter_method = "lpf"
        result = harness._stabilize_smart_force(2.0, 2.0)
        self.assertAlmostEqual(result, 2.0, places=5)

    def test_lpf_successive_calls_converge(self):
        """Validate successive LPF calls converge toward steady-state input."""
        harness = _SensorHarness()
        harness._smart_force_filter_method = "lpf"
        for _ in range(200):
            result = harness._stabilize_smart_force(5.0, 5.0)
        self.assertAlmostEqual(result, 5.0, places=2)

    def test_abg_first_call_returns_raw(self):
        """Validate first ABG call returns the raw value (initialization)."""
        harness = _SensorHarness()
        harness._smart_force_filter_method = "abg"
        result = harness._stabilize_smart_force(3.0, 3.0)
        self.assertAlmostEqual(result, 3.0, places=5)

    def test_abg_successive_calls_stay_finite(self):
        """Validate ABG filter stays finite under repeated constant input."""
        harness = _SensorHarness()
        harness._smart_force_filter_method = "abg"
        for _ in range(200):
            result = harness._stabilize_smart_force(4.0, 4.0)
        self.assertTrue(math.isfinite(result))
        self.assertGreater(result, 0.0)

    def test_robust_lpf_first_call_returns_raw(self):
        """Validate first robust LPF call returns the raw value."""
        harness = _SensorHarness()
        harness._smart_force_filter_method = "robust_lpf"
        result = harness._stabilize_smart_force(1.5, 1.5)
        self.assertAlmostEqual(result, 1.5, places=5)

    def test_filter_disabled_returns_raw(self):
        """Validate disabled filter returns the raw value directly."""
        harness = _SensorHarness()
        harness._smart_force_filter_enabled = False
        result = harness._stabilize_smart_force(7.0, 7.0)
        self.assertAlmostEqual(result, 7.0)

    def test_method_switch_reinitializes(self):
        """Validate switching filter method reinitializes state."""
        harness = _SensorHarness()
        harness._smart_force_filter_method = "lpf"
        harness._stabilize_smart_force(2.0, 2.0)
        self.assertTrue(harness._smart_force_filter_initialized)

        harness._smart_force_filter_method = "abg"
        result = harness._stabilize_smart_force(5.0, 5.0)
        # After switch, should reinitialize and return raw
        self.assertAlmostEqual(result, 5.0, places=4)

    def test_zero_force_converges_to_zero(self):
        """Validate filter converges to zero when raw force drops to zero."""
        harness = _SensorHarness()
        harness._smart_force_filter_method = "abg"
        # Prime with non-zero
        for _ in range(20):
            harness._stabilize_smart_force(2.0, 2.0)
        # Feed zero
        for _ in range(200):
            result = harness._stabilize_smart_force(0.0, 0.0)
        self.assertAlmostEqual(result, 0.0, places=2)


if __name__ == "__main__":
    unittest.main()
