"""Runtime module for robot_grasp.config.xml.builder.

Role in runtime architecture:
    Defines canonical configuration contracts consumed by runtime, control, sensing, and optimization paths.
Key collaborators:
    - `robot_grasp.robotics.sensing.xml_injection.inject_modeled_tip_blocks`
Invariants and safety constraints:
    - Keep behavior deterministic for fixed inputs and fixed scenario state.
    - Keep interfaces explicit and avoid hidden compatibility shims.
"""


import collections
import hashlib
import logging
import threading
from typing import Iterable, Mapping, Any
import xml.etree.ElementTree as ET

logger = logging.getLogger(__name__)

__all__ = ["build_active_xml", "clear_xml_cache"]

# Content-addressable XML build cache with LRU eviction.
# Thread-safe via _xml_cache_lock; OrderedDict tracks access order.
_xml_build_cache: collections.OrderedDict[str, str] = collections.OrderedDict()
_xml_cache_lock = threading.Lock()
_XML_CACHE_MAX_SIZE = 4


def _freeze_mapping(mapping: Mapping[str, Any] | None) -> tuple:
    """Convert a potentially nested mapping to a hashable tuple representation."""
    if mapping is None:
        return ()
    items = []
    for k in sorted(mapping.keys()):
        v = mapping[k]
        if isinstance(v, Mapping):
            items.append((str(k), _freeze_mapping(v)))
        else:
            items.append((str(k), str(v)))
    return tuple(items)


def _make_xml_cache_key(
    base_xml_path: str,
    active_sensors: frozenset[str],
    sensor_config: Mapping[str, Any] | None,
    object_material_params: Mapping[str, Any] | None,
) -> str:
    """Build a content-addressable cache key from all XML-determining inputs."""
    raw = (
        str(base_xml_path),
        tuple(sorted(active_sensors)),
        _freeze_mapping(sensor_config),
        _freeze_mapping(object_material_params),
    )
    return hashlib.sha256(repr(raw).encode()).hexdigest()


def clear_xml_cache() -> None:
    """Clear the XML build cache. Call on optimization stop."""
    with _xml_cache_lock:
        _xml_build_cache.clear()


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

    active_sensor_set = frozenset(str(name) for name in active_sensors if str(name))
    cache_key = _make_xml_cache_key(base_xml_path, active_sensor_set, sensor_config, object_material_params)

    with _xml_cache_lock:
        cached = _xml_build_cache.get(cache_key)
        if cached is not None:
            # Move to end for LRU ordering.
            _xml_build_cache.move_to_end(cache_key)
            logger.debug(
                "XML build cache hit",
                extra={"event": "xml_build_cache_hit", "cache_key": cache_key[:12]},
            )
            return cached

    tree = ET.parse(base_xml_path)
    root = tree.getroot()

    _filter_sensor_block(root.find("sensor"), set(active_sensor_set))

    if isinstance(sensor_config, Mapping):
        from robot_grasp.robotics.sensing.xml_injection import inject_modeled_tip_blocks

        inject_modeled_tip_blocks(root, sensor_config=sensor_config)

    _inject_object_material_params(root, object_material_params)

    result = ET.tostring(root, encoding="unicode")

    with _xml_cache_lock:
        if cache_key in _xml_build_cache:
            # Another thread may have inserted while we were building.
            _xml_build_cache.move_to_end(cache_key)
        else:
            while len(_xml_build_cache) >= _XML_CACHE_MAX_SIZE:
                _xml_build_cache.popitem(last=False)  # Evict LRU (oldest)
            _xml_build_cache[cache_key] = result

    logger.debug(
        "XML build cache miss",
        extra={"event": "xml_build_cache_miss", "cache_key": cache_key[:12], "cache_size": len(_xml_build_cache)},
    )
    return result
