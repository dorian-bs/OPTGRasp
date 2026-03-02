import numpy as np
import optuna
import os
import json
import cvxpy as cp
import casadi as ca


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

        self.filtered_measurement = 0.0
        self.filtered_setpoint = setpoint
        self.contact_state = False

        self.contact_on_threshold = 0.08
        self.contact_off_threshold = 0.04
        self.measurement_alpha = 0.25
        self.contact_kp_scale = 0.35
        self.contact_velocity_scale = 0.35
        self.contact_setpoint_rate = 4.0
        self.contact_error_deadband = 0.03

    def update(self, measurement, dt, target_force=None):
        if dt <= 0.0:
            return self.last_output
            
        if target_force is not None:
            # If standardizing API to support tracking horizons, PID only cares about the immediate target
            if isinstance(target_force, (list, np.ndarray)):
                self.setpoint = target_force[0]
            else:
                self.setpoint = target_force

        meas = float(measurement)
        self.filtered_measurement = (
            self.measurement_alpha * meas
            + (1.0 - self.measurement_alpha) * self.filtered_measurement
        )

        if self.contact_state:
            if self.filtered_measurement < self.contact_off_threshold:
                self.contact_state = False
        else:
            if self.filtered_measurement > self.contact_on_threshold:
                self.contact_state = True

        desired_setpoint = float(self.setpoint)
        if self.contact_state:
            max_sp_step = self.contact_setpoint_rate * dt
            sp_delta = desired_setpoint - self.filtered_setpoint
            sp_delta = float(np.clip(sp_delta, -max_sp_step, max_sp_step))
            self.filtered_setpoint = self.filtered_setpoint + sp_delta
        else:
            self.filtered_setpoint = desired_setpoint

        error = self.filtered_setpoint - self.filtered_measurement
        if self.contact_state and abs(error) < self.contact_error_deadband:
            error = 0.0

        kp_eff = self.kp * (self.contact_kp_scale if self.contact_state else 1.0)
        
        # 1. Proportional
        p = kp_eff * error
        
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
        velocity_scale = self.contact_velocity_scale if self.contact_state else 1.0
        max_change = (self.max_velocity * velocity_scale) * dt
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
    
