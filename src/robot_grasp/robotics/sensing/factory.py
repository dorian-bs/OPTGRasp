"""Runtime module for robot_grasp.robotics.sensing.factory.

Role in runtime architecture:
    Implements tactile sensing models, presets, and helpers used for sim-to-real realism.
Key collaborators:
    - `robot_grasp.robotics.sensing.defaults`
    - `robot_grasp.robotics.sensing.models.AnalyticalPneumaticSensor`
    - `robot_grasp.robotics.sensing.models.IdealSensor`
    - `robot_grasp.robotics.sensing.models.PassiveMechanicalSensor`
Invariants and safety constraints:
    - Keep sensing behavior grounded in calibration-driven model assumptions.
    - Preserve explicit saturation and fallback behavior for modeled and idealized paths.
"""


from __future__ import annotations

import logging
import warnings
from pathlib import Path
from typing import Any, Mapping

from . import defaults as sensor_defaults
from robot_grasp.robotics.sensing.models import (
    AnalyticalPneumaticSensor,
    HallEffectSensor,
    IdealSensor,
    PassiveMechanicalSensor,
    PiezoelectricSensor,
    PiezoresistiveSensor,
    SurrogateSensor,
)

logger = logging.getLogger(__name__)

__all__ = [
    "SensorModelResolutionError",
    "SensorProcessorCache",
    "build_sensor_processor",
    "infer_default_sensor_context",
    "infer_is_ac_model",
    "infer_is_passive_model",
    "infer_sensor_family",
]


_PASSIVE_SENSOR_FAMILIES = sensor_defaults.PASSIVE_SENSOR_FAMILIES
_ANALYTICAL_SENSOR_FAMILIES = sensor_defaults.ANALYTICAL_SENSOR_FAMILIES
_SURROGATE_SENSOR_FAMILIES = sensor_defaults.SURROGATE_SENSOR_FAMILIES
_RESISTIVE_SENSOR_FAMILIES = sensor_defaults.RESISTIVE_SENSOR_FAMILIES
_PIEZOELECTRIC_SENSOR_FAMILIES = sensor_defaults.PIEZOELECTRIC_SENSOR_FAMILIES
_HALL_SENSOR_FAMILIES = sensor_defaults.HALL_SENSOR_FAMILIES


class SensorModelResolutionError(RuntimeError):
    """Raised when strict sensor model resolution cannot honor configured routing."""


def infer_sensor_family(model_name: str) -> str:
    """Infer sensor family from model name string."""
    return sensor_defaults.infer_sensor_family(model_name)


def infer_is_ac_model(model_name: str) -> bool:
    """Check if model name indicates an AC (surrogate) sensor model."""
    return sensor_defaults.canonical_sensor_model_name(model_name) in _SURROGATE_SENSOR_FAMILIES





def infer_is_passive_model(model_name: str) -> bool:
    """Check if model name indicates a passive mechanical sensor model."""
    return sensor_defaults.canonical_sensor_model_name(model_name) in _PASSIVE_SENSOR_FAMILIES


def _repo_root_from_data_dir(data_dir: Path) -> Path:
    root = Path(data_dir)
    parents = list(root.parents)
    if len(parents) >= 2:
        return parents[1]
    if len(parents) >= 1:
        return parents[0]
    return root


def _resolve_surrogate_artifact_path(artifact_path: Any, data_dir: Path) -> Path:
    data_root = Path(data_dir)
    default_path = data_root / "surrogate" / "A2_surrogate.npz"
    if artifact_path is None:
        return default_path

    candidate = Path(str(artifact_path)).expanduser()
    if candidate.is_absolute():
        return candidate

    repo_root = _repo_root_from_data_dir(data_dir)
    # Prefer repository/data-root resolution before CWD to avoid accidentally
    # loading an unrelated workspace artifact when tests provide an isolated
    # temporary repo layout.
    probes = [
        (repo_root / candidate),
        (data_root / candidate),
        (data_root.parent / candidate),
        (Path.cwd() / candidate),
    ]
    for probe in probes:
        if probe.exists():
            return probe

    # Preserve the intended relative structure under repo root when unresolved.
    return repo_root / candidate


