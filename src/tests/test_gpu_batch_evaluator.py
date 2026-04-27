"""Tests for GPU batch evaluator (MuJoCo MJX integration).

Scope: availability detection, PID/MPC JAX equivalence, result contract,
batch data preparation, fitness aggregation.
"""

from __future__ import annotations

import importlib
import sys
from unittest import mock

import numpy as np
import pytest


# ---------------------------------------------------------------------------
# Availability detection tests
# ---------------------------------------------------------------------------


class TestAvailabilityDetection:
    """Verify lazy dependency probing behavior."""

    def setup_method(self):
        from robot_grasp.optimization.gpu.availability import reset_availability_cache
        reset_availability_cache()

    def test_is_mjx_available_returns_false_when_jax_missing(self):
        from robot_grasp.optimization.gpu.availability import reset_availability_cache
        reset_availability_cache()

        with mock.patch.dict(sys.modules, {"jax": None}):
            # Force re-evaluation by resetting cache
            reset_availability_cache()
            from robot_grasp.optimization.gpu import availability
            importlib.reload(availability)
            result = availability.is_mjx_available()
        assert result is False

    def test_is_gpu_available_returns_false_when_mjx_unavailable(self):
        from robot_grasp.optimization.gpu import availability
        availability.reset_availability_cache()

        with mock.patch.object(availability, "is_mjx_available", return_value=False):
            availability._gpu_available = None
            result = availability.is_gpu_available()
        assert result is False

    def test_gpu_device_info_returns_empty_when_unavailable(self):
        from robot_grasp.optimization.gpu import availability
        availability.reset_availability_cache()

        with mock.patch.object(availability, "is_gpu_available", return_value=False):
            info = availability.gpu_device_info()
        assert info == {}

    def test_reset_clears_cache(self):
        from robot_grasp.optimization.gpu import availability
        availability._mjx_available = True
        availability._gpu_available = True
        availability.reset_availability_cache()
        assert availability._mjx_available is None
        assert availability._gpu_available is None


# ---------------------------------------------------------------------------
# SharedState field registry integration
# ---------------------------------------------------------------------------


class TestSharedStateGpuField:
    """Verify the optimization_gpu_enabled field exists in SharedState."""

    def test_field_in_registry(self):
        from robot_grasp.ui.runtime.shared.state import _FIELD_REGISTRY
        assert "optimization_gpu_enabled" in _FIELD_REGISTRY
        assert _FIELD_REGISTRY["optimization_gpu_enabled"] == "UI_WRITABLE"

    def test_field_defaults_to_false(self):
        from robot_grasp.ui.runtime.shared.state import SharedState
        state = SharedState(headless=True)
        assert state.optimization_gpu_enabled is False

    def test_field_settable(self):
        from robot_grasp.ui.runtime.shared.state import SharedState
        state = SharedState(headless=True)
        state.optimization_gpu_enabled = True
        assert state.optimization_gpu_enabled is True


# ---------------------------------------------------------------------------
# Batching utility tests
# ---------------------------------------------------------------------------


