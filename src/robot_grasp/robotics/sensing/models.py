"""Sensor abstractions and physics-grounded Sim2Real transfer models."""

from __future__ import annotations

import logging
import math
import warnings
from dataclasses import dataclass
from typing import Any, Mapping

import numpy as np

logger = logging.getLogger(__name__)
import scipy.io as sio
from scipy.interpolate import interp1d, UnivariateSpline
from scipy.signal import savgol_filter
from sklearn.isotonic import IsotonicRegression

from robot_grasp.robotics.sensing.electrical_catalog import default_circuit_for_electrical_model
from robot_grasp.robotics.sensing.geometry import load_sensor_geometry


def _as_scalar(value: Any, default: float = 0.0) -> float:
    try:
        arr = np.asarray(value, dtype=np.float64).reshape(-1)
        if arr.size == 0:
            return float(default)
        return float(arr[0])
    except (TypeError, ValueError):
        return float(default)


def _as_bool(value: Any, default: bool = False) -> bool:
    if value is None:
        return bool(default)
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, np.integer)):
        return bool(value)
    if isinstance(value, str):
        txt = value.strip().lower()
        if txt in {"1", "true", "yes", "y", "on"}:
            return True
        if txt in {"0", "false", "no", "n", "off"}:
            return False
    return bool(default)


def _safe_dt(dt: float | None) -> float:
    if dt is None:
        return 0.002
    try:
        out = float(dt)
    except (TypeError, ValueError):
        return 0.002
    if out <= 1e-9:
        return 0.002
    return out


@dataclass
class DeformationState:
    displacement_m: float = 0.0
    strain: float = 0.0
    strain_rate: float = 0.0
    effective_force_n: float = 0.0
    hysteresis_state: float = 0.0


@dataclass
class FingerDeformationParams:
    stiffness_n_per_m: float = 2400.0
    nonlinear_stiffness_n_per_m3: float = 2.5e6
    max_deflection_m: float = 0.012
    loading_tau_s: float = 0.045
    unloading_tau_s: float = 0.095
    hysteresis_ratio: float = 0.30
    rate_force_gain: float = 0.06
    creep_ratio: float = 0.15
    temperature_coeff_per_c: float = -0.002
    reference_temperature_c: float = 25.0
    min_stiffness_scale: float = 0.35

    @classmethod
    def from_mapping(cls, cfg: Mapping[str, Any] | None) -> "FingerDeformationParams":
        if not isinstance(cfg, Mapping):
            return cls()
        return cls(
            stiffness_n_per_m=float(cfg.get("stiffness_n_per_m", cls.stiffness_n_per_m)),
            nonlinear_stiffness_n_per_m3=float(
                cfg.get("nonlinear_stiffness_n_per_m3", cls.nonlinear_stiffness_n_per_m3)
            ),
            max_deflection_m=float(cfg.get("max_deflection_m", cls.max_deflection_m)),
            loading_tau_s=float(cfg.get("loading_tau_s", cls.loading_tau_s)),
            unloading_tau_s=float(cfg.get("unloading_tau_s", cls.unloading_tau_s)),
            hysteresis_ratio=float(cfg.get("hysteresis_ratio", cls.hysteresis_ratio)),
            rate_force_gain=float(cfg.get("rate_force_gain", cls.rate_force_gain)),
            creep_ratio=float(cfg.get("creep_ratio", cls.creep_ratio)),
            temperature_coeff_per_c=float(cfg.get("temperature_coeff_per_c", cls.temperature_coeff_per_c)),
            reference_temperature_c=float(cfg.get("reference_temperature_c", cls.reference_temperature_c)),
            min_stiffness_scale=float(cfg.get("min_stiffness_scale", cls.min_stiffness_scale)),
        )


