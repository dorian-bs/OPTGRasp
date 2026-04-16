"""Concrete sensor model implementations for each tactile family (ideal, P1, N1, A2).

Role in runtime architecture:
    Provide the per-timestep read/infer_force/signal_vector/reset interface consumed
    by the physics thread observation pipeline and controller force inference path.
Key collaborators:
    - ``robot_grasp.robotics.sensing.factory`` (instantiates models from config)
    - ``robot_grasp.robotics.sensing.defaults`` (default parameters for each family)
Invariants and safety constraints:
    - Sensor outputs must stay bounded by saturation limits when enabled.
    - Unknown or missing artifacts must degrade to deterministic fallback signals,
      never silent zeros.
"""


from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from . import defaults as sensor_defaults


def _float_force(value: float | np.ndarray) -> float:
    """Fast scalar coercion -- avoids np.asarray when input is already a number."""
    if isinstance(value, (int, float)):
        return float(value)
    return float(np.asarray(value, dtype=np.float64).reshape(-1)[0])


class BaseSensor:
    """Base sensor interface used by runtime sensing pipelines."""

    def read(self, ideal_force: float | np.ndarray, dt: float | None = None, context: Mapping[str, Any] | None = None) -> Any:
        """Process a raw force sample through this sensor's forward model."""
        raise NotImplementedError

    def infer_force(self, reading: float | np.ndarray) -> Any:
        """Map a sensor reading back to an estimated contact force in newtons."""
        raise NotImplementedError

    def signal_vector(self) -> np.ndarray:
        """Return the latest high-dimensional signal output for this sensor."""

        return np.zeros((0,), dtype=np.float64)

    def reset(self) -> None:
        """Clear all internal state so the sensor behaves as freshly constructed."""
        return None


class IdealSensor(BaseSensor):
    """Perfect pass-through sensor covering ideal baseline.

    No electrical signal is produced; reading/inference are pass-through in
    force units with optional saturation limits.
    """

    def __init__(
        self,
        *,
        saturate_limits: bool = True,
        min_force_n: float | None = None,
        max_force_n: float | None = None,
    ):
        self.saturate_limits = bool(saturate_limits)
        self.min_force_n = None if min_force_n is None else float(min_force_n)
        self.max_force_n = None if max_force_n is None else float(max_force_n)

    def _clip_force(self, values: Any) -> Any:
        if not self.saturate_limits:
            return values
        if isinstance(values, (int, float)):
            out = float(values)
            if self.min_force_n is not None:
                out = max(out, self.min_force_n)
            if self.max_force_n is not None:
                out = min(out, self.max_force_n)
            return out
        out = np.asarray(values, dtype=np.float64)
        if self.min_force_n is not None:
            out = np.maximum(out, self.min_force_n)
        if self.max_force_n is not None:
            out = np.minimum(out, self.max_force_n)
        return out

    def read(self, ideal_force: float | np.ndarray, dt: float | None = None, context: Mapping[str, Any] | None = None) -> Any:
        """Read raw force directly from MuJoCo sensordata and apply optional saturation clipping."""
        _ = dt
        _ = context
        if isinstance(ideal_force, (int, float)):
            return self._clip_force(float(ideal_force))
        arr = self._clip_force(np.asarray(ideal_force, dtype=np.float64))
        if arr.ndim == 0:
            return float(arr)
        return arr

    def infer_force(self, reading: float | np.ndarray) -> Any:
        """Return the reading unchanged since ideal readings are already in newtons."""
        if isinstance(reading, (int, float)):
            return self._clip_force(float(reading))
        arr = self._clip_force(np.asarray(reading, dtype=np.float64))
        if arr.ndim == 0:
            return float(arr)
        return arr