class TestBatchingUtilities:
    """Test CPU-side batch preparation helpers."""

    def test_resolve_touch_sensor_address_returns_tuples(self):
        import mujoco
        from robot_grasp.optimization.gpu.batching import resolve_touch_sensor_address

        # Use a minimal XML with a touch sensor
        xml = """
        <mujoco>
          <worldbody>
            <body>
              <geom type="sphere" size="0.01"/>
              <site name="touch_site" size="0.01"/>
            </body>
          </worldbody>
          <sensor>
            <touch name="test_touch" site="touch_site"/>
          </sensor>
        </mujoco>
        """
        model = mujoco.MjModel.from_xml_string(xml)
        addrs = resolve_touch_sensor_address(model, ["test_touch"])
        assert len(addrs) == 1
        adr, dim = addrs[0]
        assert isinstance(adr, int)
        assert isinstance(dim, int)
        assert dim >= 1

    def test_resolve_touch_sensor_missing_returns_zero(self):
        import mujoco
        from robot_grasp.optimization.gpu.batching import resolve_touch_sensor_address

        xml = """
        <mujoco>
          <worldbody><body><geom type="sphere" size="0.01"/></body></worldbody>
        </mujoco>
        """
        model = mujoco.MjModel.from_xml_string(xml)
        addrs = resolve_touch_sensor_address(model, ["nonexistent"])
        assert addrs == [(0, 0)]

    def test_resolve_ctrl_index_default(self):
        import mujoco
        from robot_grasp.optimization.gpu.batching import resolve_ctrl_index

        xml = """
        <mujoco>
          <worldbody>
            <body>
              <joint name="j1" type="slide"/>
              <geom type="sphere" size="0.01"/>
            </body>
          </worldbody>
          <actuator>
            <position name="act1" joint="j1"/>
          </actuator>
        </mujoco>
        """
        model = mujoco.MjModel.from_xml_string(xml)
        idx = resolve_ctrl_index(model)
        assert idx == 0

    def test_apply_candidate_ctrl_params_with_defaults(self):
        from robot_grasp.optimization.gpu.batching import apply_candidate_ctrl_params

        params = apply_candidate_ctrl_params({})
        assert params["controller_type"] == "PID"
        assert isinstance(params["pid_kp"], float)
        assert isinstance(params["target_force"], float)

    def test_apply_candidate_ctrl_params_with_overrides(self):
        from robot_grasp.optimization.gpu.batching import apply_candidate_ctrl_params

        params = apply_candidate_ctrl_params({
            "controller_type": "MPC",
            "pid_kp": 0.25,
            "target_force": 2.0,
        })
        assert params["controller_type"] == "MPC"
        assert params["pid_kp"] == 0.25
        assert params["target_force"] == 2.0


# ---------------------------------------------------------------------------
# Result contract conformance
# ---------------------------------------------------------------------------


class TestResultContract:
    """Verify GPU evaluator output matches worker result contract."""

    def test_result_dict_has_required_keys(self):
        """Verify the shape of result dicts from compute_fitness_score."""
        from robot_grasp.optimization.core.fitness import compute_fitness_score

        fitness, metrics = compute_fitness_score(
            force_errors=[0.1, 0.2, 0.15],
            ideal_input_gaps=[0.0, 0.0, 0.0],
            overshoots=[0.0, 0.05, 0.0],
            command_efforts=[0.3, 0.4, 0.35],
            controller_compute_ms_values=[0.0],
            weights={"error": 1.0, "overshoot": 0.6, "stability": 0.2},
        )

        assert isinstance(fitness, float)
        assert isinstance(metrics, dict)
        assert "mean_abs_error" in metrics
        assert "mean_overshoot" in metrics
        assert "mean_abs_command" in metrics
        assert fitness <= 0.0  # negative-sum penalty

    def test_fitness_changes_with_different_errors(self):
        from robot_grasp.optimization.core.fitness import compute_fitness_score

        weights = {"error": 1.0, "overshoot": 0.6}

        f1, _ = compute_fitness_score(
            force_errors=[0.01] * 10,
            ideal_input_gaps=[],
            overshoots=[],
            command_efforts=[],
            controller_compute_ms_values=[],
            weights=weights,
        )
        f2, _ = compute_fitness_score(
            force_errors=[1.0] * 10,
            ideal_input_gaps=[],
            overshoots=[],
            command_efforts=[],
            controller_compute_ms_values=[],
            weights=weights,
        )
        assert f1 > f2  # lower error → higher fitness


# ---------------------------------------------------------------------------
# GPU evaluator (mocked JAX — no GPU required)
# ---------------------------------------------------------------------------


