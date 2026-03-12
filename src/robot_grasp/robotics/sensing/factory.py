"""Factory helpers for building phase-1 sensor processors."""

from __future__ import annotations

import warnings
from pathlib import Path
from typing import Any, Mapping

from robot_grasp.robotics.sensing.models import (
    AnalyticalPneumaticSensor,
    IdealSensor,
    PassiveMechanicalSensor,
    SurrogateSensor,
)


_PASSIVE_SENSOR_FAMILIES = {"P1"}
_ANALYTICAL_SENSOR_FAMILIES = {"N1"}
_SURROGATE_SENSOR_FAMILIES = {"A2"}


def infer_sensor_family(model_name: str) -> str:
    stem = Path(str(model_name or "").strip()).stem
    if stem.lower().startswith("sensor_"):
        stem = stem[len("sensor_"):]
    if not stem:
        return ""
    return stem.split("_", 1)[0].upper()


def infer_is_ac_model(model_name: str) -> bool:
    return infer_sensor_family(model_name) in _SURROGATE_SENSOR_FAMILIES


def infer_is_electrical_model(model_name: str) -> bool:
    _ = model_name
    return False


def infer_is_passive_model(model_name: str) -> bool:
    return infer_sensor_family(model_name) in _PASSIVE_SENSOR_FAMILIES


def _is_supported_family(family: str) -> bool:
    return family in (_PASSIVE_SENSOR_FAMILIES | _ANALYTICAL_SENSOR_FAMILIES | _SURROGATE_SENSOR_FAMILIES)


def _canonical_model_name(model_name: str) -> str:
    raw = Path(str(model_name or "").strip()).stem
    if raw.lower().startswith("sensor_"):
        raw = raw[len("sensor_") :]
    if not raw:
        return "ideal"
    if raw.lower() == "ideal":
        return "ideal"

    family = infer_sensor_family(raw)
    if not _is_supported_family(family):
        return str(raw)

    tokens = str(raw).split("_", 1)
    suffix = str(tokens[1]).strip().lower() if len(tokens) > 1 else "normal"
    if not suffix:
        suffix = "normal"
    return f"{family}_{suffix}"


def _cfg_bool(cfg: Mapping[str, Any], key: str, default: bool) -> bool:
    val = cfg.get(key, default)
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return bool(val)
    if isinstance(val, str):
        txt = val.strip().lower()
        if txt in {"1", "true", "yes", "y", "on"}:
            return True
        if txt in {"0", "false", "no", "n", "off"}:
            return False
    return bool(default)


def _repo_root_from_data_dir(data_dir) -> Path:
    root = Path(data_dir)
    parents = list(root.parents)
    if len(parents) >= 2:
        return parents[1]
    if len(parents) >= 1:
        return parents[0]
    return root


def _resolve_surrogate_artifact_path(artifact_path: Any, data_dir) -> Path:
    data_root = Path(data_dir)
    default_path = data_root / "surrogate" / "A2_surrogate.npz"
    if artifact_path is None:
        return default_path

    candidate = Path(str(artifact_path)).expanduser()
    if candidate.is_absolute():
        return candidate

    repo_root = _repo_root_from_data_dir(data_dir)
    probes = [
        (Path.cwd() / candidate),
        (repo_root / candidate),
        (data_root / candidate),
        (data_root.parent / candidate),
    ]
    for probe in probes:
        if probe.exists():
            return probe

    # Preserve the intended relative structure under repo root when unresolved.
    return repo_root / candidate


def infer_default_sensor_context(model_name: str) -> dict[str, Any]:
    family = infer_sensor_family(model_name)
    benchmark_mode = "ideal"
    if family in _PASSIVE_SENSOR_FAMILIES:
        benchmark_mode = "passive"
    elif family in _ANALYTICAL_SENSOR_FAMILIES:
        benchmark_mode = "analytical"
    elif family in _SURROGATE_SENSOR_FAMILIES:
        benchmark_mode = "surrogate"

    return {
        "temperature_c": 25.0,
        "human_touch": False,
        "benchmark_mode": benchmark_mode,
        "is_ac": family in _SURROGATE_SENSOR_FAMILIES,
        "is_electrical": False,
        "is_passive": family in _PASSIVE_SENSOR_FAMILIES,
        "compression_depth_m": 0.0,
    }


def _coerce_channel(cfg: Mapping[str, Any]) -> int:
    try:
        return max(0, int(cfg.get("channel", 0)))
    except (TypeError, ValueError):
        return 0


