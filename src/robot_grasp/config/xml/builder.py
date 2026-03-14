"""Helpers to build runtime-active MuJoCo XML strings from base scene files."""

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


def build_active_xml(
    base_xml_path: str,
    active_sensors: Iterable[str],
    sensor_config: Mapping[str, Any] | None = None,
) -> str:
    """Build active XML with selected sensors and optional tip-block injection."""

    tree = ET.parse(base_xml_path)
    root = tree.getroot()
    active_sensor_set = {str(name) for name in active_sensors if str(name)}

    _filter_sensor_block(root.find("sensor"), active_sensor_set)

    if isinstance(sensor_config, Mapping):
        inject_modeled_tip_blocks(root, sensor_config=sensor_config)

    return ET.tostring(root, encoding="unicode")