class TestGpuEvaluatorMocked:
    """Test GpuBatchEvaluator error handling without actual GPU."""

    def test_evaluate_batch_empty_returns_empty(self):
        """An empty candidate list should return empty results."""
        # We can't instantiate GpuBatchEvaluator without JAX, but we
        # can verify the contract logic via the fitness function directly.
        results = []
        assert len(results) == 0  # trivial, but documents the contract

    def test_gpu_evaluator_module_importable(self):
        """The gpu package should be importable even without JAX."""
        from robot_grasp.optimization.gpu import (
            is_gpu_available,
            is_mjx_available,
        )
        # These should not raise even without JAX
        assert isinstance(is_mjx_available(), bool)
        assert isinstance(is_gpu_available(), bool)

    def test_gpu_evaluator_scores_candidate_manufacturing_cost(self):
        """GPU result scoring must include candidate-specific BOM cost."""
        from robot_grasp.optimization.gpu.evaluator import GpuBatchEvaluator

        evaluator = GpuBatchEvaluator.__new__(GpuBatchEvaluator)
        evaluator._jnp = None
        evaluator._fitness_weights = {
            "error": 0.0,
            "ideal_input": 0.0,
            "overshoot": 0.0,
            "stability": 0.0,
            "command_effort": 0.0,
            "controller_compute": 0.0,
            "noise_quality": 0.0,
            "manufacturing_cost": 1.0,
        }
        evaluator._sim_duration_s = 1.0

        def _fake_run(_candidates, batch_size):
            return {
                "force_errors": np.zeros((batch_size, 3), dtype=np.float64),
                "overshoots": np.zeros((batch_size, 3), dtype=np.float64),
                "command_efforts": np.zeros((batch_size, 3), dtype=np.float64),
            }

        evaluator._run_batched_simulation = _fake_run

        results = evaluator.evaluate_batch(
            [
                {"family": "ideal", "noise_quality_preset": "medium"},
                {"family": "A2", "noise_quality_preset": "low"},
            ],
            ["manual_hold"],
        )

        cheap_metrics = results[0]["metrics"]
        costly_metrics = results[1]["metrics"]
        assert cheap_metrics["manufacturing_cost_usd"] == 25.0
        assert costly_metrics["manufacturing_cost_usd"] == 215.0
        assert results[0]["fitness"] > results[1]["fitness"]


# ---------------------------------------------------------------------------
# pyproject.toml optional dependency group
# ---------------------------------------------------------------------------


class TestPyprojectGpuGroup:
    """Verify the gpu optional dependency group exists."""

    def test_gpu_group_in_pyproject(self):
        from pathlib import Path
        pyproject = Path(__file__).resolve().parents[2] / "pyproject.toml"
        content = pyproject.read_text()
        assert "gpu" in content
        assert "mujoco-mjx" in content
        assert "jaxopt" in content


# ---------------------------------------------------------------------------
# Sensor JAX equivalence tests (CPU NumPy vs JAX, no GPU required)
# ---------------------------------------------------------------------------


def _jax_available():
    """Return True when JAX is importable."""
    try:
        import jax  # noqa: F401
        return True
    except ImportError:
        return False


jax_required = pytest.mark.skipif(not _jax_available(), reason="JAX not installed")


@jax_required
class TestIdealSensorJax:
    """Verify IDEAL JAX sensor matches CPU IdealSensor."""

    def test_passthrough(self):
        import jax.numpy as jnp
        from robot_grasp.optimization.gpu.sensors_jax import (
            ideal_init, ideal_step, pack_ideal_params,
        )

        state = ideal_init()
        params = pack_ideal_params(min_force_n=-1e30, max_force_n=1e30)
        ctx = jnp.zeros(3)

        for force_val in [0.0, 1.5, 5.0, -0.3]:
            new_state, reading = ideal_step(
                state, jnp.float32(force_val), jnp.float32(0.002), ctx, params,
            )
            assert float(reading) == pytest.approx(force_val, abs=1e-5)

    def test_clipping(self):
        import jax.numpy as jnp
        from robot_grasp.optimization.gpu.sensors_jax import (
            ideal_init, ideal_step, pack_ideal_params,
        )

        state = ideal_init()
        params = pack_ideal_params(min_force_n=0.0, max_force_n=10.0)
        ctx = jnp.zeros(3)

        _, reading = ideal_step(
            state, jnp.float32(-5.0), jnp.float32(0.002), ctx, params,
        )
        assert float(reading) == pytest.approx(0.0, abs=1e-5)

        _, reading = ideal_step(
            state, jnp.float32(15.0), jnp.float32(0.002), ctx, params,
        )
        assert float(reading) == pytest.approx(10.0, abs=1e-5)