class FingerDeformationModel:
    """Stateful visco-hyperelastic fingertip deformation proxy."""

    def __init__(self, params: FingerDeformationParams | None = None):
        self.params = params or FingerDeformationParams()
        self._disp = 0.0
        self._creep = 0.0
        self._prev_force = 0.0
        self._prev_disp = 0.0

    def reset(self) -> None:
        self._disp = 0.0
        self._creep = 0.0
        self._prev_force = 0.0
        self._prev_disp = 0.0

    def _solve_equilibrium_displacement(self, force_n: float, stiffness_n_per_m: float) -> float:
        if force_n <= 0.0:
            return 0.0

        k1 = max(1e-9, float(stiffness_n_per_m))
        k3 = max(0.0, float(self.params.nonlinear_stiffness_n_per_m3))

        x = min(force_n / k1, self.params.max_deflection_m)
        if k3 <= 1e-12:
            return float(np.clip(x, 0.0, self.params.max_deflection_m))

        for _ in range(4):
            f = (k1 * x) + (k3 * x * x * x) - force_n
            df = k1 + (3.0 * k3 * x * x)
            if abs(df) <= 1e-12:
                break
            x = x - (f / df)
            x = float(np.clip(x, 0.0, self.params.max_deflection_m))
        return x

    def step(self, force_n: float, dt: float, temperature_c: float = 25.0) -> DeformationState:
        dt_s = _safe_dt(dt)
        force = max(0.0, float(force_n))

        temp_scale = 1.0 + (self.params.temperature_coeff_per_c * (float(temperature_c) - self.params.reference_temperature_c))
        temp_scale = max(self.params.min_stiffness_scale, temp_scale)
        stiffness = max(1e-6, self.params.stiffness_n_per_m * temp_scale)

        target_eq = self._solve_equilibrium_displacement(force, stiffness)

        loading = force >= self._prev_force
        tau = self.params.loading_tau_s if loading else self.params.unloading_tau_s
        tau = max(1e-6, float(tau))
        alpha = 1.0 - math.exp(-dt_s / tau)

        self._creep += (target_eq - self._creep) * alpha
        target_disp = ((1.0 - self.params.hysteresis_ratio) * target_eq) + (self.params.hysteresis_ratio * self._creep)
        target_disp += self.params.creep_ratio * (self._creep - self._disp)
        target_disp = float(np.clip(target_disp, 0.0, self.params.max_deflection_m))

        self._prev_disp = self._disp
        self._disp += (target_disp - self._disp) * alpha
        self._disp = float(np.clip(self._disp, 0.0, self.params.max_deflection_m))

        strain = self._disp / max(self.params.max_deflection_m, 1e-9)
        strain_rate = (self._disp - self._prev_disp) / dt_s

        effective_force = (stiffness * self._disp) + (self.params.nonlinear_stiffness_n_per_m3 * (self._disp ** 3))
        effective_force += self.params.rate_force_gain * strain_rate
        effective_force = max(0.0, float(effective_force))

        self._prev_force = force

        return DeformationState(
            displacement_m=self._disp,
            strain=float(strain),
            strain_rate=float(strain_rate),
            effective_force_n=effective_force,
            hysteresis_state=float(self._creep),
        )


@dataclass
class SensorNoiseParams:
    gaussian_std: float = 0.0
    flicker_std: float = 0.0
    drift_std_per_s: float = 0.0
    outlier_prob_per_s: float = 0.0
    outlier_std: float = 0.0
    quantization_step: float = 0.0

    @classmethod
    def from_mapping(cls, cfg: Mapping[str, Any] | None, base_std: float = 0.0, scale: float = 1.0) -> "SensorNoiseParams":
        if not isinstance(cfg, Mapping):
            cfg = {}
        s = max(0.0, float(scale))
        g = float(cfg.get("gaussian_std", base_std)) * s
        f = float(cfg.get("flicker_std", 0.45 * base_std)) * s
        d = float(cfg.get("drift_std_per_s", 0.1 * base_std)) * s
        op = float(cfg.get("outlier_prob_per_s", 0.02))
        os = float(cfg.get("outlier_std", 3.0 * base_std)) * s
        q = float(cfg.get("quantization_step", 0.0))
        return cls(
            gaussian_std=max(0.0, g),
            flicker_std=max(0.0, f),
            drift_std_per_s=max(0.0, d),
            outlier_prob_per_s=max(0.0, op),
            outlier_std=max(0.0, os),
            quantization_step=max(0.0, q),
        )


class SensorNoiseModel:
    """Stateful colored + drift + spike noise model."""

    def __init__(self, params: SensorNoiseParams):
        self.params = params
        self._bias = 0.0
        self._flicker = 0.0

    def reset(self) -> None:
        self._bias = 0.0
        self._flicker = 0.0

    def apply(self, value: float, dt: float) -> float:
        dt_s = _safe_dt(dt)
        out = float(value)

        if self.params.drift_std_per_s > 0.0:
            self._bias += np.random.normal(0.0, self.params.drift_std_per_s * math.sqrt(dt_s))

        if self.params.flicker_std > 0.0:
            decay = math.exp(-dt_s / 0.25)
            flick = np.random.normal(0.0, self.params.flicker_std * math.sqrt(max(1e-9, 1.0 - decay * decay)))
            self._flicker = (decay * self._flicker) + flick

        white = np.random.normal(0.0, self.params.gaussian_std) if self.params.gaussian_std > 0.0 else 0.0

        spike = 0.0
        if self.params.outlier_prob_per_s > 0.0 and self.params.outlier_std > 0.0:
            if np.random.uniform(0.0, 1.0) < (self.params.outlier_prob_per_s * dt_s):
                spike = np.random.normal(0.0, self.params.outlier_std)

        out = out + self._bias + self._flicker + white + spike

        if self.params.quantization_step > 0.0:
            q = self.params.quantization_step
            out = float(np.round(out / q) * q)

        return out


