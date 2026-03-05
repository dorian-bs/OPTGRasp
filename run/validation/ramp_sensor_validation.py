import os
import time
import numpy as np
import mujoco
from mujoco import viewer

from robot_grasp.config.settings import ROOT_DIR, ASSETS_DIR, DATA_DIR, CONFIG_DIR, PLOTS_DIR

from robot_grasp.sensors.models import ModeledDataSensor
from robot_grasp.validation.plotting.sensor_validation import plot_ramp_validation

# --- 1. CONFIGURATION ---
SHOW_VIEWER = False
XML_PATH = ASSETS_DIR / 'validation/sensor_validation.xml'
SENSOR = 'sensor_N1_normal'
SENSOR_DATA_FILE = f'{DATA_DIR}/sensor_data/{SENSOR}.mat'
PLOT_SAVE_PATH = f'{PLOTS_DIR}/validations/ramp_validation_{SENSOR}.png'

if not XML_PATH.exists():
    raise FileNotFoundError(f"MuJoCo XML file not found: {XML_PATH}")

MAX_SIMULATION_TIME = 6.0
LOG_INTERVAL = 0.05  # Sampling interval (50ms / 20Hz)
SENSOR_CHANNEL = 0

# --- 2. DATA INITIALIZATION ---
print(f"Initializing Sim2Real digital twin from {SENSOR_DATA_FILE}...")
modeled_sensor = ModeledDataSensor(SENSOR_DATA_FILE, channel_idx=SENSOR_CHANNEL, method='isotonic', clean_data=True)

# --- 3. MUJOCO SETUP ---
model = mujoco.MjModel.from_xml_path(str(XML_PATH))
data = mujoco.MjData(model)
sensor_adr = model.sensor_adr[mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_SENSOR, "tactile_tip")]

history_time, history_cmd_force, history_ideal_force, history_adc = [], [], [], []
last_log_time = 0.0

def simulation_step():
    global last_log_time
    t = data.time
    
    # State machine for predefined force ramp profile
    if t < 1.0: command = 0.5
    elif t < 4.0: command = 0.5 + (2.0 * (t - 1.0))
    elif t < 5.0: command = 6.5
    else: command = 0.0

    data.ctrl[0] = command
    mujoco.mj_step(model, data)
    
    ideal_force = data.sensordata[sensor_adr]
    simulated_adc = modeled_sensor.read(ideal_force)
    
    if t - last_log_time >= LOG_INTERVAL:
        last_log_time = t
        history_time.append(t)
        history_cmd_force.append(abs(command))
        history_ideal_force.append(ideal_force)
        history_adc.append(simulated_adc)

# --- 4. SIMULATION LOOP ---
print(f"Starting ramp profile validation. Duration: {MAX_SIMULATION_TIME:.1f}s | Viewer: {SHOW_VIEWER}")

if SHOW_VIEWER:
    with viewer.launch_passive(model, data) as v:
        v.cam.azimuth, v.cam.elevation, v.cam.distance = 90, -20, 0.5
        v.cam.lookat[:] = [0.1, 0, 0.05]
        while v.is_running() and data.time < MAX_SIMULATION_TIME:
            step_start = time.time()
            simulation_step()
            v.sync()
            time.sleep(max(0, model.opt.timestep - (time.time() - step_start)))
else:
    while data.time < MAX_SIMULATION_TIME:
        simulation_step()

# --- 5. VISUALIZATION ---
print("Simulation complete. Generating validation graphs...")
plot_ramp_validation(history_time, history_cmd_force, history_ideal_force, history_adc, PLOT_SAVE_PATH)