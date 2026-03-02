import os
from opt_grasp.interactive.state import SharedState
from opt_grasp.interactive.physics import PhysicsThread
from opt_grasp.interactive.gui import UIManager
from opt_grasp.interactive.scenarios import default_scenario_for_xml
from opt_grasp.interactive.actuator_limits import infer_lift_target_bounds, infer_pid_gain_bounds
from opt_grasp.config.settings import ASSETS_DIR

XML_PROFILE_MAP = {
    "pincer/balanced_pincer.xml": "balanced_diagnostics_config.json",
}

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
    
    # Sort with preferred pincer models on top if present
    xmls.sort()
    preferred = [
        'pincer/hanging_reversed_pincer.xml',
        'pincer/balanced_pincer.xml',
        'pincer/lifting_pincer.xml',
    ]
    for candidate in reversed(preferred):
        if candidate in xmls:
            xmls.insert(0, xmls.pop(xmls.index(candidate)))
        
    return xmls if xmls else ["pincer/lifting_pincer.xml"]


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
    last_xml = SharedState.get_last_used_xml()
    if isinstance(last_xml, str) and last_xml in available_xmls:
        state.xml_file = last_xml
    else:
        state.xml_file = available_xmls[0]
    state.set_last_used_xml(state.xml_file)
    state.lift_target_min, state.lift_target_max = infer_lift_target_bounds(state.xml_file)
    pid_bounds = infer_pid_gain_bounds(state.xml_file)
    state.pid_kp_min, state.pid_kp_max = pid_bounds["kp"]
    state.pid_ki_min, state.pid_ki_max = pid_bounds["ki"]
    state.pid_kd_min, state.pid_kd_max = pid_bounds["kd"]
    state.scenario_id = default_scenario_for_xml(state.xml_file)

    # Optional XML-specific controller profile auto-load for reproducible test presets
    try:
        xml_profile = XML_PROFILE_MAP.get(state.xml_file)
        if xml_profile and xml_profile in SharedState.get_saved_configs():
            state.load_controller(xml_profile)
    except Exception:
        pass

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