@dataclass
class ACSensorPhysicsParams:
    enabled: bool = True
    demod_gain: float = 1.0
    strain_gain: float = 38.0
    strain_quadratic_gain: float = 14.0
    rate_gain: float = 1.8
    temperature_gain: float = 2.1
    human_touch_gain: float = 22.0
    cross_talk_ratio: float = 0.07
    channel_variability: float = 0.05
    line_noise_amplitude: float = 0.6
    line_noise_hz: float = 50.0
    reference_temperature_c: float = 25.0

    @classmethod
    def from_mapping(cls, cfg: Mapping[str, Any] | None) -> "ACSensorPhysicsParams":
        if not isinstance(cfg, Mapping):
            return cls()
        return cls(
            enabled=_as_bool(cfg.get("enabled", True), True),
            demod_gain=float(cfg.get("demod_gain", cls.demod_gain)),
            strain_gain=float(cfg.get("strain_gain", cls.strain_gain)),
            strain_quadratic_gain=float(cfg.get("strain_quadratic_gain", cls.strain_quadratic_gain)),
            rate_gain=float(cfg.get("rate_gain", cls.rate_gain)),
            temperature_gain=float(cfg.get("temperature_gain", cls.temperature_gain)),
            human_touch_gain=float(cfg.get("human_touch_gain", cls.human_touch_gain)),
            cross_talk_ratio=float(cfg.get("cross_talk_ratio", cls.cross_talk_ratio)),
            channel_variability=float(cfg.get("channel_variability", cls.channel_variability)),
            line_noise_amplitude=float(cfg.get("line_noise_amplitude", cls.line_noise_amplitude)),
            line_noise_hz=float(cfg.get("line_noise_hz", cls.line_noise_hz)),
            reference_temperature_c=float(cfg.get("reference_temperature_c", cls.reference_temperature_c)),
        )


@dataclass
class ElectricalSensorPhysicsParams:
    circuit: str = "piezoresistive_bridge"
    adc_gain: float = 1200.0
    adc_offset: float = 120.0
    adc_min: float = 0.0
    adc_max: float = 4095.0
    reference_temperature_c: float = 25.0
    temp_coeff_per_c: float = 0.0015
    excitation_v: float = 3.3

    resistance_ohm: float = 3000.0
    gauge_factor: float = 2.2
    strain_per_newton: float = 0.00045

    dielectric_gap_m: float = 65e-6
    electrode_area_m2: float = 12e-6
    epsilon_r: float = 3.1
    parasitic_cap_f: float = 30e-12
    demod_resistance_ohm: float = 20000.0
    drive_frequency_hz: float = 90000.0
    mechanical_deflection_per_newton_m: float = 1.6e-6

    piezo_d33_c_per_n: float = 180e-12
    piezo_d31_c_per_n: float = 70e-12
    charge_amp_cf_f: float = 1.2e-9
    charge_amp_rf_ohm: float = 2.2e6

    @classmethod
    def from_mapping(
        cls,
        cfg: Mapping[str, Any] | None,
        *,
        model_name: str = "",
        processor_hint: str = "",
    ) -> "ElectricalSensorPhysicsParams":
        if not isinstance(cfg, Mapping):
            cfg = {}

        hint = str(processor_hint or "").strip().lower()
        default_circuit = default_circuit_for_electrical_model(model_name)
        if hint == "electrical_capacitive":
            default_circuit = "capacitive_ac"
        elif hint == "electrical_piezoelectric":
            default_circuit = "piezoelectric_charge"
        elif hint == "electrical_piezoresistive":
            default_circuit = "piezoresistive_bridge"

        return cls(
            circuit=str(cfg.get("circuit", default_circuit) or default_circuit).strip().lower(),
            adc_gain=float(cfg.get("adc_gain", cls.adc_gain)),
            adc_offset=float(cfg.get("adc_offset", cls.adc_offset)),
            adc_min=float(cfg.get("adc_min", cls.adc_min)),
            adc_max=float(cfg.get("adc_max", cls.adc_max)),
            reference_temperature_c=float(cfg.get("reference_temperature_c", cls.reference_temperature_c)),
            temp_coeff_per_c=float(cfg.get("temp_coeff_per_c", cls.temp_coeff_per_c)),
            excitation_v=float(cfg.get("excitation_v", cls.excitation_v)),
            resistance_ohm=float(cfg.get("resistance_ohm", cls.resistance_ohm)),
            gauge_factor=float(cfg.get("gauge_factor", cls.gauge_factor)),
            strain_per_newton=float(cfg.get("strain_per_newton", cls.strain_per_newton)),
            dielectric_gap_m=float(cfg.get("dielectric_gap_m", cls.dielectric_gap_m)),
            electrode_area_m2=float(cfg.get("electrode_area_m2", cls.electrode_area_m2)),
            epsilon_r=float(cfg.get("epsilon_r", cls.epsilon_r)),
            parasitic_cap_f=float(cfg.get("parasitic_cap_f", cls.parasitic_cap_f)),
            demod_resistance_ohm=float(cfg.get("demod_resistance_ohm", cls.demod_resistance_ohm)),
            drive_frequency_hz=float(cfg.get("drive_frequency_hz", cls.drive_frequency_hz)),
            mechanical_deflection_per_newton_m=float(
                cfg.get("mechanical_deflection_per_newton_m", cls.mechanical_deflection_per_newton_m)
            ),
            piezo_d33_c_per_n=float(cfg.get("piezo_d33_c_per_n", cls.piezo_d33_c_per_n)),
            piezo_d31_c_per_n=float(cfg.get("piezo_d31_c_per_n", cls.piezo_d31_c_per_n)),
            charge_amp_cf_f=float(cfg.get("charge_amp_cf_f", cls.charge_amp_cf_f)),
            charge_amp_rf_ohm=float(cfg.get("charge_amp_rf_ohm", cls.charge_amp_rf_ohm)),
        )


