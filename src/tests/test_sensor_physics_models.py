"""Regression and contract coverage for tests.test_sensor_physics_models.

Role in runtime architecture:
    Verifies deterministic behavior and regression contracts for runtime-critical modules.
Key collaborators:
    - `robot_grasp.robotics.sensing.factory.SensorModelResolutionError`
    - `robot_grasp.robotics.sensing.factory.build_sensor_processor`
    - `robot_grasp.robotics.sensing.factory.infer_default_sensor_context`
    - `robot_grasp.robotics.sensing.factory.infer_is_ac_model`
Invariants and safety constraints:
    - Tests should encode deterministic and realism-critical contracts as explicit assertions.
    - Avoid brittle checks that depend on nondeterministic ordering or timing side effects.
"""

import tempfile
import unittest
import warnings
from pathlib import Path

import numpy as np

from robot_grasp.robotics.sensing.factory import (
    SensorModelResolutionError,
    build_sensor_processor,
    infer_default_sensor_context,
    infer_is_ac_model,
    infer_is_passive_model,
)
from robot_grasp.robotics.sensing.models import (
    AnalyticalPneumaticSensor,
    IdealSensor,
    PassiveMechanicalSensor,
    SurrogateSensor,
)


class TestSensorPhysicsModels(unittest.TestCase):
    """Validate sensor factory routing and model-family classification for all sensor types."""
    def test_factory_routes_passive_p1(self):
        """Validate factory routes passive p1 to PassiveMechanicalSensor."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            sensor, cfg, ctx = build_sensor_processor(
                sensor_name="tactile_left_tip",
                config_value={"model": "P1", "channel": 2},
                data_dir=tmp_dir,
                saturate_limits=False,
            )

        self.assertIsInstance(sensor, PassiveMechanicalSensor)
        self.assertEqual(str(cfg.get("model")), "P1")
        self.assertEqual(int(cfg.get("channel", -1)), 2)
        self.assertEqual(str(cfg.get("processor")), "passive")
        self.assertTrue(bool(ctx.get("is_passive", False)))

    def test_factory_routes_analytical_n1(self):
        """Validate factory routes analytical n1."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            sensor, cfg, _ = build_sensor_processor(
                sensor_name="tactile_left_tip",
                config_value={"model": "N1", "channel": 1},
                data_dir=tmp_dir,
                saturate_limits=False,
            )

        self.assertIsInstance(sensor, AnalyticalPneumaticSensor)
        self.assertEqual(str(cfg.get("processor")), "analytical")
        reading = float(sensor.read(1.2, context={"compression_depth_m": 0.0004}))
        inferred_force = float(sensor.infer_force(reading))
        self.assertGreaterEqual(reading, 0.0)
        self.assertGreaterEqual(inferred_force, 0.0)
        self.assertEqual(sensor.signal_vector().shape, (1,))

    def test_factory_saturation_toggle_controls_analytical_voltage_clipping(self):
        """Validate factory saturation toggle controls analytical voltage clipping."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            sat_sensor, sat_cfg, _ = build_sensor_processor(
                sensor_name="tactile_left_tip",
                config_value={
                    "model": "N1",
                    "channel": 0,
                    "analytical": {
                        "stiffness_n_per_m": 1.0,
                        "voltage_gain_v_per_m": 1000.0,
                        "min_voltage_v": 0.0,
                        "max_voltage_v": 1.0,
                        "depth_force_consistency_ratio": 1.0,
                        "depth_force_blend": 1.0,
                        "depth_dynamics_tau_s": 0.0,
                    },
                },
                data_dir=tmp_dir,
                saturate_limits=True,
            )
            unsat_sensor, unsat_cfg, _ = build_sensor_processor(
                sensor_name="tactile_left_tip",
                config_value={
                    "model": "N1",
                    "channel": 0,
                    "analytical": {
                        "stiffness_n_per_m": 1.0,
                        "voltage_gain_v_per_m": 1000.0,
                        "min_voltage_v": 0.0,
                        "max_voltage_v": 1.0,
                        "depth_force_consistency_ratio": 1.0,
                        "depth_force_blend": 1.0,
                        "depth_dynamics_tau_s": 0.0,
                    },
                },
                data_dir=tmp_dir,
                saturate_limits=False,
            )

        self.assertTrue(bool(sat_cfg.get("saturate_limits", False)))
        self.assertFalse(bool(unsat_cfg.get("saturate_limits", True)))

        # Very large depth-induced voltage saturates only when limits are enabled.
        sat_reading = float(sat_sensor.read(0.01, context={"compression_depth_m": 0.01}))
        unsat_reading = float(unsat_sensor.read(0.01, context={"compression_depth_m": 0.01}))
        self.assertAlmostEqual(sat_reading, 1.0, places=9)
        self.assertGreater(unsat_reading, 1.0)

    def test_factory_saturation_toggle_controls_surrogate_negative_force_clamp(self):
        """Validate factory saturation toggle controls surrogate negative force clamp."""
        with tempfile.TemporaryDirectory() as tmp_dir, warnings.catch_warnings(record=True) as captured:
            warnings.simplefilter("always")
            surrogate_cfg = {
                "model": "A2",
                "channel": 0,
                "surrogate": {"artifact_path": "does/not/exist/A2_surrogate.npz"},
            }
            sat_sensor, _, _ = build_sensor_processor(
                sensor_name="tactile_right_tip",
                config_value=surrogate_cfg,
                data_dir=tmp_dir,
                saturate_limits=True,
            )
            unsat_sensor, _, _ = build_sensor_processor(
                sensor_name="tactile_right_tip",
                config_value=surrogate_cfg,
                data_dir=tmp_dir,
                saturate_limits=False,
            )

        _ = sat_sensor.read(-0.5, context={"compression_depth_m": 0.0})
        _ = unsat_sensor.read(-0.5, context={"compression_depth_m": 0.0})

        self.assertEqual(float(sat_sensor.infer_force(0.0)), 0.0)
        self.assertLess(float(unsat_sensor.infer_force(0.0)), 0.0)
        self.assertTrue(any("deterministic fallback signal generator" in str(w.message) for w in captured))

    def test_analytical_n1_caps_depth_when_context_implies_force_far_above_input(self):
        """Validate analytical n1 caps depth when context implies force far above input."""
        sensor = AnalyticalPneumaticSensor(
            stiffness_n_per_m=3000.0,
            voltage_bias_v=0.0,
            voltage_gain_v_per_m=3000.0,
            voltage_quadratic_v_per_m2=0.0,
            depth_force_consistency_ratio=1.05,
            depth_force_blend=0.9,
            depth_dynamics_tau_s=0.0,
        )

        # Force-consistent depth is 1.0 / 3000, but contact context reports 3x.
        reading = float(sensor.read(1.0, context={"compression_depth_m": 0.001}))
        inferred_force = float(sensor.infer_force(reading))

        self.assertAlmostEqual(inferred_force, 1.005, places=6)

    def test_analytical_n1_depth_consistency_guard_can_be_disabled(self):
        """Validate analytical n1 depth consistency guard can be disabled."""
        sensor = AnalyticalPneumaticSensor(
            stiffness_n_per_m=3000.0,
            voltage_bias_v=0.0,
            voltage_gain_v_per_m=3000.0,
            voltage_quadratic_v_per_m2=0.0,
            depth_force_consistency_ratio=0.0,
            depth_force_blend=0.0,
            depth_dynamics_tau_s=0.0,
        )

        reading = float(sensor.read(1.0, context={"compression_depth_m": 0.001}))
        inferred_force = float(sensor.infer_force(reading))

        self.assertAlmostEqual(inferred_force, 3.0, places=6)

    def test_analytical_n1_depth_dynamics_introduce_realistic_rise_transient(self):
        """Validate analytical n1 depth dynamics introduce realistic rise transient."""
        sensor = AnalyticalPneumaticSensor(
            stiffness_n_per_m=3000.0,
            voltage_bias_v=0.0,
            voltage_gain_v_per_m=3000.0,
            voltage_quadratic_v_per_m2=0.0,
            depth_force_consistency_ratio=1.0,
            depth_force_blend=1.0,
            depth_dynamics_tau_s=0.02,
        )

        first = float(sensor.infer_force(sensor.read(1.0, dt=0.002, context={"compression_depth_m": 0.001})))
        for _ in range(80):
            sensor.read(1.0, dt=0.002, context={"compression_depth_m": 0.001})
        settled = float(sensor.infer_force(sensor.signal_vector()[0]))

        self.assertGreater(first, 0.0)
        self.assertLess(first, 0.5)
        self.assertAlmostEqual(settled, 1.0, places=2)

    def test_factory_rejects_legacy_variant_suffixes(self):
        """Validate factory rejects legacy variant suffixes."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            with warnings.catch_warnings(record=True) as captured:
                warnings.simplefilter("always")
                sensor, cfg, _ = build_sensor_processor(
                    sensor_name="tactile_left_tip",
                    config_value={"model": "N1_straight", "channel": 0},
                    data_dir=tmp_dir,
                    saturate_limits=False,
                )

        self.assertIsInstance(sensor, IdealSensor)
        self.assertEqual(str(cfg.get("model")), "ideal")
        self.assertTrue(any("not implemented in phase-1 routing" in str(w.message) for w in captured))

    def test_factory_routes_surrogate_a2(self):
        """Validate factory routes surrogate a2."""
        with tempfile.TemporaryDirectory() as tmp_dir, warnings.catch_warnings(record=True) as captured:
            warnings.simplefilter("always")
            sensor, cfg, ctx = build_sensor_processor(
                sensor_name="tactile_right_tip",
                config_value={
                    "model": "A2",
                    "channel": 0,
                    "surrogate": {"artifact_path": "does/not/exist/A2_surrogate.npz"},
                },
                data_dir=tmp_dir,
                saturate_limits=False,
            )

        self.assertIsInstance(sensor, SurrogateSensor)
        self.assertEqual(str(cfg.get("processor")), "surrogate")
        self.assertTrue(bool(ctx.get("is_ac", False)))
        self.assertTrue(any("deterministic fallback signal generator" in str(w.message) for w in captured))

        _ = sensor.read(
            0.9,
            context={
                "contact_xy": [0.001, -0.002],
                "compression_depth_m": 0.0015,
            },
        )
        signal = sensor.signal_vector()
        self.assertGreater(signal.size, 0)

    def test_surrogate_prefers_surface_projection_xy(self):
        """Validate surrogate prefers surface projection xy."""
        sensor = SurrogateSensor(output_dim=8, artifact_path=None)
        captured = {}

        def _capture_forward(features):
            captured["features"] = np.asarray(features, dtype=np.float64).copy()
            return np.zeros((sensor.output_dim,), dtype=np.float64)

        sensor._forward_signal = _capture_forward
        _ = sensor.read(
            1.0,
            context={
                "contact_xy": [0.009, 0.010],
                "contact_surface_xy": [0.001, -0.002],
                "compression_depth_m": 0.0015,
            },
        )
        features = np.asarray(captured.get("features"), dtype=np.float64).reshape(3)
        self.assertAlmostEqual(
            float(features[0]),
            0.001 / sensor.input_scale_xy_m,
            places=9,
        )
        self.assertAlmostEqual(
            float(features[1]),
            -0.002 / sensor.input_scale_xy_m,
            places=9,
        )

    def test_surrogate_xy_falls_back_to_legacy_contact_xy(self):
        """Validate surrogate xy falls back to legacy contact xy."""
        sensor = SurrogateSensor(output_dim=8, artifact_path=None)
        captured = {}

        def _capture_forward(features):
            captured["features"] = np.asarray(features, dtype=np.float64).copy()
            return np.zeros((sensor.output_dim,), dtype=np.float64)

        sensor._forward_signal = _capture_forward
        _ = sensor.read(
            1.0,
            context={
                "contact_xy": [0.003, -0.004],
                "compression_depth_m": 0.0015,
            },
        )
        features = np.asarray(captured.get("features"), dtype=np.float64).reshape(3)
        self.assertAlmostEqual(
            float(features[0]),
            0.003 / sensor.input_scale_xy_m,
            places=9,
        )
        self.assertAlmostEqual(
            float(features[1]),
            -0.004 / sensor.input_scale_xy_m,
            places=9,
        )

    def test_surrogate_artifact_relative_path_is_resolved_from_repo_root(self):
        """Validate surrogate artifact relative path is resolved from repo root."""
        with tempfile.TemporaryDirectory() as tmp:
            repo_root = Path(tmp)
            data_dir = repo_root / "data" / "sensor_models"
            artifact_path = repo_root / "data" / "sensor_models" / "surrogate" / "A2_surrogate.npz"
            artifact_path.parent.mkdir(parents=True, exist_ok=True)

            # Single-layer network: y = x @ W + b.
            # With W=0 and b=1, every output channel should be 1.
            np.savez(
                str(artifact_path),
                output_dim=np.array(4, dtype=np.int64),
                weights_0=np.zeros((3, 4), dtype=np.float64),
                biases_0=np.ones((4,), dtype=np.float64),
            )

            sensor, cfg, _ = build_sensor_processor(
                sensor_name="tactile_right_tip",
                config_value={
                    "model": "A2",
                    "surrogate": {
                        "artifact_path": "data/sensor_models/surrogate/A2_surrogate.npz",
                        "output_dim": 4,
                    },
                },
                data_dir=data_dir,
                saturate_limits=False,
            )

        self.assertIsInstance(sensor, SurrogateSensor)
        self.assertIn("surrogate", cfg)
        self.assertTrue(str(cfg["surrogate"].get("artifact_path", "")).endswith("A2_surrogate.npz"))

        _ = sensor.read(0.7, context={"contact_xy": [0.0, 0.0], "compression_depth_m": 0.001})
        signal = sensor.signal_vector()
        self.assertEqual(signal.shape, (4,))
        self.assertTrue(np.allclose(signal, np.ones((4,), dtype=np.float64)))

    def test_unknown_model_falls_back_to_ideal(self):
        """Validate unknown model falls back to ideal."""
        with tempfile.TemporaryDirectory() as tmp_dir, warnings.catch_warnings(record=True) as captured:
            warnings.simplefilter("always")
            sensor, cfg, _ = build_sensor_processor(
                sensor_name="tactile_left_tip",
                config_value={"model": "X9_unknown", "channel": 0},
                data_dir=tmp_dir,
                saturate_limits=False,
            )

        self.assertIsInstance(sensor, IdealSensor)
        self.assertEqual(str(cfg.get("model")), "ideal")
        self.assertTrue(any("not implemented in phase-1 routing" in str(w.message) for w in captured))

    def test_unknown_model_raises_in_strict_mode(self):
        """Validate unknown model raises in strict mode."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            with self.assertRaises(SensorModelResolutionError):
                build_sensor_processor(
                    sensor_name="tactile_left_tip",
                    config_value={"model": "X9_unknown", "channel": 0},
                    data_dir=tmp_dir,
                    saturate_limits=False,
                    strict_mode=True,
                )

    def test_missing_surrogate_artifact_raises_in_strict_mode(self):
        """Validate missing surrogate artifact raises in strict mode."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            with self.assertRaises(SensorModelResolutionError):
                build_sensor_processor(
                    sensor_name="tactile_right_tip",
                    config_value={
                        "model": "A2",
                        "surrogate": {
                            "artifact_path": "does/not/exist/A2_surrogate.npz",
                        },
                    },
                    data_dir=tmp_dir,
                    saturate_limits=False,
                    strict_mode=True,
                )

    def test_inference_helpers_match_phase1_families(self):
        """Validate inference helpers match phase1 families."""
        self.assertTrue(infer_is_ac_model("A2"))
        self.assertTrue(infer_is_passive_model("P1"))
        ctx = infer_default_sensor_context("N1")
        self.assertEqual(ctx.get("benchmark_mode"), "analytical")


