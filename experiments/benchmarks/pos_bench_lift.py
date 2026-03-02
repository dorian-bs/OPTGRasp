import time
import numpy as np
import mujoco
from mujoco import viewer

from opt_grasp.config.settings import ROOT_DIR, ASSETS_DIR, DATA_DIR, CONFIG_DIR, PLOTS_DIR

from opt_grasp.utils.xml_generator import generate_active_xml
from opt_grasp.envs.pinch_env import PinchTaskEnv
from opt_grasp.utils.plot_utils import plot_benchmark_lift
from opt_grasp.utils.sim_runner import TaskRunner

# --- 1. CONFIGURATION ---
SHOW_VIEWER = True
VERBOSE = False  # Set to False to disable 20Hz terminal output
PLOT_SAVE_PATH = f"{PLOTS_DIR}/benchmarks/pos_states_bench_lift.png"

TEST_CONFIG = {
    "tactile_left_tip": "N1_normal",     
    "tactile_right_tip": "N1_normal",    
    "torque_left_j1": "ideal",    
    "torque_right_j1": "ideal"
}

# --- 2. INITIALIZATION ---
xml_string = generate_active_xml(f'{ASSETS_DIR}/pincer/lifting_pincer.xml', list(TEST_CONFIG.keys()))
env = PinchTaskEnv(xml_string, TEST_CONFIG)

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
runner = TaskRunner(
    env=env,
    tf_times=tf_times,
    tf_actions=tf_actions,
    control_mapping={},
    control_window=(0.0, 0.0) # Pure position, no force control window
)

# --- 5. EXECUTION ---
if __name__ == "__main__":
    print(f"Launching Pure Position Benchmark. Duration: {MAX_SIMULATION_TIME}s")
    
    if SHOW_VIEWER:
        with viewer.launch_passive(env.model, env.data) as v:
            v.cam.azimuth, v.cam.elevation, v.cam.distance = 90, -15, 0.8
            v.cam.lookat[:] = [0, 0, 0.1]
            log_data = runner.run(controllers={}, logging_enabled=True, viewer_obj=v)
    else:
        log_data = runner.run(controllers={}, logging_enabled=True, viewer_obj=None)

    print("\nGenerating benchmark graphs...")
    plot_benchmark_lift(
        log_data["time"], log_data["t_left"], log_data["t_right"], 
        log_data["trq_l"], log_data["trq_r"], PLOT_SAVE_PATH
    )