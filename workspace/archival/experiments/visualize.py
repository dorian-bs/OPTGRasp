import time
import os
import numpy as np
import mujoco
from mujoco import viewer

# --- FIX FOR MACOS GUI CRASH ---
import matplotlib
matplotlib.use('Agg')  # Must be called BEFORE importing pyplot
import matplotlib.pyplot as plt
# -------------------------------

from src.xml_generator import generate_active_xml
from src.environment import PinchTaskEnv

MANUAL_CONTROL = False  

TEST_CONFIG = {
    "tactile_left_tip": "N1",     
    "tactile_right_tip": "N1",    
    "torque_left_j1": "ideal",    
    "torque_right_j1": "ideal"
}

xml_string = generate_active_xml('assets/pincer/hanging_reversed_pincer.xml', list(TEST_CONFIG.keys()))
env = PinchTaskEnv(xml_string, TEST_CONFIG)
env.reset()

# ==========================================
# DATA STORAGE FOR POST-SIMULATION GRAPHING
# ==========================================
history_time = []
history_tactile_left = []
history_tactile_right = []
history_torque_left = []   # We'll store the Y-axis (pitch) torque
history_torque_right = []  # We'll store the Y-axis (pitch) torque

print("Launching Viewer... Press ESC to close.")
with viewer.launch_passive(env.model, env.data) as v:
    while v.is_running() and data.time < MAX_TIME:
        step_start = time.time()
        
        # 1. Execute the action
        if MANUAL_CONTROL:
            obs, fitness = env.step(action=None)
        else:
            action = [0.32, 0.32, -0.32, -0.32]
            obs, fitness = env.step(action=action)
            
        # 2. Print terminal output & Record data (10Hz)
        if int(env.data.time * 1000) % 100 == 0:
            # --- Terminal Output ---
            terminal_output = f"Time: {env.data.time:>5.2f}s || "
            for s_name, s_val in obs.items():
                if isinstance(s_val, np.ndarray):
                    val_str = f"[{s_val[0]:>5.2f}, {s_val[1]:>5.2f}, {s_val[2]:>5.2f}] Nm"
                else:
                    val_str = f"{float(s_val):>7.2f} ADC"
                terminal_output += f"{s_name}: {val_str} | "
            print(terminal_output)
            
            # --- Data Recording ---
            history_time.append(env.data.time)
            
            # Extract tactiles (scalars)
            if "tactile_left_tip" in obs:
                history_tactile_left.append(float(obs["tactile_left_tip"]))
            if "tactile_right_tip" in obs:
                history_tactile_right.append(float(obs["tactile_right_tip"]))
                
            # Extract torques (taking index 1, which is rotation around the Y hinge axis)
            if "torque_left_j1" in obs:
                history_torque_left.append(float(obs["torque_left_j1"][1]))
            if "torque_right_j1" in obs:
                history_torque_right.append(float(obs["torque_right_j1"][1]))

        # 3. Sync the viewer
        v.sync()
        
        time_until_next_step = env.model.opt.timestep - (time.time() - step_start)
        if time_until_next_step > 0:
            time.sleep(time_until_next_step)

# ==========================================
# GENERATE PLOTS AFTER VIEWER CLOSES
# ==========================================
print("\nSimulation closed. Generating graphs...")

# We use subplots to separate ADC (Tactile) from Nm (Torque)
fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 8), sharex=True)

# --- Top Plot: Tactile Sensors (ADC) ---
if history_tactile_left:
    ax1.plot(history_time, history_tactile_left, label='Left Tip (N1)', color='blue', linewidth=2)
if history_tactile_right:
    ax1.plot(history_time, history_tactile_right, label='Right Tip (N1)', color='orange', linewidth=2)

ax1.set_title("Sim2Real Tactile Sensor Output")
ax1.set_ylabel("Sensor Reading (ADC)")
ax1.grid(True, alpha=0.3)
ax1.legend()

# --- Bottom Plot: Joint Torques (Nm) ---
if history_torque_left:
    ax2.plot(history_time, history_torque_left, label='Left Joint 1 Torque', color='green', linestyle='--')
if history_torque_right:
    ax2.plot(history_time, history_torque_right, label='Right Joint 1 Torque', color='red', linestyle='--')

ax2.set_title("Ideal Joint Torques (Y-Axis)")
ax2.set_xlabel("Time (s)")
ax2.set_ylabel("Torque (Nm)")
ax2.grid(True, alpha=0.3)
ax2.legend()

plt.tight_layout()

# Save the plot silently to disk
image_filename = "plots/simulation_results.png"
plt.savefig(image_filename)
print(f"Saved graph to '{image_filename}'.")

# Use macOS native 'open' command to pop up the image automatically
os.system(f"open {image_filename}")