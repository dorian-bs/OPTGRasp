"""Helpers to build runtime-active MuJoCo XML strings from base scene files."""

import xml.etree.ElementTree as ET

from .tip_injection import inject_modeled_tip_blocks


def build_active_xml(base_xml_path, active_sensors, sensor_config=None):
    """Build active XML with selected sensors and optional tip-block injection."""

    tree = ET.parse(base_xml_path)
    root = tree.getroot()

    sensor_block = root.find("sensor")
    if sensor_block is not None:
        for child in list(sensor_block):
            name = child.get("name")
            if name not in active_sensors:
                sensor_block.remove(child)

    if isinstance(sensor_config, dict):
        inject_modeled_tip_blocks(root, sensor_config=sensor_config)

    rough_string = ET.tostring(root, encoding="utf-8")
    return rough_string.decode("utf-8")
