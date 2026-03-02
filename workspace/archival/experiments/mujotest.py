import mujoco
import mujoco.viewer
import time
from pathlib import Path

# Load the model
# model = mujoco.MjModel.from_xml_path("mujoco_menagerie/shadow_hand/scene_left.xml")
ROOT_DIR = Path(__file__).resolve().parents[2]
XML_PATH = ROOT_DIR / 'mymenagerie' / 'pincer' / 'pincer.xml'
if not XML_PATH.exists():
    raise FileNotFoundError(f"MuJoCo XML file not found: {XML_PATH}")

model = mujoco.MjModel.from_xml_path(str(XML_PATH))
data = mujoco.MjData(model)

# Launch the viewer and simulate
with mujoco.viewer.launch_passive(model, data) as viewer:
    while viewer.is_running():
        step_start = time.time()
        
        # Step the physics
        mujoco.mj_step(model, data)
        
        # Sync the viewer
        viewer.sync()
        
        # Maintain real-time speed
        time_until_next_step = model.opt.timestep - (time.time() - step_start)
        if time_until_next_step > 0:
            time.sleep(time_until_next_step)