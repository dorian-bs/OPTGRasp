"""Tests for SharedState grasped-object shape/size/mass/mesh fields.

Role in runtime architecture:
    Verify SharedState defaults populate, snapshot exposes the new fields, and
    object_config_from_state produces the dict consumed by inject_modeled_object.
Key collaborators:
    - ``robot_grasp.ui.runtime.shared.state``
    - ``robot_grasp.ui.runtime.shared.defaults``
Invariants and safety constraints:
    - Tests must not require DearPyGui.
"""

from __future__ import annotations

from robot_grasp.simulator.object_xml_library import OBJECT_SIZE_PRESETS

from robot_grasp.ui.runtime.shared import defaults as ui_defaults
from robot_grasp.ui.runtime.shared.state import SharedState


def _fresh_state() -> SharedState:
    return SharedState()


def test_defaults_populate() -> None:
    state = _fresh_state()
    assert state.grasped_object_shape == ui_defaults.DEFAULT_OBJECT_SHAPE
    # SharedState() applies persisted sensor preferences on construction, which
    # may override the bare module default. Verify the loaded value is a valid
    # canonical preset rather than equal to the module-level default constant.
    assert state.grasped_object_size_preset in OBJECT_SIZE_PRESETS
    assert float(state.grasped_object_mass_kg) == float(ui_defaults.DEFAULT_OBJECT_MASS_KG)
    assert state.grasped_object_mesh == ui_defaults.DEFAULT_OBJECT_MESH


def test_snapshot_includes_new_fields() -> None:
    state = _fresh_state()
    snap = state.snapshot()
    assert snap.grasped_object_shape == state.grasped_object_shape
    assert snap.grasped_object_size_preset == state.grasped_object_size_preset
    assert float(snap.grasped_object_mass_kg) == float(state.grasped_object_mass_kg)
    assert snap.grasped_object_mesh == state.grasped_object_mesh


def test_object_config_from_state_returns_canonical_dict() -> None:
    state = _fresh_state()
    state.grasped_object_shape = "sphere"
    state.grasped_object_size_preset = "small"
    state.grasped_object_mass_kg = 0.05
    cfg = ui_defaults.object_config_from_state(state)
    assert cfg["shape"] == "sphere"
    assert cfg["size_preset"] == "small"
    assert float(cfg["mass_kg"]) == 0.05
    assert "mesh_filename" in cfg


def test_unknown_shape_falls_back_via_canonical() -> None:
    state = _fresh_state()
    state.grasped_object_shape = "tetrahedron"
    cfg = ui_defaults.object_config_from_state(state)
    assert cfg["shape"] == ui_defaults.DEFAULT_OBJECT_SHAPE


def test_mass_clamps_via_canonical() -> None:
    state = _fresh_state()
    state.grasped_object_mass_kg = -5.0
    cfg = ui_defaults.object_config_from_state(state)
    assert float(cfg["mass_kg"]) == ui_defaults.OBJECT_MASS_MIN_KG
