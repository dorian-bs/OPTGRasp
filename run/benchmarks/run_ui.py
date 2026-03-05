"""Interactive UI application entrypoint.

This module is the composition root for interactive runtime execution:
it discovers available XML assets, restores persisted state defaults,
starts the physics thread, and launches the dashboard UI.
"""

import os

from robot_grasp.ui.runtime.shared import SharedState
from robot_grasp.ui.runtime.physics import PhysicsThread
from robot_grasp.ui.dashboard import UIManager
from robot_grasp.benchmarks.scenarios import default_scenario_for_xml
from robot_grasp.control.inference.actuator_limits import infer_lift_target_bounds
from robot_grasp.core.paths import ASSETS_DIR


def discover_xmls() -> list[str]:
    """Discover user-selectable XML assets under the project assets directory."""

    xmls = []
    for root, _, files in os.walk(ASSETS_DIR):
        for filename in files:
            if not filename.endswith(".xml"):
                continue
            full_path = os.path.join(root, filename)
            rel_path = os.path.relpath(full_path, ASSETS_DIR)
            if rel_path.startswith("mujoco_menagerie/"):
                continue
            xmls.append(rel_path)
    xmls.sort()
    return xmls


def main() -> None:
    """Bootstrap and run the interactive UI + physics runtime pair."""

    state = SharedState()

    try:
        startup_profile = SharedState.get_last_used_profile() or "default_config"
        state.load_controller(startup_profile)
    except Exception:
        pass

    available_xmls = discover_xmls()
    if not available_xmls:
        raise RuntimeError(f"No XML files found under assets directory: {ASSETS_DIR}")

    last_xml = SharedState.get_last_used_xml()
    if isinstance(last_xml, str) and last_xml in available_xmls:
        state.xml_file = last_xml
    else:
        state.xml_file = available_xmls[0]

    state.set_last_used_xml(state.xml_file)
    state.lift_target_min, state.lift_target_max = infer_lift_target_bounds(state.xml_file)
    state.scenario_id = default_scenario_for_xml(state.xml_file)

    state.target_force = 0.0
    state.position_target = 0.0
    state.lift_target = 0.0
    state.scenario_id = "manual_hold"

    physics_worker = PhysicsThread(state)
    physics_worker.start()

    ui = UIManager(state, available_xmls)
    ui.build()
    ui.run()


__all__ = ["discover_xmls", "main"]


if __name__ == "__main__":
    main()
