import time
import numpy as np

class TaskRunner:
    """
    A generalized simulation runner that handles decoupled control/physics rates, 
    trajectory interpolation, admittance control overlays, and standardized logging.
    """
    def __init__(self, env, tf_times, tf_actions, control_mapping, 
                 control_rate=50.0, control_window=(2.0, 6.5)):
        self.env = env
        self.tf_times = tf_times
        self.tf_actions = tf_actions
        self.control_mapping = control_mapping
        
        self.control_dt = 1.0 / control_rate
        self.control_window = control_window  # (Start time, End time) for active PID
        self.max_time = tf_times[-1]

    def run(self, controllers, logging_enabled=False, viewer_obj=None):
        self.env.reset()
        obs = self.env._get_observations()
        
        last_log_time, last_control_time = 0.0, -self.control_dt
        final_action = np.zeros(self.tf_actions.shape[1])
        
        # Standardized Data Logging
        log_data = {"time": [], "t_left": [], "t_right": [], "trq_l": [], "trq_r": [],
                    "pid_p": [], "pid_i": [], "pid_d": [], "pid_total": [], "pid_error": []}
        
        total_squared_error, error_samples = 0.0, 0

        while self.env.data.time < self.max_time:
            if viewer_obj and not viewer_obj.is_running(): 
                break
                
            step_start = time.time()
            t = self.env.data.time
            
            # --- A. DECOUPLED CONTROL LOOP ---
            if t - last_control_time >= self.control_dt:
                dt = t - last_control_time
                last_control_time = t
                
                # 1. Base Trajectory Interpolation
                base_action = [np.interp(t, self.tf_times, self.tf_actions[:, i]) for i in range(self.tf_actions.shape[1])]
                final_action = np.array(base_action, dtype=np.float64)
                
                # 2. Hybrid Force Control (Active only during the specified contact window)
                if self.control_window[0] < t < self.control_window[1]:
                    for sensor_name, controller in controllers.items():
                        if sensor_name in obs:
                            # INFER FORCE: Convert ADC to Newtons so controllers are sensor-agnostic
                            current_adc = float(obs[sensor_name])
                            current_force = self.env.sensor_processors[sensor_name].infer_force(current_adc)
                            
                            mapping = self.control_mapping[sensor_name]
                            adjustment = controller.update(current_force, dt)
                            
                            for joint_idx in mapping["joints"]:
                                final_action[joint_idx] += (adjustment * mapping["direction"])

                            # Metric tracking for Optimization
                            total_squared_error += (current_force - mapping["target_force"])**2
                            error_samples += 1

            # --- B. PHYSICS LOOP ---
            obs, _ = self.env.step(action=final_action)
                
            # --- C. LOGGING ---
            if logging_enabled and (t - last_log_time >= 0.05):
                last_log_time = t 
                log_data["time"].append(t) 
                log_data["t_left"].append(float(obs.get("tactile_left_tip", 0)))
                log_data["t_right"].append(float(obs.get("tactile_right_tip", 0)))
                
                if "torque_left_j1" in obs:
                    log_data["trq_l"].append(float(obs["torque_left_j1"][1]))
                    log_data["trq_r"].append(float(obs["torque_right_j1"][1]))

                # Log left finger internals
                left_ctrl = controllers.get("tactile_left_tip")
                if left_ctrl and hasattr(left_ctrl, 'last_output'):
                    log_data["pid_p"].append(left_ctrl.last_p)
                    log_data["pid_i"].append(left_ctrl.last_i)
                    log_data["pid_d"].append(left_ctrl.last_d)
                    log_data["pid_total"].append(left_ctrl.last_output)
                    log_data["pid_error"].append(left_ctrl.last_error)

            # --- D. VIEWER SYNC ---
            if viewer_obj:
                viewer_obj.sync()
                time.sleep(max(0, self.env.model.opt.timestep - (time.time() - step_start)))

        mse = total_squared_error / max(1, error_samples)
        return mse if not logging_enabled else log_data