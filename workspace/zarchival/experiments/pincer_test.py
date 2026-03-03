import mujoco
from mujoco import viewer  # Using the OFFICIAL DeepMind viewer
import time
from pathlib import Path

# 1. Load the model
ROOT_DIR = Path(__file__).resolve().parents[2]
XML_PATH = ROOT_DIR / 'mymenagerie' / 'pincer' / 'pincer.xml'
if not XML_PATH.exists():
    raise FileNotFoundError(f"MuJoCo XML file not found: {XML_PATH}")

model = mujoco.MjModel.from_xml_path(str(XML_PATH))
data = mujoco.MjData(model)

# Helper function to read sensor data by name
def get_sensor_data(model, data, sensor_name):
    sensor_id = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_SENSOR, sensor_name)
    adr = model.sensor_adr[sensor_id]
    dim = model.sensor_dim[sensor_id]
    return data.sensordata[adr:adr+dim].copy()

print("Starting simulation... Grasping the cube!")

# 2. Launch the native passive viewer
with viewer.launch_passive(model, data) as viewer:
    
    # 3. Simulation Loop
    while viewer.is_running():
        step_start = time.time()

        # --- AUTOMATED TASK ---
        # Command the fingers to close inward to pinch the cube.
        # data.ctrl[0] = 0.32   # left_j1
        # data.ctrl[1] = 0.32   # left_j2
        # data.ctrl[2] = -0.32  # right_j1
        # data.ctrl[3] = -0.32  # right_j2

        # Step physics
        mujoco.mj_step(model, data)
        
        # --- SENSOR EXTRACTION ---
        if int(data.time * 1000) % 100 == 0: 
            touch_L = get_sensor_data(model, data, "tactile_left_tip")[0]
            touch_R = get_sensor_data(model, data, "tactile_right_tip")[0]
            torque_L1 = get_sensor_data(model, data, "torque_left_j1")[1] 
            
            print(f"Time: {data.time:.1f}s | "
                  f"Left Touch: {touch_L:.5f} N | "
                  f"Right Touch: {touch_R:.5f} N | "
                  f"Base Left Torque (Y): {torque_L1:.3f} Nm")

        # Sync the viewer with the physics state
        viewer.sync()

        # Timekeeping to match real-time
        time_until_next_step = model.opt.timestep - (time.time() - step_start)
        if time_until_next_step > 0:
            time.sleep(time_until_next_step)