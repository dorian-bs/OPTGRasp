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

# # ==========================================
# # 1. SETUP AND LOAD MATLAB DATA
# # ==========================================
# # Target the specific 'normal' force experiment for N1

# MAT_FILE = 'data/sensor_N1_normal.mat' 
# print(f"Loading empirical data from {MAT_FILE}...")

# mat_data = sio.loadmat(MAT_FILE)

# # Extract the exact data without the arange hack!
# real_forces = mat_data['forces'].flatten()
# real_measurements = mat_data['measurements']
# real_times = mat_data['times'].flatten()  # Now it works perfectly!

# if real_measurements.ndim > 1:
#     real_measurements = real_measurements[:, 0]
# else:
#     real_measurements = real_measurements.flatten()

# # Ensure time starts at 0
# real_times = real_times - real_times[0]
# MAX_TIME = real_times[-1]

# # Initialize our Sim2Real Sensor model using the same file
# sim2real_sensor = ModeledDataSensor(MAT_FILE, channel_idx=0)

# ==========================================
# 1. SETUP AND LOAD MATLAB DATA
# ==========================================
MAT_FILE = 'data/sensor_N1.mat'
print(f"Loading empirical data from {MAT_FILE}...")

mat_data = sio.loadmat(MAT_FILE)

# Extract forces and measurements (These DO exist)
real_forces = mat_data['forces'].flatten()
real_measurements = mat_data['measurements']

if real_measurements.ndim > 1:
    real_measurements = real_measurements[:, 0]
else:
    real_measurements = real_measurements.flatten()

sample_rate = 20.0  # Hz
time_step = 1.0 / sample_rate
num_samples = len(real_forces)

# Generate an artificial time array: [0.00, 0.02, 0.04, ... ]
real_times = np.arange(0, num_samples) * time_step
MAX_TIME = real_times[-1]

# Initialize our Sim2Real Sensor model using the same file
sim2real_sensor = ModeledDataSensor(MAT_FILE, channel_idx=0)

# ==========================================
# 2. SETUP MUJOCO
# ==========================================
xml_path = 'assets/sensor_validation.xml'
model = mujoco.MjModel.from_xml_path(xml_path)
data = mujoco.MjData(model)

# Find the sensor ID to extract data later
sensor_id = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_SENSOR, "tactile_tip")
sensor_adr = model.sensor_adr[sensor_id]

# Data storage for plotting
log_times = []
log_target_forces = []
log_mujoco_forces = []
log_simulated_adc = []

print(f"Starting Validation. Simulation will run for {MAX_TIME:.1f} seconds.")

# ==========================================
# 3. RUN THE SIMULATION
# ==========================================
with viewer.launch_passive(model, data) as v:
    # Set camera to look at the contact point
    v.cam.azimuth = 90
    v.cam.elevation = -20
    v.cam.distance = 0.5
    v.cam.lookat[:] = [0.1, 0, 0.05]

    while v.is_running() and data.time < MAX_TIME:
        step_start = time.time()
        t = data.time
        
        # --- THE MAGIC TRICK ---
        # Interpolate the MATLAB force curve to find out exactly how hard 
        # we should be pushing at this specific millisecond.
        target_force = np.interp(t, real_times, real_forces)
        
        # Command the motor to push the finger with this exact force
        data.ctrl[0] = -target_force
        
        # Step physics
        mujoco.mj_step(model, data)
        
        # --- SENSOR EXTRACTION ---
        # 1. Get the pure physics contact force (should match target_force closely)
        ideal_mujoco_force = data.sensordata[sensor_adr]
        
        # 2. Pass it through our transfer function to get the Simulated ADC
        simulated_adc = sim2real_sensor.read(ideal_mujoco_force)
        
        # Log data (at full physics resolution for the best graph)
        log_times.append(t)
        log_target_forces.append(target_force)
        log_mujoco_forces.append(ideal_mujoco_force)
        log_simulated_adc.append(simulated_adc)
        
        v.sync()
        time_until_next_step = model.opt.timestep - (time.time() - step_start)
        if time_until_next_step > 0:
            time.sleep(time_until_next_step)

print("Simulation finished! Generating validation graphs...")

# ==========================================
# 4. GENERATE VALIDATION GRAPHS
# ==========================================
fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 8))

# --- Plot 1: Physics Validation ---
# Proves that MuJoCo successfully recreated the real-world physical interaction
ax1.plot(real_times, real_forces, label='MATLAB Target Force', color='black', linewidth=2, linestyle='--')
ax1.plot(log_times, log_mujoco_forces, label='MuJoCo Sensed Force', color='blue', alpha=0.7)
ax1.set_title("Force: Model vs Simulation")
ax1.set_ylabel("Force (N)")
ax1.legend()
ax1.grid(True, alpha=0.3)

# --- Plot 2: Sensor Model Validation ---
# Proves that your transfer function accurately mimics the real prototype
ax2.plot(real_times, real_measurements, label='Real Prototype (MATLAB)', color='black', linewidth=2)
ax2.scatter(log_times[::10], log_simulated_adc[::10], label='Simulated Sensor (MuJoCo)', color='red', s=5, alpha=0.5)
ax2.set_title("Sensor ouput ADC: Model vs Simulation")
ax2.set_xlabel("Time (s)")
ax2.set_ylabel("Reading (ADC)")
ax2.legend()
ax2.grid(True, alpha=0.3)

plt.tight_layout()
image_filename = "plots/sensor_validation_results.png"
plt.savefig(image_filename)
print(f"Saved graph to '{image_filename}'. Opening image...")
os.system(f"open {image_filename}")