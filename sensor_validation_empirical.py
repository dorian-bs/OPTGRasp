import os
import time
import numpy as np
import scipy.io as sio
import mujoco
from mujoco import viewer

import matplotlib
matplotlib.use('Agg') 
import matplotlib.pyplot as plt

from src.sensor_models import ModeledDataSensor

# --- 1. CONFIGURATION ---
SHOW_VIEWER = False  # Toggle to False to run headless (much faster execution)

XML_PATH = 'assets/sensor_validation.xml'
SENSOR = 'sensor_N1_normal'
SENSOR_DATA_FILE = f'data/{SENSOR}.mat'
PLOT_SAVE_PATH = f'plots/validation_empirical_{SENSOR}.png'

SAMPLE_RATE = 5.0  # Hz
TIME_STEP = 1.0 / SAMPLE_RATE
SENSOR_CHANNEL = 0

# Ensure output directory exists
os.makedirs(os.path.dirname(PLOT_SAVE_PATH), exist_ok=True)

# --- 2. DATA INITIALIZATION ---
print(f"Loading empirical data from {SENSOR_DATA_FILE}...")
mat_data = sio.loadmat(SENSOR_DATA_FILE)

# Extract empirical force and measurement arrays
real_forces = mat_data['forces'].flatten()
real_measurements = mat_data['measurements']

if real_measurements.ndim > 1:
    real_measurements = real_measurements[:, SENSOR_CHANNEL]
else:
    real_measurements = real_measurements.flatten()

num_samples = len(real_forces)
real_times = np.arange(0, num_samples) * TIME_STEP
max_simulation_time = real_times[-1]

# Initialize the Sim2Real digital twin model
modeled_sensor = ModeledDataSensor(SENSOR_DATA_FILE, channel_idx=SENSOR_CHANNEL, poly_degree=100, noise=False)

# --- 3. MUJOCO SETUP ---
model = mujoco.MjModel.from_xml_path(XML_PATH)
data = mujoco.MjData(model)

# Retrieve sensor memory address
sensor_id = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_SENSOR, "tactile_tip")
sensor_adr = model.sensor_adr[sensor_id]

# Data structures for simulation logging
log_times = []
log_target_forces = []
log_mujoco_forces = []
log_simulated_adc = []

# --- 4. SIMULATION LOOP ---
def simulation_step():
    """Executes a single physics step, calculates sensor logic, and logs data."""
    t = data.time
    
    # Interpolate target force from empirical dataset
    target_force = np.interp(t, real_times, real_forces)
    
    # Apply force command to the prismatic joint actuator
    data.ctrl[0] = target_force
    mujoco.mj_step(model, data)
    
    # Extract physical collision force and apply the sensor model
    ideal_mujoco_force = data.sensordata[sensor_adr]
    simulated_adc = modeled_sensor.read(ideal_mujoco_force)
    
    # Log simulation states
    log_times.append(t)
    log_target_forces.append(target_force)
    log_mujoco_forces.append(ideal_mujoco_force)
    log_simulated_adc.append(simulated_adc)

print(f"Starting empirical validation. Duration: {max_simulation_time:.1f}s | Viewer: {SHOW_VIEWER}")

if SHOW_VIEWER:
    with viewer.launch_passive(model, data) as v:
        # Configure viewer camera
        v.cam.azimuth = 90
        v.cam.elevation = -20
        v.cam.distance = 0.5
        v.cam.lookat[:] = [0.1, 0, 0.05]

        while v.is_running() and data.time < max_simulation_time:
            step_start = time.time()
            
            simulation_step()
            
            v.sync()
            
            # Maintain real-time execution speed for viewing
            time_until_next_step = model.opt.timestep - (time.time() - step_start)
            if time_until_next_step > 0:
                time.sleep(time_until_next_step)
else:
    # Headless execution: processes physics as fast as CPU allows
    while data.time < max_simulation_time:
        simulation_step()

# --- 5. VISUALIZATION ---
print("Simulation complete. Generating validation graphs...")

fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 8))

# Dynamic validation: Commanded vs. physical response
ax1.plot(real_times, real_forces, label='Empirical Target Force', color='black', linewidth=2, linestyle='--')
ax1.plot(log_times, log_mujoco_forces, label='MuJoCo Collision Force', color='blue', alpha=0.7)
ax1.set_title("Force Tracking: Empirical Target vs. Simulation")
ax1.set_ylabel("Force (N)")
ax1.legend()
ax1.grid(True, alpha=0.3)

# Sensor model validation: Real vs. simulated ADC
ax2.plot(real_times, real_measurements, label='Empirical Sensor Data', color='black', linewidth=2)
# Scatter plot used for simulation to highlight sampling distribution
ax2.scatter(log_times[::10], log_simulated_adc[::10], label='Simulated Sensor Output', color='red', s=5, alpha=0.5)
ax2.set_title("Sensor Output Validation: Empirical vs. Simulation")
ax2.set_xlabel("Time (s)")
ax2.set_ylabel("Reading (ADC)")
ax2.legend()
ax2.grid(True, alpha=0.3)

plt.tight_layout()
plt.savefig(PLOT_SAVE_PATH)
print(f"Graph saved to '{PLOT_SAVE_PATH}'.")
os.system(f"open {PLOT_SAVE_PATH}")