import mujoco
import mujoco.viewer
import time

# Load the model
# model = mujoco.MjModel.from_xml_path("mujoco_menagerie/shadow_hand/scene_left.xml")
model = mujoco.MjModel.from_xml_path("mymenagerie/pincer/pincer.xml")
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