def build_sensor_processor(
    sensor_name: str,
    config_value: str | Mapping[str, Any],
    data_dir,
    saturate_limits: bool = True,
):
    """Build one sensor processor and normalized config from UI/runtime settings."""

    _ = saturate_limits
    _ = sensor_name

    if isinstance(config_value, Mapping):
        cfg = dict(config_value)
    else:
        cfg = {"model": str(config_value)}

    requested_model = _canonical_model_name(str(cfg.get("model", "ideal") or "ideal"))
    family = infer_sensor_family(requested_model)
    channel_idx = _coerce_channel(cfg)

    normalized_cfg = dict(cfg)
    normalized_cfg["model"] = requested_model
    normalized_cfg["channel"] = channel_idx

    if requested_model.lower() == "ideal":
        normalized_cfg["processor"] = "ideal"
        normalized_cfg["enable_physics"] = False
        normalized_cfg["enable_deformation"] = False
        normalized_cfg["enable_noise"] = False
        return IdealSensor(), normalized_cfg, infer_default_sensor_context("ideal")

    if family in _PASSIVE_SENSOR_FAMILIES:
        normalized_cfg.setdefault("processor", "passive")
        normalized_cfg["enable_physics"] = _cfg_bool(normalized_cfg, "enable_physics", True)
        normalized_cfg["enable_deformation"] = False
        normalized_cfg["enable_noise"] = False
        return PassiveMechanicalSensor(), normalized_cfg, infer_default_sensor_context(requested_model)

    if family in _ANALYTICAL_SENSOR_FAMILIES:
        analytical_cfg = normalized_cfg.get("analytical", {})
        if not isinstance(analytical_cfg, Mapping):
            analytical_cfg = {}

        processor = AnalyticalPneumaticSensor(
            stiffness_n_per_m=float(analytical_cfg.get("stiffness_n_per_m", 3000.0)),
            voltage_bias_v=float(analytical_cfg.get("voltage_bias_v", 0.0)),
            voltage_gain_v_per_m=float(analytical_cfg.get("voltage_gain_v_per_m", 3000.0)),
            voltage_quadratic_v_per_m2=float(analytical_cfg.get("voltage_quadratic_v_per_m2", 0.0)),
            min_voltage_v=analytical_cfg.get("min_voltage_v", 0.0),
            max_voltage_v=analytical_cfg.get("max_voltage_v", None),
            force_deadzone_n=float(analytical_cfg.get("force_deadzone_n", 0.02)),
        )
        normalized_cfg.setdefault("processor", "analytical")
        normalized_cfg["enable_physics"] = _cfg_bool(normalized_cfg, "enable_physics", True)
        normalized_cfg["enable_deformation"] = _cfg_bool(normalized_cfg, "enable_deformation", False)
        normalized_cfg["enable_noise"] = _cfg_bool(normalized_cfg, "enable_noise", False)
        return processor, normalized_cfg, infer_default_sensor_context(requested_model)

    if family in _SURROGATE_SENSOR_FAMILIES:
        surrogate_cfg = normalized_cfg.get("surrogate", {})
        if not isinstance(surrogate_cfg, Mapping):
            surrogate_cfg = {}

        artifact_path = _resolve_surrogate_artifact_path(
            surrogate_cfg.get("artifact_path"),
            data_dir,
        )
        if not artifact_path.exists():
            warnings.warn(
                f"Surrogate artifact not found at '{artifact_path}'. Using deterministic fallback signal generator.",
                RuntimeWarning,
            )

        processor = SurrogateSensor(
            artifact_path=artifact_path,
            output_dim=int(surrogate_cfg.get("output_dim", 32)),
            input_scale_xy_m=float(surrogate_cfg.get("input_scale_xy_m", 0.01)),
            input_scale_depth_m=float(surrogate_cfg.get("input_scale_depth_m", 0.004)),
            output_scale=float(surrogate_cfg.get("output_scale", 1.0)),
            scalar_mode=str(surrogate_cfg.get("scalar_mode", "l2") or "l2"),
            force_to_depth_m_per_n=float(surrogate_cfg.get("force_to_depth_m_per_n", 3e-4)),
        )
        normalized_cfg.setdefault("processor", "surrogate")
        normalized_cfg.setdefault("surrogate", dict(surrogate_cfg))
        if isinstance(normalized_cfg.get("surrogate"), Mapping):
            surrogate_cfg_norm = dict(normalized_cfg["surrogate"])
            surrogate_cfg_norm["artifact_path"] = str(artifact_path)
            normalized_cfg["surrogate"] = surrogate_cfg_norm
        normalized_cfg["enable_physics"] = _cfg_bool(normalized_cfg, "enable_physics", True)
        normalized_cfg["enable_deformation"] = _cfg_bool(normalized_cfg, "enable_deformation", False)
        normalized_cfg["enable_noise"] = _cfg_bool(normalized_cfg, "enable_noise", False)
        return processor, normalized_cfg, infer_default_sensor_context(requested_model)

    # Unknown families are intentionally degraded to ideal to keep runtime stable.
    if requested_model.lower() != "ideal":
        warnings.warn(
            f"Sensor model '{requested_model}' is not implemented in phase-1 routing. Falling back to 'ideal'.",
            RuntimeWarning,
        )
    normalized_cfg["model"] = "ideal"
    normalized_cfg["processor"] = "ideal"
    normalized_cfg["enable_physics"] = False
    normalized_cfg["enable_deformation"] = False
    normalized_cfg["enable_noise"] = False
    return IdealSensor(), normalized_cfg, infer_default_sensor_context("ideal")