class PassiveMechanicalSensor(BaseSensor):
    """Passive mechanical fingertip sensor (P1 family).

    Implements a first-order low-pass compliance filter with direction-dependent
    hysteresis and material-dependent soft saturation.  This is a REAL sensing
    model replacing the former IdealSensor alias for the P1 family.

    Forward model:
        F_sensed = alpha * F_applied + (1 - alpha) * F_prev

    where *alpha* derives from the material Young's modulus and contact
    frequency.  During unloading the effective alpha is reduced by the
    hysteresis loss fraction, producing a loading/unloading loop that
    encloses a non-zero area proportional to the dissipated energy.

    Saturation is applied via a smooth ``tanh`` soft-clamp at a
    material-dependent force ceiling so gradients remain finite.

    Temperature context is read but identity-scaled (placeholder for
    Phase 2.7 thermal coupling).
    """

    def __init__(
        self,
        *,
        saturate_limits: bool = True,
        young_modulus_pa: float = sensor_defaults.DEFAULT_P1_YOUNG_MODULUS_PA,
        contact_frequency_hz: float = sensor_defaults.DEFAULT_P1_CONTACT_FREQUENCY_HZ,
        compliance_reference_pa: float = sensor_defaults.DEFAULT_P1_COMPLIANCE_REFERENCE_PA,
        hysteresis_loss_fraction: float = sensor_defaults.DEFAULT_P1_HYSTERESIS_LOSS_FRACTION,
        saturation_ceiling_n: float = sensor_defaults.DEFAULT_P1_SATURATION_CEILING_N,
        min_force_n: float | None = None,
        max_force_n: float | None = None,
    ):
        self.saturate_limits = bool(saturate_limits)
        self._young_modulus_pa = max(1.0, float(young_modulus_pa))
        self._contact_frequency_hz = max(1.0, float(contact_frequency_hz))
        self._compliance_reference_pa = max(1.0, float(compliance_reference_pa))
        self._hysteresis_loss_fraction = min(max(float(hysteresis_loss_fraction), 0.0), 1.0)
        self._saturation_ceiling_n = max(0.0, float(saturation_ceiling_n))
        self.min_force_n = None if min_force_n is None else float(min_force_n)
        self.max_force_n = None if max_force_n is None else float(max_force_n)

        # Internal state
        self._prev_force: float = 0.0
        self._prev_sensed: float = 0.0

        # Pre-compute immutable derived alpha
        freq_scale = max(1e-6, self._contact_frequency_hz / sensor_defaults.DEFAULT_P1_REFERENCE_FREQUENCY_HZ)
        effective_ref = self._compliance_reference_pa / freq_scale
        self._compliance_alpha_cached = float(self._young_modulus_pa / (self._young_modulus_pa + effective_ref))

    # -- Derived properties --------------------------------------------------

    @property
    def compliance_alpha(self) -> float:
        """Compliance filter coefficient derived from Young's modulus and contact frequency."""
        return self._compliance_alpha_cached

    # -- Internal helpers -----------------------------------------------------

    def _soft_saturate(self, force_n: float) -> float:
        """Soft-clamp force at material-dependent ceiling using tanh."""
        if self._saturation_ceiling_n <= 0.0:
            return force_n
        return float(self._saturation_ceiling_n * math.tanh(force_n / self._saturation_ceiling_n))

    def _clip_force(self, value: float) -> float:
        """Apply hard min/max force limits when saturation is enabled."""
        if not self.saturate_limits:
            return value
        out = float(value)
        if self.min_force_n is not None:
            out = max(out, self.min_force_n)
        if self.max_force_n is not None:
            out = min(out, self.max_force_n)
        return out

    @staticmethod
    def _temperature_scale(context: Mapping[str, Any] | None) -> float:
        """Temperature scaling placeholder -- identity for Phase 2.7.

        Reads ``temperature_c`` from context but applies no scaling.
        """
        if isinstance(context, Mapping):
            _ = context.get("temperature_c", sensor_defaults.DEFAULT_SENSOR_CONTEXT_TEMPERATURE_C)
        return 1.0

    # -- Public API -----------------------------------------------------------

    def read(self, ideal_force: float | np.ndarray, dt: float | None = None, context: Mapping[str, Any] | None = None) -> float:
        """Filter applied force through compliance, hysteresis, and soft saturation.

        Read the scalar ideal force in newtons, apply temperature scaling
        (identity placeholder), tanh soft-saturation at the material ceiling,
        and first-order low-pass compliance with direction-dependent hysteresis.
        Return the filtered sensed force in newtons after optional hard limits.
        """
        _ = dt
        force_n = _float_force(ideal_force)

        # Temperature placeholder (identity scaling, ready for Phase 2.7)
        temp_scale = self._temperature_scale(context)
        force_n *= temp_scale

        # Soft saturation at material ceiling
        force_n = self._soft_saturate(force_n)

        # Determine loading/unloading for hysteresis
        alpha = self.compliance_alpha
        if force_n < self._prev_force:
            # Unloading: reduced responsiveness produces hysteresis lag
            alpha *= (1.0 - self._hysteresis_loss_fraction)

        # First-order low-pass compliance
        sensed = alpha * force_n + (1.0 - alpha) * self._prev_sensed

        # Update state
        self._prev_force = force_n
        self._prev_sensed = sensed

        return self._clip_force(sensed)

    def infer_force(self, reading: float | np.ndarray) -> float:
        """Return the reading with optional hard force limits applied.

        For a passive mechanical sensor the reading is already in force units.
        No electrical-to-force conversion is needed.
        """
        val = _float_force(reading)
        return self._clip_force(val)

    def signal_vector(self) -> np.ndarray:
        """Return the latest sensed force as a single-element vector."""
        return np.array([self._prev_sensed], dtype=np.float64)

    def reset(self) -> None:
        """Clear all hysteresis and compliance filter state."""
        self._prev_force = 0.0
        self._prev_sensed = 0.0



