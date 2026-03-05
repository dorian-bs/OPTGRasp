import os
import time
import numpy as np
import scipy.io as sio
import mujoco
from mujoco import viewer

from robot_grasp.config.settings import ROOT_DIR, ASSETS_DIR, DATA_DIR, CONFIG_DIR, PLOTS_DIR

from robot_grasp.sensors.models import ModeledDataSensor
from robot_grasp.validation.plotting.sensor_validation import plot_empirical_validation

# --- 1. CONFIGURATION ---
SHOW_VIEWER = False  # Toggle to False to run headless (much faster execution)

XML_PATH = ASSETS_DIR / 'validation/sensor_validation.xml'
SENSOR = 'sensor_N1_normal'
SENSOR_DATA_FILE = f'{DATA_DIR}/sensor_data/{SENSOR}.mat'
PLOT_SAVE_PATH = f'{PLOTS_DIR}/validations/empirical_validation_{SENSOR}.png'

if not XML_PATH.exists():
    raise FileNotFoundError(f"MuJoCo XML file not found: {XML_PATH}")

SAMPLE_RATE = 5.0  # Hz
TIME_STEP = 1.0 / SAMPLE_RATE
SENSOR_CHANNEL = 0

# --- 2. DATA INITIALIZATION ---
print(f"Loading empirical data from {SENSOR_DATA_FILE}...")
mat_data = sio.loadmat(SENSOR_DATA_FILE)

real_forces = mat_data['forces'].flatten()
real_measurements = mat_data['measurements']
if real_measurements.ndim > 1:
    real_measurements = real_measurements[:, SENSOR_CHANNEL]
else:
    real_measurements = real_measurements.flatten()

num_samples = len(real_forces)
real_times = np.arange(0, num_samples) * TIME_STEP
max_simulation_time = real_times[-1]

modeled_sensor = ModeledDataSensor(SENSOR_DATA_FILE, channel_idx=SENSOR_CHANNEL, method='isotonic', clean_data=True)

# --- 3. MUJOCO SETUP ---
model = mujoco.MjModel.from_xml_path(str(XML_PATH))
data = mujoco.MjData(model)
sensor_adr = model.sensor_adr[mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_SENSOR, "tactile_tip")]

log_times, log_target_forces, log_mujoco_forces, log_simulated_adc = [], [], [], []

def simulation_step():
    t = data.time
    target_force = np.interp(t, real_times, real_forces)
    
    data.ctrl[0] = target_force
    mujoco.mj_step(model, data)
    
    ideal_mujoco_force = data.sensordata[sensor_adr]
    simulated_adc = modeled_sensor.read(ideal_mujoco_force)
    
    log_times.append(t)
    log_target_forces.append(target_force)
    log_mujoco_forces.append(ideal_mujoco_force)
    log_simulated_adc.append(simulated_adc)

# --- 4. SIMULATION LOOP ---
print(f"Starting empirical validation. Duration: {max_simulation_time:.1f}s | Viewer: {SHOW_VIEWER}")

if SHOW_VIEWER:
    with viewer.launch_passive(model, data) as v:
        v.cam.azimuth, v.cam.elevation, v.cam.distance = 90, -20, 0.5
        v.cam.lookat[:] = [0.1, 0, 0.05]
        while v.is_running() and data.time < max_simulation_time:
            step_start = time.time()
            simulation_step()
            v.sync()
            time.sleep(max(0, model.opt.timestep - (time.time() - step_start)))
else:
    while data.time < max_simulation_time:
        simulation_step()

# --- 5. VISUALIZATION ---
print("Simulation complete. Generating validation graphs...")
plot_empirical_validation(real_times, real_forces, log_times, log_mujoco_forces, 
                          real_measurements, log_simulated_adc, PLOT_SAVE_PATH)