def infer_default_sensor_context(model_name: str) -> dict[str, Any]:
    """Infer default sensor context dict from model name."""
    canonical = sensor_defaults.canonical_sensor_model_name(model_name)
    benchmark_mode = sensor_defaults.BENCHMARK_MODE_IDEAL
    if canonical in _PASSIVE_SENSOR_FAMILIES:
        benchmark_mode = sensor_defaults.BENCHMARK_MODE_PASSIVE
    elif canonical in _ANALYTICAL_SENSOR_FAMILIES:
        benchmark_mode = sensor_defaults.BENCHMARK_MODE_ANALYTICAL
    elif canonical in _SURROGATE_SENSOR_FAMILIES:
        benchmark_mode = sensor_defaults.BENCHMARK_MODE_SURROGATE
    elif canonical in _RESISTIVE_SENSOR_FAMILIES:
        benchmark_mode = sensor_defaults.BENCHMARK_MODE_RESISTIVE
    elif canonical in _PIEZOELECTRIC_SENSOR_FAMILIES:
        benchmark_mode = sensor_defaults.BENCHMARK_MODE_PIEZOELECTRIC
    elif canonical in _HALL_SENSOR_FAMILIES:
        benchmark_mode = sensor_defaults.BENCHMARK_MODE_HALL

    is_electrical = canonical in (
        _ANALYTICAL_SENSOR_FAMILIES
        | _RESISTIVE_SENSOR_FAMILIES
        | _PIEZOELECTRIC_SENSOR_FAMILIES
        | _HALL_SENSOR_FAMILIES
    )

    return {
        "temperature_c": sensor_defaults.DEFAULT_SENSOR_CONTEXT_TEMPERATURE_C,
        "human_touch": sensor_defaults.DEFAULT_SENSOR_CONTEXT_HUMAN_TOUCH,
        "benchmark_mode": benchmark_mode,
        "is_ac": canonical in _SURROGATE_SENSOR_FAMILIES,
        "is_electrical": is_electrical,
        "is_passive": canonical in _PASSIVE_SENSOR_FAMILIES,
        "compression_depth_m": sensor_defaults.DEFAULT_SENSOR_CONTEXT_COMPRESSION_DEPTH_M,
    }


def _coerce_channel(cfg: Mapping[str, Any]) -> int:
    try:
        return max(0, int(cfg.get("channel", sensor_defaults.DEFAULT_SENSOR_CHANNEL)))
    except (TypeError, ValueError):
        return sensor_defaults.DEFAULT_SENSOR_CHANNEL