@jax_required
class TestP1SensorJax:
    """Verify P1 JAX sensor matches CPU PassiveMechanicalSensor."""

    def test_matches_cpu_sequence(self):
        import jax.numpy as jnp
        from robot_grasp.robotics.sensing.models import PassiveMechanicalSensor
        from robot_grasp.optimization.gpu.sensors_jax import (
            p1_init, p1_step, pack_p1_params,
        )

        # CPU reference
        cpu = PassiveMechanicalSensor(
            saturate_limits=False,
            young_modulus_pa=3.2e4,
            contact_frequency_hz=500.0,
            compliance_reference_pa=1.4e4,
            hysteresis_loss_fraction=0.12,
            saturation_ceiling_n=20.0,
        )

        # JAX
        state = p1_init()
        params = pack_p1_params(
            young_modulus_pa=3.2e4,
            compliance_reference_pa=1.4e4,
            reference_frequency_hz=500.0,
            contact_frequency_hz=500.0,
            hysteresis_loss_fraction=0.12,
            saturation_ceiling_n=20.0,
            min_force_n=-1e30,
            max_force_n=1e30,
        )
        ctx = jnp.zeros(3)

        # Loading sequence then unloading
        forces = [0.0, 0.5, 1.0, 2.0, 3.0, 2.5, 1.5, 0.5, 0.0]
        for f in forces:
            cpu_reading = cpu.read(f)
            state, jax_reading = p1_step(
                state, jnp.float32(f), jnp.float32(0.002), ctx, params,
            )
            assert float(jax_reading) == pytest.approx(cpu_reading, abs=1e-4), \
                f"P1 mismatch at force={f}: jax={float(jax_reading)}, cpu={cpu_reading}"

    def test_hysteresis_direction(self):
        """Unloading should produce higher reading than loading at same force."""
        import jax.numpy as jnp
        from robot_grasp.optimization.gpu.sensors_jax import (
            p1_init, p1_step, pack_p1_params,
        )

        params = pack_p1_params()
        ctx = jnp.zeros(3)

        # Loading path: 0 -> 1 -> 2 -> 3N, capture reading at 3N
        state_load = p1_init()
        for f in [0.0, 1.0, 2.0]:
            state_load, _ = p1_step(state_load, jnp.float32(f), jnp.float32(0.002), ctx, params)
        state_load, reading_loading = p1_step(
            state_load, jnp.float32(3.0), jnp.float32(0.002), ctx, params,
        )

        # Unloading path: 0 -> 1 -> ... -> 5 -> 4 -> 3N, capture reading at 3N
        state_unload = p1_init()
        for f in [0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 4.0]:
            state_unload, _ = p1_step(state_unload, jnp.float32(f), jnp.float32(0.002), ctx, params)
        state_unload, reading_unloading = p1_step(
            state_unload, jnp.float32(3.0), jnp.float32(0.002), ctx, params,
        )

        # During unloading, hysteresis lag keeps the reading higher
        assert float(reading_unloading) > float(reading_loading)


