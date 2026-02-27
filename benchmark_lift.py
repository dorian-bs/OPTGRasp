import time
import os
import numpy as np
import mujoco
from mujoco import viewer

import matplotlib
matplotlib.use('Agg') 
import matplotlib.pyplot as plt

from src.xml_generator import generate_active_xml
from src.environment import PinchTaskEnv

TEST_CONFIG = {
    "tactile_left_tip": "N1_normal",     
    "tactile_right_tip": "N1_normal",    
    "torque_left_j1": "ideal",    
    "torque_right_j1": "ideal"
}

# Use the NEW xml file
xml_string = generate_active_xml('assets/pincer/lifting_pincer.xml', list(TEST_CONFIG.keys()))
env = PinchTaskEnv(xml_string, TEST_CONFIG)
env.reset()

# Data storage
history_time = []
history_tactile_left, history_tactile_right = [], []
history_torque_left, history_torque_right = [], []

last_log_time = 0.0
log_interval = 0.05  # 50ms (20Hz)
last_t = 0.0

print("Launching Benchmark... Press ESC to close.")
with viewer.launch_passive(env.model, env.data) as v:
    
    # Configure camera to look at the floor for a better view
    v.cam.azimuth = 90
    v.cam.elevation = -15
    v.cam.distance = 0.8
    v.cam.lookat[:] = [0, 0, 0.1]
    
    while v.is_running():
        step_start = time.time()
        t = env.data.time
        a = 0.25
        b = 0.25
        
        # ==========================================
        # THE STATE MACHINE COMMAND SEQUENCE
        # ==========================================
        # Action format: [Lift_Z, Left_j1, Left_j2, Right_j1, Right_j2]
        # Positive Left/Negative Right = Pinch inward
        # Negative Lift_Z = Move down
        
        if t < 1.0:
            # 1. Lower the open arm to the box
            action = [-0.035, 0.0, 0.0, 0.0, 0.0]
            status = "Lowering"
            
        elif t < 2.5:
            # 2. Pinch the box
            action = [-0.035, -a, -b, a, b]
            status = "Pinching"
            
        elif t < 4.5:
            # 3. Lift the box in the air!
            action = [0.1, -a, -b, a, b]
            status = "Lifting "
            
        elif t < 6.0:
            # 4. Put the box back down
            action = [-0.035, -a, -b, a, b]
            status = "Lowering"
            
        elif t < 7.0:
            # 5. Open the fingers (Release)
            action = [-0.035, 0.0, 0.0, 0.0, 0.0]
            status = "Released"
            
        else:
            # 6. Return to starting home position
            action = [0.0, 0.0, 0.0, 0.0, 0.0]
            status = "Home"
            
        obs, fitness = env.step(action=action)
            
        # ==========================================
        # LOGGING AND GRAPHING
        # ==========================================
        if t - last_log_time >= log_interval:
            last_log_time = t  # Reset the tracker
            
            print(f"Time: {t:>5.2f}s | State: [{status}] | Tactile Left: {float(obs.get('tactile_left_tip', 0)):>6.1f}")

            history_time.append(t) 
            history_tactile_left.append(float(obs.get("tactile_left_tip", 0)))
            history_tactile_right.append(float(obs.get("tactile_right_tip", 0)))
            
            if "torque_left_j1" in obs:
                history_torque_left.append(float(obs["torque_left_j1"][1]))
                history_torque_right.append(float(obs["torque_right_j1"][1]))

        v.sync()
        time_until_next_step = env.model.opt.timestep - (time.time() - step_start)
        if time_until_next_step > 0:
            time.sleep(time_until_next_step)

# ==========================================
# GENERATE PLOTS 
# ==========================================
print("\nSimulation closed. Generating benchmark graphs...")

fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 8), sharex=True)

# Annotate the different phases of the benchmark
for ax in [ax1, ax2]:
    ax.axvspan(0, 1.0, color='gray', alpha=0.1, label='Lower')
    ax.axvspan(1.0, 2.5, color='green', alpha=0.1, label='Pinch')
    ax.axvspan(2.5, 4.5, color='blue', alpha=0.1, label='Lift')
    ax.axvspan(4.5, 6.0, color='gray', alpha=0.1)
    ax.axvspan(6.0, 7.0, color='red', alpha=0.1, label='Release')

# Top Plot: Tactile
ax1.plot(history_time, history_tactile_left, label='Left Tip', color='blue')
ax1.plot(history_time, history_tactile_right, label='Right Tip', color='orange')
ax1.set_title("Tactile Sensor Response (ADC) During Pick & Place")
ax1.set_ylabel("Reading (ADC)")
ax1.grid(True, alpha=0.3)
ax1.legend(loc='upper right')

# Bottom Plot: Torques
ax2.plot(history_time, history_torque_left, label='Left Torque', color='green', linestyle='--')
ax2.plot(history_time, history_torque_right, label='Right Torque', color='red', linestyle='--')
ax2.set_title("Joint Torques (Nm) Over Time")
ax2.set_xlabel("Time (s)")
ax2.set_ylabel("Torque (Nm)")
ax2.grid(True, alpha=0.3)
ax2.legend(loc='upper right')

plt.tight_layout()
image_filename = "plot/benchmark_lift_results.png"
plt.savefig(image_filename)
print(f"Saved graph to '{image_filename}'. Opening image...")
os.system(f"open {image_filename}")