import numpy as np
import optuna
import os
import json
import cvxpy as cp


class PIDController:
    """
    A standard PID controller with integral anti-windup clamping,
    output saturation (position limits), and slew-rate limiting (velocity limits).
    Used for realistic Admittance/Hybrid Force-Position control.
    """
    def __init__(self, kp, ki, kd, setpoint, 
                 output_limit=0.5,     # Maximum total position offset allowed (radians)
                 max_velocity=2.0):    # Maximum change in position per second (rad/s)
        self.kp = kp
        self.ki = ki
        self.kd = kd
        self.setpoint = setpoint
        
        # Real-world constraints
        self.output_limit = output_limit
        self.max_velocity = max_velocity
        
        self.integral = 0.0
        self.prev_error = 0.0
        
        # Track components for logging
        self.last_p = 0.0
        self.last_i = 0.0
        self.last_d = 0.0
        self.last_error = 0.0
        self.last_output = 0.0

    def update(self, measurement, dt):
        if dt <= 0.0:
            return self.last_output
            
        error = self.setpoint - measurement
        
        # 1. Proportional
        p = self.kp * error
        
        # 2. Integral (with anti-windup clamping based on our output limits)
        # We clamp the integral so it can't wind up past what the motor can physically achieve
        self.integral += error * dt
        if self.ki > 0:
            self.integral = np.clip(self.integral, -self.output_limit / self.ki, self.output_limit / self.ki)
        i = self.ki * self.integral
        
        # 3. Derivative (Filtered slightly by dt to prevent massive noise spikes)
        raw_d = (error - self.prev_error) / dt
        # Apply simple low-pass filter (EMA) to derivative to mitigate noise spikes
        alpha = 0.5
        filtered_d = alpha * raw_d + (1 - alpha) * (self.last_d / self.kd if self.kd > 0 else 0)
        
        d = self.kd * filtered_d
        self.prev_error = error
        
        # 4. Calculate raw desired output
        desired_output = p + i + d
        
        # ==========================================
        # 5. APPLY REAL-WORLD CONSTRAINTS
        # ==========================================
        
        # Constraint A: Slew-Rate Limiting (Velocity Limit)
        # The motor cannot instantly jump to the desired output. It must move over time.
        max_change = self.max_velocity * dt
        desired_change = desired_output - self.last_output
        
        # Clip the change so it doesn't exceed what the motor can physically do in 'dt' seconds
        actual_change = np.clip(desired_change, -max_change, max_change)
        output = self.last_output + actual_change
        
        # Constraint B: Output Saturation (Position Limit)
        # The PID shouldn't command the motor to bend 90 degrees just to fix a tiny force error.
        output = np.clip(output, -self.output_limit, self.output_limit)
        
        # ==========================================
        
        # Update logging components
        self.last_p = p
        self.last_i = i
        self.last_d = d
        self.last_error = error
        self.last_output = output
        
        return self.last_output
    
def tune_pid(eval_callback, config_key, active_sensors, cache_file="pid_cache.json", n_trials=30):
    """
    Generic PID tuner using Optuna.
    Checks for cached optimal parameters based on the current configuration.
    If no cache matches, it runs a study using the provided evaluation callback.
    """
    if os.path.exists(cache_file):
        try:
            with open(cache_file, "r") as f:
                cached_data = json.load(f)
            if cached_data.get("config_key") == config_key:
                print("-> Loaded Optimized PID gains from cache.")
                return cached_data["best_gains"]
        except Exception: 
            pass

    print("-> New Config Detected or Cache Missing: Running fast PID Optimization...")
    optuna.logging.set_verbosity(optuna.logging.WARNING) # Silence spam
    
    def objective(trial):
        gains = {}
        for sensor_name in active_sensors:
            gains[sensor_name] = {
                "kp": trial.suggest_float(f"{sensor_name}_kp", 1e-4, 1e-1, log=True),  # Broadened upper bounds
                "ki": trial.suggest_float(f"{sensor_name}_ki", 1e-5, 5e-2, log=True),
                "kd": trial.suggest_float(f"{sensor_name}_kd", 1e-6, 1e-2, log=True)
            }
        # Call the external simulation runner
        return eval_callback(gains)

    study = optuna.create_study(direction="minimize")
    study.optimize(objective, n_trials=n_trials, show_progress_bar=True)
    
    best_gains = {}
    for sensor_name in active_sensors:
        best_gains[sensor_name] = {
            "kp": study.best_params[f"{sensor_name}_kp"],
            "ki": study.best_params[f"{sensor_name}_ki"],
            "kd": study.best_params[f"{sensor_name}_kd"]
        }
        
    # Save to Cache
    with open(cache_file, "w") as f:
        json.dump({"config_key": config_key, "best_gains": best_gains}, f, indent=4)
        
    return best_gains

