"""Deterministic simulation runner for scripted validation and benchmarking."""

import time
import numpy as np
import mujoco


class TaskRunner:
    """
    Generalized simulation runner for scripted validation/optimization routines.
    """

    def __init__(self, env, tf_times, tf_actions, control_mapping, control_rate=50.0, control_window=(2.0, 6.5)):
        """Initialize runner with trajectory, control mapping, and timing settings."""

        self.env = env
        self.tf_times = tf_times
        self.tf_actions = tf_actions
        self.control_mapping = control_mapping

        self.control_dt = 1.0 / control_rate
        self.control_window = control_window
        self.max_time = tf_times[-1]

    def run(self, controllers, logging_enabled=False, viewer_obj=None):
        """Execute scenario rollout and return MSE or full logged traces."""

        self.env.reset()
        obs = self.env._get_observations()

        last_log_time, last_control_time = 0.0, -self.control_dt
        final_action = np.zeros(self.tf_actions.shape[1])

        log_data = {
            "time": [],
            "t_left": [],
            "t_right": [],
            "trq_l": [],
            "trq_r": [],
            "pid_p": [],
            "pid_i": [],
            "pid_d": [],
            "pid_total": [],
            "pid_error": [],
            "ideal_force": [],
            "measured_force": [],
            "target_force": [],
        }

        total_squared_error, error_samples = 0.0, 0

        while self.env.data.time < self.max_time:
            if viewer_obj and not viewer_obj.is_running():
                break

            step_start = time.time()
            t = self.env.data.time

            if t - last_control_time >= self.control_dt:
                dt = t - last_control_time
                last_control_time = t

                base_action = [np.interp(t, self.tf_times, self.tf_actions[:, i]) for i in range(self.tf_actions.shape[1])]
                final_action = np.array(base_action, dtype=np.float64)

                if self.control_window[0] < t < self.control_window[1]:
                    current_forces = {}
                    for sensor_name in self.control_mapping.keys():
                        if sensor_name in obs:
                            current_adc = float(obs[sensor_name])
                            current_forces[sensor_name] = self.env.sensor_processors[sensor_name].infer_force(current_adc)

                    if len(current_forces) > 0:
                        for sensor_name, controller in controllers.items():
                            if sensor_name in current_forces:
                                mapping = self.control_mapping[sensor_name]
                                horizon_length = getattr(controller, "N", 1)
                                future_targets = []
                                for step_k in range(horizon_length):
                                    future_time = t + step_k * dt
                                    if self.control_window[0] < future_time < self.control_window[1]:
                                        future_targets.append(mapping["target_force"])
                                    else:
                                        future_targets.append(0.0)

                                measured_force = float(current_forces[sensor_name])
                                adjustment = controller.update(measured_force, dt, target_force=future_targets)

                                joints = list(mapping.get("joints", []))
                                direction_cfg = mapping.get("direction", 1.0)
                                if isinstance(direction_cfg, (list, tuple, np.ndarray)):
                                    directions = list(direction_cfg)
                                    if len(directions) < len(joints):
                                        fallback = float(directions[-1]) if len(directions) > 0 else 1.0
                                        directions.extend([fallback] * (len(joints) - len(directions)))
                                else:
                                    directions = [float(direction_cfg)] * len(joints)

                                for joint_idx, joint_dir in zip(joints, directions):
                                    final_action[joint_idx] += adjustment * float(joint_dir)

                                total_squared_error += (measured_force - future_targets[0]) ** 2
                                error_samples += 1
                else:
                    for sensor_name, controller in controllers.items():
                        if hasattr(controller, "last_output") and sensor_name in self.control_mapping:
                            mapping = self.control_mapping[sensor_name]

                            if t >= self.control_window[1]:
                                time_past = t - self.control_window[1]
                                decay_factor = max(0.0, 1.0 - (time_past / 1.0))
                            else:
                                decay_factor = 0.0

                            adjustment = controller.last_output * decay_factor

                            joints = list(mapping.get("joints", []))
                            direction_cfg = mapping.get("direction", 1.0)
                            if isinstance(direction_cfg, (list, tuple, np.ndarray)):
                                directions = list(direction_cfg)
                                if len(directions) < len(joints):
                                    fallback = float(directions[-1]) if len(directions) > 0 else 1.0
                                    directions.extend([fallback] * (len(joints) - len(directions)))
                            else:
                                directions = [float(direction_cfg)] * len(joints)

                            for joint_idx, joint_dir in zip(joints, directions):
                                final_action[joint_idx] += adjustment * float(joint_dir)

            obs, _ = self.env.step(action=final_action)

            if logging_enabled and (t - last_log_time >= 0.05):
                last_log_time = t
                log_data["time"].append(t)

                tactile_keys = [k for k in obs.keys() if "tactile" in k]
                if len(tactile_keys) > 0:
                    log_data["t_left"].append(float(obs.get(tactile_keys[0], 0)))
                if len(tactile_keys) > 1:
                    log_data["t_right"].append(float(obs.get(tactile_keys[1], 0)))

                torque_keys = [k for k in obs.keys() if "torque" in k]
                if len(torque_keys) > 0:
                    val = obs[torque_keys[0]]
                    log_data["trq_l"].append(float(val[1] if isinstance(val, (list, np.ndarray)) else val))
                if len(torque_keys) > 1:
                    val = obs[torque_keys[1]]
                    log_data["trq_r"].append(float(val[1] if isinstance(val, (list, np.ndarray)) else val))

                if len(controllers) > 0:
                    first_ctrl = list(controllers.values())[0]
                    if hasattr(first_ctrl, "last_output"):
                        log_data["pid_p"].append(first_ctrl.last_p)
                        log_data["pid_i"].append(first_ctrl.last_i)
                        log_data["pid_d"].append(first_ctrl.last_d)
                        log_data["pid_total"].append(first_ctrl.last_output)
                        log_data["pid_error"].append(first_ctrl.last_error)

                current_target = 0.0
                if self.control_window[0] < t < self.control_window[1] and len(self.control_mapping) > 0:
                    current_target = list(self.control_mapping.values())[0]["target_force"]

                raw_f_total = 0.0
                meas_f_total = 0.0
                t_count = 0
                for s_name in self.control_mapping.keys():
                    if "tactile" in s_name:
                        t_count += 1
                        sensor_id = mujoco.mj_name2id(self.env.model, mujoco.mjtObj.mjOBJ_SENSOR, s_name)
                        if sensor_id != -1:
                            adr = self.env.model.sensor_adr[sensor_id]
                            raw_f_total += self.env.data.sensordata[adr].copy()

                        if s_name in obs:
                            meas_f = self.env.sensor_processors[s_name].infer_force(float(obs[s_name]))
                            meas_f_total += meas_f

                log_data["ideal_force"].append(raw_f_total / max(1, t_count))
                log_data["measured_force"].append(meas_f_total / max(1, t_count))
                log_data["target_force"].append(current_target)

            if viewer_obj:
                viewer_obj.sync()
                time.sleep(max(0, self.env.model.opt.timestep - (time.time() - step_start)))

        mse = total_squared_error / max(1, error_samples)
        return mse if not logging_enabled else log_data