def build_sensor_processor(
    sensor_name: str,
    config_value: str | Mapping[str, Any],
    data_dir: Path,
    saturate_limits: bool = True,
    strict_mode: bool = False,
) -> tuple[Any, dict[str, Any], dict[str, Any]]:
    """Build one sensor processor and normalized config from UI/runtime settings."""

    saturate_limits = bool(saturate_limits)
    strict_mode = bool(strict_mode)

    if isinstance(config_value, Mapping):
        cfg = dict(config_value)
    else:
        cfg = {"model": str(config_value)}

    requested_model = sensor_defaults.canonical_sensor_model_name(
        str(
            cfg.get("model", sensor_defaults.DEFAULT_SENSOR_MODEL)
            or sensor_defaults.DEFAULT_SENSOR_MODEL
        )
    )
    channel_idx = _coerce_channel(cfg)

    normalized_cfg = dict(cfg)
    normalized_cfg["model"] = requested_model
    normalized_cfg["channel"] = channel_idx
    normalized_cfg["saturate_limits"] = saturate_limits

    limits_cfg = normalized_cfg.get("limits", {})
    if not isinstance(limits_cfg, Mapping):
        limits_cfg = {}

    min_force_n = limits_cfg.get("min_force_n") if saturate_limits else None
    max_force_n = limits_cfg.get("max_force_n") if saturate_limits else None

    if requested_model.lower() == sensor_defaults.DEFAULT_SENSOR_MODEL:
        normalized_cfg["processor"] = sensor_defaults.DEFAULT_SENSOR_MODEL
        return (
            IdealSensor(
                saturate_limits=saturate_limits,
                min_force_n=min_force_n,
                max_force_n=max_force_n,
            ),
            normalized_cfg,
            infer_default_sensor_context(sensor_defaults.DEFAULT_SENSOR_MODEL),
        )

    if requested_model in _PASSIVE_SENSOR_FAMILIES:
        passive_cfg = normalized_cfg.get("passive_mechanical", {})
        if not isinstance(passive_cfg, Mapping):
            passive_cfg = {}

        processor = PassiveMechanicalSensor(
            saturate_limits=saturate_limits,
            young_modulus_pa=float(
                passive_cfg.get(
                    "young_modulus_pa",
                    sensor_defaults.DEFAULT_P1_YOUNG_MODULUS_PA,
                )
            ),
            contact_frequency_hz=float(
                passive_cfg.get(
                    "contact_frequency_hz",
                    sensor_defaults.DEFAULT_P1_CONTACT_FREQUENCY_HZ,
                )
            ),
            compliance_reference_pa=float(
                passive_cfg.get(
                    "compliance_reference_pa",
                    sensor_defaults.DEFAULT_P1_COMPLIANCE_REFERENCE_PA,
                )
            ),
            hysteresis_loss_fraction=float(
                passive_cfg.get(
                    "hysteresis_loss_fraction",
                    sensor_defaults.DEFAULT_P1_HYSTERESIS_LOSS_FRACTION,
                )
            ),
            saturation_ceiling_n=float(
                passive_cfg.get(
                    "saturation_ceiling_n",
                    sensor_defaults.DEFAULT_P1_SATURATION_CEILING_N,
                )
            ),
            min_force_n=min_force_n,
            max_force_n=max_force_n,
        )
        normalized_cfg.setdefault("processor", "passive")
        return processor, normalized_cfg, infer_default_sensor_context(requested_model)

    if requested_model in _ANALYTICAL_SENSOR_FAMILIES:
        analytical_cfg = normalized_cfg.get("analytical", {})
        if not isinstance(analytical_cfg, Mapping):
            analytical_cfg = {}

        processor = AnalyticalPneumaticSensor(
            saturate_limits=saturate_limits,
            stiffness_n_per_m=float(
                analytical_cfg.get(
                    "stiffness_n_per_m",
                    sensor_defaults.DEFAULT_ANALYTICAL_STIFFNESS_N_PER_M,
                )
            ),
            voltage_bias_v=float(
                analytical_cfg.get(
                    "voltage_bias_v",
                    sensor_defaults.DEFAULT_ANALYTICAL_VOLTAGE_BIAS_V,
                )
            ),
            voltage_gain_v_per_m=float(
                analytical_cfg.get(
                    "voltage_gain_v_per_m",
                    sensor_defaults.DEFAULT_ANALYTICAL_VOLTAGE_GAIN_V_PER_M,
                )
            ),
            voltage_quadratic_v_per_m2=float(
                analytical_cfg.get(
                    "voltage_quadratic_v_per_m2",
                    sensor_defaults.DEFAULT_ANALYTICAL_VOLTAGE_QUADRATIC_V_PER_M2,
                )
            ),
            min_voltage_v=analytical_cfg.get(
                "min_voltage_v",
                sensor_defaults.DEFAULT_ANALYTICAL_MIN_VOLTAGE_V,
            ) if saturate_limits else None,
            max_voltage_v=analytical_cfg.get(
                "max_voltage_v",
                sensor_defaults.DEFAULT_ANALYTICAL_MAX_VOLTAGE_V,
            ) if saturate_limits else None,
            force_deadzone_n=float(
                analytical_cfg.get(
                    "force_deadzone_n",
                    sensor_defaults.DEFAULT_ANALYTICAL_FORCE_DEADZONE_N,
                )
            ),
            depth_force_consistency_ratio=float(
                analytical_cfg.get(
                    "depth_force_consistency_ratio",
                    sensor_defaults.DEFAULT_ANALYTICAL_DEPTH_FORCE_CONSISTENCY_RATIO,
                )
            ),
            depth_force_blend=float(
                analytical_cfg.get(
                    "depth_force_blend",
                    sensor_defaults.DEFAULT_ANALYTICAL_DEPTH_FORCE_BLEND,
                )
            ),
            depth_dynamics_tau_s=float(
                analytical_cfg.get(
                    "depth_dynamics_tau_s",
                    sensor_defaults.DEFAULT_ANALYTICAL_DEPTH_DYNAMICS_TAU_S,
                )
            ),
        )
        normalized_cfg.setdefault("processor", "analytical")
        return processor, normalized_cfg, infer_default_sensor_context(requested_model)

    if requested_model in _SURROGATE_SENSOR_FAMILIES:
        surrogate_cfg = normalized_cfg.get("surrogate", {})
        if not isinstance(surrogate_cfg, Mapping):
            surrogate_cfg = {}

        artifact_path = _resolve_surrogate_artifact_path(
            surrogate_cfg.get("artifact_path"),
            data_dir,
        )
        if not artifact_path.exists():
            message = (
                f"Surrogate artifact not found at '{artifact_path}' for sensor '{sensor_name}' "
                f"(model '{requested_model}')."
            )
            if strict_mode:
                raise SensorModelResolutionError(
                    f"{message} Strict sensor mode forbids deterministic fallback signal generation."
                )
            warnings.warn(
                f"{message} Using deterministic fallback signal generator.",
                RuntimeWarning,
            )

        processor = SurrogateSensor(
            saturate_limits=saturate_limits,
            artifact_path=artifact_path,
            output_dim=int(surrogate_cfg.get("output_dim", sensor_defaults.DEFAULT_SURROGATE_OUTPUT_DIM)),
            input_scale_xy_m=float(
                surrogate_cfg.get(
                    "input_scale_xy_m",
                    sensor_defaults.DEFAULT_SURROGATE_INPUT_SCALE_XY_M,
                )
            ),
            input_scale_depth_m=float(
                surrogate_cfg.get(
                    "input_scale_depth_m",
                    sensor_defaults.DEFAULT_SURROGATE_INPUT_SCALE_DEPTH_M,
                )
            ),
            output_scale=float(
                surrogate_cfg.get("output_scale", sensor_defaults.DEFAULT_SURROGATE_OUTPUT_SCALE)
            ),
            scalar_mode=str(
                surrogate_cfg.get(
                    "scalar_mode",
                    sensor_defaults.DEFAULT_SURROGATE_SCALAR_MODE,
                )
                or sensor_defaults.DEFAULT_SURROGATE_SCALAR_MODE
            ),
            force_to_depth_m_per_n=float(
                surrogate_cfg.get(
                    "force_to_depth_m_per_n",
                    sensor_defaults.DEFAULT_SURROGATE_FORCE_TO_DEPTH_M_PER_N,
                )
            ),
            min_scalar_output=surrogate_cfg.get("min_scalar_output") if saturate_limits else None,
            max_scalar_output=surrogate_cfg.get("max_scalar_output") if saturate_limits else None,
            max_force_n=float(surrogate_cfg.get("max_force_n", 20.0)),
        )
        normalized_cfg.setdefault("processor", "surrogate")
        normalized_cfg.setdefault("surrogate", dict(surrogate_cfg))
        if isinstance(normalized_cfg.get("surrogate"), Mapping):
            surrogate_cfg_norm = dict(normalized_cfg["surrogate"])
            surrogate_cfg_norm["artifact_path"] = str(artifact_path)
            normalized_cfg["surrogate"] = surrogate_cfg_norm
        return processor, normalized_cfg, infer_default_sensor_context(requested_model)

    if requested_model in _RESISTIVE_SENSOR_FAMILIES:
        resistive_cfg = normalized_cfg.get("piezoresistive", {})
        if not isinstance(resistive_cfg, Mapping):
            resistive_cfg = {}

        processor = PiezoresistiveSensor(
            saturate_limits=saturate_limits,
            r0_ohms=float(resistive_cfg.get("r0_ohms", sensor_defaults.DEFAULT_R1_R0_OHMS)),
            r_fixed_ohms=float(resistive_cfg.get("r_fixed_ohms", sensor_defaults.DEFAULT_R1_R_FIXED_OHMS)),
            v_cc_v=float(resistive_cfg.get("v_cc_v", sensor_defaults.DEFAULT_R1_V_CC_V)),
            alpha=float(resistive_cfg.get("alpha", sensor_defaults.DEFAULT_R1_ALPHA)),
            f_ref_n=float(resistive_cfg.get("f_ref_n", sensor_defaults.DEFAULT_R1_F_REF_N)),
            hysteresis_fraction=float(
                resistive_cfg.get("hysteresis_fraction", sensor_defaults.DEFAULT_R1_HYSTERESIS_FRACTION)
            ),
            noise_v_rms=float(resistive_cfg.get("noise_v_rms", sensor_defaults.DEFAULT_R1_NOISE_V_RMS)),
            min_voltage_v=resistive_cfg.get("min_voltage_v", sensor_defaults.DEFAULT_R1_MIN_VOLTAGE_V) if saturate_limits else None,
            max_voltage_v=resistive_cfg.get("max_voltage_v", sensor_defaults.DEFAULT_R1_MAX_VOLTAGE_V) if saturate_limits else None,
        )
        normalized_cfg.setdefault("processor", "resistive")
        return processor, normalized_cfg, infer_default_sensor_context(requested_model)

    if requested_model in _PIEZOELECTRIC_SENSOR_FAMILIES:
        piezo_cfg = normalized_cfg.get("piezoelectric", {})
        if not isinstance(piezo_cfg, Mapping):
            piezo_cfg = {}

        processor = PiezoelectricSensor(
            saturate_limits=saturate_limits,
            d33_pcn=float(piezo_cfg.get("d33_pcn", sensor_defaults.DEFAULT_D1_D33_PCN)),
            c_s_nf=float(piezo_cfg.get("c_s_nf", sensor_defaults.DEFAULT_D1_C_S_NF)),
            r_i_gohm=float(piezo_cfg.get("r_i_gohm", sensor_defaults.DEFAULT_D1_R_I_GOHM)),
            n_stack=int(piezo_cfg.get("n_stack", sensor_defaults.DEFAULT_D1_N_STACK)),
            noise_v_rms=float(piezo_cfg.get("noise_v_rms", sensor_defaults.DEFAULT_D1_NOISE_V_RMS)),
            min_voltage_v=piezo_cfg.get("min_voltage_v", sensor_defaults.DEFAULT_D1_MIN_VOLTAGE_V) if saturate_limits else None,
            max_voltage_v=piezo_cfg.get("max_voltage_v", sensor_defaults.DEFAULT_D1_MAX_VOLTAGE_V) if saturate_limits else None,
            integrator_leak_tau_s=float(
                piezo_cfg.get("integrator_leak_tau_s", sensor_defaults.DEFAULT_D1_INTEGRATOR_LEAK_TAU_S)
            ),
        )
        normalized_cfg.setdefault("processor", "piezoelectric")
        return processor, normalized_cfg, infer_default_sensor_context(requested_model)

    if requested_model in _HALL_SENSOR_FAMILIES:
        hall_cfg = normalized_cfg.get("hall", {})
        if not isinstance(hall_cfg, Mapping):
            hall_cfg = {}

        processor = HallEffectSensor(
            saturate_limits=saturate_limits,
            magnet_moment_am2=float(hall_cfg.get("magnet_moment_am2", sensor_defaults.DEFAULT_H1_MAGNET_MOMENT_AM2)),
            rest_offset_m=float(hall_cfg.get("rest_offset_m", sensor_defaults.DEFAULT_H1_REST_OFFSET_M)),
            k_hall_v_per_t=float(hall_cfg.get("k_hall_v_per_t", sensor_defaults.DEFAULT_H1_K_HALL_V_PER_T)),
            k_elast_n_per_m=float(hall_cfg.get("k_elast_n_per_m", sensor_defaults.DEFAULT_H1_K_ELAST_N_PER_M)),
            lateral_k_n_per_m=float(hall_cfg.get("lateral_k_n_per_m", sensor_defaults.DEFAULT_H1_LATERAL_K_N_PER_M)),
            noise_t_rms=float(hall_cfg.get("noise_t_rms", sensor_defaults.DEFAULT_H1_NOISE_T_RMS)),
            min_voltage_v=hall_cfg.get("min_voltage_v", sensor_defaults.DEFAULT_H1_MIN_VOLTAGE_V) if saturate_limits else None,
            max_voltage_v=hall_cfg.get("max_voltage_v", sensor_defaults.DEFAULT_H1_MAX_VOLTAGE_V) if saturate_limits else None,
        )
        normalized_cfg.setdefault("processor", "hall")
        return processor, normalized_cfg, infer_default_sensor_context(requested_model)

    # Unknown families are intentionally degraded to ideal to keep runtime stable.
    if requested_model.lower() != sensor_defaults.DEFAULT_SENSOR_MODEL:
        message = (
            f"Sensor model '{requested_model}' is not implemented in phase-1 routing. "
            f"Supported models: {', '.join(sensor_defaults.SENSOR_MODEL_OPTIONS)}."
        )
        if strict_mode:
            raise SensorModelResolutionError(
                f"{message} Strict sensor mode forbids fallback to '{sensor_defaults.DEFAULT_SENSOR_MODEL}'."
            )
        warnings.warn(
            f"{message} Falling back to '{sensor_defaults.DEFAULT_SENSOR_MODEL}'.",
            RuntimeWarning,
        )
    normalized_cfg["model"] = sensor_defaults.DEFAULT_SENSOR_MODEL
    normalized_cfg["processor"] = sensor_defaults.DEFAULT_SENSOR_MODEL
    return (
        IdealSensor(),
        normalized_cfg,
        infer_default_sensor_context(sensor_defaults.DEFAULT_SENSOR_MODEL),
    )


