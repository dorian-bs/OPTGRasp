"""Tests for grasped-object XML injection into pincer scenes.

Role in runtime architecture:
    Verify the opt-in flag detection, anchor-body geom replacement, asset-mesh
    deduplication, and no-op behavior on scenes without the opt-in flag.
Key collaborators:
    - ``robot_grasp.simulator.object_injection``
    - ``data/assets/pincer/two_finger/*_modular_tips.xml``
Invariants and safety constraints:
    - Tests must not modify the on-disk XML files.
    - Tests must run without MuJoCo.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from robot_grasp.config.paths import ASSETS_DIR
from robot_grasp.simulator.object_injection import (
    inject_modeled_object,
    xml_supports_modeled_objects_from_path,
    xml_supports_modeled_objects_from_root,
)


_LIFTING_XML = Path(ASSETS_DIR) / "pincer" / "two_finger" / "pincer_lifting_modular_tips.xml"
_HANGING_XML = Path(ASSETS_DIR) / "pincer" / "two_finger" / "pincer_hanging_modular_tips.xml"
_NON_MODULAR_XML = Path(ASSETS_DIR) / "pincer" / "two_finger" / "pincer_lifting.xml"


def _root(xml_path: Path) -> ET.Element:
    return ET.parse(str(xml_path)).getroot()


def test_modular_tips_scenes_opt_in() -> None:
    assert xml_supports_modeled_objects_from_path(_LIFTING_XML) is True
    assert xml_supports_modeled_objects_from_path(_HANGING_XML) is True


def test_non_modular_scene_opts_out() -> None:
    if not _NON_MODULAR_XML.exists():
        pytest.skip("non-modular pincer scene not present")
    assert xml_supports_modeled_objects_from_path(_NON_MODULAR_XML) is False


@pytest.mark.parametrize("shape", ["cube", "sphere", "cylinder", "capsule"])
def test_inject_swaps_geom_for_each_shape(shape: str) -> None:
    root = _root(_LIFTING_XML)
    cfg = {"shape": shape, "size_preset": "medium", "mass_kg": 0.05}
    assert inject_modeled_object(root, cfg) is True

    anchors = [b for b in root.iter("body") if b.get("name") == "target_object_anchor"]
    assert len(anchors) == 1
    geoms = anchors[0].findall("geom")
    assert len(geoms) == 1
    assert geoms[0].get("name") == "target_object_geom"
    assert float(geoms[0].get("mass") or 0.0) == pytest.approx(0.05)


def test_inject_preserves_freejoint() -> None:
    root = _root(_LIFTING_XML)
    cfg = {"shape": "sphere", "size_preset": "small", "mass_kg": 0.02}
    inject_modeled_object(root, cfg)
    anchor = next(b for b in root.iter("body") if b.get("name") == "target_object_anchor")
    assert anchor.find("freejoint") is not None


def test_inject_obj_mesh_registers_asset_once() -> None:
    root = _root(_LIFTING_XML)
    cfg = {"shape": "obj_mesh", "size_preset": "medium", "mass_kg": 0.04, "mesh_filename": "fake.obj"}
    # First call may or may not register depending on asset availability; second
    # call must not duplicate any asset registered on the first call.
    inject_modeled_object(root, cfg)
    inject_modeled_object(root, cfg)
    asset_block = root.find("asset")
    if asset_block is None:
        pytest.skip("no asset block - canonicalization fell back to cube")
    names = [m.get("name") for m in asset_block.findall("mesh")]
    assert len(names) == len(set(names))


def test_inject_returns_false_without_opt_in() -> None:
    root = ET.fromstring("<mujoco><worldbody/></mujoco>")
    assert inject_modeled_object(root, {"shape": "cube"}) is False


def test_xml_supports_modeled_objects_from_root_handles_none() -> None:
    assert xml_supports_modeled_objects_from_root(None) is False