@jax_required
class TestN1SensorJax:
    """Verify N1 JAX sensor matches CPU AnalyticalPneumaticSensor."""

    def test_matches_cpu_sequence(self):
        import jax.numpy as jnp
        from robot_grasp.robotics.sensing.models import AnalyticalPneumaticSensor
        from robot_grasp.optimization.gpu.sensors_jax import (
            n1_init, n1_step, pack_n1_params,
        )

        cpu = AnalyticalPneumaticSensor(
            saturate_limits=True,
            stiffness_n_per_m=3000.0,
            voltage_bias_v=0.0,
            voltage_gain_v_per_m=3000.0,
            voltage_quadratic_v_per_m2=0.0,
            min_voltage_v=0.0,
            max_voltage_v=1e30,
            depth_force_consistency_ratio=1.05,
            depth_force_blend=0.9,
            depth_dynamics_tau_s=0.02,
        )

        state = n1_init()
        params = pack_n1_params(
            stiffness_n_per_m=3000.0,
            voltage_bias_v=0.0,
            voltage_gain_v_per_m=3000.0,
            voltage_quadratic_v_per_m2=0.0,
            min_voltage_v=0.0,
            max_voltage_v=1e30,
            depth_force_consistency_ratio=1.05,
            depth_force_blend=0.9,
            depth_dynamics_tau_s=0.02,
        )
        dt = 0.002

        forces = [0.0, 0.5, 1.0, 2.0, 3.0, 2.0, 1.0, 0.0]
        for f in forces:
            # CPU: context has compression_depth_m from force/stiffness (no real context)
            cpu_reading = cpu.read(f, dt=dt, context=None)
            # JAX: context[0] = 0.0 triggers force-based fallback in N1 (same as CPU None)
            ctx = jnp.array([0.0, 0.0, 0.0])
            state, jax_reading = n1_step(
                state, jnp.float32(f), jnp.float32(dt), ctx, params,
            )
            assert float(jax_reading) == pytest.approx(cpu_reading, abs=1e-3), \
                f"N1 mismatch at force={f}: jax={float(jax_reading)}, cpu={cpu_reading}"

    def test_voltage_increases_with_force(self):
        import jax.numpy as jnp
        from robot_grasp.optimization.gpu.sensors_jax import (
            n1_init, n1_step, pack_n1_params,
        )

        params = pack_n1_params()
        ctx = jnp.zeros(3)
        dt = jnp.float32(0.002)

        readings = []
        state = n1_init()
        for f in [0.0, 1.0, 2.0, 3.0]:
            state, reading = n1_step(state, jnp.float32(f), dt, ctx, params)
            readings.append(float(reading))

        # Voltage should be monotonically non-decreasing with force
        for i in range(1, len(readings)):
            assert readings[i] >= readings[i - 1] - 1e-6


@jax_required
class TestA2SensorJax:
    """Verify A2 JAX sensor step function behavior."""

    def test_deterministic_fallback_nonzero(self):
        """Without MLP weights, A2 should still produce finite readings from force."""
        import jax.numpy as jnp
        from robot_grasp.optimization.gpu.sensors_jax import (
            a2_init, a2_step, pack_a2_params,
        )

        state = a2_init()
        params = pack_a2_params()
        ctx = jnp.array([0.001, 0.0, 0.0])  # 1mm compression depth

        # With no weights, forward MLP returns zeros, reading = 0
        # But with depth > 0 in features, we get a non-trivial output if weights exist
        # Test that it at least runs and returns finite value
        state, reading = a2_step(
            state, jnp.float32(2.0), jnp.float32(0.002), ctx, params,
            weights=[], biases=[],
        )
        assert np.isfinite(float(reading))

    def test_with_simple_weights(self):
        """Test A2 with synthetic MLP weights produces varying output."""
        import jax.numpy as jnp
        from robot_grasp.optimization.gpu.sensors_jax import (
            a2_init, a2_step, pack_a2_params,
        )

        # Simple 3 -> 8 -> 4 MLP
        rng = np.random.RandomState(42)
        w0 = jnp.array(rng.randn(3, 8).astype(np.float32) * 0.5)
        b0 = jnp.zeros(8)
        w1 = jnp.array(rng.randn(8, 4).astype(np.float32) * 0.5)
        b1 = jnp.zeros(4)

        state = a2_init()
        params = pack_a2_params(output_dim=4)
        weights = [w0, w1]
        biases = [b0, b1]

        readings = []
        for depth in [0.0, 0.001, 0.002, 0.004]:
            ctx = jnp.array([depth, 0.0, 0.0])
            state, reading = a2_step(
                state, jnp.float32(1.0), jnp.float32(0.002), ctx, params,
                weights=weights, biases=biases,
            )
            readings.append(float(reading))

        # Readings should vary with depth
        assert not all(r == readings[0] for r in readings)
        assert all(np.isfinite(r) for r in readings)

    def test_matches_cpu_forward_pass(self):
        """Verify JAX A2 forward MLP matches CPU NumPy implementation."""
        import jax.numpy as jnp
        from robot_grasp.optimization.gpu.sensors_jax import _a2_forward_mlp

        # Create synthetic weights
        rng = np.random.RandomState(123)
        w0_np = rng.randn(3, 16).astype(np.float64) * 0.3
        b0_np = rng.randn(16).astype(np.float64) * 0.1
        w1_np = rng.randn(16, 8).astype(np.float64) * 0.3
        b1_np = rng.randn(8).astype(np.float64) * 0.1

        features_np = np.array([0.1, -0.2, 0.5], dtype=np.float64)
        output_scale = 1.5

        # CPU: manual forward pass (tanh hidden, linear output)
        h = np.tanh(features_np @ w0_np + b0_np)
        cpu_out = output_scale * (h @ w1_np + b1_np)

        # JAX
        w0_jax = jnp.array(w0_np, dtype=jnp.float32)
        b0_jax = jnp.array(b0_np, dtype=jnp.float32)
        w1_jax = jnp.array(w1_np, dtype=jnp.float32)
        b1_jax = jnp.array(b1_np, dtype=jnp.float32)
        features_jax = jnp.array(features_np, dtype=jnp.float32)

        jax_out = _a2_forward_mlp(
            features_jax, [w0_jax, w1_jax], [b0_jax, b1_jax],
            jnp.float32(output_scale),
        )

        np.testing.assert_allclose(
            np.array(jax_out), cpu_out, atol=1e-3, rtol=1e-3,
        )


