import time
import numpy as np
import mujoco
from mujoco import viewer

from grasp_sim.utils.xml_generator import generate_active_xml
from grasp_sim.envs.pinch_env import PinchTaskEnv
from grasp_sim.control.controllers import PIDController
from grasp_sim.utils.plot_utils import plot_benchmark_lift, plot_pid_components

# --- 1. CONFIGURATION ---
SHOW_VIEWER = True
VERBOSE = True  
PLOT_SAVE_PATH = "plots/benchmark_lift_results.png"
PID_PLOT_SAVE_PATH = "plots/benchmark_lift_pid_internals.png"

CONTROL_RATE = 50.0  # Hz
CONTROL_DT = 1.0 / CONTROL_RATE

TEST_CONFIG = {
    "tactile_left_tip": "N1_normal",
    "tactile_right_tip": "N1_normal",
    "torque_left_j1": "ideal",
    "torque_right_j1": "ideal"
}

# CONTROLLER IS NOW SENSOR AGNOSTIC! Target is in Newtons.
FORCE_CONTROL_MAPPING = {
    "tactile_left_tip":  {"target_force": 1.5, "joints": [1, 2], "direction": 1.0},
    "tactile_right_tip": {"target_force": 1.5, "joints": [3, 4], "direction": -1.0}
}

# --- 2. INITIALIZATION ---
pid_controllers = {}
for sensor_name, config in FORCE_CONTROL_MAPPING.items():
    if sensor_name in TEST_CONFIG:
        # Note: Gains are increased because the error is now in Newtons (~1.5) instead of ADC (~880)
        pid_controllers[sensor_name] = PIDController(
            kp=0.0005, ki=0.0005, kd=0.002, 
            setpoint=config["target_force"],
            output_limit=0.5, max_velocity=2.0
        )

xml_string = generate_active_xml('assets/pincer/lifting_pincer.xml', list(TEST_CONFIG.keys()))
env = PinchTaskEnv(xml_string, TEST_CONFIG)

# Data Storage Lists 
history_time, history_tactile_left, history_tactile_right = [], [], []
history_torque_left, history_torque_right = [], []
history_pid_p, history_pid_i, history_pid_d, history_pid_total, history_pid_error = [], [], [], [], []

# --- 3. TRAJECTORY GENERATION ---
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

# --- 4. SIMULATION LOGIC ---
def simulation_loop(viewer_obj=None):
    obs = env._get_observations()
    last_log_time = 0.0
    last_control_time = -CONTROL_DT
    final_action = np.zeros(5)

    while env.data.time < MAX_SIMULATION_TIME:
        if viewer_obj and not viewer_obj.is_running():
            break
            
        step_start = time.time()
        t = env.data.time
        
        # --- A. CONTROL LOOP (50 Hz) ---
        if t - last_control_time >= CONTROL_DT:
            dt = t - last_control_time
            last_control_time = t
            
            # 1. Base Position Interpolation
            base_action = [np.interp(t, tf_times, tf_actions[:, i]) for i in range(5)]
            final_action = np.array(base_action, dtype=np.float64)
            
            # 2. Admittance Force Control Overlay
            if 2.0 < t < 6.5:
                for sensor_name, pid in pid_controllers.items():
                    if sensor_name in obs:
                        # Convert Raw ADC -> Inferred Force (Newtons) using the Inverse Model
                        current_adc = float(obs[sensor_name])
                        current_force = env.sensor_processors[sensor_name].infer_force(current_adc)
                        
                        mapping = FORCE_CONTROL_MAPPING[sensor_name]
                        pid_adjustment = pid.update(current_force, dt)
                        
                        for joint_idx in mapping["joints"]:
                            final_action[joint_idx] += (pid_adjustment * mapping["direction"])

        # --- B. PHYSICS LOOP (500 Hz) ---
        obs, fitness = env.step(action=final_action)
            
        # --- C. LOGGING (20 Hz) ---
        if t - last_log_time >= 0.05:
            last_log_time = t 
            
            if VERBOSE:
                left_adc = float(obs.get('tactile_left_tip', 0))
                left_f = env.sensor_processors['tactile_left_tip'].infer_force(left_adc)
                print(f"Time: {t:>5.2f}s | L_Tip Force: {left_f:>4.2f}N ({left_adc:>6.1f} ADC) | L_Joint1: {final_action[1]:>5.2f}")
            
            # Standard metrics
            history_time.append(t) 
            history_tactile_left.append(float(obs.get("tactile_left_tip", 0)))
            history_tactile_right.append(float(obs.get("tactile_right_tip", 0)))
            if "torque_left_j1" in obs:
                history_torque_left.append(float(obs["torque_left_j1"][1]))
                history_torque_right.append(float(obs["torque_right_j1"][1]))

            # PID Internals (Targeting Left Finger)
            left_pid = pid_controllers.get("tactile_left_tip")
            if left_pid:
                history_pid_p.append(left_pid.last_p)
                history_pid_i.append(left_pid.last_i)
                history_pid_d.append(left_pid.last_d)
                history_pid_total.append(left_pid.last_output)
                history_pid_error.append(left_pid.last_error)

        # --- D. VIEWER SYNC ---
        if viewer_obj:
            viewer_obj.sync()
            time.sleep(max(0, env.model.opt.timestep - (time.time() - step_start)))

# --- 5. EXECUTION ---
if __name__ == "__main__":
    print(f"Launching PID Benchmark. Duration: {MAX_SIMULATION_TIME}s")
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

    try:
        plot_pid_components(
            history_time, history_pid_p, history_pid_i, history_pid_d, 
            history_pid_total, history_pid_error, PID_PLOT_SAVE_PATH
        )
    except NameError:
        print("Note: plot_pid_components function not found in plot_utils. Skipping PID graph.")