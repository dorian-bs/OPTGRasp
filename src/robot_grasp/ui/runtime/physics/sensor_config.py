"""Sensor configuration assembly helpers for physics runtime."""

import xml.etree.ElementTree as ET
from typing import Any, Mapping, Sequence

from robot_grasp.robotics.robots.profiles import infer_sensor_layout
from robot_grasp.robotics.sensing.presets import auto_sensor_overrides_for_xml
from robot_grasp.config.xml.tip_injection import xml_supports_modeled_tip_blocks_from_path
from robot_grasp.ui.runtime.shared import defaults as ui_defaults


def xml_has_include(xml_path: str) -> bool:
    try:
        xml_root = ET.parse(xml_path).getroot()
        return any(child.tag == "include" for child in list(xml_root))
    except (ET.ParseError, OSError, TypeError, ValueError):
        return False


def normalize_sensor_config(raw_cfg: Any, default_model: str = "ideal") -> dict[str, Any]:
    if isinstance(raw_cfg, dict):
        model_name = str(raw_cfg.get("model", default_model) or default_model).strip() or default_model
        try:
            channel_idx = int(raw_cfg.get("channel", 0))
        except (TypeError, ValueError):
            channel_idx = 0
        extra = {k: v for k, v in raw_cfg.items() if k not in {"model", "channel"}}
        return {
            "model": model_name,
            "channel": max(0, channel_idx),
            **extra,
        }

    model_name = str(raw_cfg or default_model).strip() or default_model
    return {
        "model": model_name,
        "channel": 0,
    }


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


def _model_family(model_name: str) -> str:
    model = str(model_name or "").strip()
    if not model:
        return ""
    if model.lower() == "ideal":
        return "IDEAL"
    stem = str(model).split("/", 1)[-1]
    if stem.lower().startswith("sensor_"):
        stem = stem[len("sensor_") :]
    return str(stem).split("_", 1)[0].upper()


def _default_processor_for_model(model_name: str) -> str:
    family = _model_family(model_name)
    if family == "P1":
        return "passive"
    if family == "N1":
        return "analytical"
    if family == "A2":
        return "surrogate"
    if family == "IDEAL":
        return "ideal"
    return "auto"


def _is_tactile_tip_sensor_name(sensor_name: str, tactile_tokens: Sequence[str]) -> bool:
    lname = str(sensor_name or "").lower()
    if "tip" not in lname:
        return False
    return any(str(tok).lower() in lname for tok in tactile_tokens)


def build_active_sensor_config(
    *,
    state,
    test_config: Mapping[str, Any],
    xml_rel_path: str,
    xml_path: str,
    available_sensors: set[str],
    tactile_tokens: Sequence[str],
):
    sensor_layout = infer_sensor_layout(xml_rel_path, sorted(available_sensors))
    with state.lock:
        sensor_overrides = dict(getattr(state, "sensor_model_overrides", {}) or {})
        saturation_limits_enabled = bool(
            getattr(
                state,
                "sensor_saturation_limits_enabled",
                ui_defaults.DEFAULT_SENSOR_SATURATION_LIMITS_ENABLED,
            )
        )

    active_config = {
        k: normalize_sensor_config(v)
        for k, v in dict(test_config).items()
        if k in available_sensors
    }

    auto_overrides = auto_sensor_overrides_for_xml(
        xml_rel_path=xml_rel_path,
        available_sensors=sorted(available_sensors),
        tactile_tokens=tuple(str(tok).lower() for tok in tactile_tokens if str(tok)),
    )
    for sensor_name, auto_cfg in auto_overrides.items():
        if sensor_name not in available_sensors:
            continue
        active_config[str(sensor_name)] = normalize_sensor_config(auto_cfg, default_model="N1_normal")

    for sensor_name, raw_cfg in sensor_overrides.items():
        if sensor_name not in available_sensors or not isinstance(raw_cfg, dict):
            continue

        parsed_cfg = normalize_sensor_config(raw_cfg, default_model="ideal")
        model_name = str(parsed_cfg.get("model", "") or "").strip()
        if not model_name:
            continue
        active_config[str(sensor_name)] = parsed_cfg

    for sensor_name in sensor_layout.torque_channels:
        if sensor_name not in active_config:
            active_config[sensor_name] = {
                "model": "ideal",
                "channel": 0,
                "enable_physics": False,
                "enable_deformation": False,
                "enable_noise": False,
            }

    tactile_token_set = tuple(str(tok).lower() for tok in tactile_tokens if str(tok))
    tactile_candidates = [
        s
        for s in sorted(available_sensors)
        if any(tok in str(s).lower() for tok in tactile_token_set)
    ]
    for tactile_name in tactile_candidates:
        if tactile_name not in active_config:
            active_config[tactile_name] = {
                "model": "N1_normal",
                "channel": 0,
            }

    if not active_config:
        active_config = {
            "tactile_left_tip": {"model": "N1_normal", "channel": 0},
            "tactile_right_tip": {"model": "N1_normal", "channel": 0},
        }

    modeled_tip_blocks_supported = xml_supports_modeled_tip_blocks_from_path(xml_path)

    for sensor_name, cfg in list(active_config.items()):
        if not isinstance(cfg, dict):
            cfg = normalize_sensor_config(cfg)

        model_name = str(cfg.get("model", "ideal") or "ideal").strip() or "ideal"
        family = _model_family(model_name)

        if (
            modeled_tip_blocks_supported is False
            and _is_tactile_tip_sensor_name(sensor_name, tactile_token_set)
            and family != "IDEAL"
        ):
            model_name = "ideal"
            family = "IDEAL"
            cfg["model"] = model_name
            cfg["channel"] = 0
            cfg["processor"] = "ideal"

        cfg["model"] = model_name
        try:
            cfg["channel"] = max(0, int(cfg.get("channel", 0)))
        except (TypeError, ValueError):
            cfg["channel"] = 0
        cfg.setdefault("processor", _default_processor_for_model(model_name))

        if family == "IDEAL":
            cfg["enable_physics"] = False
            cfg["enable_deformation"] = False
            cfg["enable_noise"] = False
        elif family == "P1":
            per_sensor_physics = _cfg_bool(cfg, "enable_physics", True)
            effective_physics = bool(per_sensor_physics)
            cfg["enable_physics"] = effective_physics
            cfg["enable_deformation"] = False
            cfg["enable_noise"] = False
        else:
            per_sensor_physics = _cfg_bool(cfg, "enable_physics", True)
            effective_physics = bool(per_sensor_physics)

            per_sensor_deformation = _cfg_bool(cfg, "enable_deformation", False)
            effective_deformation = bool(
                effective_physics and per_sensor_deformation
            )

            per_sensor_noise = _cfg_bool(cfg, "enable_noise", False)
            effective_noise = bool(effective_physics and per_sensor_noise)

            cfg["enable_physics"] = effective_physics
            cfg["enable_deformation"] = effective_deformation
            cfg["enable_noise"] = effective_noise

        try:
            noise_scale = float(cfg.get("noise_scale", 1.0))
        except (TypeError, ValueError):
            noise_scale = 1.0
        cfg["noise_scale"] = max(0.0, noise_scale)

        active_config[sensor_name] = cfg

    active_sensor_names = list(active_config.keys())
    return (
        xml_has_include(xml_path),
        sensor_layout,
        active_config,
        active_sensor_names,
        saturation_limits_enabled,
    )