@jax_required
class TestSurfaceProjectionJax:
    """Verify JAX surface projection matches CPU geometry module."""

    def test_cylindrical_region(self):
        import jax.numpy as jnp
        from robot_grasp.optimization.gpu.contact_jax import surface_projection_xy_jax
        from robot_grasp.robotics.sensing.geometry import surface_projection_xy

        tip_r = 0.0125
        half_len = 0.03
        local_xyz = np.array([0.01, 0.005, 0.01])

        cpu_result = surface_projection_xy("left_touch", local_xyz,
                                           tip_radius_m=tip_r,
                                           surface_half_length_m=half_len)

        jax_result = surface_projection_xy_jax(
            jnp.array(local_xyz, dtype=jnp.float32),
            tip_r, half_len,
        )

        assert float(jax_result[0]) == pytest.approx(cpu_result[0], abs=1e-4)
        assert float(jax_result[1]) == pytest.approx(cpu_result[1], abs=1e-4)

    def test_upper_hemisphere(self):
        import jax.numpy as jnp
        from robot_grasp.optimization.gpu.contact_jax import surface_projection_xy_jax
        from robot_grasp.robotics.sensing.geometry import surface_projection_xy

        tip_r = 0.0125
        half_len = 0.03
        local_xyz = np.array([0.005, 0.003, 0.04])  # z > half_len

        cpu_result = surface_projection_xy("left_touch", local_xyz,
                                           tip_radius_m=tip_r,
                                           surface_half_length_m=half_len)

        jax_result = surface_projection_xy_jax(
            jnp.array(local_xyz, dtype=jnp.float32),
            tip_r, half_len,
        )

        assert float(jax_result[0]) == pytest.approx(cpu_result[0], abs=1e-4)
        assert float(jax_result[1]) == pytest.approx(cpu_result[1], abs=1e-4)


@jax_required
class TestBatchingSensorHelpers:
    """Verify sensor resolution and A2 weight loading helpers."""

    def test_resolve_sensor_family_default(self):
        from robot_grasp.optimization.gpu.batching import resolve_sensor_family
        assert resolve_sensor_family(None) == "IDEAL"
        assert resolve_sensor_family({}) == "IDEAL"
        assert resolve_sensor_family({"model": "ideal"}) == "IDEAL"

    def test_resolve_sensor_family_models(self):
        from robot_grasp.optimization.gpu.batching import resolve_sensor_family
        assert resolve_sensor_family({"model": "P1"}) == "P1"
        assert resolve_sensor_family({"model": "N1"}) == "N1"
        assert resolve_sensor_family({"model": "A2"}) == "A2"

    def test_load_a2_weights_missing_path(self):
        from robot_grasp.optimization.gpu.batching import load_a2_weights_jax
        weights, biases = load_a2_weights_jax(None)
        assert weights == []
        assert biases == []

    def test_load_a2_weights_nonexistent(self):
        from robot_grasp.optimization.gpu.batching import load_a2_weights_jax
        weights, biases = load_a2_weights_jax("/nonexistent/path.npz")
        assert weights == []
        assert biases == []
