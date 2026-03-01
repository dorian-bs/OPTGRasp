import time
import numpy as np
import mujoco
from mujoco import viewer

from grasp_sim.utils.xml_generator import generate_active_xml
from grasp_sim.envs.pinch_env import PinchTaskEnv
from grasp_sim.control.controllers import PIDController, RobustGraspMPC, tune_pid
from grasp_sim.utils.plot_utils import plot_benchmark_lift, plot_pid_components

# --- 1. CONFIGURATION ---
SHOW_VIEWER = True
PID = True
PLOT_SAVE_PATH = "../../plots/benchmark_lift_results.png"
PID_PLOT_SAVE_PATH = "../../plots/benchmark_lift_pid_internals.png"
CACHE_FILE = "pid_cache.json"


CONTROL_RATE = 50.0  # Hz
CONTROL_DT = 1.0 / CONTROL_RATE

TEST_CONFIG = {
    "tactile_left_tip": "N1_normal",
    "tactile_right_tip": "N1_normal",
    "torque_left_j1": "ideal",
    "torque_right_j1": "ideal"
}

FORCE_CONTROL_MAPPING = {
    "tactile_left_tip":  {"target_force": 1.5, "joints": [1, 2], "direction": 1.0},
    "tactile_right_tip": {"target_force": 1.5, "joints": [3, 4], "direction": -1.0}
}

# --- 2. TRAJECTORY GENERATION ---
a, b = 0.20, 0.20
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

# Initialize Environment globally to avoid reloading XML every trial
xml_string = generate_active_xml('../../assets/pincer/lifting_pincer.xml', list(TEST_CONFIG.keys()))
env = PinchTaskEnv(xml_string, TEST_CONFIG)

# --- 3. CORE SIMULATION FUNCTION ---
def run_simulation(gains, logging_enabled=False, viewer_obj=None):
    env.reset()
    obs = env._get_observations()
    
    # Initialize Controllers with specific gains
    pid_controllers = {}
    for sensor_name, config in FORCE_CONTROL_MAPPING.items():
        if sensor_name in TEST_CONFIG:

            if PID:
                pid_controllers[sensor_name] = PIDController(
                    kp=gains[sensor_name]["kp"], 
                    ki=gains[sensor_name]["ki"], 
                    kd=gains[sensor_name]["kd"], 
                    setpoint=config["target_force"],
                    output_limit=0.5, max_velocity=2.0
                )
            else:
                pid_controllers[sensor_name] = RobustGraspMPC(
                    block_mass=0.01,          
                    friction_coeff=1.0,       
                    dt=CONTROL_DT,
                    horizon=10,                # How many steps ahead to look
                )

    # Data Tracking
    last_log_time, last_control_time = 0.0, -CONTROL_DT
    final_action = np.zeros(5)
    
    # Logging Lists
    log_data = {"time": [], "t_left": [], "t_right": [], "trq_l": [], "trq_r": [],
                "pid_p": [], "pid_i": [], "pid_d": [], "pid_total": [], "pid_error": []}
    
    # Optimizer Metric
    total_squared_error, error_samples = 0.0, 0

    while env.data.time < MAX_SIMULATION_TIME:
        if viewer_obj and not viewer_obj.is_running(): break
        step_start = time.time()
        t = env.data.time
        
        # --- A. CONTROL LOOP (50 Hz) ---
        if t - last_control_time >= CONTROL_DT:
            dt = t - last_control_time
            last_control_time = t
            base_action = [np.interp(t, tf_times, tf_actions[:, i]) for i in range(5)]
            final_action = np.array(base_action, dtype=np.float64)
            
            if 2.0 < t < 6.5:
                for sensor_name, pid in pid_controllers.items():
                    if sensor_name in obs:
                        current_adc = float(obs[sensor_name])
                        current_force = env.sensor_processors[sensor_name].infer_force(current_adc)
                        
                        mapping = FORCE_CONTROL_MAPPING[sensor_name]
                        pid_adjustment = pid.update(current_force, dt)
                        
                        for joint_idx in mapping["joints"]:
                            final_action[joint_idx] += (pid_adjustment * mapping["direction"])

                        # Accumulate tracking error for the Optimizer
                        total_squared_error += (current_force - mapping["target_force"])**2
                        error_samples += 1

        # --- B. PHYSICS LOOP (500 Hz) ---
        obs, _ = env.step(action=final_action)
            
        # --- C. LOGGING ---
        if logging_enabled and (t - last_log_time >= 0.05):
            last_log_time = t 
            
            log_data["time"].append(t) 
            log_data["t_left"].append(float(obs.get("tactile_left_tip", 0)))
            log_data["t_right"].append(float(obs.get("tactile_right_tip", 0)))
            
            if "torque_left_j1" in obs:
                log_data["trq_l"].append(float(obs["torque_left_j1"][1]))
                log_data["trq_r"].append(float(obs["torque_right_j1"][1]))

            left_pid = pid_controllers.get("tactile_left_tip")
            if left_pid:
                log_data["pid_p"].append(left_pid.last_p)
                log_data["pid_i"].append(left_pid.last_i)
                log_data["pid_d"].append(left_pid.last_d)
                log_data["pid_total"].append(left_pid.last_output)
                log_data["pid_error"].append(left_pid.last_error)

        # --- D. VIEWER SYNC ---
        if viewer_obj:
            viewer_obj.sync()
            time.sleep(max(0, env.model.opt.timestep - (time.time() - step_start)))

    # Return MSE for tuning, or complete logs for plotting
    mse = total_squared_error / max(1, error_samples)
    return mse if not logging_enabled else log_data

# --- 4. EXECUTION ---
if __name__ == "__main__":
    
    active_sensors = [s for s in FORCE_CONTROL_MAPPING.keys() if s in TEST_CONFIG]
    
    # We define a simple callback for the optimizer returning the MSE
    def evaluate_gains(gains):
        return run_simulation(gains, logging_enabled=False)

    gains_to_use = tune_pid(
        eval_callback=evaluate_gains,
        config_key=TEST_CONFIG,
        active_sensors=active_sensors,
        cache_file=CACHE_FILE,
        n_trials=30
    )
        
    print(f"\nLaunching Final Simulation. Duration: {MAX_SIMULATION_TIME}s")
    
    # Run the final simulation
    log_data = None
    if SHOW_VIEWER:
        with viewer.launch_passive(env.model, env.data) as v:
            v.cam.azimuth, v.cam.elevation, v.cam.distance = 90, -15, 0.8
            v.cam.lookat[:] = [0, 0, 0.1]
            log_data = run_simulation(gains_to_use, logging_enabled=True, viewer_obj=v)
    else:
        log_data = run_simulation(gains_to_use, logging_enabled=True, viewer_obj=None)

    print("\nGenerating benchmark graphs...")
    plot_benchmark_lift(
        log_data["time"], log_data["t_left"], log_data["t_right"], 
        log_data["trq_l"], log_data["trq_r"], PLOT_SAVE_PATH
    )

    try:
        plot_pid_components(
            log_data["time"], log_data["pid_p"], log_data["pid_i"], log_data["pid_d"], 
            log_data["pid_total"], log_data["pid_error"], PID_PLOT_SAVE_PATH
        )
    except NameError:
        print("Note: plot_pid_components function not found in plot_utils. Skipping PID graph.")