import os
from opt_grasp.interactive.state import SharedState
from opt_grasp.interactive.physics import PhysicsThread
from opt_grasp.interactive.gui import UIManager
from opt_grasp.config.settings import ASSETS_DIR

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
    
    # Sort with main pincer on top if present
    xmls.sort()
    if 'pincer/lifting_pincer.xml' in xmls:
        xmls.insert(0, xmls.pop(xmls.index('pincer/lifting_pincer.xml')))
        
    return xmls if xmls else ["pincer/lifting_pincer.xml"]


def main():
    # 1. Initialize Thread-Safe State & Data
    state = SharedState()
    
    # Grab available MuJoCo files
    available_xmls = discover_xmls()
    state.xml_file = available_xmls[0]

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