class AnalyticalPneumaticSensor(BaseSensor):
    """Analytical pneumatic sensor with multi-channel aggregation (N1 family).

    Voltage model (per channel):
        V = c0 + c1 * d + c2 * d^2
    where d is compression depth (meters).

    Multi-channel aggregation (see docs/reference/n1-equation-sheet.md):
        1 channel:  direct pass-through.
        2 channels: adaptive blend between mean and max using spread-based weight.
        3+ channels: 0.65 * Q25 + 0.35 * mean (robust to outliers).
    """

    def __init__(
        self,
        *,
        saturate_limits: bool = True,
        stiffness_n_per_m: float = sensor_defaults.DEFAULT_ANALYTICAL_STIFFNESS_N_PER_M,
        voltage_bias_v: float = sensor_defaults.DEFAULT_ANALYTICAL_VOLTAGE_BIAS_V,
        voltage_gain_v_per_m: float = sensor_defaults.DEFAULT_ANALYTICAL_VOLTAGE_GAIN_V_PER_M,
        voltage_quadratic_v_per_m2: float = sensor_defaults.DEFAULT_ANALYTICAL_VOLTAGE_QUADRATIC_V_PER_M2,
        min_voltage_v: float | None = sensor_defaults.DEFAULT_ANALYTICAL_MIN_VOLTAGE_V,
        max_voltage_v: float | None = sensor_defaults.DEFAULT_ANALYTICAL_MAX_VOLTAGE_V,
        force_deadzone_n: float = sensor_defaults.DEFAULT_ANALYTICAL_FORCE_DEADZONE_N,
        depth_force_consistency_ratio: float = sensor_defaults.DEFAULT_ANALYTICAL_DEPTH_FORCE_CONSISTENCY_RATIO,
        depth_force_blend: float = sensor_defaults.DEFAULT_ANALYTICAL_DEPTH_FORCE_BLEND,
        depth_dynamics_tau_s: float = sensor_defaults.DEFAULT_ANALYTICAL_DEPTH_DYNAMICS_TAU_S,
    ):
        self.saturate_limits = bool(saturate_limits)
        self.stiffness_n_per_m = max(1e-6, float(stiffness_n_per_m))
        self.c0 = float(voltage_bias_v)
        self.c1 = float(voltage_gain_v_per_m)
        self.c2 = float(voltage_quadratic_v_per_m2)
        self.vmin = None if min_voltage_v is None else float(min_voltage_v)
        self.vmax = None if max_voltage_v is None else float(max_voltage_v)
        self.force_deadzone_n = max(0.0, float(force_deadzone_n))
        self.depth_force_consistency_ratio = max(0.0, float(depth_force_consistency_ratio))
        self.depth_force_blend = min(max(float(depth_force_blend), 0.0), 1.0)
        self.depth_dynamics_tau_s = max(0.0, float(depth_dynamics_tau_s))
        self._last_voltage = 0.0
        self._last_depth_m = 0.0

    def _clip_voltage(self, voltage_v: float) -> float:
        if not self.saturate_limits:
            return float(voltage_v)
        voltage = float(voltage_v)
        if self.vmin is not None:
            voltage = max(self.vmin, voltage)
        if self.vmax is not None:
            voltage = min(self.vmax, voltage)
        return float(voltage)

    @staticmethod
    def _coerce_depth_from_context(context: Mapping[str, Any] | None, fallback_depth_m: float) -> float:
        if not isinstance(context, Mapping):
            return max(0.0, float(fallback_depth_m))
        try:
            depth = float(context.get("compression_depth_m", fallback_depth_m))
        except (TypeError, ValueError):
            depth = float(fallback_depth_m)
        return max(0.0, depth)

    def read(self, ideal_force: float | np.ndarray, dt: float | None = None, context: Mapping[str, Any] | None = None) -> float:
        """Read ideal force and compute passive P1 sensor voltage response.

        Apply first-order dynamics and polynomial depth-to-voltage mapping.
        """
        force_n = max(0.0, _float_force(ideal_force))
        force_depth_m = force_n / self.stiffness_n_per_m
        context_depth_m = self._coerce_depth_from_context(context, force_depth_m)

        if force_depth_m <= 0.0:
            target_depth_m = 0.0
        else:
            if self.depth_force_consistency_ratio > 0.0:
                depth_cap = force_depth_m * self.depth_force_consistency_ratio
                bounded_context_depth_m = min(context_depth_m, float(depth_cap))
            else:
                bounded_context_depth_m = context_depth_m

            # Blend force-anchored and contact-anchored depths. This keeps the
            # model physically plausible while allowing local contact geometry
            # to modulate the signal without introducing sustained force bias.
            target_depth_m = (
                (self.depth_force_blend * force_depth_m)
                + ((1.0 - self.depth_force_blend) * bounded_context_depth_m)
            )

        dt_s = None
        try:
            if dt is not None:
                dt_s = max(0.0, float(dt))
        except (TypeError, ValueError):
            dt_s = None

        if self.depth_dynamics_tau_s > 0.0 and dt_s is not None and dt_s > 0.0:
            alpha = 1.0 - math.exp(-dt_s / self.depth_dynamics_tau_s)
            depth_m = ((1.0 - alpha) * self._last_depth_m) + (alpha * target_depth_m)
        else:
            depth_m = target_depth_m

        depth_m = max(0.0, float(depth_m))
        self._last_depth_m = depth_m

        voltage = self.c0 + (self.c1 * depth_m) + (self.c2 * depth_m * depth_m)
        voltage = self._clip_voltage(float(voltage))

        self._last_voltage = float(voltage)
        return self._last_voltage

    def infer_force(self, reading: float | np.ndarray) -> float:
        """Infer contact force from a voltage reading via polynomial inversion."""
        try:
            voltage = _float_force(reading)
        except (TypeError, ValueError, IndexError):
            return 0.0

        voltage = self._clip_voltage(voltage)

        if abs(self.c2) <= 1e-12:
            if abs(self.c1) <= 1e-12:
                depth_m = 0.0
            else:
                depth_m = (voltage - self.c0) / self.c1
        else:
            a = self.c2
            b = self.c1
            c = self.c0 - voltage
            disc = max(0.0, (b * b) - (4.0 * a * c))
            sqrt_disc = math.sqrt(disc)
            root1 = (-b + sqrt_disc) / (2.0 * a)
            root2 = (-b - sqrt_disc) / (2.0 * a)
            candidates = [r for r in (root1, root2) if math.isfinite(r)]
            positives = [r for r in candidates if r >= 0.0]
            depth_m = min(positives) if positives else 0.0

        force_n = max(0.0, float(depth_m) * self.stiffness_n_per_m)
        if force_n <= self.force_deadzone_n:
            return 0.0
        return float(force_n)

    def signal_vector(self) -> np.ndarray:
        """Return the last computed voltage as a single-element diagnostic vector."""
        return np.array([self._last_voltage], dtype=np.float64)

    def reset(self) -> None:
        """Clear internal state for a new episode."""
        self._last_voltage = 0.0
        self._last_depth_m = 0.0

    @staticmethod
    def aggregate_channel_forces(channel_forces: np.ndarray) -> float:
        """Aggregate per-channel signed forces into a single raw aggregate.

        Implements the multi-channel aggregation contract from
        ``docs/reference/n1-equation-sheet.md``:

        * **1 channel** -- direct pass-through.
        * **2 channels** -- adaptive blend between mean and max using a
          spread-based weight:
          ``blend = clip(|Fmax - Fmin| / 1.2, 0, 1)``
          ``F_agg = blend * Fmax + (1 - blend) * Favg``
        * **3+ channels** -- robust blend:
          ``F_agg = 0.65 * Q25 + 0.35 * mean``
        """
        forces = np.asarray(channel_forces, dtype=np.float64).ravel()
        n_channels = forces.size

        if n_channels == 0:
            return 0.0

        if n_channels == 1:
            return float(forces[0])

        if n_channels == 2:
            f0, f1 = float(forces[0]), float(forces[1])
            f_avg = (f0 + f1) * 0.5
            f_max = max(f0, f1)
            f_min = min(f0, f1)
            blend = min(max(abs(f_max - f_min) / 1.2, 0.0), 1.0)
            return blend * f_max + (1.0 - blend) * f_avg

        # 3+ channels: median-like blend with lower quantile
        q25 = float(np.percentile(forces, 25))
        f_mean = float(np.mean(forces))
        return 0.65 * q25 + 0.35 * f_mean


