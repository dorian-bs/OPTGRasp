"""Data-driven surrogate signal model (A2 family).

Role in runtime architecture:
    Forward MLP maps (x, y, depth) features to a learned signal vector and an
    optional inverse MLP maps the signal back to a force estimate.
Key collaborators:
    - ``robot_grasp.robotics.sensing.factory.build_sensor_processor``
    - ``robot_grasp.robotics.sensing.defaults`` (DEFAULT_SURROGATE_* parameters)
    - ``data/sensor_models/surrogate/A2_surrogate.npz`` (default artifact)
Invariants and safety constraints:
    - When the artifact is missing the deterministic fallback signal generator
      is used; never silent zeros.
    - ``infer_force`` falls back to the last force when no inverse MLP is loaded.
"""


from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from .. import defaults as sensor_defaults
from ._base import BaseSensor, _float_force


__all__ = ["SurrogateSensor"]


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
        return math.sqrt(float(np.dot(signal, signal)) / signal.size)

    def read(self, ideal_force: float | np.ndarray, dt: float | None = None, context: Mapping[str, Any] | None = None) -> float:
        """Read contact geometry and compute force estimate using surrogate MLP."""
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
        """Run forward pass through the inverse MLP (ReLU hidden, linear output)."""
        x = np.asarray(signal, dtype=np.float64).reshape(-1)
        for idx, (w, b) in enumerate(self._inverse_layers):
            x = (x @ w) + b
            if idx < (len(self._inverse_layers) - 1):
                x = np.maximum(0.0, x)
        force = float(x.reshape(-1)[0])
        return min(max(force, 0.0), self.max_force_n)

    def infer_force(self, reading: float | np.ndarray) -> float:
        """Infer force from a signal vector (or the last cached one) via inverse MLP.

        If *reading* is array-like with the model's output dimensionality, it is
        used directly as the inverse-MLP input — making the call idempotent and
        decoupled from any prior ``read()``.  Scalar or mismatched-shape inputs
        fall back to the most recent cached signal.
        """
        if self._inverse_layers:
            signal = self._last_signal
            if isinstance(reading, np.ndarray):
                arr = np.asarray(reading, dtype=np.float64).reshape(-1)
                if arr.size == self.output_dim:
                    signal = arr
            return self._inverse_forward(signal)
        return float(self._last_force_n)

    def signal_vector(self) -> np.ndarray:
        """Return the MLP output signal vector for diagnostic logging."""
        return self._last_signal.copy()

    def reset(self) -> None:
        """Clear internal state for a new episode."""
        self._last_force_n = 0.0
        self._last_signal = np.zeros((self.output_dim,), dtype=np.float64)