class BaseSensor:
    """Base sensor interface used by runtime sensing pipelines."""

    def read(self, ideal_force, dt: float | None = None, context: Mapping[str, Any] | None = None):
        raise NotImplementedError

    def infer_force(self, reading):
        raise NotImplementedError

    def reset(self) -> None:
        return None


class IdealSensor(BaseSensor):
    """Perfect MuJoCo physics sensor. No noise, no deformation."""

    def read(self, ideal_force, dt: float | None = None, context: Mapping[str, Any] | None = None):
        _ = dt
        _ = context
        return ideal_force

    def infer_force(self, reading):
        return reading


class ModeledDataSensor(BaseSensor):
    """Empirical transfer model with optional deformation and realistic noise."""

    def __init__(
        self,
        mat_file_path,
        channel_idx=0,
        poly_degree=3,
        noise=False,
        method="isotonic",
        clean_data=True,
        saturate_limits=True,
        deformation: Mapping[str, Any] | None = None,
        noise_config: Mapping[str, Any] | None = None,
        sensor_name: str = "",
        noise_scale: float = 1.0,
        enable_deformation: bool = False,
    ):
        self.sensor_name = str(sensor_name or "")
        self.method = str(method)
        self.noise_enabled = _as_bool(noise, False)
        self.saturate_limits = bool(saturate_limits)
        self.force_deadzone = 0.02

        self.strain_signal_gain = 0.0
        self.rate_signal_gain = 0.0
        self.hysteresis_signal_gain = 0.0
        self._last_force_gain = 1.0
        self._last_deformation = DeformationState()

        forces, full_measurements, selected_measurements, safe_channel_idx = self._load_mat_data(
            mat_file_path,
            channel_idx,
        )
        self.channel_idx = safe_channel_idx
        self.channel_count = int(full_measurements.shape[1])
        self._full_measurements = full_measurements

        measurements = np.asarray(selected_measurements, dtype=np.float64).flatten()
        forces = np.asarray(forces, dtype=np.float64).flatten()

        self.min_val = float(np.min(measurements))
        self.max_val = float(np.max(measurements))

        if clean_data:
            measurements = self._clean_measurements(measurements)

        sort_idx = np.argsort(forces)
        self._forces_sorted = forces[sort_idx]
        self._measurements_sorted = measurements[sort_idx]
        forces_unique, unique_indices = np.unique(self._forces_sorted, return_index=True)
        measurements_unique = self._measurements_sorted[unique_indices]

        self.transfer_function = self._build_transfer_function(
            method=self.method,
            poly_degree=self._resolve_poly_degree(poly_degree),
            forces=forces,
            forces_sorted=self._forces_sorted,
            measurements=measurements,
            forces_unique=forces_unique,
            measurements_unique=measurements_unique,
        )

        predicted_measurements = np.asarray(self.transfer_function(forces), dtype=np.float64).reshape(-1)
        residuals = measurements - predicted_measurements
        self.noise_std = float(np.std(residuals)) if residuals.size > 0 else 0.0

        self.inverse_transfer_function = self._build_inverse_transfer(
            forces=forces,
            measurements=measurements,
            saturate_limits=self.saturate_limits,
        )

        self.zero_adc, self.force_offset = self._calibrate_zero_force()

        self.deformation_model = None
        if _as_bool(enable_deformation, False):
            self.deformation_model = FingerDeformationModel(FingerDeformationParams.from_mapping(deformation))
            if isinstance(deformation, Mapping):
                self.strain_signal_gain = float(deformation.get("strain_signal_gain", 0.0))
                self.rate_signal_gain = float(deformation.get("rate_signal_gain", 0.0))
                self.hysteresis_signal_gain = float(deformation.get("hysteresis_signal_gain", 0.0))

        self.noise_model = None
        if self.noise_enabled:
            nparams = SensorNoiseParams.from_mapping(noise_config, base_std=self.noise_std, scale=float(noise_scale))
            self.noise_model = SensorNoiseModel(nparams)

    @staticmethod
    def _clean_measurements(measurements: np.ndarray) -> np.ndarray:
        if len(measurements) <= 6:
            return measurements

        dynamic_window = int(np.sqrt(len(measurements)))
        if dynamic_window % 2 == 0:
            dynamic_window += 1

        dynamic_window = max(5, min(dynamic_window, len(measurements) - 1))
        if dynamic_window % 2 == 0:
            dynamic_window += 1

        poly_order = 3
        if dynamic_window <= poly_order:
            dynamic_window = poly_order + 2

        return savgol_filter(
            measurements,
            window_length=dynamic_window,
            polyorder=poly_order,
            mode="nearest",
        )

    @staticmethod
    def _load_mat_data(mat_file_path, channel_idx):
        try:
            data = sio.loadmat(mat_file_path)
        except Exception as e:
            raise FileNotFoundError(f"Failed to load {mat_file_path}. Error: {e}") from e

        if "forces" not in data or "measurements" not in data:
            raise KeyError(
                f"Invalid modeled sensor file '{mat_file_path}': expected keys 'forces' and 'measurements'."
            )

        forces = np.asarray(data["forces"], dtype=np.float64).reshape(-1)
        measurements = np.asarray(data["measurements"], dtype=np.float64)
        if measurements.ndim == 1:
            measurements = measurements.reshape(-1, 1)
        elif measurements.ndim > 2:
            measurements = measurements.reshape(measurements.shape[0], -1)

        try:
            requested_channel_idx = int(channel_idx)
        except (TypeError, ValueError):
            requested_channel_idx = 0

        max_channel_idx = int(max(0, measurements.shape[1] - 1))
        safe_channel_idx = int(np.clip(requested_channel_idx, 0, max_channel_idx))

        if safe_channel_idx != requested_channel_idx:
            warnings.warn(
                (
                    f"Requested channel {requested_channel_idx} is out of range for '{mat_file_path}' "
                    f"(available: 0..{max_channel_idx}). Using channel {safe_channel_idx} instead."
                ),
                RuntimeWarning,
            )

        selected = measurements[:, safe_channel_idx]
        return forces, measurements, selected, safe_channel_idx

    def _resolve_poly_degree(self, poly_degree: Any) -> int:
        """Return a robust polynomial degree, only required for poly regression."""
        if str(self.method).strip().lower() != "poly":
            return 3
        try:
            degree = int(poly_degree)
        except (TypeError, ValueError):
            degree = 3
        return max(1, degree)

    def _build_transfer_function(
        self,
        method: str,
        poly_degree: int,
        forces: np.ndarray,
        forces_sorted: np.ndarray,
        measurements: np.ndarray,
        forces_unique: np.ndarray,
        measurements_unique: np.ndarray,
    ):
        method = str(method).strip().lower()

        if method == "isotonic":
            out_of_bounds = "clip" if self.saturate_limits else "nan"
            iso_reg = IsotonicRegression(out_of_bounds=out_of_bounds)
            iso_reg.fit(forces_sorted, measurements[np.argsort(forces)])

            if self.saturate_limits:
                return iso_reg.predict

            x_thr = np.asarray(getattr(iso_reg, "X_thresholds_", []), dtype=np.float64)
            y_thr = np.asarray(getattr(iso_reg, "y_thresholds_", []), dtype=np.float64)

            def _iso_predict_extrap(values):
                x = np.asarray(values, dtype=np.float64)
                if x_thr.size < 2 or y_thr.size < 2:
                    return iso_reg.predict(x)

                y = np.interp(x, x_thr, y_thr)

                left_mask = x < float(x_thr[0])
                if np.any(left_mask):
                    left_den = float(x_thr[1] - x_thr[0])
                    left_slope = 0.0 if abs(left_den) <= 1e-12 else float((y_thr[1] - y_thr[0]) / left_den)
                    y[left_mask] = float(y_thr[0]) + (x[left_mask] - float(x_thr[0])) * left_slope

                right_mask = x > float(x_thr[-1])
                if np.any(right_mask):
                    right_den = float(x_thr[-1] - x_thr[-2])
                    right_slope = 0.0 if abs(right_den) <= 1e-12 else float((y_thr[-1] - y_thr[-2]) / right_den)
                    y[right_mask] = float(y_thr[-1]) + (x[right_mask] - float(x_thr[-1])) * right_slope

                return y

            return _iso_predict_extrap

        if method == "poly":
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                coeffs = np.polyfit(forces, measurements, poly_degree)
                return np.poly1d(coeffs)

        if method == "interp":
            return interp1d(
                forces_unique,
                measurements_unique,
                kind="linear",
                fill_value="extrapolate",
            )

        if method == "spline":
            return UnivariateSpline(forces_unique, measurements_unique, s=None)

        raise ValueError(f"Unknown regression method: {method}.")

    def _build_inverse_transfer(self, forces: np.ndarray, measurements: np.ndarray, saturate_limits: bool):
        sort_meas_idx = np.argsort(measurements)
        meas_sorted_inv = measurements[sort_meas_idx]
        forces_sorted_inv = forces[sort_meas_idx]

        meas_unique_inv, unique_inv_indices = np.unique(meas_sorted_inv, return_index=True)
        forces_unique_inv = forces_sorted_inv[unique_inv_indices]

        return interp1d(
            meas_unique_inv,
            forces_unique_inv,
            kind="linear",
            bounds_error=False,
            fill_value=(forces_unique_inv[0], forces_unique_inv[-1]) if saturate_limits else "extrapolate",
        )

    def _calibrate_zero_force(self):
        try:
            zero_adc = float(np.asarray(self.transfer_function(np.array([0.0]))).reshape(-1)[0])
        except Exception:
            logger.debug("Zero-force ADC calibration failed for '%s', using min_val", getattr(self, 'mat_file_path', '?'), exc_info=True)
            zero_adc = float(self.min_val)

        if self.saturate_limits:
            zero_adc = float(np.clip(zero_adc, self.min_val, self.max_val))

        try:
            baseline_force = float(self.inverse_transfer_function(zero_adc))
        except Exception:
            logger.debug("Inverse transfer calibration failed for '%s', using 0.0", getattr(self, 'mat_file_path', '?'), exc_info=True)
            baseline_force = 0.0

        return float(zero_adc), float(baseline_force)

    def _compute_modeled_reading(self, ideal_force: float, dt: float, context: Mapping[str, Any] | None) -> float:
        force_n = max(0.0, float(ideal_force))
        eff_force = force_n

        if self.deformation_model is not None:
            temp_c = _as_scalar((context or {}).get("temperature_c", 25.0), 25.0)
            deformation_state = self.deformation_model.step(force_n, dt=dt, temperature_c=temp_c)
            self._last_deformation = deformation_state
            eff_force = float(deformation_state.effective_force_n)
        else:
            self._last_deformation = DeformationState(effective_force_n=eff_force)

        base_read = _as_scalar(self.transfer_function(np.array([eff_force])), 0.0)

        if self.deformation_model is not None:
            base_read += self.strain_signal_gain * self._last_deformation.strain
            base_read += self.rate_signal_gain * self._last_deformation.strain_rate
            base_read += self.hysteresis_signal_gain * self._last_deformation.hysteresis_state

        denom = max(1e-9, force_n)
        self._last_force_gain = max(1e-6, eff_force / denom) if force_n > 0.0 else 1.0
        return float(base_read)

    def _apply_postprocessing(self, reading: float, dt: float, context: Mapping[str, Any] | None) -> float:
        _ = context
        out = float(reading)
        if self.noise_enabled and self.noise_model is not None:
            out = self.noise_model.apply(out, dt)

        if self.saturate_limits:
            out = float(np.clip(out, self.min_val, self.max_val))
        return out

    def _read_single(self, ideal_force: float, dt: float, context: Mapping[str, Any] | None) -> float:
        base = self._compute_modeled_reading(ideal_force=ideal_force, dt=dt, context=context)
        return self._apply_postprocessing(base, dt=dt, context=context)

    def read(self, ideal_force, dt: float | None = None, context: Mapping[str, Any] | None = None):
        dt_s = _safe_dt(dt)
        arr = np.asarray(ideal_force, dtype=np.float64).reshape(-1)
        scalar_input = np.asarray(ideal_force).ndim == 0 or arr.size == 1

        out = np.array([self._read_single(float(v), dt=dt_s, context=context) for v in arr], dtype=np.float64)
        return float(out[0]) if scalar_input else out

    def infer_force(self, reading):
        reading_val = _as_scalar(reading, 0.0)
        inferred_eff = float(self.inverse_transfer_function(reading_val)) - self.force_offset
        inferred_nominal = inferred_eff / max(1e-6, self._last_force_gain)
        inferred_nominal = max(0.0, float(inferred_nominal))

        if inferred_nominal <= self.force_deadzone:
            return 0.0
        return inferred_nominal

    def reset(self) -> None:
        self._last_force_gain = 1.0
        self._last_deformation = DeformationState()
        if self.deformation_model is not None:
            self.deformation_model.reset()
        if self.noise_model is not None:
            self.noise_model.reset()