class SensorProcessorCache:
    """Caches sensor processors to avoid re-loading neural net weights on reset.

    Each entry is keyed by (sensor_name, canonical_model, config_items, saturate, strict).
    On cache hit the processor is reset() to clear observation state while keeping
    loaded model artifacts (e.g. surrogate network weights).

    Lifecycle: create per-worker, call clear() on optimization stop.
    """

    def __init__(self):
        self._cache: dict[tuple, tuple] = {}

    @staticmethod
    def _make_key(
        sensor_name: str,
        config_value: str | Mapping[str, Any],
        saturate_limits: bool,
        strict_mode: bool,
    ) -> tuple:
        if isinstance(config_value, Mapping):
            cfg_items = tuple(sorted((str(k), str(v)) for k, v in config_value.items()))
        else:
            cfg_items = (str(config_value),)
        return (str(sensor_name), cfg_items, bool(saturate_limits), bool(strict_mode))

    def get_or_build(
        self,
        sensor_name: str,
        config_value: str | Mapping[str, Any],
        data_dir: Path,
        saturate_limits: bool = True,
        strict_mode: bool = False,
    ) -> tuple[Any, dict[str, Any], dict[str, Any]]:
        """Return cached (processor, normalized_cfg, default_ctx) or build new."""
        key = self._make_key(sensor_name, config_value, saturate_limits, strict_mode)
        cached = self._cache.get(key)
        if cached is not None:
            processor, normalized_cfg, default_ctx = cached
            if hasattr(processor, "reset"):
                processor.reset()
            logger.debug(
                "Sensor processor cache hit",
                extra={
                    "event": "sensor_processor_cache_hit",
                    "sensor_name": str(sensor_name),
                },
            )
            return processor, normalized_cfg, default_ctx

        result = build_sensor_processor(
            sensor_name=sensor_name,
            config_value=config_value,
            data_dir=data_dir,
            saturate_limits=saturate_limits,
            strict_mode=strict_mode,
        )
        self._cache[key] = result
        logger.debug(
            "Sensor processor cache miss",
            extra={
                "event": "sensor_processor_cache_miss",
                "sensor_name": str(sensor_name),
                "cache_size": len(self._cache),
            },
        )
        return result

    def clear(self) -> None:
        """Clear cache. Call on optimization stop."""
        self._cache.clear()
