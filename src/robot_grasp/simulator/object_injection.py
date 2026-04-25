"""Modeled-object XML injection for swappable graspable objects.

Role in runtime architecture:
    Replace the placeholder geom inside the ``target_object_anchor`` body of
    pincer scenes that opt in via the ``supports_modeled_objects`` flag, using
    user-selected shape/size/mass parameters from the dashboard.
Key collaborators:
    - ``robot_grasp.simulator.object_xml_library`` (parametric geom rendering)
    - ``robot_grasp.config.xml.builder`` (build-time injection orchestrator)
Invariants and safety constraints:
    - Deterministic for fixed inputs.
    - Preserve the ``<freejoint>`` and any non-geom children of the anchor body.
    - Never registers the same mesh asset twice.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping
import xml.etree.ElementTree as ET

from robot_grasp.simulator import object_xml_library


_OBJECT_FLAGS = {"supports_modeled_objects"}
_ANCHOR_BODY_NAME = "target_object_anchor"


def _first_float(text: str | None) -> float | None:
    raw = str(text or "").strip().split()
    if not raw:
        return None
    try:
        return float(raw[0])
    except (TypeError, ValueError):
        return None


def xml_supports_modeled_objects_from_root(root: ET.Element | None) -> bool:
    """Return True when XML root explicitly opts in to object injection."""

    if root is None:
        return False
    custom = root.find("custom")
    if custom is None:
        return False
    enabled = False
    for numeric in custom.findall("numeric"):
        key = str(numeric.get("name") or "").strip().lower()
        if key not in _OBJECT_FLAGS:
            continue
        value = _first_float(numeric.get("data"))
        enabled = enabled or bool(value is not None and value > 0.5)
    return enabled


def xml_supports_modeled_objects_from_path(xml_path: str | Path | None) -> bool | None:
    """Return modeled-object capability from xml_path, or None on parse error."""

    if not xml_path:
        return None
    try:
        root = ET.parse(str(xml_path)).getroot()
    except (ET.ParseError, OSError):
        return None
    return bool(xml_supports_modeled_objects_from_root(root))


def _find_body_by_name(root: ET.Element, body_name: str) -> ET.Element | None:
    for body in root.iter("body"):
        if str(body.get("name") or "") == body_name:
            return body
    return None


def _ensure_mesh_asset(root: ET.Element, asset_name: str, mesh_file: str, scale: str) -> None:
    asset_block = root.find("asset")
    if asset_block is None:
        asset_block = ET.SubElement(root, "asset")
    for mesh_el in asset_block.findall("mesh"):
        if str(mesh_el.get("name") or "") == asset_name:
            mesh_el.set("file", mesh_file)
            mesh_el.set("scale", scale)
            return
    ET.SubElement(
        asset_block,
        "mesh",
        attrib={"name": asset_name, "file": mesh_file, "scale": scale},
    )


def _parse_fragment(fragment_xml: str) -> list[ET.Element]:
    wrapper = ET.fromstring(f"<wrapper>{fragment_xml}</wrapper>")
    return list(wrapper)


def inject_modeled_object(root: ET.Element, object_config: Mapping[str, Any] | None) -> bool:
    """Inject a parametric object geom into the target_object_anchor body."""

    if not xml_supports_modeled_objects_from_root(root):
        return False
    if not isinstance(object_config, Mapping):
        return False

    anchor = _find_body_by_name(root, _ANCHOR_BODY_NAME)
    if anchor is None:
        return False

    shape = object_xml_library.canonical_object_shape(object_config.get("shape"))
    size_preset = object_xml_library.canonical_object_size_preset(object_config.get("size_preset"))
    mass_kg = object_xml_library.canonical_object_mass_kg(object_config.get("mass_kg"))
    mesh_filename = object_config.get("mesh_filename")
    rgba = str(object_config.get("rgba") or object_xml_library.DEFAULT_OBJECT_RGBA)

    # Drop existing geoms (keep freejoint + sites + other children).
    for geom in list(anchor.findall("geom")):
        anchor.remove(geom)

    if shape == object_xml_library.OBJECT_SHAPE_MESH:
        asset_info = object_xml_library.render_object_mesh_asset(mesh_filename, size_preset)
        if asset_info is not None:
            asset_name, mesh_file, scale = asset_info
            _ensure_mesh_asset(root, asset_name, mesh_file, scale)

    fragment = object_xml_library.render_object_geom_fragment(
        shape=shape,
        size_preset=size_preset,
        mass_kg=mass_kg,
        mesh_filename=mesh_filename,
        rgba=rgba,
    )
    for node in _parse_fragment(fragment):
        anchor.append(node)
    return True


__all__ = [
    "inject_modeled_object",
    "xml_supports_modeled_objects_from_path",
    "xml_supports_modeled_objects_from_root",
]
