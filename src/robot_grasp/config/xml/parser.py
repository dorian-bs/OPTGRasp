"""XML path resolution and MuJoCo scene parsing utilities.

Role in runtime architecture:
    Resolve asset-relative paths to absolute filesystem locations, parse
    MuJoCo XML roots, rewrite relative file references for ``MjModel``
    string-based loading, and detect flex-mounted soft-touch sensors.
Key collaborators:
    - ``robot_grasp.config.paths.ASSETS_DIR`` (base directory for XML assets)
    - ``robot_grasp.simulator.pinch_task.PinchTaskEnv`` (consumes parsed XML)
    - ``robot_grasp.config.xml.builder.build_active_xml`` (pre-processes XML before parsing)
Invariants and safety constraints:
    - XML path/string loading behavior must stay consistent and explicit.
    - Relative path resolution must never silently drop unresolvable references.
"""


from __future__ import annotations

from pathlib import Path
from typing import Iterable
import xml.etree.ElementTree as ET

from robot_grasp.config.paths import ASSETS_DIR

__all__ = [
    "asset_xml_path",
    "parse_xml_root",
    "prepare_xml_string_for_loading",
    "detect_soft_touch_sensor_names",
    "read_custom_numerics",
    "read_custom_numeric",
]


def asset_xml_path(xml_rel_path: str) -> Path:
    """Return absolute filesystem path for an asset-relative XML path."""

    return Path(ASSETS_DIR) / str(xml_rel_path)


def parse_xml_root(xml_rel_path: str) -> ET.Element | None:
    """Parse XML root from asset-relative path, returning ``None`` on failure."""

    xml_path = asset_xml_path(xml_rel_path)
    if not xml_path.exists():
        return None
    try:
        return ET.parse(str(xml_path)).getroot()
    except (ET.ParseError, OSError, TypeError, ValueError):
        return None


def read_custom_numerics(root: ET.Element | None) -> dict[str, float]:
    """Read `<custom><numeric>` values from parsed MuJoCo XML root."""

    custom_block = root.find("custom") if root is not None else None
    if custom_block is None:
        return {}

    values: dict[str, float] = {}
    for numeric in custom_block.findall("numeric"):
        key = str(numeric.get("name") or "").strip().lower()
        data = str(numeric.get("data") or "").strip().split()
        if not key or not data:
            continue
        try:
            values[key] = float(data[0])
        except (TypeError, ValueError):
            continue
    return values


def read_custom_numeric(xml_rel_path: str, keys: Iterable[str]) -> float | None:
    """Read first matching custom numeric value for a list of candidate keys."""

    normalized_keys = [str(key).strip().lower() for key in keys if str(key).strip()]
    if not normalized_keys:
        return None

    root = parse_xml_root(xml_rel_path)
    if root is None:
        return None

    values = read_custom_numerics(root)
    for key in normalized_keys:
        if key in values:
            return float(values[key])
    return None


def _is_relative_path(path_value: str | None) -> bool:
    """Return True when a MuJoCo file path should be resolved against XML dir."""

    text = str(path_value or "").strip()
    if not text:
        return False
    return not Path(text).is_absolute()


def prepare_xml_string_for_loading(xml_string: str, xml_path: str | None = None) -> str:
    """Resolve relative XML file references against the source XML directory."""

    if not xml_string or not xml_path:
        return xml_string

    try:
        base_dir = Path(xml_path).expanduser().resolve().parent
    except (OSError, RuntimeError, TypeError, ValueError):
        return xml_string

    try:
        root = ET.fromstring(xml_string)
    except ET.ParseError:
        return xml_string

    for compiler in root.iter("compiler"):
        for attr_name in ("meshdir", "texturedir", "assetdir"):
            attr_value = compiler.get(attr_name)
            if _is_relative_path(attr_value):
                compiler.set(attr_name, str((base_dir / str(attr_value)).resolve()))

    for node in root.iter():
        file_attr = node.get("file")
        if not _is_relative_path(file_attr):
            continue

        # Keep basename-only mesh/texture filenames intact so MuJoCo can
        # combine them with compiler meshdir/texturedir when provided.
        tag = str(node.tag or "").strip().lower()
        file_text = str(file_attr).strip()
        has_explicit_subpath = ("/" in file_text) or ("\\" in file_text)
        if tag == "include" or has_explicit_subpath:
            node.set("file", str((base_dir / file_text).resolve()))

    return ET.tostring(root, encoding="unicode")


def detect_soft_touch_sensor_names(xml_string: str | None) -> set[str]:
    """Return touch sensor names whose site is mounted in a body with flex/flexcomp."""

    if not xml_string:
        return set()

    try:
        root = ET.fromstring(xml_string)
    except ET.ParseError:
        return set()

    sensor_block = root.find("sensor")
    if sensor_block is None:
        return set()

    touch_site_to_name = {}
    for sensor in sensor_block.findall("touch"):
        sensor_name = str(sensor.get("name") or "").strip()
        site_name = str(sensor.get("site") or "").strip()
        if sensor_name and site_name:
            touch_site_to_name[site_name] = sensor_name
    if not touch_site_to_name:
        return set()

    soft_sites = set()

    def _walk_body(body_elem: ET.Element, inherited_soft: bool = False) -> None:
        """Recurse into body tree, propagating soft-body status to descendant sites."""
        local_soft = inherited_soft or any(
            str(child.tag or "").strip().lower() in {"flex", "flexcomp"}
            for child in list(body_elem)
        )

        for site_elem in body_elem.findall("site"):
            site_name = str(site_elem.get("name") or "").strip()
            if local_soft and site_name:
                soft_sites.add(site_name)

        for child_body in body_elem.findall("body"):
            _walk_body(child_body, inherited_soft=local_soft)

    worldbody = root.find("worldbody")
    if worldbody is not None:
        for body in worldbody.findall("body"):
            _walk_body(body, inherited_soft=False)

    return {
        touch_site_to_name[site_name]
        for site_name in soft_sites
        if site_name in touch_site_to_name
    }
