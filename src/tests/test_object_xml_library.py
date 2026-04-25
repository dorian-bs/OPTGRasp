"""Tests for parametric grasped-object geom XML library.

Role in runtime architecture:
    Verify shape catalog, canonicalization, and rendered geom fragments stay
    parseable for each supported shape.
Key collaborators:
    - ``robot_grasp.simulator.object_xml_library``
Invariants and safety constraints:
    - Pure rendering: tests must not require MuJoCo or filesystem mesh assets.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET

import pytest

from robot_grasp.simulator import object_xml_library as lib


@pytest.mark.parametrize("shape", ["cube", "sphere", "cylinder", "capsule"])
def test_render_geom_fragment_parses(shape: str) -> None:
    fragment = lib.render_object_geom_fragment(
        shape=shape, size_preset="medium", mass_kg=0.04
    )
    el = ET.fromstring(fragment)
    assert el.tag == "geom"
    assert el.get("name") == "target_object_geom"
    assert float(el.get("mass") or 0.0) == pytest.approx(0.04)


def test_render_obj_mesh_falls_back_when_unavailable(tmp_path) -> None:
    # No mesh files registered; canonicalize then render -> falls back to cube.
    fragment = lib.render_object_geom_fragment(
        shape="obj_mesh", size_preset="medium", mass_kg=0.02, mesh_filename=""
    )
    el = ET.fromstring(fragment)
    assert el.get("type") == "box"


def test_canonical_shape_maps_aliases() -> None:
    assert lib.canonical_object_shape("box") == lib.OBJECT_SHAPE_CUBE
    assert lib.canonical_object_shape("MESH") == lib.OBJECT_SHAPE_MESH
    assert lib.canonical_object_shape("nonsense") == lib.DEFAULT_OBJECT_SHAPE


def test_canonical_mass_clamps() -> None:
    assert lib.canonical_object_mass_kg(-1.0) == lib.OBJECT_MASS_MIN_KG
    assert lib.canonical_object_mass_kg(99.0) == lib.OBJECT_MASS_MAX_KG
    assert lib.canonical_object_mass_kg("garbage") == lib.DEFAULT_OBJECT_MASS_KG


def test_canonical_size_preset_falls_back() -> None:
    assert lib.canonical_object_size_preset("XL") == lib.DEFAULT_OBJECT_SIZE_PRESET
    assert lib.canonical_object_size_preset("small") == "small"