class RobustGraspMPC:
    """
    Admittance Model Predictive Controller integrating physics constraints.
    Uses CVXPY/OSQP to solve the receding horizon optimization in real-time.
    """
    def __init__(self, block_mass=0.01, friction_coeff=1.0, dt=0.02, horizon=4, 
                 safety_margin=1.5, output_limit=0.5, max_velocity=2.0):
        self.m = block_mass
        self.mu = friction_coeff
        self.dt = dt
        self.N = horizon
        self.safety_margin = safety_margin
        
        self.output_limit = output_limit
        self.max_velocity = max_velocity
        self.estimated_stiffness = 250.0  # Assumed simulation compliance (dF/dx)
        
        # Cost weights
        self.Q = 1.0   # State tracking penalty
        self.R = 0.05  # Control effort penalty
        
        self.last_output = 0.0
        self.last_error = 0.0
        
        # Structure variables to remain compatible with your PID graph plotting functions
        self.last_p = 0.0
        self.last_i = 0.0
        self.last_d = 0.0

        # ==========================================
        # Pre-Compile CVXPY Optimization Problem
        # ==========================================
        self.dU = cp.Variable(self.N) # Control sequence (delta joint pos)
        
        # Real-time parameters injected during the update loop
        self.f_curr_p = cp.Parameter()
        self.f_ref_p = cp.Parameter()
        self.f_req_p = cp.Parameter()
        self.max_du_p = cp.Parameter(nonneg=True)
        
        cost = 0.0
        constraints = []
        f_pred = self.f_curr_p
        
        for k in range(self.N):
            # Linear discrete dynamics model
            f_pred = f_pred + self.estimated_stiffness * self.dU[k]
            
            # Quadratic cost function: track setpoint and penalize heavy control actions
            cost += self.Q * cp.square(f_pred - self.f_ref_p) + self.R * cp.square(self.dU[k])
            
            # Constraints: Velocity limits and Slip prevention
            constraints += [
                self.dU[k] >= -self.max_du_p,
                self.dU[k] <= self.max_du_p,
                f_pred >= self.f_req_p # Force must stay above minimum slip boundary
            ]
            
        self.prob = cp.Problem(cp.Minimize(cost), constraints)

    def update(self, current_force, dt, z_accel=0.0, target_force=1.5):
        if dt <= 0.0: return self.last_output
        
        # 1. Physics Constraint: Minimum normal force to prevent slipping
        f_min_slip = (self.m * (9.81 + z_accel)) / (2.0 * self.mu)
        f_required = f_min_slip * self.safety_margin
        f_ref = max(target_force, f_required)
        
        self.last_error = f_ref - current_force
        max_du = self.max_velocity * dt
        
        # 2. Inject current state into Convex Optimizer
        self.f_curr_p.value = current_force
        self.f_ref_p.value = f_ref
        self.f_req_p.value = f_required
        self.max_du_p.value = max_du
        
        # 3. Solve (OSQP is heavily parallelized and very fast)
        try:
            self.prob.solve(solver=cp.OSQP, warm_start=True)
            if self.prob.status in ["optimal", "optimal_inaccurate"] and self.dU.value is not None:
                optimal_du = self.dU.value[0]
            else:
                # Fallback if the constraints are mathematically impossible (infeasible)
                optimal_du = np.clip(0.001 * self.last_error, -max_du, max_du)
        except cp.error.SolverError:
            optimal_du = np.clip(0.001 * self.last_error, -max_du, max_du)
            
        # 4. Integrate action and apply limits
        self.last_output = np.clip(self.last_output + optimal_du, -self.output_limit, self.output_limit)
        
        # Log states for plotting
        self.last_p = optimal_du   # Visualizing optimal joint velocity request
        self.last_total = self.last_output
        
        return self.last_output