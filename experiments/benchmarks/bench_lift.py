import numpy as np
from mujoco import viewer
from pathlib import Path

from opt_grasp.config.settings import ROOT_DIR, ASSETS_DIR, DATA_DIR, CONFIG_DIR, PLOTS_DIR, CONTROLLER_CONFIG_DIR

from opt_grasp.utils.xml_generator import generate_active_xml
from opt_grasp.envs.pinch_env import PinchTaskEnv
from opt_grasp.control.controllers import PIDController, RobustGraspMPC, tune_pid
from opt_grasp.utils.plot_utils import plot_benchmark_lift, plot_pid_components
from opt_grasp.utils.sim_runner import TaskRunner  # <--- Import your new generalized runner
from opt_grasp.learning.runner_utils import tune_mpc_with_nn

# --- 1. CONFIGURATION ---
SHOW_VIEWER = True
USE_MPC = True

# Set a filename (e.g. "default_config.json") to load a saved controller. Set to None to use MANUAL_GAINS/Optuna
LOAD_SAVED_CONTROLLER = "balanced_diagnostics_config.json"
SCENARIO_XML = "pincer/lifting_pincer.xml"

CAMERA_CONFIG = {
    "azimuth": -90.0,
    "elevation": -22.0,
    "distance": 0.58,
    "lookat": [0.0, 0.03, 0.14],
}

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
MPC_PLOT_SAVE_PATH = f"{PLOTS_DIR}/benchmarks/mpc_command_bench_lift.png"
CACHE_FILE = "pid_cache.json"

MPC_NN_TUNER_CONFIG = {
    "lr": 3e-3,
    "device": "cpu",
    "qr_reg_weight": 0.08,
    "obs_reg_weight": 0.02,
    "entropy_coef": 0.01,
}

TEST_CONFIG = {
    "tactile_left_tip":  {"model": "N1_normal", "channel": 0},
    "tactile_right_tip": {"model": "N1_normal", "channel": 0},
    "torque_left_j1":    {"model": "ideal"},
    "torque_right_j1":   {"model": "ideal"}
}

FORCE_CONTROL_MAPPING = {
    "tactile_left_tip":  {"target_force": 2.5, "joints": [1, 2], "direction": [-1.0, 1.0]},
    "tactile_right_tip": {"target_force": 2.5, "joints": [3, 4], "direction": [1.0, -1.0]}
}

# --- 2. TRAJECTORY GENERATION ---
a, b = 0.25, 0.25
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
scenario_path = Path(ASSETS_DIR) / SCENARIO_XML
if not scenario_path.exists():
    fallback_path = Path(ASSETS_DIR) / "pincer" / "lifting_pincer.xml"
    if fallback_path.exists():
        print(f"[!] Scene '{SCENARIO_XML}' not found. Falling back to '{fallback_path.relative_to(ASSETS_DIR)}'.")
        scenario_path = fallback_path
    else:
        raise FileNotFoundError(
            f"Could not find scene XML: '{scenario_path}'. Also missing fallback: '{fallback_path}'."
        )

