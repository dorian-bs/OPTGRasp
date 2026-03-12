"""Tip-block injection utilities for modular MuJoCo fingertip morphologies."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping
import xml.etree.ElementTree as ET


_MODELED_FAMILIES = {"P1", "A2", "N1"}
_TIP_SIDES = ("left", "right")


def _sensor_family_from_model(model_name: str) -> str:
    model = str(model_name or "").strip()
    if not model:
        return ""
    if model.lower() == "ideal":
        return "IDEAL"
    stem = Path(model).stem
    if stem.lower().startswith("sensor_"):
        stem = stem[len("sensor_") :]
    return str(stem).split("_", 1)[0].upper()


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

    for numeric in custom.findall("numeric"):
        key = str(numeric.get("name") or "").strip().lower()
        if key not in {"supports_modeled_tip_blocks", "supports_modeled_tips"}:
            continue
        value = _first_float(numeric.get("data"))
        return bool(value is not None and value > 0.5)

    return False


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
    except (ET.ParseError, OSError, RuntimeError, TypeError, ValueError):
        return None
    return bool(xml_supports_modeled_tip_blocks_from_root(root))


def _is_tactile_tip_sensor_name(sensor_name: str) -> bool:
    lname = str(sensor_name or "").lower()
    return ("tip" in lname) and ("tactile" in lname or "touch" in lname)


def _family_for_side(sensor_config: Mapping[str, Any], side: str) -> str:
    side = str(side or "").strip().lower()
    if side not in {"left", "right"}:
        return "IDEAL"

    fallback_family = "IDEAL"
    for sensor_name, cfg in sensor_config.items():
        s_name = str(sensor_name or "")
        if not _is_tactile_tip_sensor_name(s_name):
            continue
        if side not in s_name.lower():
            continue

        if isinstance(cfg, dict):
            model_name = str(cfg.get("model", "ideal") or "ideal")
        else:
            model_name = str(cfg or "ideal")

        family = _sensor_family_from_model(model_name)
        if family in _MODELED_FAMILIES:
            return family
        if family == "IDEAL":
            fallback_family = "IDEAL"

    return fallback_family


def _infer_axis_sign(anchor_body: ET.Element) -> int:
    pos_txt = str(anchor_body.get("pos") or "").strip().split()
    if len(pos_txt) != 3:
        return -1
    try:
        return 1 if float(pos_txt[2]) >= 0.0 else -1
    except (TypeError, ValueError):
        return -1


def _tip_scalar(axis_sign: int, value: float) -> str:
    return f"{float(axis_sign) * float(value):.6f}".rstrip("0").rstrip(".")


def _parse_fragment(fragment_xml: str) -> list[ET.Element]:
    wrapper = ET.fromstring(f"<wrapper>{fragment_xml}</wrapper>")
    return list(wrapper)


def _ideal_tip_fragment(side: str, axis_sign: int) -> str:
    color = "0.45 0.78 0.92 1" if side == "left" else "0.35 0.78 0.55 1"
    return f"""\
<geom name="{side}_tip_shaft_geom" type="cylinder" fromto="0 0 0 0 0 {_tip_scalar(axis_sign, 0.055)}" size="0.0125" rgba="{color}"
      solref="0.02 1" solimp="0.9 0.95 0.001 0.5 2" friction="1.2 0.2 0.0002" mass="0.070"/>
<geom name="{side}_tip_cap_geom" type="sphere" pos="0 0 {_tip_scalar(axis_sign, 0.0675)}" size="0.0125" rgba="{color}"
      solref="0.02 1" solimp="0.9 0.95 0.001 0.5 2" friction="1.2 0.2 0.0002" mass="0.030"/>
