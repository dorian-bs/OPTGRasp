import time
import numpy as np
import mujoco
from mujoco import viewer

from grasp_sim.utils.xml_generator import generate_active_xml
from grasp_sim.envs.pinch_env import PinchTaskEnv
from grasp_sim.utils.plot_utils import plot_benchmark_lift

# --- 1. CONFIGURATION ---
SHOW_VIEWER = True
VERBOSE = False  # Set to False to disable 20Hz terminal output
PLOT_SAVE_PATH = "../../plots/benchmark_lift_pure_position.png"

TEST_CONFIG = {
    "tactile_left_tip": "N1_normal",     
    "tactile_right_tip": "N1_normal",    
    "torque_left_j1": "ideal",    
    "torque_right_j1": "ideal"
}

# --- 2. INITIALIZATION ---
xml_string = generate_active_xml('../../assets/pincer/lifting_pincer.xml', list(TEST_CONFIG.keys()))
env = PinchTaskEnv(xml_string, TEST_CONFIG)

history_time, history_tactile_left, history_tactile_right = [], [], []
history_torque_left, history_torque_right = [], []

# --- 3. TRAJECTORY GENERATION ---
a, b = 0.25, 0.25  # Slightly stronger base pinch since there is no force feedback
z_down, z_up = -0.035, 0.10

keyframes = np.array([
    [0.0,   0.00,  0.0,  0.0,  0.0,  0.0],
    [1.0, z_down,  0.0,  0.0,  0.0,  0.0],
    [1.5, z_down,  0.0,  0.0,  0.0,  0.0],
    [2.5, z_down,   -a,   -b,    a,    b],  # Pinch
    [3.0, z_down,   -a,   -b,    a,    b],
    [4.5,   z_up,   -a,   -b,    a,    b],  # Lift
    [5.0,   z_up,   -a,   -b,    a,    b],
    [6.0, z_down,   -a,   -b,    a,    b],  # Lower
    [6.5, z_down,   -a,   -b,    a,    b],
    [7.0, z_down,  0.0,  0.0,  0.0,  0.0],  # Release
    [7.5, z_down,  0.0,  0.0,  0.0,  0.0],
    [8.5,   0.00,  0.0,  0.0,  0.0,  0.0],  # Home
])

tf_times = keyframes[:, 0]
tf_actions = keyframes[:, 1:]
MAX_SIMULATION_TIME = tf_times[-1]

# --- 4. SIMULATION LOGIC ---
def simulation_loop(viewer_obj=None):
    last_log_time = 0.0
    
    while env.data.time < MAX_SIMULATION_TIME:
        if viewer_obj and not viewer_obj.is_running():
            break
            
        step_start = time.time()
        t = env.data.time
        
        # --- A. PURE POSITION CONTROL ---
        smooth_action = [np.interp(t, tf_times, tf_actions[:, i]) for i in range(5)]
        
        # --- B. PHYSICS LOOP ---
        obs, fitness = env.step(action=smooth_action)
            
        # --- C. LOGGING (20 Hz) ---
        if t - last_log_time >= 0.05:
            last_log_time = t 
            
            if VERBOSE:
                print(f"Time: {t:>5.2f}s | L_Tip ADC: {float(obs.get('tactile_left_tip', 0)):>6.1f}")
            
            history_time.append(t) 
            history_tactile_left.append(float(obs.get("tactile_left_tip", 0)))
            history_tactile_right.append(float(obs.get("tactile_right_tip", 0)))
            
            if "torque_left_j1" in obs:
                history_torque_left.append(float(obs["torque_left_j1"][1]))
                history_torque_right.append(float(obs["torque_right_j1"][1]))

        # --- D. VIEWER SYNC ---
        if viewer_obj:
            viewer_obj.sync()
            time.sleep(max(0, env.model.opt.timestep - (time.time() - step_start)))

# --- 5. EXECUTION ---
if __name__ == "__main__":
    print(f"Launching Pure Position Benchmark. Duration: {MAX_SIMULATION_TIME}s")
    env.reset()
    
    if SHOW_VIEWER:
        with viewer.launch_passive(env.model, env.data) as v:
            v.cam.azimuth, v.cam.elevation, v.cam.distance = 90, -15, 0.8
            v.cam.lookat[:] = [0, 0, 0.1]
            simulation_loop(viewer_obj=v)
    else:
        simulation_loop(viewer_obj=None)

    print("\nGenerating benchmark graphs...")
    plot_benchmark_lift(
        history_time, history_tactile_left, history_tactile_right, 
        history_torque_left, history_torque_right, PLOT_SAVE_PATH
    )