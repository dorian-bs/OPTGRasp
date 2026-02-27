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

# Load Model
model = mujoco.MjModel.from_xml_path('assets/sensor_validation.xml')
data = mujoco.MjData(model)

# Load the Digital Twin Sensor for N1
print("Loading MATLAB Digital Twin...")
n1_sensor = ModeledDataSensor('data/sensor_N1_normal.mat')

# Data Storage
history_time = []
history_cmd_force = []    # What the motor is told to do
history_ideal_force = []  # What the MuJoCo physics actually feels
history_adc = []          # What the simulated N1 sensor outputs

last_log_time = 0.0
log_interval = 0.05  # 50ms (20Hz)
last_t = 0.0
MAX_TIME = 6


print("Launching Calibration Benchmark... Press ESC to close.")
with viewer.launch_passive(model, data) as v:
    
    # Position camera for a side profile view
    v.cam.azimuth = 90
    v.cam.elevation = -20
    v.cam.distance = 0.5
    v.cam.lookat[:] = [0.1, 0, 0.05]
    
    while v.is_running() and data.time < MAX_TIME:
        step_start = time.time()
        t = data.time
        
        # ==========================================
        # STATE MACHINE: The Force Ramp Profile
        # ==========================================
        
        if t < 1.0:
            # 1. Approach: Gentle forward force
            command = -0.5
            state = "Approach"
        elif t < 4.0:
            # 2. Ramp Up: Steadily increase force from 0.5N to 6.5N over 3 seconds
            command = -0.5 - (2.0 * (t - 1.0))
            state = "Ramping Up"
        elif t < 5.0:
            # 3. Hold: Keep max force
            command = -6.5
            state = "Holding"
        else:
            # 4. Release: Stop pushing
            command = 0.0
            state = "Release"

        # Apply command to the motor
        data.ctrl[0] = command
        mujoco.mj_step(model, data)
        
        # ==========================================
        # SENSOR READING & SIM2REAL CONVERSION
        # ==========================================
        # 1. Get Ideal Physics Force (from the touch sensor)
        sensor_id = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_SENSOR, "tactile_tip")
        adr = model.sensor_adr[sensor_id]
        ideal_force = data.sensordata[adr]
        
        # 2. Convert to Noisy ADC using your MATLAB data
        simulated_adc = n1_sensor.read(ideal_force)
        
        # ==========================================
        # LOGGING
        # ==========================================
        if t - last_log_time >= log_interval:
            last_log_time = t  # Reset the tracker

            history_time.append(t)
            history_cmd_force.append(abs(command)) # absolute value for plotting
            history_ideal_force.append(ideal_force)
            history_adc.append(simulated_adc)

        v.sync()
        time_until_next_step = model.opt.timestep - (time.time() - step_start)
        if time_until_next_step > 0:
            time.sleep(time_until_next_step)

# ==========================================
# GENERATE CALIBRATION GRAPH
# ==========================================
print("\nSimulation closed. Generating calibration graph...")

fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 8), sharex=True)

# Annotate phases
for ax in [ax1, ax2]:
    ax.axvspan(0, 1.0, color='gray', alpha=0.1, label='Approach')
    ax.axvspan(1.0, 4.0, color='red', alpha=0.1, label='Ramp Up')
    ax.axvspan(4.0, 5.0, color='orange', alpha=0.1, label='Hold')
    ax.axvspan(5.0, 6.0, color='green', alpha=0.1, label='Release')

# Top Plot: Forces (Newton)
ax1.plot(history_time, history_cmd_force, label='Commanded Motor Force (N)', color='black', linestyle=':')
ax1.plot(history_time, history_ideal_force, label='Measured Collision Force (N)', color='blue', linewidth=2)
ax1.set_title("Physics Layer: Commanded vs Actual Collision Force")
ax1.set_ylabel("Force (N)")
ax1.grid(True, alpha=0.3)
ax1.legend(loc='upper left')

# Bottom Plot: Sim2Real Sensor Output (ADC)
ax2.plot(history_time, history_adc, label='N1 Output (ADC)', color='purple', linewidth=2)
ax2.set_title("Sim2Real Layer: Digital Twin Sensor Output")
ax2.set_xlabel("Time (s)")
ax2.set_ylabel("Reading (ADC)")
ax2.grid(True, alpha=0.3)
ax2.legend(loc='upper left')

plt.tight_layout()
image_filename = "plots/sensor_validation_ramp.png"
plt.savefig(image_filename)
print(f"Saved graph to '{image_filename}'. Opening image...")
os.system(f"open {image_filename}")