<site name="site_touch_{side}_tip" pos="0 0 {_tip_scalar(axis_sign, 0.0675)}" size="0.0135" type="sphere" rgba="1 1 0 0.9"/>
"""


def _soft_tip_fragment(side: str, family: str, axis_sign: int) -> str:
    family = str(family or "").upper()

    if family == "N1":
        young = "2.0e4"
        damping = "0.06"
        shaft_rgba = "0.88 0.56 0.30 0.9" if side == "left" else "0.89 0.60 0.36 0.9"
        cap_rgba = "0.95 0.68 0.40 0.9" if side == "left" else "0.95 0.72 0.45 0.9"
    elif family == "A2":
        young = "8.5e3"
        damping = "0.09"
        shaft_rgba = "0.28 0.68 0.85 0.86" if side == "left" else "0.32 0.72 0.88 0.86"
        cap_rgba = "0.38 0.78 0.92 0.86" if side == "left" else "0.42 0.82 0.94 0.86"
    else:  # P1
        young = "3.2e4"
        damping = "0.07"
        shaft_rgba = "0.76 0.76 0.80 0.9" if side == "left" else "0.70 0.74 0.76 0.9"
        cap_rgba = "0.86 0.86 0.90 0.9" if side == "left" else "0.80 0.84 0.86 0.9"

    shaft_contype = "2" if side == "left" else "8"
    cap_contype = "4" if side == "left" else "16"
    tip_pos = _tip_scalar(axis_sign, 0.0675)
    shaft_pos = _tip_scalar(axis_sign, 0.0275)
    cavity_pos = _tip_scalar(axis_sign, 0.0045)

    extra_sites = ""
    if family == "N1":
        extra_sites = f"""\
<site name="{side}_n1_cavity_site" pos="0 0 {cavity_pos}" size="0.0016" rgba="1 0.7 0.2 0.95"/>
"""
    elif family == "A2":
        ring_y = _tip_scalar(axis_sign, 0.0600)
        extra_sites = f"""\
<site name="{side}_a2_surface_0" pos="0.004 0 {ring_y}" size="0.0013" rgba="1 0.3 0.3 0.9"/>
<site name="{side}_a2_surface_1" pos="0 0.004 {ring_y}" size="0.0013" rgba="0.3 1 0.3 0.9"/>
<site name="{side}_a2_surface_2" pos="-0.004 0 {ring_y}" size="0.0013" rgba="0.3 0.5 1 0.9"/>
<site name="{side}_a2_surface_3" pos="0 -0.004 {ring_y}" size="0.0013" rgba="1 1 0.3 0.9"/>
"""

    return f"""\
<flexcomp
    name="{side}_{family.lower()}_tip_shaft_soft"
    type="cylinder"
    dim="3"
    dof="trilinear"
    count="3 3 4"
    spacing="0.0125 0.0125 0.018333"
    pos="0 0 {shaft_pos}"
    mass="0.008"
    radius="0.0016"
    rgba="{shaft_rgba}">
    <contact selfcollide="none" contype="{shaft_contype}" conaffinity="1"/>
    <elasticity young="{young}" poisson="0.35" damping="{damping}"/>
    <pin gridrange="0 0 2 2 2 3"/>
</flexcomp>
<flexcomp
    name="{side}_{family.lower()}_tip_cap_soft"
    type="ellipsoid"
    dim="3"
    dof="trilinear"
    count="3 3 3"
    spacing="0.0125 0.0125 0.0125"
    pos="0 0 {tip_pos}"
    mass="0.004"
    radius="0.0016"
    rgba="{cap_rgba}">
    <contact selfcollide="none" contype="{cap_contype}" conaffinity="1"/>
    <elasticity young="{young}" poisson="0.35" damping="{damping}"/>
    <pin gridrange="0 0 2 2 2 2"/>
</flexcomp>
<site name="site_touch_{side}_tip" pos="0 0 {tip_pos}" size="0.0135" type="sphere" rgba="1 1 0 0.92"/>
{extra_sites}"""


def _inject_side_tip(anchor_body: ET.Element, side: str, family: str):
    axis_sign = _infer_axis_sign(anchor_body)
    family = str(family or "IDEAL").upper()
    if family not in _MODELED_FAMILIES:
        family = "IDEAL"

    for child in list(anchor_body):
        anchor_body.remove(child)

    if family == "IDEAL":
        fragment = _ideal_tip_fragment(side=side, axis_sign=axis_sign)
    else:
        fragment = _soft_tip_fragment(side=side, family=family, axis_sign=axis_sign)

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
        if s_name == "tactile_left_tip":
            sensor.set("site", "site_touch_left_tip")
        elif s_name == "tactile_right_tip":
            sensor.set("site", "site_touch_right_tip")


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
        family = _family_for_side(sensor_config, side)
        _inject_side_tip(anchor_body, side=side, family=family)
        changed = True

    if changed:
        _retarget_tip_touch_sensors(root)
    return changed


__all__ = [
    "inject_modeled_tip_blocks",
    "xml_supports_modeled_tip_blocks_from_path",
    "xml_supports_modeled_tip_blocks_from_root",
]