class ACModeledSensor(ModeledDataSensor):
    """Physics-inspired AC/EIT sensor model on top of empirical transfer curves."""

    def __init__(
        self,
        mat_file_path,
        channel_idx=0,
        poly_degree=3,
        noise=True,
        method="isotonic",
        clean_data=True,
        saturate_limits=True,
        deformation: Mapping[str, Any] | None = None,
        noise_config: Mapping[str, Any] | None = None,
        ac_config: Mapping[str, Any] | None = None,
        sensor_name: str = "",
        noise_scale: float = 1.0,
        enable_deformation: bool = True,
    ):
        super().__init__(
            mat_file_path=mat_file_path,
            channel_idx=channel_idx,
            poly_degree=poly_degree,
            noise=noise,
            method=method,
            clean_data=clean_data,
            saturate_limits=saturate_limits,
            deformation=deformation,
            noise_config=noise_config,
            sensor_name=sensor_name,
            noise_scale=noise_scale,
            enable_deformation=enable_deformation,
        )
        self.ac_params = ACSensorPhysicsParams.from_mapping(ac_config)
        self._line_phase = 0.0

        chan_std = np.std(self._full_measurements, axis=0) if self._full_measurements.size > 0 else np.ones(1)
        if chan_std.size == 0:
            chan_std = np.ones(1)
        denom = float(np.max(np.abs(chan_std)))
        if denom <= 1e-12:
            chan_signature = np.zeros_like(chan_std, dtype=np.float64)
        else:
            chan_signature = chan_std / denom
        idx = int(np.clip(self.channel_idx, 0, len(chan_signature) - 1))
        self._channel_signature = float(chan_signature[idx])
        self._global_channel_activity = float(np.mean(chan_signature)) if chan_signature.size > 0 else 0.0

    def _compute_modeled_reading(self, ideal_force: float, dt: float, context: Mapping[str, Any] | None) -> float:
        base = super()._compute_modeled_reading(ideal_force=ideal_force, dt=dt, context=context)
        if not self.ac_params.enabled:
            return base

        ctx = context or {}
        temp_c = _as_scalar(ctx.get("temperature_c", self.ac_params.reference_temperature_c), self.ac_params.reference_temperature_c)
        human_touch = _as_bool(ctx.get("human_touch", False), False)

        d = self._last_deformation
        modulation = 0.0
        modulation += self.ac_params.strain_gain * d.strain
        modulation += self.ac_params.strain_quadratic_gain * (d.strain ** 2)
        modulation += self.ac_params.rate_gain * d.strain_rate
        modulation += self.ac_params.temperature_gain * (temp_c - self.ac_params.reference_temperature_c)
        if human_touch:
            modulation += self.ac_params.human_touch_gain

        channel_term = 1.0 + (self.ac_params.channel_variability * self._channel_signature)
        modulation *= channel_term
        modulation += self.ac_params.cross_talk_ratio * self._global_channel_activity

        if self.noise_enabled and self.ac_params.line_noise_amplitude != 0.0:
            self._line_phase += (2.0 * math.pi * self.ac_params.line_noise_hz * dt)
            self._line_phase = float(np.mod(self._line_phase, 2.0 * math.pi))
            line_noise = self.ac_params.line_noise_amplitude * math.sin(self._line_phase)
        else:
            line_noise = 0.0

        return float(base + (self.ac_params.demod_gain * modulation) + line_noise)


