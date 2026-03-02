import numpy as np
from mujoco import viewer

from sim.config import ROOT_DIR, ASSETS_DIR, DATA_DIR, CONFIG_DIR, PLOTS_DIR

from sim.utils.xml_generator import generate_active_xml
from sim.envs.pinch_env import PinchTaskEnv
from sim.control.controllers import PIDController, RobustGraspMPC, tune_pid
from sim.utils.plot_utils import plot_benchmark_lift, plot_pid_components
from sim.utils.sim_runner import TaskRunner  # <--- Import your new generalized runner

# --- 1. CONFIGURATION ---
SHOW_VIEWER = True
USE_MPC = True

# Mode toggle: "optimize" (runs Optuna to find best tuning) or "manual"
PID_MODE = "manual" 

# Manual baseline values based on recent optimal tunings. You can change these here!
MANUAL_GAINS = {
    "tactile_left_tip":  {"kp": 0.00005, "ki": 0.000001, "kd": 0.000001},
    "tactile_right_tip": {"kp": 0.00005, "ki": 0.000001, "kd": 0.000001}
}

PLOT_SAVE_PATH = f"{PLOTS_DIR}/benchmarks/pid_states_bench_lift.png"
PLOT_SAVE_PATH_MPC = f"{PLOTS_DIR}/benchmarks/mpc_states_bench_lift.png"
PID_PLOT_SAVE_PATH = f"{PLOTS_DIR}/benchmarks/pid_command_bench_lift.png"
PID_PLOT_SAVE_PATH_MPC = f"{PLOTS_DIR}/benchmarks/mpc_command_bench_liff.png"
CACHE_FILE = "pid_cache.json"

TEST_CONFIG = {
    "tactile_left_tip":  {"model": "N1_normal", "channel": 0},
    "tactile_right_tip": {"model": "N1_normal", "channel": 0},
    "torque_left_j1":    {"model": "ideal"},
    "torque_right_j1":   {"model": "ideal"}
}

FORCE_CONTROL_MAPPING = {
    "tactile_left_tip":  {"target_force": 2.5, "joints": [1, 2], "direction": -1.0},
    "tactile_right_tip": {"target_force": 2.5, "joints": [3, 4], "direction": 1.0}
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

# --- 3. ENVIRONMENT & RUNNER SETUP ---
# Adjusting fingertip softness bounds to prevent deep penetration
xml_string = generate_active_xml(
    f'{ASSETS_DIR}/pincer/lifting_pincer.xml', 
    list(TEST_CONFIG.keys()),
    fingertip_solref="0.015 1",        # Lower time constant -> stiffer, faster rebound to prevent penetration
    fingertip_solimp="0.95 0.99 0.001 0.5 2"  # Sharper impedance curve for firmer grasp
)
env = PinchTaskEnv(xml_string, TEST_CONFIG)

runner = TaskRunner(
    env=env, 
    tf_times=keyframes[:, 0], 
    tf_actions=keyframes[:, 1:], 
    control_mapping=FORCE_CONTROL_MAPPING,
    control_rate=50.0,
    control_window=(2.0, 6.5)
)

# --- 4. EXECUTION ---
if __name__ == "__main__":
    
    # 1. Evaluate/Tune Gains
    def evaluate_gains(gains):
        controllers = {}
        for s_name in FORCE_CONTROL_MAPPING:
            if s_name in TEST_CONFIG:
                controllers[s_name] = PIDController(
                    kp=gains[s_name]["kp"], ki=gains[s_name]["ki"], kd=gains[s_name]["kd"], 
                    setpoint=FORCE_CONTROL_MAPPING[s_name]["target_force"],
                    output_limit=0.5, max_velocity=2.0
                )
        return runner.run(controllers, logging_enabled=False)

    active_sensors = [s for s in FORCE_CONTROL_MAPPING.keys() if s in TEST_CONFIG]
    
    # Check if we should ignore Optimization/MPC and rely strictly on manual tuning
    gains_to_use = {}
    if PID_MODE == "manual":
        print("\n[!] Manual Gain Mode Active: Using explicitly defined gains.")
        gains_to_use = MANUAL_GAINS
    elif not USE_MPC:
        gains_to_use = tune_pid(
            eval_callback=evaluate_gains,
            config_key=TEST_CONFIG,
            active_sensors=active_sensors,
            cache_file=CACHE_FILE,
            n_trials=30
        )
        
    print("\nLaunching Final Simulation...")
    
    # 2. Initialize Final Controllers
    final_controllers = {}
    if USE_MPC:
        for s_name in active_sensors:
            final_controllers[s_name] = RobustGraspMPC(
                block_mass=0.05, friction_coeff=0.1, dt=0.02, # matching 50g cube, low friction, 50Hz control
                output_limit=0.5, max_velocity=2.0
            )
    else:
        for s_name in active_sensors:
            final_controllers[s_name] = PIDController(
                kp=gains_to_use[s_name]["kp"], ki=gains_to_use[s_name]["ki"], kd=gains_to_use[s_name]["kd"], 
                setpoint=FORCE_CONTROL_MAPPING[s_name]["target_force"],
                output_limit=0.5, max_velocity=2.0
            )

    # 3. Run Final Simulation
    if SHOW_VIEWER:
        with viewer.launch_passive(env.model, env.data) as v:
            v.cam.azimuth, v.cam.elevation, v.cam.distance = 90, -15, 0.8
            v.cam.lookat[:] = [0, 0, 0.1]
            log_data = runner.run(final_controllers, logging_enabled=True, viewer_obj=v)
    else:
        log_data = runner.run(final_controllers, logging_enabled=True, viewer_obj=None)

    # 4. Generate Plots
    print("\nGenerating benchmark graphs...")
    if not USE_MPC:
        plot_benchmark_lift(
            log_data["time"], log_data["t_left"], log_data["t_right"], 
            log_data["trq_l"], log_data["trq_r"], 
            log_data["ideal_force"], log_data["measured_force"], log_data["target_force"],
            PLOT_SAVE_PATH
        )

    try:
        from sim.utils.plot_utils import plot_mpc_components
        
        if USE_MPC:
            plot_mpc_components(
                log_data["time"], log_data["pid_p"], 
                log_data["pid_total"], log_data["pid_error"], PID_PLOT_SAVE_PATH_MPC
            )
            plot_benchmark_lift(
                log_data["time"], log_data["t_left"], log_data["t_right"], 
                log_data["trq_l"], log_data["trq_r"],
                log_data["ideal_force"], log_data["measured_force"], log_data["target_force"],
                PLOT_SAVE_PATH_MPC
            )
        else:
            plot_pid_components(
                log_data["time"], log_data["pid_p"], log_data["pid_i"], log_data["pid_d"],
                log_data["pid_total"], log_data["pid_error"], PID_PLOT_SAVE_PATH
            )
    except NameError:
        pass
    except ImportError:
        if not USE_MPC:
            plot_pid_components(
                log_data["time"], log_data["pid_p"], log_data["pid_i"], log_data["pid_d"],
                log_data["pid_total"], log_data["pid_error"], PID_PLOT_SAVE_PATH
            )