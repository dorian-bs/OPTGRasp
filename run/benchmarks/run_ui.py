import os
from robot_grasp.ui.runtime.shared_state import SharedState
from robot_grasp.ui.runtime.physics_thread import PhysicsThread
from robot_grasp.ui.ui_manager import UIManager
from robot_grasp.config.scenarios import default_scenario_for_xml
from robot_grasp.control.actuator_limits import infer_lift_target_bounds
from robot_grasp.config.settings import ASSETS_DIR


def discover_xmls():
    """
    Searches the assets directory for all .xml environment files.
    Returns them as relative paths to ASSETS_DIR for drop-down viewing.
    """
    xmls = []
    for root, dirs, files in os.walk(ASSETS_DIR):
        for f in files:
            if f.endswith(".xml"):
                full_path = os.path.join(root, f)
                rel_path = os.path.relpath(full_path, ASSETS_DIR)
                if rel_path.startswith("mujoco_menagerie/"):
                    continue
                xmls.append(rel_path)

    # Keep a deterministic order for stable UI selection.
    xmls.sort()
    return xmls


def main():
    # 1. Initialize Thread-Safe State & Data
    state = SharedState()

    # Load last used profile on startup, fallback to default profile
    try:
        startup_profile = SharedState.get_last_used_profile() or "default_config"
        state.load_controller(startup_profile)
    except Exception:
        pass

    # Grab available MuJoCo files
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

    # Startup behavior for each new UI session:
    # keep loaded PID/MPC parameters, but always begin from neutral command state.
    state.target_force = 0.0
    state.position_target = 0.0
    state.lift_target = 0.0
    state.scenario_id = "manual_hold"

    # 2. Setup Background Physics Loop using the shared State Object.
    # It will read GUI parameter inputs on real-time offsets and return arrays.
    physics_worker = PhysicsThread(state)
    physics_worker.start()

    # 3. Setup the UI on the Main Thread.
    # Must wait for physics to establish the first baseline texture, but
    # we initialize standard layouts and bind parameter callbacks heavily
    # integrated via DPG's engine.
    ui = UIManager(state, available_xmls)
    # The layout calls 'setup_dearpygui' etc
    ui.build()

    # Renders forever fetching out state.plot_data and state.frame_buffer
    ui.run()


if __name__ == "__main__":
    main()