class TestPassiveMechanicalSensor(unittest.TestCase):
    """Validate P1 passive mechanical sensor compliance, hysteresis, saturation, and reset."""

    def test_p1_compliance_attenuates_step_input(self):
        """Step force applied to a fresh sensor produces a sensed force that undershoots."""
        sensor = PassiveMechanicalSensor(
            saturate_limits=False,
            saturation_ceiling_n=1000.0,  # High ceiling to isolate compliance behavior
        )
        # Apply a step force from 0 to 5 N.
        sensed = float(sensor.read(5.0))
        # With alpha ~0.70 and prev_sensed=0, sensed should be ~3.5 (< 5.0).
        self.assertGreater(sensed, 0.0)
        self.assertLess(sensed, 5.0)
        # After many steps the sensor should converge toward the applied force.
        for _ in range(200):
            sensed = float(sensor.read(5.0))
        self.assertAlmostEqual(sensed, 5.0, places=1)

    def test_p1_hysteresis_loop_area_positive(self):
        """Loading and unloading paths must enclose a non-zero area (energy dissipation)."""
        sensor = PassiveMechanicalSensor(
            saturate_limits=False,
            saturation_ceiling_n=100.0,  # High ceiling to avoid saturation interference
        )
        n_steps = 50
        forces_up = [float(i) / n_steps * 10.0 for i in range(n_steps + 1)]
        forces_down = list(reversed(forces_up))

        loading_path = []
        for f in forces_up:
            loading_path.append(float(sensor.read(f)))

        unloading_path = []
        for f in forces_down:
            unloading_path.append(float(sensor.read(f)))

        # Compute area between loading and unloading curves using the
        # trapezoidal rule. The hysteresis loop encloses positive area
        # because unloading lags behind loading.
        #
        # We compare sensed values at the same applied-force levels.
        # loading_path[i] corresponds to force_up[i] (ascending).
        # unloading_path[i] corresponds to force_down[i] = force_up[n_steps - i] (descending).
        # So unloading at the same force level as loading[i] is unloading_path[n_steps - i].
        area = 0.0
        for i in range(n_steps):
            f0 = forces_up[i]
            f1 = forces_up[i + 1]
            load_avg = 0.5 * (loading_path[i] + loading_path[i + 1])
            # Unloading at same force levels (reversed index)
            unload_avg = 0.5 * (
                unloading_path[n_steps - i] + unloading_path[n_steps - i - 1]
            )
            area += abs(unload_avg - load_avg) * (f1 - f0)

        self.assertGreater(area, 0.0, "Hysteresis loop must enclose positive area")

    def test_p1_saturation_clips_at_material_ceiling(self):
        """Forces far above the saturation ceiling must be soft-clamped below the ceiling."""
        ceiling = 10.0
        sensor = PassiveMechanicalSensor(
            saturate_limits=False,
            saturation_ceiling_n=ceiling,
        )
        # Apply a very large force and let the sensor settle.
        for _ in range(300):
            sensed = float(sensor.read(1000.0))
        # tanh(1000/10) is effectively 1.0, so sensed converges to ceiling.
        self.assertLessEqual(sensed, ceiling + 0.01)
        self.assertGreater(sensed, ceiling * 0.95)

    def test_p1_reset_clears_hysteresis_state(self):
        """After reset(), the sensor must behave identically to a freshly constructed one."""
        sensor = PassiveMechanicalSensor(saturate_limits=False)
        # Drive state
        for _ in range(20):
            sensor.read(5.0)
        self.assertGreater(sensor._prev_sensed, 0.0)
        self.assertGreater(sensor._prev_force, 0.0)

        # Reset
        sensor.reset()
        self.assertEqual(sensor._prev_sensed, 0.0)
        self.assertEqual(sensor._prev_force, 0.0)

        # First read after reset must match a fresh sensor
        fresh = PassiveMechanicalSensor(saturate_limits=False)
        self.assertAlmostEqual(
            float(sensor.read(5.0)),
            float(fresh.read(5.0)),
            places=12,
        )


if __name__ == "__main__":
    unittest.main()
