"""Benchmark helpers for cross-fingertip sensor simulation and quality scoring."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping
import csv

import numpy as np
import scipy.io as sio

from robot_grasp.robotics.sensing.factory import (
    build_sensor_processor,
    infer_sensor_family,
)
from robot_grasp.robotics.sensing.presets import sensor_preset_for_model
from robot_grasp.robotics.sensing.utils import (
    list_sensor_model_options,
    resolve_sensor_model_mat_path,
)


BENCHMARK_MODES: tuple[str, ...] = ("normal", "bent", "straight")
TEMPERATURE_SWEEP_C: np.ndarray = np.linspace(24.0, 38.0, 41)
PASSIVE_FAMILIES: frozenset[str] = frozenset({"P1", "P2", "T1", "T2"})


@dataclass(frozen=True)
class FingertipBenchmarkResult:
    """Aggregated benchmark summary for one fingertip family."""

    family: str
    anchor_mode: str
    force_sensitivity_adc_per_n: float
    force_inference_rmse_n: float
    hysteresis_index: float
    orientation_anisotropy_index: float
    temperature_corr: float
    temperature_slope_adc_per_c: float
    human_touch_delta_adc: float
    human_touch_ratio: float
    channel_count: int
    effective_channel_count: float
    multimodal_index: float
    robustness_index: float
    quality_score: float

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def discover_fingertip_families(data_dir) -> list[str]:
    """Discover unique fingertip family IDs from available `.mat` sensor models."""

    families: set[str] = set()
    for model_id in list_sensor_model_options(data_dir):
        model = str(model_id or "").strip()
        if not model:
            continue
        family = infer_sensor_family(model)
        if not family:
            continue
        if family in {"A1", "A2", "B1", "F1", "F2", "G1", "H1", "N1", "P1", "P2", "Q1", "R1", "T1", "T2", "Z1"}:
            families.add(family)
    return sorted(families)


def estimate_effective_channel_count(measurements: np.ndarray) -> float:
    """Estimate information-bearing channel count from covariance effective rank."""

    arr = np.asarray(measurements, dtype=np.float64)
    if arr.ndim == 1:
        arr = arr.reshape(-1, 1)
    if arr.size == 0:
        return 1.0

    centered = arr - np.mean(arr, axis=0, keepdims=True)
    if centered.shape[0] < 2:
        return 1.0

    cov = np.cov(centered, rowvar=False)
    cov = np.atleast_2d(np.asarray(cov, dtype=np.float64))
    if cov.size == 0:
        return 1.0

    eigvals = np.linalg.eigvalsh(cov)
    eigvals = np.clip(np.real(eigvals), 0.0, None)
    total = float(np.sum(eigvals))
    if total <= 1e-12:
        return 1.0

    p = eigvals / total
    p = p[p > 0.0]
    if p.size == 0:
        return 1.0

    entropy = -float(np.sum(p * np.log(p)))
    eff = float(np.exp(entropy))
    return float(np.clip(eff, 1.0, float(arr.shape[1])))


def compute_hysteresis_index(force_n: np.ndarray, reading: np.ndarray) -> float:
    """Compute normalized loading-unloading loop area proxy from one ramp cycle."""

    f = np.asarray(force_n, dtype=np.float64).reshape(-1)
    y = np.asarray(reading, dtype=np.float64).reshape(-1)
    n = int(min(f.size, y.size))
    if n < 10:
        return 0.0

    f = f[:n]
    y = y[:n]
    peak_idx = int(np.argmax(f))
    if peak_idx < 3 or peak_idx >= (n - 4):
        return 0.0

    f_load = f[: peak_idx + 1]
    y_load = y[: peak_idx + 1]
    f_unload = f[peak_idx:][::-1]
    y_unload = y[peak_idx:][::-1]

    f_load_u, i_load = np.unique(f_load, return_index=True)
    y_load_u = y_load[i_load]
    f_unload_u, i_unload = np.unique(f_unload, return_index=True)
    y_unload_u = y_unload[i_unload]

    lo = max(float(np.min(f_load_u)), float(np.min(f_unload_u)))
    hi = min(float(np.max(f_load_u)), float(np.max(f_unload_u)))
    if hi <= lo:
        return 0.0

    probe = np.linspace(lo, hi, 96)
    y_load_i = np.interp(probe, f_load_u, y_load_u)
    y_unload_i = np.interp(probe, f_unload_u, y_unload_u)

    span = max(1e-9, float(np.ptp(y)))
    return float(np.mean(np.abs(y_load_i - y_unload_i)) / span)


def _resolve_existing_model(model_id: str, data_dir) -> str | None:
    path = resolve_sensor_model_mat_path(model_id, data_dir)
    return model_id if path is not None and Path(path).exists() else None


def _load_force_measurements(model_id: str, data_dir) -> tuple[np.ndarray, np.ndarray] | None:
    path = resolve_sensor_model_mat_path(model_id, data_dir)
    if path is None or not Path(path).exists():
        return None

    data = sio.loadmat(str(path))
    if "forces" not in data or "measurements" not in data:
        return None

    forces = np.asarray(data["forces"], dtype=np.float64).reshape(-1)
    measurements = np.asarray(data["measurements"], dtype=np.float64)
    if measurements.ndim == 1:
        measurements = measurements.reshape(-1, 1)
    elif measurements.ndim > 2:
        measurements = measurements.reshape(measurements.shape[0], -1)
    return forces, measurements


def _linear_sensitivity(force_n: np.ndarray, reading: np.ndarray) -> float:
    f = np.asarray(force_n, dtype=np.float64).reshape(-1)
    y = np.asarray(reading, dtype=np.float64).reshape(-1)
    if f.size < 4 or y.size < 4:
        return 0.0

    f_cap = min(1.0, max(0.2, 0.35 * float(np.max(f))))
    mask = (f >= 0.0) & (f <= f_cap)
    if int(np.sum(mask)) < 4:
        mask = f >= 0.0

    f_sel = f[mask]
    y_sel = y[mask]
    if f_sel.size < 2:
        return 0.0

    try:
        slope, _ = np.polyfit(f_sel, y_sel, deg=1)
    except (TypeError, ValueError, np.linalg.LinAlgError):
        return 0.0
    return float(slope)


def _run_trace(sensor, base_context: Mapping[str, Any], force_profile_n: np.ndarray, dt_s: float) -> tuple[np.ndarray, np.ndarray]:
    readings = []
    inferred = []
    sensor.reset()
    for force_n in force_profile_n:
        reading = float(sensor.read(float(force_n), dt=dt_s, context=base_context))
        readings.append(reading)
        inferred.append(float(sensor.infer_force(reading)))
    return np.asarray(readings, dtype=np.float64), np.asarray(inferred, dtype=np.float64)


def _safe_corrcoef(x: np.ndarray, y: np.ndarray) -> float:
    xx = np.asarray(x, dtype=np.float64).reshape(-1)
    yy = np.asarray(y, dtype=np.float64).reshape(-1)
    if xx.size < 3 or yy.size < 3:
        return 0.0
    if float(np.std(xx)) <= 1e-12 or float(np.std(yy)) <= 1e-12:
        return 0.0
    return float(np.corrcoef(xx, yy)[0, 1])


def _safe_slope(x: np.ndarray, y: np.ndarray) -> float:
    xx = np.asarray(x, dtype=np.float64).reshape(-1)
    yy = np.asarray(y, dtype=np.float64).reshape(-1)
    if xx.size < 2 or yy.size < 2:
        return 0.0
    try:
        slope, _ = np.polyfit(xx, yy, deg=1)
    except (TypeError, ValueError, np.linalg.LinAlgError):
        return 0.0
    return float(slope)


def _normalize_metric(values: list[float], higher_is_better: bool = True) -> list[float]:
    arr = np.asarray(values, dtype=np.float64)
    if arr.size == 0:
        return []

    lo = float(np.min(arr))
    hi = float(np.max(arr))
    if hi - lo <= 1e-12:
        out = np.full_like(arr, 0.5, dtype=np.float64)
    else:
        out = (arr - lo) / (hi - lo)

    if not higher_is_better:
        out = 1.0 - out
    return [float(v) for v in out]


def run_fingertip_benchmark(
    *,
    data_dir,
    families: Iterable[str] | None = None,
    channel: int = 0,
    include_noise: bool = False,
    include_deformation: bool = True,
    saturate_limits: bool = True,
    sample_count: int = 180,
    dt_s: float = 0.01,
) -> tuple[list[FingertipBenchmarkResult], dict[str, dict[str, dict[str, list[float]]]]]:
    """Run benchmarking pass and return summary metrics plus plotting traces."""

    selected_families = list(families) if families is not None else discover_fingertip_families(data_dir)
    selected_families = [str(f).upper().strip() for f in selected_families if str(f).strip()]

    traces: dict[str, dict[str, dict[str, list[float]]]] = {}
    raw_rows: list[dict[str, Any]] = []

    for family in selected_families:
        mode_metrics: dict[str, dict[str, float]] = {}
        mode_traces: dict[str, dict[str, list[float]]] = {}
        is_passive = family in PASSIVE_FAMILIES

        for mode in BENCHMARK_MODES:
            model_id = _resolve_existing_model(f"{family}_{mode}", data_dir)
            if model_id is None:
                continue

            loaded = _load_force_measurements(model_id, data_dir)
            if loaded is None:
                continue
            forces_emp, measurements_emp = loaded
            max_force = float(np.quantile(forces_emp, 0.98)) if forces_emp.size > 0 else 0.0
            if max_force <= 0.02:
                continue

            profile = np.concatenate(
                [
                    np.linspace(0.0, max_force, max(12, sample_count)),
                    np.linspace(max_force, 0.0, max(12, sample_count)),
                ]
            )

            malformed_single_point = (
                measurements_emp.size <= 1
                or measurements_emp.shape[0] != forces_emp.size
            )

            if is_passive or malformed_single_point:
                # Passive fingertips have force trajectories but no meaningful sensor channels.
                readings = np.asarray(profile, dtype=np.float64)
                inferred = np.asarray(profile, dtype=np.float64)
            else:
                cfg = sensor_preset_for_model(model_id, sensor_name=f"benchmark_{family}_{mode}")
                cfg["channel"] = int(max(0, channel))
                cfg["enable_noise"] = bool(include_noise)
                cfg["enable_deformation"] = bool(include_deformation)
                cfg["enable_physics"] = True

                try:
                    sensor, _, ctx = build_sensor_processor(
                        sensor_name=f"benchmark_{family}_{mode}",
                        config_value=cfg,
                        data_dir=data_dir,
                        saturate_limits=saturate_limits,
                    )
                except (FileNotFoundError, KeyError, ValueError, IndexError):
                    continue

                readings, inferred = _run_trace(sensor, ctx, profile, dt_s)

            slope = _linear_sensitivity(profile, readings)
            rmse = float(np.sqrt(np.mean((inferred - profile) ** 2)))
            hyst = compute_hysteresis_index(profile, readings)
            mode_metrics[mode] = {
                "sensitivity": float(slope),
                "rmse": rmse,
                "hysteresis": float(hyst),
            }
            mode_traces[mode] = {
                "force_n": [float(v) for v in profile],
                "reading_adc": [float(v) for v in readings],
                "inferred_force_n": [float(v) for v in inferred],
            }

        if not mode_metrics:
            continue

        traces[family] = mode_traces
        anchor_mode = "normal" if "normal" in mode_metrics else next(iter(mode_metrics.keys()))
        anchor = mode_metrics[anchor_mode]

        normal_model = _resolve_existing_model(f"{family}_normal", data_dir)
        human_model = _resolve_existing_model(f"{family}_human", data_dir)
        temp_model = _resolve_existing_model(f"{family}_temp", data_dir)

        if normal_model is None:
            normal_model = _resolve_existing_model(f"{family}_{anchor_mode}", data_dir)

        human_delta = 0.0
        human_ratio = 0.0
        if (not is_passive) and normal_model is not None and human_model is not None:
            ncfg = sensor_preset_for_model(normal_model, sensor_name=f"benchmark_{family}_human_baseline")
            hcfg = sensor_preset_for_model(human_model, sensor_name=f"benchmark_{family}_human_contact")
            ncfg["channel"] = int(max(0, channel))
            hcfg["channel"] = int(max(0, channel))
            ncfg["enable_noise"] = bool(include_noise)
            hcfg["enable_noise"] = bool(include_noise)
            ncfg["enable_deformation"] = bool(include_deformation)
            hcfg["enable_deformation"] = bool(include_deformation)

            n_sensor, _, n_ctx = build_sensor_processor(
                sensor_name=f"benchmark_{family}_human_baseline",
                config_value=ncfg,
                data_dir=data_dir,
                saturate_limits=saturate_limits,
            )
            h_sensor, _, h_ctx = build_sensor_processor(
                sensor_name=f"benchmark_{family}_human_contact",
                config_value=hcfg,
                data_dir=data_dir,
                saturate_limits=saturate_limits,
            )
            n_sensor.reset()
            h_sensor.reset()
            force_touch = 0.2
            baseline = float(n_sensor.read(force_touch, dt=dt_s, context=n_ctx))
            contact = float(h_sensor.read(force_touch, dt=dt_s, context=h_ctx))
            human_delta = float(contact - baseline)
            human_ratio = float(human_delta / max(1e-9, abs(baseline)))

        temp_corr = 0.0
        temp_slope = 0.0
        if (not is_passive) and temp_model is not None:
            tcfg = sensor_preset_for_model(temp_model, sensor_name=f"benchmark_{family}_temp")
            tcfg["channel"] = int(max(0, channel))
            tcfg["enable_noise"] = bool(include_noise)
            tcfg["enable_deformation"] = bool(include_deformation)
            t_sensor, _, t_ctx = build_sensor_processor(
                sensor_name=f"benchmark_{family}_temp",
                config_value=tcfg,
                data_dir=data_dir,
                saturate_limits=saturate_limits,
            )
            t_sensor.reset()
            force_hold = max(0.2, 0.35)
            temp_read = []
            for tc in TEMPERATURE_SWEEP_C:
                sweep_ctx = dict(t_ctx)
                sweep_ctx["temperature_c"] = float(tc)
                temp_read.append(float(t_sensor.read(force_hold, dt=dt_s, context=sweep_ctx)))
            temp_arr = np.asarray(temp_read, dtype=np.float64)
            temp_corr = _safe_corrcoef(TEMPERATURE_SWEEP_C, temp_arr)
            temp_slope = _safe_slope(TEMPERATURE_SWEEP_C, temp_arr)

        anchor_model = _resolve_existing_model(f"{family}_{anchor_mode}", data_dir)
        channel_count = 1
        effective_channels = 1.0
        if anchor_model is not None:
            loaded = _load_force_measurements(anchor_model, data_dir)
            if loaded is not None:
                _, meas = loaded
                channel_count = int(max(1, meas.shape[1]))
                effective_channels = estimate_effective_channel_count(meas)

        sens_values = [float(v["sensitivity"]) for v in mode_metrics.values()]
        sensitivity_mean = float(np.mean(sens_values)) if sens_values else 0.0
        orientation_anisotropy = float(np.std(sens_values) / max(1e-9, abs(sensitivity_mean)))

        robustness = 1.0 / (1.0 + float(anchor["rmse"]) + (2.0 * float(anchor["hysteresis"])))
        multimodal = (0.45 * abs(float(temp_corr))) + (0.35 * abs(float(human_ratio))) + (
            0.20 * float(effective_channels / max(1.0, float(channel_count)))
        )

        raw_rows.append(
            {
                "family": family,
                "anchor_mode": anchor_mode,
                "force_sensitivity_adc_per_n": float(anchor["sensitivity"]),
                "force_inference_rmse_n": float(anchor["rmse"]),
                "hysteresis_index": float(anchor["hysteresis"]),
                "orientation_anisotropy_index": orientation_anisotropy,
                "temperature_corr": float(temp_corr),
                "temperature_slope_adc_per_c": float(temp_slope),
                "human_touch_delta_adc": float(human_delta),
                "human_touch_ratio": float(human_ratio),
                "channel_count": int(channel_count),
                "effective_channel_count": float(effective_channels),
                "multimodal_index": float(multimodal),
                "robustness_index": float(robustness),
            }
        )

    if not raw_rows:
        return [], traces

    sensitivity_norm = _normalize_metric([r["force_sensitivity_adc_per_n"] for r in raw_rows], higher_is_better=True)
    rmse_norm = _normalize_metric([r["force_inference_rmse_n"] for r in raw_rows], higher_is_better=False)
    hysteresis_norm = _normalize_metric([r["hysteresis_index"] for r in raw_rows], higher_is_better=False)
    multimodal_norm = _normalize_metric([r["multimodal_index"] for r in raw_rows], higher_is_better=True)
    robust_norm = _normalize_metric([r["robustness_index"] for r in raw_rows], higher_is_better=True)

    out: list[FingertipBenchmarkResult] = []
    for idx, row in enumerate(raw_rows):
        quality = (
            0.28 * sensitivity_norm[idx]
            + 0.20 * rmse_norm[idx]
            + 0.12 * hysteresis_norm[idx]
            + 0.22 * multimodal_norm[idx]
            + 0.18 * robust_norm[idx]
        )
        out.append(
            FingertipBenchmarkResult(
                family=str(row["family"]),
                anchor_mode=str(row["anchor_mode"]),
                force_sensitivity_adc_per_n=float(row["force_sensitivity_adc_per_n"]),
                force_inference_rmse_n=float(row["force_inference_rmse_n"]),
                hysteresis_index=float(row["hysteresis_index"]),
                orientation_anisotropy_index=float(row["orientation_anisotropy_index"]),
                temperature_corr=float(row["temperature_corr"]),
                temperature_slope_adc_per_c=float(row["temperature_slope_adc_per_c"]),
                human_touch_delta_adc=float(row["human_touch_delta_adc"]),
                human_touch_ratio=float(row["human_touch_ratio"]),
                channel_count=int(row["channel_count"]),
                effective_channel_count=float(row["effective_channel_count"]),
                multimodal_index=float(row["multimodal_index"]),
                robustness_index=float(row["robustness_index"]),
                quality_score=float(np.clip(quality, 0.0, 1.0)),
            )
        )

    out.sort(key=lambda item: item.quality_score, reverse=True)
    return out, traces


def write_benchmark_csv(results: Iterable[FingertipBenchmarkResult], csv_path: str | Path) -> None:
    """Persist benchmark summary rows to CSV."""

    rows = [r.as_dict() for r in results]
    if not rows:
        return

    path = Path(csv_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(rows[0].keys())

    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
