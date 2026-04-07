"""Runtime module for robot_grasp.ui.runtime.physics.sensor_config.

Role in runtime architecture:
    Coordinates physics-thread lifecycle, sensing, control cadence, and telemetry publishing.
Key collaborators:
    - `robot_grasp.robotics.robots.profiles.infer_sensor_layout`
    - `robot_grasp.robotics.sensing.defaults`
    - `robot_grasp.robotics.sensing.presets.auto_sensor_overrides_for_xml`
    - `robot_grasp.ui.runtime.shared.defaults`
Invariants and safety constraints:
    - Preserve lock-safe SharedState access boundaries between UI and physics threads.
    - Keep runtime state transitions explicit and deterministic across reset/start/stop operations.
"""


import xml.etree.ElementTree as ET
from typing import Any, Mapping, Sequence

from robot_grasp.robotics.robots.profiles import infer_sensor_layout
import robot_grasp.robotics.sensing.defaults as sensor_defaults
from robot_grasp.robotics.sensing.presets import auto_sensor_overrides_for_xml
import robot_grasp.ui.runtime.shared.defaults as ui_defaults


def xml_has_include(xml_path: str) -> bool:
    """Check whether an XML file contains include directives."""
    try:
        xml_root = ET.parse(xml_path).getroot()
        return any(child.tag == "include" for child in list(xml_root))
    except (ET.ParseError, OSError, TypeError, ValueError):
        return False


def normalize_sensor_config(raw_cfg: Any, default_model: str = sensor_defaults.DEFAULT_SENSOR_MODEL) -> dict[str, Any]:
    """Convert raw sensor configuration to canonical dict format with model and channel keys."""
    if isinstance(raw_cfg, dict):
        model_name = str(raw_cfg.get("model", default_model) or default_model).strip() or default_model
        try:
            channel_idx = int(raw_cfg.get("channel", sensor_defaults.DEFAULT_SENSOR_CHANNEL))
        except (TypeError, ValueError):
            channel_idx = int(sensor_defaults.DEFAULT_SENSOR_CHANNEL)
        extra = {k: v for k, v in raw_cfg.items() if k not in {"model", "channel"}}
        raw_tip_body = extra.pop("tip_body", None)
        if raw_tip_body is not None:
            extra["tip_body"] = sensor_defaults.canonical_tip_body_type(raw_tip_body)
        return {
            "model": model_name,
            "channel": max(0, channel_idx),
            **extra,
        }

    model_name = str(raw_cfg or default_model).strip() or default_model
    return {
        "model": model_name,
        "channel": int(sensor_defaults.DEFAULT_SENSOR_CHANNEL),
    }


def build_active_sensor_config(
    *,
    state,
    test_config: Mapping[str, Any],
    xml_rel_path: str,
    xml_path: str,
    available_sensors: set[str],
    tactile_tokens: Sequence[str],
):
    """Build active sensor config."""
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
        active_config[str(sensor_name)] = normalize_sensor_config(
            auto_cfg,
            default_model=sensor_defaults.DEFAULT_TACTILE_SENSOR_MODEL,
        )

    for sensor_name, raw_cfg in sensor_overrides.items():
        if sensor_name not in available_sensors or not isinstance(raw_cfg, dict):
            continue

        parsed_cfg = normalize_sensor_config(raw_cfg, default_model=sensor_defaults.DEFAULT_SENSOR_MODEL)
        model_name = str(parsed_cfg.get("model", "") or "").strip()
        if not model_name:
            continue
        active_config[str(sensor_name)] = parsed_cfg

    for sensor_name in sensor_layout.torque_channels:
        if sensor_name not in active_config:
            active_config[sensor_name] = sensor_defaults.default_sensor_config_entry(
                sensor_defaults.DEFAULT_SENSOR_MODEL,
            )

    tactile_token_set = tuple(str(tok).lower() for tok in tactile_tokens if str(tok))
    tactile_candidates = [
        s
        for s in sorted(available_sensors)
        if any(tok in str(s).lower() for tok in tactile_token_set)
    ]
    for tactile_name in tactile_candidates:
        if tactile_name not in active_config:
            active_config[tactile_name] = sensor_defaults.default_sensor_config_entry(
                sensor_defaults.DEFAULT_TACTILE_SENSOR_MODEL,
            )

    if not active_config:
        active_config = {
            "tactile_left_tip": sensor_defaults.default_sensor_config_entry(
                sensor_defaults.DEFAULT_TACTILE_SENSOR_MODEL,
            ),
            "tactile_right_tip": sensor_defaults.default_sensor_config_entry(
                sensor_defaults.DEFAULT_TACTILE_SENSOR_MODEL,
            ),
        }

    for sensor_name, cfg in list(active_config.items()):
        if not isinstance(cfg, dict):
            cfg = normalize_sensor_config(cfg)

        model_name = (
            str(
                cfg.get("model", sensor_defaults.DEFAULT_SENSOR_MODEL)
                or sensor_defaults.DEFAULT_SENSOR_MODEL
            ).strip()
            or sensor_defaults.DEFAULT_SENSOR_MODEL
        )

        cfg["model"] = model_name
        try:
            cfg["channel"] = max(0, int(cfg.get("channel", sensor_defaults.DEFAULT_SENSOR_CHANNEL)))
        except (TypeError, ValueError):
            cfg["channel"] = sensor_defaults.DEFAULT_SENSOR_CHANNEL
        cfg.setdefault("processor", sensor_defaults.default_processor_for_model(model_name))

        active_config[sensor_name] = cfg

    active_sensor_names = list(active_config.keys())
    return (
        xml_has_include(xml_path),
        sensor_layout,
        active_config,
        active_sensor_names,
        saturation_limits_enabled,
    )