xml_string = generate_active_xml(
    str(scenario_path),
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
    
    import json

    active_sensors = [s for s in FORCE_CONTROL_MAPPING.keys() if s in TEST_CONFIG]

    saved_cfg = None
    if LOAD_SAVED_CONTROLLER:
        cfg_path = Path(CONTROLLER_CONFIG_DIR) / LOAD_SAVED_CONTROLLER
        if not cfg_path.name.endswith(".json"):
            cfg_path = cfg_path.with_suffix(".json")
        if cfg_path.exists():
            with open(cfg_path, "r") as f:
                saved_cfg = json.load(f)
            print(f"\n[!] Loaded saved controller: {cfg_path.name}")
            USE_MPC = (saved_cfg.get("controller_type", "PID") == "MPC")
        else:
            print(f"\n[!] Could not find saved controller: {cfg_path}. Falling back.")

    # 1. Evaluate/Tune Gains
    def evaluate_gains(gains):
        controllers = {}
        for s_name in FORCE_CONTROL_MAPPING:
            if s_name in TEST_CONFIG:
                if USE_MPC:
                    ctrl = RobustGraspMPC(
                        block_mass=0.05, friction_coeff=0.1, dt=0.02,
                        output_limit=0.5, max_velocity=2.0
                    )
                    ctrl.Q = gains[s_name].get("Q", 100.0)
                    ctrl.R = gains[s_name].get("R", 1.0)
                    ctrl.L_f = gains[s_name].get("L_f", 0.3)
                    ctrl.L_d = gains[s_name].get("L_d", 0.2)
                    controllers[s_name] = ctrl
                else:
                    controllers[s_name] = PIDController(
                        kp=gains[s_name]["kp"], ki=gains[s_name]["ki"], kd=gains[s_name]["kd"], 
                        setpoint=FORCE_CONTROL_MAPPING[s_name]["target_force"],
                        output_limit=0.5, max_velocity=2.0
                    )
        return runner.run(controllers, logging_enabled=False)
    
    # Check if we should ignore Optimization/MPC and rely strictly on manual tuning
    gains_to_use = {}
    if not saved_cfg:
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
        elif USE_MPC:
            # Context representing the lifting benchmark physical properties
            context = [2.5, 0.05, 0.1] # target_force, mass, friction
            gains_to_use = tune_mpc_with_nn(
                eval_callback=evaluate_gains,
                config_key=TEST_CONFIG,
                active_sensors=active_sensors,
                context_vector=context,
                cache_file=str(Path(CONTROLLER_CONFIG_DIR) / "mpc_nn_cache.json"),
                model_file="mpc_nn_weights.pth",
                lr=MPC_NN_TUNER_CONFIG["lr"],
                device=MPC_NN_TUNER_CONFIG["device"],
                qr_reg_weight=MPC_NN_TUNER_CONFIG["qr_reg_weight"],
                obs_reg_weight=MPC_NN_TUNER_CONFIG["obs_reg_weight"],
                entropy_coef=MPC_NN_TUNER_CONFIG["entropy_coef"],
                n_epochs=15,
                samples_per_epoch=4
            )
        
    print("\nLaunching Final Simulation...")
    
    # 2. Initialize Final Controllers
    final_controllers = {}
    if saved_cfg:
        # Build controllers from interactive UI json
        out_limit = saved_cfg.get("out_limit", 0.6)
        max_vel = saved_cfg.get("max_vel", 2.0)
        
        # Override the forces from the interactive UI tuning session
        # If your trajectories expect 2.5N, the json might be 1.5N from live tuning. We adopt the saved value.
        target_f = saved_cfg.get("target_force", 2.5) 
        
        for s_name in active_sensors:
            FORCE_CONTROL_MAPPING[s_name]["target_force"] = target_f
            
            if USE_MPC:
                horizon_val = saved_cfg.get("mpc_horizon", 4)
                ctrl = RobustGraspMPC(
                    block_mass=0.05, friction_coeff=0.1, dt=0.02, # matching standard
                    horizon=horizon_val,
                    output_limit=out_limit, max_velocity=max_vel
                )
                ctrl.Q = saved_cfg.get("mpc_q", 100.0)
                ctrl.R = saved_cfg.get("mpc_r", 1.0)
                ctrl.L_f = saved_cfg.get("mpc_lf", 0.3)
                ctrl.L_d = saved_cfg.get("mpc_ld", 0.2)
                final_controllers[s_name] = ctrl
            else:
                ctrl = PIDController(
                    kp=saved_cfg.get("pid_kp", 0.0005), 
                    ki=saved_cfg.get("pid_ki", 0.00001), 
                    kd=saved_cfg.get("pid_kd", 0.00001), 
                    setpoint=target_f,
                    output_limit=out_limit, max_velocity=max_vel
                )
                final_controllers[s_name] = ctrl
    else:
        # Fallback to standard config implementation
        if USE_MPC:
            for s_name in active_sensors:
                ctrl = RobustGraspMPC(
                    block_mass=0.05, friction_coeff=0.1, dt=0.02, # matching 50g cube, low friction, 50Hz control
                    output_limit=0.5, max_velocity=2.0
                )
                if gains_to_use and s_name in gains_to_use:
                    ctrl.Q = gains_to_use[s_name].get("Q", 100.0)
                    ctrl.R = gains_to_use[s_name].get("R", 1.0)
                    ctrl.L_f = gains_to_use[s_name].get("L_f", 0.3)
                    ctrl.L_d = gains_to_use[s_name].get("L_d", 0.2)
                final_controllers[s_name] = ctrl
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
            v.cam.azimuth = CAMERA_CONFIG["azimuth"]
            v.cam.elevation = CAMERA_CONFIG["elevation"]
            v.cam.distance = CAMERA_CONFIG["distance"]
            v.cam.lookat[:] = CAMERA_CONFIG["lookat"]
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
        from opt_grasp.utils.plot_utils import plot_mpc_components
        
        if USE_MPC:
            plot_mpc_components(
                log_data["time"], log_data["pid_p"], 
                log_data["pid_total"], log_data["pid_error"], MPC_PLOT_SAVE_PATH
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