class SurrogateSensor(BaseSensor):
    """Data-driven surrogate signal model (A2 family).

    Expected NPZ artifact format:
    - output_dim (scalar)
    - weights_0, biases_0, ..., weights_L, biases_L  (forward model)
    - inverse_weights_0, inverse_biases_0, ...        (optional inverse model)

    The inverse MLP maps signal_vector -> force_estimate using a ReLU
    feedforward network (last layer has no activation).  When inverse
    weights are not available the sensor falls back to returning
    ``_last_force_n`` from the most recent ``read()`` call.
    """

    def __init__(
        self,
        *,
        saturate_limits: bool = True,
        artifact_path: str | Path | None = None,
        output_dim: int = sensor_defaults.DEFAULT_SURROGATE_OUTPUT_DIM,
        input_scale_xy_m: float = sensor_defaults.DEFAULT_SURROGATE_INPUT_SCALE_XY_M,
        input_scale_depth_m: float = sensor_defaults.DEFAULT_SURROGATE_INPUT_SCALE_DEPTH_M,
        output_scale: float = sensor_defaults.DEFAULT_SURROGATE_OUTPUT_SCALE,
        scalar_mode: str = sensor_defaults.DEFAULT_SURROGATE_SCALAR_MODE,
        force_to_depth_m_per_n: float = sensor_defaults.DEFAULT_SURROGATE_FORCE_TO_DEPTH_M_PER_N,
        min_scalar_output: float | None = None,
        max_scalar_output: float | None = None,
        max_force_n: float = 20.0,
        inverse_weights: list[np.ndarray] | None = None,
        inverse_biases: list[np.ndarray] | None = None,
    ):
        self.saturate_limits = bool(saturate_limits)
        self.artifact_path = None if artifact_path is None else Path(artifact_path)
        self.output_dim = max(1, int(output_dim))
        self.input_scale_xy_m = max(1e-6, float(input_scale_xy_m))
        self.input_scale_depth_m = max(1e-6, float(input_scale_depth_m))
        self.output_scale = max(0.0, float(output_scale))
        self.scalar_mode = str(scalar_mode or "l2").strip().lower()
        self.force_to_depth_m_per_n = max(0.0, float(force_to_depth_m_per_n))
        self.min_scalar_output = None if min_scalar_output is None else float(min_scalar_output)
        self.max_scalar_output = None if max_scalar_output is None else float(max_scalar_output)
        self.max_force_n = max(0.0, float(max_force_n))

        self._layers: list[tuple[np.ndarray, np.ndarray]] = []
        self._inverse_layers: list[tuple[np.ndarray, np.ndarray]] = []
        self._last_signal = np.zeros((self.output_dim,), dtype=np.float64)
        self._last_force_n = 0.0
        self._feature_buf = np.zeros(3, dtype=np.float64)
        self._load_artifact_if_available()

        # Accept externally supplied inverse weights (override artifact-loaded ones).
        if inverse_weights is not None and inverse_biases is not None:
            self._inverse_layers = [
                (np.asarray(w, dtype=np.float64), np.asarray(b, dtype=np.float64).reshape(-1))
                for w, b in zip(inverse_weights, inverse_biases)
            ]

    def _clip_scalar_output(self, value: float) -> float:
        if not self.saturate_limits:
            return float(value)
        out = float(value)
        if self.min_scalar_output is not None:
            out = max(out, self.min_scalar_output)
        if self.max_scalar_output is not None:
            out = min(out, self.max_scalar_output)
        return float(out)

    def _load_artifact_if_available(self) -> None:
        if self.artifact_path is None or not self.artifact_path.exists():
            return
        try:
            payload = np.load(str(self.artifact_path))
        except (OSError, ValueError):
            return

        try:
            loaded_output_dim = int(payload["output_dim"]) if "output_dim" in payload else self.output_dim
        except (TypeError, ValueError):
            loaded_output_dim = self.output_dim

        layers: list[tuple[np.ndarray, np.ndarray]] = []
        idx = 0
        while True:
            w_key = f"weights_{idx}"
            b_key = f"biases_{idx}"
            if (w_key not in payload) or (b_key not in payload):
                break

            w = np.asarray(payload[w_key], dtype=np.float64)
            b = np.asarray(payload[b_key], dtype=np.float64).reshape(-1)
            if w.ndim != 2 or b.ndim != 1:
                break
            if w.shape[1] != b.shape[0]:
                break
            layers.append((w, b))
            idx += 1

        if not layers:
            return
        if layers[0][0].shape[0] != 3:
            return

        self._layers = layers
        self.output_dim = int(max(1, loaded_output_dim, layers[-1][0].shape[1]))
        self._last_signal = np.zeros((self.output_dim,), dtype=np.float64)

        # Load inverse MLP weights if present in artifact.
        inv_layers: list[tuple[np.ndarray, np.ndarray]] = []
        inv_idx = 0
        while True:
            iw_key = f"inverse_weights_{inv_idx}"
            ib_key = f"inverse_biases_{inv_idx}"
            if (iw_key not in payload) or (ib_key not in payload):
                break
            iw = np.asarray(payload[iw_key], dtype=np.float64)
            ib = np.asarray(payload[ib_key], dtype=np.float64).reshape(-1)
            if iw.ndim != 2 or ib.ndim != 1:
                break
            if iw.shape[1] != ib.shape[0]:
                break
            inv_layers.append((iw, ib))
            inv_idx += 1

        if inv_layers:
            self._inverse_layers = inv_layers

    @staticmethod
    def _coerce_xy(context: Mapping[str, Any] | None) -> tuple[float, float]:
        if not isinstance(context, Mapping):
            return 0.0, 0.0

        raw = context.get("contact_surface_xy", None)
        if raw is None:
            raw = context.get("contact_xy", [0.0, 0.0])
        if isinstance(raw, (list, tuple)) and len(raw) >= 2:
            return float(raw[0]), float(raw[1])
        arr = np.asarray(raw, dtype=np.float64).reshape(-1)
        x = float(arr[0]) if arr.size > 0 else 0.0
        y = float(arr[1]) if arr.size > 1 else 0.0
        return x, y

    def _coerce_depth(self, context: Mapping[str, Any] | None) -> float:
        if isinstance(context, Mapping):
            try:
                depth = float(context.get("compression_depth_m", 0.0))
                return max(0.0, depth)
            except (TypeError, ValueError):
                pass
        return max(0.0, self._last_force_n * self.force_to_depth_m_per_n)

    def _forward_signal(self, features: np.ndarray) -> np.ndarray:
        if self._layers:
            out = features
            for idx, (w, b) in enumerate(self._layers):
                out = (out @ w) + b
                if idx < (len(self._layers) - 1):
                    out = np.tanh(out)
            if out.size != self.output_dim:
                if out.size < self.output_dim:
                    pad = np.zeros((self.output_dim - out.size,), dtype=np.float64)
                    out = np.concatenate([out, pad])
                else:
                    out = out[: self.output_dim]
            return self.output_scale * out

        # Deterministic fallback when no artifact is provided.
        idx = np.arange(self.output_dim, dtype=np.float64)
        phase = (0.9 * features[0]) + (1.3 * features[1]) + (2.2 * features[2])
        amp = max(0.0, features[2])
        base = np.sin((idx + 1.0) * phase) + 0.5 * np.cos((idx + 1.0) * (phase + 0.37))
        return self.output_scale * amp * base

    def _scalarize(self, signal: np.ndarray) -> float:
        if signal.size == 0:
            return 0.0
        if self.scalar_mode == "mean_abs":
            return float(np.mean(np.abs(signal)))
        if self.scalar_mode == "max_abs":
            return float(np.max(np.abs(signal)))
        # default: l2 norm normalized by sqrt(dim)
        return math.sqrt(float(np.dot(signal, signal)) / signal.size)

    def read(self, ideal_force: float | np.ndarray, dt: float | None = None, context: Mapping[str, Any] | None = None) -> float:
        """Read contact geometry and compute force estimate using surrogate MLP.

        Map (x, y, depth) features through the forward MLP to produce a signal vector.
        """
        _ = dt
        raw_force = _float_force(ideal_force)
        self._last_force_n = max(0.0, raw_force) if self.saturate_limits else raw_force

        x_m, y_m = self._coerce_xy(context)
        depth_m = self._coerce_depth(context)
        self._feature_buf[0] = x_m / self.input_scale_xy_m
        self._feature_buf[1] = y_m / self.input_scale_xy_m
        self._feature_buf[2] = depth_m / self.input_scale_depth_m

        self._last_signal = self._forward_signal(self._feature_buf)
        return self._clip_scalar_output(self._scalarize(self._last_signal))

    def _inverse_forward(self, signal: np.ndarray) -> float:
        """Run forward pass through the inverse MLP (ReLU hidden, linear output).

        Returns a scalar force estimate clamped to ``[0, max_force_n]``.
        """
        x = np.asarray(signal, dtype=np.float64).reshape(-1)
        for idx, (w, b) in enumerate(self._inverse_layers):
            x = (x @ w) + b
            if idx < (len(self._inverse_layers) - 1):
                x = np.maximum(0.0, x)  # ReLU
        force = float(x.reshape(-1)[0])
        return min(max(force, 0.0), self.max_force_n)

    def infer_force(self, reading: float | np.ndarray) -> float:
        """Infer force from the latest signal vector.

        When an inverse MLP is available the signal vector is mapped back
        to force space via the learned inverse model, and the result is
        clamped to ``[0, max_force_n]``.  Otherwise falls back to
        ``_last_force_n`` recorded during the most recent ``read()`` call.
        """
        _ = reading
        if self._inverse_layers:
            return self._inverse_forward(self._last_signal)
        return float(self._last_force_n)

    def signal_vector(self) -> np.ndarray:
        """Return the MLP output signal vector for diagnostic logging."""
        return self._last_signal.copy()

    def reset(self) -> None:
        """Clear internal state for a new episode."""
        self._last_force_n = 0.0
        self._last_signal = np.zeros((self.output_dim,), dtype=np.float64)
