import os
from opt_grasp.interactive.state import SharedState
from opt_grasp.interactive.physics import PhysicsThread
from opt_grasp.interactive.gui import UIManager
from opt_grasp.interactive.scenarios import default_scenario_for_xml
from opt_grasp.config.settings import ASSETS_DIR

XML_PROFILE_MAP = {
    "pincer/balancer_pincer.xml": "balanced_diagnostics_config.json",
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
                xmls.append(rel_path)
    
    # Sort with preferred pincer models on top if present
    xmls.sort()
    preferred = [
        'pincer/balanced_pincer.xml',
        'pincer/initial_pincer.xml',
    ]
    for candidate in reversed(preferred):
        if candidate in xmls:
            xmls.insert(0, xmls.pop(xmls.index(candidate)))
        
    return xmls if xmls else ["pincer/initial_pincer.xml"]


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
    state.xml_file = available_xmls[0]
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
