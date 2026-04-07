"""Modeled-tip XML injection for sensor-aware simulation scenes.

Role in runtime architecture:
    Injects sensor-specific tip geometry blocks into MuJoCo XML trees when
    the scene opts in via custom numeric flags. Called during XML build.
Key collaborators:
    - ``robot_grasp.robotics.sensing.defaults`` (injectable family set, family inference)
    - ``robot_grasp.robotics.sensing.tip_xml_library`` (XML fragment rendering)
Invariants and safety constraints:
    - Keep behavior deterministic for fixed inputs and fixed scenario state.
    - Keep interfaces explicit and avoid hidden compatibility shims.
"""


from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping
import xml.etree.ElementTree as ET

from robot_grasp.robotics.sensing import defaults as sensor_defaults
from robot_grasp.robotics.sensing.tip_xml_library import render_tip_xml_fragment


_MODELED_FAMILIES = set(sensor_defaults.INJECTABLE_TIP_SENSOR_FAMILIES)
_TIP_SIDES = ("left", "right")
_MODELED_TIP_FLAGS = {"supports_modeled_tip_blocks", "supports_modeled_tips"}
_TIP_TOUCH_SITE_BY_SENSOR = {
    "tactile_left_tip": "site_touch_left_tip",
    "tactile_right_tip": "site_touch_right_tip",
}


def _first_float(text: str | None) -> float | None:
    raw = str(text or "").strip().split()
    if not raw:
        return None
    try:
        return float(raw[0])
    except (TypeError, ValueError):
        return None


def xml_supports_modeled_tip_blocks_from_root(root: ET.Element | None) -> bool:
    """Return True when XML root explicitly opts in to modeled tip injection."""

    if root is None:
        return False
    custom = root.find("custom")
    if custom is None:
        return False

    enabled = False
    for numeric in custom.findall("numeric"):
        key = str(numeric.get("name") or "").strip().lower()
        if key not in _MODELED_TIP_FLAGS:
            continue
        value = _first_float(numeric.get("data"))
        enabled = enabled or bool(value is not None and value > 0.5)

    return enabled


def xml_supports_modeled_tip_blocks_from_path(xml_path: str | Path | None) -> bool | None:
    """Read modeled-tip capability from xml_path.

    Returns:
        True/False when file parses successfully and capability is known.
        None when file cannot be parsed/read.
    """

    if not xml_path:
        return None
    try:
        root = ET.parse(str(xml_path)).getroot()
    except (ET.ParseError, OSError):
        return None
    return bool(xml_supports_modeled_tip_blocks_from_root(root))


def _is_tactile_tip_sensor_name(sensor_name: str) -> bool:
    lname = str(sensor_name or "").lower()
    return ("tip" in lname) and ("tactile" in lname or "touch" in lname)


def _family_and_cfg_for_side(sensor_config: Mapping[str, Any], side: str) -> tuple[str, Mapping[str, Any]]:
    side = str(side or "").strip().lower()
    if side not in {"left", "right"}:
        return "IDEAL", {}

    fallback_family = "IDEAL"
    fallback_cfg: Mapping[str, Any] = {}
    for sensor_name in sorted(sensor_config.keys(), key=lambda name: str(name or "")):
        s_name = str(sensor_name or "")
        if not _is_tactile_tip_sensor_name(s_name):
            continue
        if side not in s_name.lower():
            continue

        cfg = sensor_config[sensor_name]

        sensor_cfg: Mapping[str, Any]
        if isinstance(cfg, Mapping):
            sensor_cfg = cfg
            model_name = str(cfg.get("model", "ideal") or "ideal")
        else:
            sensor_cfg = {}
            model_name = str(cfg or "ideal")

        family = sensor_defaults.infer_sensor_family(model_name)
        if family in _MODELED_FAMILIES:
            return family, sensor_cfg

    return fallback_family, fallback_cfg


def _infer_axis_sign(anchor_body: ET.Element) -> int:
    pos_txt = str(anchor_body.get("pos") or "").strip().split()
    if len(pos_txt) != 3:
        return -1
    try:
        return 1 if float(pos_txt[2]) >= 0.0 else -1
    except (TypeError, ValueError):
        return -1


def _parse_fragment(fragment_xml: str) -> list[ET.Element]:
    wrapper = ET.fromstring(f"<wrapper>{fragment_xml}</wrapper>")
    return list(wrapper)


def _inject_side_tip(anchor_body: ET.Element, side: str, family: str, sensor_cfg: Mapping[str, Any] | None = None):
    axis_sign = _infer_axis_sign(anchor_body)
    family = str(family or "IDEAL").upper()
    if family not in _MODELED_FAMILIES:
        family = "IDEAL"

    for child in list(anchor_body):
        anchor_body.remove(child)

    fragment = render_tip_xml_fragment(
        side=side,
        family=family,
        axis_sign=axis_sign,
        sensor_model_cfg=sensor_cfg,
    )

    for node in _parse_fragment(fragment):
        anchor_body.append(node)


def _find_body_by_name(root: ET.Element, body_name: str) -> ET.Element | None:
    for body in root.iter("body"):
        if str(body.get("name") or "") == body_name:
            return body
    return None


def _retarget_tip_touch_sensors(root: ET.Element):
    sensor_block = root.find("sensor")
    if sensor_block is None:
        return

    for sensor in sensor_block.findall("touch"):
        s_name = str(sensor.get("name") or "")
        target_site = _TIP_TOUCH_SITE_BY_SENSOR.get(s_name)
        if target_site is not None:
            sensor.set("site", target_site)


def inject_modeled_tip_blocks(root: ET.Element, sensor_config: Mapping[str, Any] | None) -> bool:
    """Inject per-side tip blocks into anchor bodies when XML supports it."""

    if not xml_supports_modeled_tip_blocks_from_root(root):
        return False
    if not isinstance(sensor_config, Mapping):
        return False

    changed = False
    for side in _TIP_SIDES:
        anchor_name = f"{side}_tip_block_anchor"
        anchor_body = _find_body_by_name(root, anchor_name)
        if anchor_body is None:
            continue
        family, model_cfg = _family_and_cfg_for_side(sensor_config, side)
        _inject_side_tip(anchor_body, side=side, family=family, sensor_cfg=model_cfg)
        changed = True

    if changed:
        _retarget_tip_touch_sensors(root)
    return changed


__all__ = [
    "inject_modeled_tip_blocks",
    "xml_supports_modeled_tip_blocks_from_path",
    "xml_supports_modeled_tip_blocks_from_root",
]
