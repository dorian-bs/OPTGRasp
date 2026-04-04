"""Runtime module for robot_grasp.config.xml.builder.

Role in runtime architecture:
    Defines canonical configuration contracts consumed by runtime, control, sensing, and optimization paths.
Key collaborators:
    - `robot_grasp.config.xml.tip_injection.inject_modeled_tip_blocks`
Invariants and safety constraints:
    - Keep behavior deterministic for fixed inputs and fixed scenario state.
    - Keep interfaces explicit and avoid hidden compatibility shims.
"""


from typing import Iterable, Mapping, Any
import xml.etree.ElementTree as ET

from .tip_injection import inject_modeled_tip_blocks


def _filter_sensor_block(sensor_block: ET.Element | None, active_sensors: set[str]) -> None:
    if sensor_block is None:
        return

    for child in list(sensor_block):
        name = str(child.get("name") or "")
        if name not in active_sensors:
            sensor_block.remove(child)


def _object_body_has_free_joint(body_el: ET.Element) -> bool:
    for joint_el in body_el.findall("joint"):
        if str(joint_el.get("type") or "").strip().lower() == "free":
            return True
    return False


def _iter_target_object_geoms(root: ET.Element):
    tokens = ("cube", "object", "payload", "target")
    worldbody = root.find("worldbody")
    if worldbody is None:
        return

    for body_el in worldbody.iter("body"):
        body_name = str(body_el.get("name") or "").strip().lower()
        if "tip_block_anchor" in body_name:
            continue
        body_hit = any(tok in body_name for tok in tokens)
        free_body = _object_body_has_free_joint(body_el)
        for geom_el in body_el.findall("geom"):
            geom_name = str(geom_el.get("name") or "").strip().lower()
            geom_hit = any(tok in geom_name for tok in tokens)
            if body_hit or geom_hit or free_body:
                if str(geom_el.get("type") or "").strip().lower() == "plane":
                    continue
                yield geom_el


def _inject_object_material_params(root: ET.Element, object_material_params: Mapping[str, Any] | None) -> None:
    if not isinstance(object_material_params, Mapping):
        return

    target_geoms = list(_iter_target_object_geoms(root))
    if not target_geoms:
        return

    for geom_el in target_geoms:
        for attr_name in ("friction", "solref", "solimp"):
            attr_value = object_material_params.get(attr_name)
            if attr_value is None:
                continue
            geom_el.set(attr_name, str(attr_value))


def build_active_xml(
    base_xml_path: str,
    active_sensors: Iterable[str],
    sensor_config: Mapping[str, Any] | None = None,
    object_material_params: Mapping[str, Any] | None = None,
) -> str:
    """Build active XML with selected sensors and optional tip-block injection."""

    tree = ET.parse(base_xml_path)
    root = tree.getroot()
    active_sensor_set = {str(name) for name in active_sensors if str(name)}

    _filter_sensor_block(root.find("sensor"), active_sensor_set)

    if isinstance(sensor_config, Mapping):
        inject_modeled_tip_blocks(root, sensor_config=sensor_config)

    _inject_object_material_params(root, object_material_params)

    return ET.tostring(root, encoding="unicode")
