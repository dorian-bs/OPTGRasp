import optuna
import numpy as np
import time  # <-- Added for the reading pause

# Import the simulation environment and variables
import benchmark_lift_PID
from benchmark_lift_PID import simulation_loop, env, FORCE_CONTROL_MAPPING, pid_controllers

# Force headless mode for blazing fast optimization
benchmark_lift_PID.SHOW_VIEWER = False

# ==========================================
# TURN OFF OPTUNA'S DEFAULT TERMINAL SPAM
# ==========================================
optuna.logging.set_verbosity(optuna.logging.WARNING)


def objective(trial):
    """
    The Optuna objective function. 
    It suggests parameters, runs the simulation, and returns an error score to minimize.
    """
    # 1. Suggest hyperparameter values (Log scale)
    kp = trial.suggest_float("kp", 1e-6, 1e-2, log=True)
    ki = trial.suggest_float("ki", 1e-6, 1e-2, log=True)
    kd = trial.suggest_float("kd", 1e-6, 1e-2, log=True)

    # 2. Reset Environment & Global tracking lists
    env.reset()
    benchmark_lift_PID.history_pid_error.clear()
    benchmark_lift_PID.history_time.clear()
    
    # 3. Apply the suggested parameters
    for sensor_name in FORCE_CONTROL_MAPPING:
        if sensor_name in pid_controllers:
            pid = pid_controllers[sensor_name]
            pid.kp = kp
            pid.ki = ki
            pid.kd = kd
            pid.integral = 0.0
            pid.prev_error = 0.0
            
    # 4. Run the simulation safely
    try:
        simulation_loop(viewer_obj=None)
        
        # 5. Extract errors during the critical Pinch/Lift phase (t=3.0 to t=5.5)
        errors = [
            abs(err) for t, err in zip(benchmark_lift_PID.history_time, benchmark_lift_PID.history_pid_error) 
            if 3.0 <= t <= 5.5
        ]
        
        if len(errors) == 0:
            raise ValueError("No data logged in time window.")
            
        mean_error = np.mean(errors)
        max_error = np.max(errors)
        
        # FITNESS FUNCTION
        score = mean_error + (0.5 * max_error)
        return score

    except Exception as e:
        return float('inf')


# ==========================================
# CUSTOM CALLBACK FOR CLEAN LOGGING
# ==========================================
def recap_callback(study, trial):
    """Prints a clean summary every 10 trials and pauses to let you read it."""
    # trial.number is 0-indexed, so we add 1
    current_iteration = trial.number + 1
    
    if current_iteration % 10 == 0:
        best = study.best_params
        print("\n" + "="*45)
        print(f"   Optuna Recap: Completed {current_iteration} / 100 Trials")
        print("="*45)
        print(f"   Current Best Score: {study.best_value:.2f}")
        print(f"   Current Best P:  {best['kp']:.6f}")
        print(f"   Current Best I:  {best['ki']:.6f}")
        print(f"   Current Best D:  {best['kd']:.6f}")
        print("="*45 + "\n")
        
        # Pause for 1.5 seconds so you can actually read it
        time.sleep(1.5)


if __name__ == "__main__":
    print("Starting Optuna PID Optimization...")
    print("Default spam is disabled. Recaps will appear every 10 trials.\n")
    
    # Create the study
    study = optuna.create_study(direction="minimize", study_name="Admittance_PID_Tuning")
    
    # Run 100 trials, passing our custom callback!
    study.optimize(objective, n_trials=100, callbacks=[recap_callback])

    # --- FINAL PRINT ---
    print("\n" + "█"*45)
    print("🏆 OPTIMIZATION FINISHED 🏆".center(45))
    print("█"*45)
    print(f"Final Best Score (Combined Error): {study.best_value:.2f}\n")
    print("Paste these values into benchmark_lift_PID.py:")
    
    best = study.best_params
    print(f"kp = {best['kp']:.6f}")
    print(f"ki = {best['ki']:.6f}")
    print(f"kd = {best['kd']:.6f}")
    print("█"*45)