def tune_pid(
    eval_callback,
    config_key,
    active_sensors,
    cache_file="pid_cache.json",
    n_trials=30,
    pid_bounds=None,
    regularization_weight=0.1,
):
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
        param_penalty = 0.0
        for sensor_name in active_sensors:
            # Shift the search space so Optuna is more comfortable picking stronger P and D gains 
            # to handle stiff robot bodies.
            if isinstance(pid_bounds, dict):
                kp_min, kp_max = pid_bounds.get("kp", (1e-4, 5e-1))
                ki_min, ki_max = pid_bounds.get("ki", (1e-5, 5e-1))
                kd_min, kd_max = pid_bounds.get("kd", (1e-6, 1e-1))
            else:
                kp_min, kp_max = 1e-4, 5e-1
                ki_min, ki_max = 1e-5, 5e-1
                kd_min, kd_max = 1e-6, 1e-1

            kp = trial.suggest_float(f"{sensor_name}_kp", float(kp_min), float(kp_max), log=True)
            ki = trial.suggest_float(f"{sensor_name}_ki", float(ki_min), float(ki_max), log=True)
            kd = trial.suggest_float(f"{sensor_name}_kd", float(kd_min), float(kd_max), log=True)
            
            gains[sensor_name] = {"kp": kp, "ki": ki, "kd": kd}
            
            # Reduce penalty to avoid choking out necessary responsiveness. 
            # D should be lightly penalized so it can act as a damper.
            param_penalty += (kp**2) + (ki**2) + (kd)**2

        # Base tracking error from the simulation
        mse = eval_callback(gains)
        
        # Penalize slowly: heavily punishing parameters often traps the controller 
        # in terrible local minima (slugishness causing bouncy collisions). 
        reg_w = float(max(0.0, regularization_weight))

        return mse + (reg_w * param_penalty)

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
    Offset-Free Tracking Nonlinear Model Predictive Controller using CasADi.
    Includes an extended state observer for offset estimation and steady-state 
    target calculations for zero-steady-state error tracking.
    """
    def __init__(self, block_mass=0.01, friction_coeff=1.0, dt=0.02, horizon=4, 
                 safety_margin=1.5, output_limit=0.5, max_velocity=2.0):
        import casadi as ca
        import numpy as np
        
        self.m = block_mass
        self.mu = friction_coeff
        self.dt = dt
        self.N = horizon
        self.safety_margin = safety_margin
        
        self.output_limit = output_limit
        self.max_velocity = max_velocity
        
        # System parameters (stiffness model F_{k+1} = F_k + (k0 + k1*F_k)*du)
        self.k0 = 800.0   
        self.k1 = 100.0   
        
        # Tuning weights
        self.Q = 1.0  # State tracking penalty
        self.R = 1.0    # Input slew penalty
        
        # Observer gains
        self.L_f = 0.3  # Gain for state update
        self.L_d = 0.2  # Gain for disturbance update
        
        # State estimates
        self.F_est = 0.0
        self.d_est = 0.0
        
        # Logging and memory
        self.last_output = 0.0
        self.last_error = 0.0
        self.last_p = 0.0
        self.last_i = 0.0
        self.last_d = 0.0
        self.last_total = 0.0
        self.last_dU = None
        self.was_releasing = False
        
        self.opti = ca.Opti()
        
        # Variables
        self.dU = self.opti.variable(self.N)
        self.F_pred = self.opti.variable(self.N + 1)
        
        # Parameters
        self.f_curr_p = self.opti.parameter()
        self.d_est_p = self.opti.parameter()
        self.f_ref_p = self.opti.parameter(self.N)
        self.u_curr_p = self.opti.parameter()
        self.max_du_p = self.opti.parameter()
        self.min_f_p = self.opti.parameter(self.N)
        
        cost = 0.0
        self.opti.subject_to(self.F_pred[0] == self.f_curr_p)
        
        U_k = self.u_curr_p
        
        for k in range(self.N):
            # Dynamic model with estimated disturbance
            stiffness = self.k0 + self.k1 * self.F_pred[k]
            f_next = self.F_pred[k] + stiffness * self.dU[k] + self.d_est_p
            
            self.opti.subject_to(self.F_pred[k+1] == f_next)
            
            # Steady-state target calculation for this step's reference
            stiffness_ref = self.k0 + self.k1 * self.f_ref_p[k]
            # Regularize to prevent division by zero or negative stiffness
            dU_s = -self.d_est_p / ca.fmax(stiffness_ref, 1.0)
            
            # Offset-free Tracking cost formulation
            cost += self.Q * (self.F_pred[k+1] - self.f_ref_p[k])**2 + self.R * (self.dU[k] - dU_s)**2
            
            # Slew rate constraint (velocity limit)
            self.opti.subject_to(self.dU[k] >= -self.max_du_p)
            self.opti.subject_to(self.dU[k] <= self.max_du_p)
            
            # Absolute position constraint
            U_k = U_k + self.dU[k]
            self.opti.subject_to(U_k >= -self.output_limit)
            self.opti.subject_to(U_k <= self.output_limit)
            
            # Physics constraint: prevent dropping the object or negative forces
            self.opti.subject_to(self.F_pred[k+1] >= self.min_f_p[k])
            
        self.opti.minimize(cost)
        
        p_opts = {"expand": True, "print_time": False}
        s_opts = {"max_iter": 100, "print_level": 0, "tol": 1e-3, "acceptable_tol": 1e-2}
        self.opti.solver("ipopt", p_opts, s_opts)

    def update(self, current_force, dt, z_accel=0.0, target_force=1.5):
        import numpy as np
        if dt <= 0.0: return self.last_output
        
        if not isinstance(target_force, (list, tuple, np.ndarray)):
            target_force_seq = np.full(self.N, target_force)
        else:
            target_force_seq = np.array(target_force)
            if len(target_force_seq) < self.N:
                target_force_seq = np.pad(target_force_seq, (0, self.N - len(target_force_seq)), "edge")
            else:
                target_force_seq = target_force_seq[:self.N]

        target_f0 = float(target_force_seq[0])

        # ---------------------------------------------------------
        # SYMMETRIC PRE-CONTACT COMMAND MODE
        # ---------------------------------------------------------
        # Before tactile contact is established, positive and negative force
        # references should produce motion with the same speed envelope. We map
        # force target -> desired command symmetrically and apply the same
        # max_velocity limiter (from UI) for both signs.
        if float(current_force) < 0.05:
            force_scale = 2.0
            desired_cmd = float(np.tanh(target_f0 / force_scale)) * self.output_limit
            max_du = self.max_velocity * dt
            command_du = float(np.clip(desired_cmd - self.last_output, -max_du, max_du))

            self.last_dU = command_du
            self.last_output = float(np.clip(self.last_output + command_du, -self.output_limit, self.output_limit))
            self.F_est = max(0.0, float(current_force))
            self.d_est *= 0.5

            self.last_error = float(target_f0 - current_force)
            self.last_p = command_du
            self.last_i = float(self.d_est)
            self.last_d = 0.0
            self.last_total = self.last_output
            self.was_releasing = (target_f0 <= 0.0)
            return self.last_output

        # ---------------------------------------------------------
        # RELEASE / OPEN MODE
        # ---------------------------------------------------------
        # Negative (or zero) force references are physically not measurable as
        # negative contact on a touch sensor, but they should still produce a
        # commanded opening of the fingers. In this mode we bypass force-tracking
        # optimization and directly slew the command toward an opening offset.
        if target_f0 <= 0.0:
            release_strength = min(1.0, abs(target_f0) / 2.0)
            desired_open = -self.output_limit * (0.20 + 0.50 * release_strength)

            # Contact-aware release:
            # while still pressing on the object, reduce force smoothly first
            # before allowing explicit opening commands.
            in_contact = float(current_force) > 0.10
            max_du = self.max_velocity * dt
            if in_contact:
                max_du *= 0.35

            desired_change = desired_open - self.last_output
            optimal_du = float(np.clip(desired_change, -max_du, max_du))

            self.last_dU = optimal_du
            updated_output = self.last_output + optimal_du
            if in_contact:
                # While contact remains, avoid jumping directly into strong opening.
                updated_output = max(0.0, updated_output)
            self.last_output = float(np.clip(updated_output, -self.output_limit, self.output_limit))

            # Prevent stale observer bias from fighting release.
            self.F_est = max(0.0, float(current_force))
            self.d_est *= 0.5

            self.last_error = float(target_f0 - current_force)
            self.last_p = optimal_du
            self.last_i = float(self.d_est)
            self.last_d = 0.0
            self.last_total = self.last_output
            self.was_releasing = True
            return self.last_output

        # Transition from release->grasp: clear observer bias and stale warm-start.
        if self.was_releasing:
            self.was_releasing = False
            self.F_est = max(0.0, float(current_force))
            self.d_est = 0.0
            self.last_dU = 0.0
                
        # Estimator update (Extended State Observer)
        if self.last_dU is not None:
            stiffness_est = self.k0 + self.k1 * self.F_est
            F_model = self.F_est + stiffness_est * self.last_dU + self.d_est
            
            meas_error = current_force - F_model
            
            # Update state and disturbance
            self.F_est = F_model + self.L_f * meas_error
            self.d_est = self.d_est + self.L_d * meas_error
            
            target_f0 = target_force_seq[0]
            # Prevent disturbance windup if dropping or target is zero
            if target_f0 < 0.1 or current_force < 0.1:
                self.d_est *= 0.1  
        else:
            self.F_est = current_force
            self.d_est = 0.0
            
        # Determine minimum required force to prevent slip
        safe_mu = max(self.mu, 1e-6)
        calculated_slip = (self.m * (9.81 + z_accel)) / (2.0 * safe_mu)
        f_min_slip = min(calculated_slip, 4.0)
        base_f_req = f_min_slip * self.safety_margin
        
        f_ref_horizon = np.zeros(self.N)
        f_req_horizon = np.zeros(self.N)
        
        dynamic_velocity_limit = self.max_velocity
        if target_force_seq[0] < 0.1:
            dynamic_velocity_limit = self.max_velocity * 0.25
            
        for k in range(self.N):
            if target_force_seq[k] < 0.1:
                f_ref_horizon[k] = target_force_seq[k]
                f_req_horizon[k] = 0.0
            else:
                f_ref_horizon[k] = max(target_force_seq[k], base_f_req)
                f_req_horizon[k] = base_f_req
        
        max_du = dynamic_velocity_limit * dt

        # Set parameters
        self.opti.set_value(self.f_curr_p, float(self.F_est))
        self.opti.set_value(self.d_est_p, float(self.d_est))
        self.opti.set_value(self.f_ref_p, f_ref_horizon)
        self.opti.set_value(self.u_curr_p, float(self.last_output))
        self.opti.set_value(self.max_du_p, float(max_du))
        self.opti.set_value(self.min_f_p, f_req_horizon)
        
        # Warm start
        try:
            prev_dU = self.opti.debug.value(self.dU)
            if isinstance(prev_dU, np.ndarray) and len(prev_dU) > 1:
                shifted_dU = np.append(prev_dU[1:], prev_dU[-1])
            else:
                shifted_dU = np.zeros(self.N)
            self.opti.set_initial(self.dU, shifted_dU)
        except Exception:
            self.opti.set_initial(self.dU, np.zeros(self.N))
            
        # Solve NLP
        try:
            sol = self.opti.solve()
            dU_vals = np.array(sol.value(self.dU)).flatten()
            optimal_du = float(dU_vals[0])
        except Exception:
            # Fallback on failure: use error-proportional slew instead of stale debug values.
            fallback_err = float(f_ref_horizon[0] - max(0.0, current_force))
            optimal_du = float(np.clip(0.05 * fallback_err, -max_du, max_du))
            
        self.last_dU = optimal_du
            
        raw_output = self.last_output + optimal_du
        
        self.last_output = float(np.clip(raw_output, -self.output_limit, self.output_limit))
        
        # Logging vars
        self.last_error = float(f_ref_horizon[0] - current_force)
        self.last_p = optimal_du   
        self.last_i = float(self.d_est)
        self.last_d = float(current_force - self.F_est)
        self.last_total = self.last_output
        
        return self.last_output