class ElectricalPhysicsSensor(BaseSensor):
    """Explicit electrical circuit model with geometry-aware multi-site tactile response."""

    def __init__(
        self,
        *,
        model_name: str,
        data_dir,
        sensor_name: str = "",
        processor_hint: str = "electrical",
        electrical_config: Mapping[str, Any] | None = None,
        geometry_config: Mapping[str, Any] | str | None = None,
        noise: bool = True,
        noise_config: Mapping[str, Any] | None = None,
        noise_scale: float = 1.0,
        deformation: Mapping[str, Any] | None = None,
        enable_deformation: bool = True,
        saturate_limits: bool = True,
    ):
        self.sensor_name = str(sensor_name or "")
        self.model_name = str(model_name or "")
        self.saturate_limits = bool(saturate_limits)
        self.force_deadzone = 0.02

        self.params = ElectricalSensorPhysicsParams.from_mapping(
            electrical_config,
            model_name=self.model_name,
            processor_hint=processor_hint,
        )
        self.geometry = load_sensor_geometry(
            data_dir=data_dir,
            model_name=self.model_name,
            geometry_config=geometry_config,
        )

        self.deformation_model = None
        self._last_deformation = DeformationState()
        if _as_bool(enable_deformation, True):
            self.deformation_model = FingerDeformationModel(FingerDeformationParams.from_mapping(deformation))

        self.noise_enabled = _as_bool(noise, True)
        self.noise_model = None
        if self.noise_enabled:
            nparams = SensorNoiseParams.from_mapping(noise_config, base_std=2.0, scale=float(noise_scale))
            self.noise_model = SensorNoiseModel(nparams)

        self._line_phase = 0.0
        self._last_charge_c = 0.0
        self._last_transfer_gain = 1.0

    @staticmethod
    def _vector2(value: Any) -> np.ndarray:
        arr = np.asarray(value if value is not None else [0.0, 0.0], dtype=np.float64).reshape(-1)
        x = float(arr[0]) if arr.size > 0 else 0.0
        y = float(arr[1]) if arr.size > 1 else 0.0
        return np.array([x, y], dtype=np.float64)

    def _effective_force(self, force_n: float, dt: float, context: Mapping[str, Any]) -> float:
        if self.deformation_model is None:
            self._last_deformation = DeformationState(effective_force_n=force_n)
            return max(0.0, float(force_n))

        temp_c = _as_scalar(context.get("temperature_c", self.params.reference_temperature_c), self.params.reference_temperature_c)
        self._last_deformation = self.deformation_model.step(max(0.0, float(force_n)), dt=dt, temperature_c=temp_c)
        return max(0.0, float(self._last_deformation.effective_force_n))

    def _apply_temperature_scale(self, value: float, context: Mapping[str, Any]) -> float:
        temp_c = _as_scalar(context.get("temperature_c", self.params.reference_temperature_c), self.params.reference_temperature_c)
        scale = 1.0 + (self.params.temp_coeff_per_c * (temp_c - self.params.reference_temperature_c))
        return float(value) * max(0.2, float(scale))

    def _piezoresistive_bridge_adc(self, site_forces: np.ndarray) -> float:
        gf = float(self.params.gauge_factor)
        k_strain = float(self.params.strain_per_newton)

        site_strain = k_strain * np.asarray(site_forces, dtype=np.float64)
        bridge_terms = (self.params.excitation_v / 4.0) * gf * site_strain
        vout = float(np.sum(bridge_terms))
        vout /= max(1.0, float(len(site_forces)))

        adc = self.params.adc_offset + (self.params.adc_gain * vout)
        return float(adc)

    def _capacitive_ac_adc(self, site_forces: np.ndarray, dt: float) -> float:
        eps0 = 8.854e-12
        eps = eps0 * max(1.0, float(self.params.epsilon_r))
        area = max(1e-12, float(self.params.electrode_area_m2))
        gap0 = max(1e-7, float(self.params.dielectric_gap_m))
        mech = max(1e-9, float(self.params.mechanical_deflection_per_newton_m))

        caps = []
        for force_i in np.asarray(site_forces, dtype=np.float64):
            gap = max(1e-7, gap0 - (mech * max(0.0, float(force_i))))
            caps.append(eps * area / gap)

        c_total = float(np.sum(caps)) + max(0.0, float(self.params.parasitic_cap_f))
        omega = 2.0 * math.pi * max(1.0, float(self.params.drive_frequency_hz))
        rc = max(1e-9, float(self.params.demod_resistance_ohm) * c_total)
        carrier = self.params.excitation_v * ((omega * rc) / math.sqrt(1.0 + (omega * rc * omega * rc)))

        self._line_phase += (2.0 * math.pi * self.params.drive_frequency_hz * dt)
        self._line_phase = float(np.mod(self._line_phase, 2.0 * math.pi))
        ripple = 0.02 * math.sin(self._line_phase) if self.noise_enabled else 0.0
        demod = carrier * (1.0 + ripple)

        adc = self.params.adc_offset + (self.params.adc_gain * demod)
        return float(adc)

    def _piezoelectric_adc(self, site_forces: np.ndarray, shear_xy: np.ndarray, dt: float) -> float:
        fn = float(np.sum(np.asarray(site_forces, dtype=np.float64)))
        fs = float(np.linalg.norm(shear_xy))
        q_c = (self.params.piezo_d33_c_per_n * fn) + (self.params.piezo_d31_c_per_n * fs)

        dq_dt = (q_c - self._last_charge_c) / max(1e-6, float(dt))
        self._last_charge_c = q_c

        cf = max(1e-12, float(self.params.charge_amp_cf_f))
        rf = max(1.0, float(self.params.charge_amp_rf_ohm))
        tau = max(1e-6, rf * cf)

        quasi_static = q_c / cf
        dynamic = rf * dq_dt
        high_pass_scale = math.exp(-dt / tau)
        vout = (high_pass_scale * dynamic) + ((1.0 - high_pass_scale) * quasi_static)

        adc = self.params.adc_offset + (self.params.adc_gain * vout)
        return float(adc)

    def _compute_adc(self, force_n: float, dt: float, context: Mapping[str, Any]) -> float:
        contact_xy = context.get("contact_xy", [0.0, 0.0])
        shear_xy = self._vector2(context.get("contact_tangent_force_xy", [0.0, 0.0]))
        context_normal_force = max(0.0, _as_scalar(context.get("contact_normal_force", force_n), force_n))
        nominal_force = max(0.0, float(max(force_n, context_normal_force)))

        eff_force = self._effective_force(nominal_force, dt=dt, context=context)
        site_forces = self.geometry.site_stimulus(
            normal_force_n=eff_force,
            shear_xy_n=shear_xy,
            contact_xy=contact_xy,
        )

        circuit = str(self.params.circuit or "piezoresistive_bridge").strip().lower()
        if circuit == "capacitive_ac":
            adc = self._capacitive_ac_adc(site_forces=site_forces, dt=dt)
        elif circuit == "piezoelectric_charge":
            adc = self._piezoelectric_adc(site_forces=site_forces, shear_xy=shear_xy, dt=dt)
        else:
            adc = self._piezoresistive_bridge_adc(site_forces=site_forces)

        adc = self._apply_temperature_scale(adc, context=context)
        denom = max(1e-9, nominal_force)
        self._last_transfer_gain = max(1e-6, adc / denom) if nominal_force > 0.0 else 1.0
        return float(adc)

    def read(self, ideal_force, dt: float | None = None, context: Mapping[str, Any] | None = None):
        dt_s = _safe_dt(dt)
        ctx = dict(context or {})

        force_n = max(0.0, _as_scalar(ideal_force, 0.0))
        adc = self._compute_adc(force_n=force_n, dt=dt_s, context=ctx)

        if self.noise_enabled and self.noise_model is not None:
            adc = self.noise_model.apply(adc, dt_s)

        if self.saturate_limits:
            adc = float(np.clip(adc, self.params.adc_min, self.params.adc_max))
        return float(adc)

    def infer_force(self, reading):
        reading_val = max(0.0, _as_scalar(reading, 0.0))
        inferred = reading_val / max(1e-6, self._last_transfer_gain)
        if inferred <= self.force_deadzone:
            return 0.0
        return float(max(0.0, inferred))

    def reset(self) -> None:
        self._line_phase = 0.0
        self._last_charge_c = 0.0
        self._last_transfer_gain = 1.0
        self._last_deformation = DeformationState()
        if self.deformation_model is not None:
            self.deformation_model.reset()
        if self.noise_model is not None:
            self.noise_model.reset()