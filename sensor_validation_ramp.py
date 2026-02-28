import os
import time
import numpy as np
import mujoco
from mujoco import viewer

import matplotlib
matplotlib.use('Agg') 
import matplotlib.pyplot as plt

from src.sensor_models import ModeledDataSensor

# --- 1. CONFIGURATION ---
SHOW_VIEWER = False  # Toggle to False to run headless (much faster execution)

XML_PATH = 'assets/sensor_validation.xml'
SENSOR = 'sensor_Q1_bent'
SENSOR_DATA_FILE = f'data/{SENSOR}.mat'
PLOT_SAVE_PATH = f'plots/validation_ramp_{SENSOR}.png'

MAX_SIMULATION_TIME = 6.0
LOG_INTERVAL = 0.05  # Sampling interval (50ms / 20Hz)
SENSOR_CHANNEL = 0

# Ensure output directory exists
os.makedirs(os.path.dirname(PLOT_SAVE_PATH), exist_ok=True)

# --- 2. DATA INITIALIZATION ---
print(f"Initializing Sim2Real digital twin from {SENSOR_DATA_FILE}...")
modeled_sensor = ModeledDataSensor(SENSOR_DATA_FILE, channel_idx=SENSOR_CHANNEL, poly_degree=100, noise=False)

# Data structures for simulation logging
history_time = []
history_cmd_force = []
history_ideal_force = []
history_adc = []

last_log_time = 0.0

# --- 3. MUJOCO SETUP ---
model = mujoco.MjModel.from_xml_path(XML_PATH)
data = mujoco.MjData(model)

# Retrieve sensor memory address
sensor_id = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_SENSOR, "tactile_tip")
sensor_adr = model.sensor_adr[sensor_id]

# --- 4. SIMULATION LOOP ---
def simulation_step():
    """Executes a single physics step, calculates sensor logic, and logs data."""
    global last_log_time
    t = data.time
    
    # State machine for predefined force ramp profile
    if t < 1.0:
        command = 0.5
    elif t < 4.0:
        command = 0.5 + (2.0 * (t - 1.0))
    elif t < 5.0:
        command = 6.5
    else:
        command = 0.0

    # Apply force command to the prismatic joint actuator
    data.ctrl[0] = command
    mujoco.mj_step(model, data)
    
    # Extract physical collision force and apply the sensor model
    ideal_force = data.sensordata[sensor_adr]
    simulated_adc = modeled_sensor.read(ideal_force)
    
    # Log simulation states at predefined intervals
    if t - last_log_time >= LOG_INTERVAL:
        last_log_time = t
        
        history_time.append(t)
        history_cmd_force.append(abs(command))
        history_ideal_force.append(ideal_force)
        history_adc.append(simulated_adc)

print(f"Starting ramp profile validation. Duration: {MAX_SIMULATION_TIME:.1f}s | Viewer: {SHOW_VIEWER}")

if SHOW_VIEWER:
    with viewer.launch_passive(model, data) as v:
        # Configure viewer camera
        v.cam.azimuth = 90
        v.cam.elevation = -20
        v.cam.distance = 0.5
        v.cam.lookat[:] = [0.1, 0, 0.05]
        
        while v.is_running() and data.time < MAX_SIMULATION_TIME:
            step_start = time.time()
            
            simulation_step()

            v.sync()
            
            # Maintain real-time execution speed for viewing
            time_until_next_step = model.opt.timestep - (time.time() - step_start)
            if time_until_next_step > 0:
                time.sleep(time_until_next_step)
else:
    # Headless execution: processes physics as fast as CPU allows
    while data.time < MAX_SIMULATION_TIME:
        simulation_step()

# --- 5. VISUALIZATION ---
print("Simulation complete. Generating validation graphs...")

fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 8), sharex=True)

# Annotate force profile phases
for ax in [ax1, ax2]:
    ax.axvspan(0, 1.0, color='gray', alpha=0.1, label='Approach')
    ax.axvspan(1.0, 4.0, color='red', alpha=0.1, label='Ramp Up')
    ax.axvspan(4.0, 5.0, color='orange', alpha=0.1, label='Hold')
    ax.axvspan(5.0, 6.0, color='green', alpha=0.1, label='Release')

# Dynamic validation: Commanded vs. physical response
ax1.plot(history_time, history_cmd_force, label='Commanded Force (N)', color='black', linestyle=':')
ax1.plot(history_time, history_ideal_force, label='Measured Collision Force (N)', color='blue', linewidth=2)
ax1.set_title("Force Tracking: Commanded vs. Actual Collision")
ax1.set_ylabel("Force (N)")
ax1.grid(True, alpha=0.3)
ax1.legend(loc='upper left')

# Sensor model validation: Simulated ADC response
ax2.plot(history_time, history_adc, label='Simulated Output (ADC)', color='purple', linewidth=2)
ax2.set_title("Sensor Model Response to Dynamic Load")
ax2.set_xlabel("Time (s)")
ax2.set_ylabel("Reading (ADC)")
ax2.grid(True, alpha=0.3)
ax2.legend(loc='upper left')

plt.tight_layout()
plt.savefig(PLOT_SAVE_PATH)
print(f"Graph saved to '{PLOT_SAVE_PATH}'.")
os.system(f"open {PLOT_SAVE_PATH}")