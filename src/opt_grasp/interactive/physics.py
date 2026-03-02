import time
import threading
import numpy as np
import mujoco
import xml.etree.ElementTree as ET
import collections
import scipy.io as sio

from opt_grasp.config.settings import ASSETS_DIR
from opt_grasp.config.settings import DATA_DIR
from opt_grasp.utils.xml_generator import generate_active_xml
from opt_grasp.envs.pinch_env import PinchTaskEnv
from opt_grasp.control.controllers import PIDController, RobustGraspMPC
from opt_grasp.interactive.scenarios import ScenarioPlayer, get_scenario

class PhysicsThread(threading.Thread):
    def __init__(self, state):
        super().__init__(daemon=True)
        self.state = state
        
        self.control_rate = 50.0
        self.sim_dt = 0.002
        self.control_steps = int(max(1, (1.0 / self.control_rate) / self.sim_dt))
        
        self.env = None
        self.renderer = None
        self.free_camera = None
        self.scenario_player = ScenarioPlayer()
        self._active_scenario_id = None
        
        self.ctrl_left = None
        self.ctrl_right = None
        self.joint_map = {
            "left": {"j": [1, 2], "dir": [-1.0, -1.0]},
            "right": {"j": [3, 4], "dir": [1.0, 1.0]}
        }
        
        # We rely on this basic configuration mapping that we previously established
        self.test_config = {
            "tactile_left_tip":  {"model": "N1_normal", "channel": 0},
            "tactile_right_tip": {"model": "N1_normal", "channel": 0},
            "torque_left_j1":    {"model": "ideal"},
            "torque_left_j2":    {"model": "ideal"},
            "torque_right_j1":   {"model": "ideal"},
            "torque_right_j2":   {"model": "ideal"}
        }
        self.active_sensor_names = []
        self.sys_time = 0.0
        self.lift_zero_offset = 0.0

    @staticmethod
    def _available_sensor_names_from_xml(xml_path):
        try:
            root = ET.parse(xml_path).getroot()
            sensor_block = root.find('sensor')
            if sensor_block is None:
                return set()
            return {child.get('name') for child in sensor_block if child.get('name')}
        except Exception:
            return set()

    @staticmethod
    def _torque_scalar(obs, key):
        if key not in obs:
            return None
        val = obs[key]
        arr = np.array(val).flatten()
        if arr.size == 0:
            return None
        if arr.size >= 2:
            return float(arr[1])
        return float(arr[0])

    @staticmethod
    def _obs_scalar(obs, key):
        if key not in obs:
            return None
        arr = np.array(obs[key]).flatten()
        if arr.size == 0:
            return None
        return float(arr[0])

    @staticmethod
    def _pick_tactile_pair(obs):
        tactile_keys = [k for k in obs.keys() if ("tactile" in k or "touch" in k)]
        if not tactile_keys:
            return None, None

        left_key = next((k for k in tactile_keys if "left" in k), None)
        right_key = next((k for k in tactile_keys if "right" in k), None)

        if left_key is None:
            left_key = tactile_keys[0]
        if right_key is None:
            remaining = [k for k in tactile_keys if k != left_key]
            right_key = remaining[0] if remaining else None

        return left_key, right_key

    @staticmethod
    def _sensor_measurement_bounds(active_config):
        mins = []
        maxs = []

        for sensor_name, cfg in active_config.items():
            if not isinstance(cfg, dict):
                continue
            model_name = str(cfg.get("model", "ideal"))
            if model_name.lower() == "ideal":
                continue

            channel_idx = int(cfg.get("channel", 0))
            mat_path = DATA_DIR / "sensors" / f"sensor_{model_name}.mat"
            if not mat_path.exists():
                continue

            try:
                data = sio.loadmat(str(mat_path))
                measurements = data.get("measurements")
                if measurements is None:
                    continue

                arr = np.array(measurements)
                if arr.ndim > 1 and arr.shape[1] > 1:
                    channel_idx = int(np.clip(channel_idx, 0, arr.shape[1] - 1))
                    arr = arr[:, channel_idx]
                else:
                    arr = arr.flatten()

                if arr.size == 0:
                    continue

                mins.append(float(np.min(arr)))
                maxs.append(float(np.max(arr)))
            except Exception:
                continue

        if not mins or not maxs:
            return None

        lo = float(min(mins))
        hi = float(max(maxs))
        span = hi - lo
        margin = max(10.0, 0.08 * span) if span > 1e-9 else max(10.0, 0.05 * max(abs(hi), 1.0))
        return lo - margin, hi + margin

    @staticmethod
    def _sensor_force_bounds(active_config):
        mins = []
        maxs = []

        for sensor_name, cfg in active_config.items():
            if not isinstance(cfg, dict):
                continue
            model_name = str(cfg.get("model", "ideal"))
            if model_name.lower() == "ideal":
                continue

            mat_path = DATA_DIR / "sensors" / f"sensor_{model_name}.mat"
            if not mat_path.exists():
                continue

            try:
                data = sio.loadmat(str(mat_path))
                forces = data.get("forces")
                if forces is None:
                    continue
                arr = np.array(forces).flatten()
                if arr.size == 0:
                    continue
                mins.append(float(np.min(arr)))
                maxs.append(float(np.max(arr)))
            except Exception:
                continue

        if not mins or not maxs:
            return None

        lo = float(min(mins))
        hi = float(max(maxs))
        span = hi - lo
        margin = max(0.05, 0.08 * span) if span > 1e-9 else max(0.05, 0.1 * max(abs(hi), 1.0))
        return lo - margin, hi + margin

    def _torque_default_bounds_from_model(self):
        if self.env is None or self.env.model is None:
            return None

        try:
            fr = np.array(self.env.model.actuator_forcerange)
            if fr.size == 0:
                return None
            max_abs = float(np.max(np.abs(fr)))
            if not np.isfinite(max_abs) or max_abs <= 0.0:
                return None
            margin = max(0.1, 0.1 * max_abs)
            return -max_abs - margin, max_abs + margin
        except Exception:
            return None

    def _compute_lift_zero_offset(self):
        if self.env is None:
            return 0.0

        try:
            cube_body_id = mujoco.mj_name2id(self.env.model, mujoco.mjtObj.mjOBJ_BODY, "target_cube")
            if cube_body_id < 0:
                return 0.0

            cube_center_z = float(self.env.data.xpos[cube_body_id][2])

            tactile_site_z = []
            for sensor_name in self.active_sensor_names:
                s_lower = str(sensor_name).lower()
                if ("tactile" not in s_lower) and ("touch" not in s_lower):
                    continue

                sensor_id = mujoco.mj_name2id(self.env.model, mujoco.mjtObj.mjOBJ_SENSOR, sensor_name)
                if sensor_id < 0:
                    continue

                site_id = int(self.env.model.sensor_objid[sensor_id])
                if 0 <= site_id < self.env.model.nsite:
                    tactile_site_z.append(float(self.env.data.site_xpos[site_id][2]))

            if not tactile_site_z:
                return 0.0

            mean_tactile_z = float(np.mean(tactile_site_z))
            return cube_center_z - mean_tactile_z
        except Exception:
            return 0.0

    def init_env(self):
        with self.state.lock:
            xml_rel_path = self.state.xml_file
            render_w = self.state.render_w
            render_h = self.state.render_h
            scenario_id = getattr(self.state, "scenario_id", "manual_hold")
            
        print(f"[Physics] Loading env: {xml_rel_path}")
        xml_path = f'{ASSETS_DIR}/{xml_rel_path}'
        available_sensors = self._available_sensor_names_from_xml(xml_path)
        active_config = {k: v for k, v in self.test_config.items() if k in available_sensors}
        discovered_torques = sorted([
            s for s in available_sensors
            if s.startswith("torque_") and (("left" in s) or ("right" in s))
        ])
        for sensor_name in discovered_torques:
            if sensor_name not in active_config:
                active_config[sensor_name] = {"model": "ideal"}
        if not active_config:
            active_config = {
                "tactile_left_tip": {"model": "N1_normal", "channel": 0},
                "tactile_right_tip": {"model": "N1_normal", "channel": 0},
            }

        self.active_sensor_names = list(active_config.keys())
        torque_channels = sorted([
            s for s in self.active_sensor_names
            if s.startswith("torque_") and (("left" in s) or ("right" in s))
        ])
        history_maxlen = self.state.plot_data["time"].maxlen if "time" in self.state.plot_data else None
        adc_bounds = self._sensor_measurement_bounds(active_config)
        force_bounds = self._sensor_force_bounds(active_config)
        with self.state.lock:
            # Clear all historical traces on XML/scenario re-init to avoid mixing old and new runs.
            for deque_buf in self.state.plot_data.values():
                deque_buf.clear()

            self.state.torque_channels = torque_channels
            if history_maxlen is None:
                self.state.torque_data = {
                    k: collections.deque(maxlen=None)
                    for k in torque_channels
                }
            else:
                self.state.torque_data = {
                    k: collections.deque([0.0] * history_maxlen, maxlen=history_maxlen)
                    for k in torque_channels
                }
            if adc_bounds is not None:
                self.state.adc_y_min, self.state.adc_y_max = adc_bounds
            if force_bounds is not None:
                self.state.force_y_min, self.state.force_y_max = force_bounds

        xml_string = generate_active_xml(
            xml_path,
            self.active_sensor_names,
            fingertip_solref="0.015 1",        
            fingertip_solimp="0.95 0.99 0.001 0.5 2"  
        )
        
        self.env = PinchTaskEnv(xml_string, active_config)
        
        if self.renderer is not None:
            self.renderer.close()
            self.renderer = None
            
        try:
            self.renderer = mujoco.Renderer(self.env.model, height=render_h, width=render_w)
            self.free_camera = mujoco.MjvCamera()
            mujoco.mjv_defaultCamera(self.free_camera)
        except Exception as e:
            print("Could not initialize renderer:", e)
            
        self.env.reset()
        self.lift_zero_offset = self._compute_lift_zero_offset()
        torque_bounds = self._torque_default_bounds_from_model()
        if torque_bounds is not None:
            with self.state.lock:
                self.state.torque_y_min, self.state.torque_y_max = torque_bounds
        nu = self.env.model.nu
        self.scenario_player.configure(
            scenario_id=scenario_id,
            xml_rel_path=xml_rel_path,
            nu=nu,
        )
        self._active_scenario_id = self.scenario_player.scenario_id

        camera_cfg = get_scenario(self._active_scenario_id).default_camera
        if camera_cfg:
            with self.state.lock:
                self.state.camera_azimuth = float(camera_cfg.get("azimuth", self.state.camera_azimuth))
                self.state.camera_elevation = float(camera_cfg.get("elevation", self.state.camera_elevation))
                self.state.camera_distance = float(camera_cfg.get("distance", self.state.camera_distance))
                lookat = camera_cfg.get("lookat", None)
                if isinstance(lookat, (list, tuple)) and len(lookat) >= 3:
                    self.state.camera_lookat_x = float(lookat[0])
                    self.state.camera_lookat_y = float(lookat[1])
                    self.state.camera_lookat_z = float(lookat[2])
        self.sys_time = 0.0

    def init_controllers(self):
        with self.state.lock:
            t_type = self.state.controller_type
            limit = self.state.out_limit
            m_vel = self.state.max_vel
            kp, ki, kd = self.state.pid_kp, self.state.pid_ki, self.state.pid_kd
            H = int(self.state.mpc_horizon)
            q, r = self.state.mpc_q, self.state.mpc_r
            lf, ld = self.state.mpc_lf, self.state.mpc_ld
            target = self.state.target_force
            
        if t_type == "PID":
            self.ctrl_left = PIDController(kp, ki, kd, target, limit, m_vel)
            self.ctrl_right = PIDController(kp, ki, kd, target, limit, m_vel)
        else:
            self.ctrl_left = RobustGraspMPC(horizon=H, output_limit=limit, max_velocity=m_vel)
            self.ctrl_right = RobustGraspMPC(horizon=H, output_limit=limit, max_velocity=m_vel)
            self.ctrl_left.Q, self.ctrl_left.R = q, r
            self.ctrl_right.Q, self.ctrl_right.R = q, r
            self.ctrl_left.L_f, self.ctrl_left.L_d = lf, ld
            self.ctrl_right.L_f, self.ctrl_right.L_d = lf, ld

    def sync_controller_params(self):
        with self.state.lock:
            ctrl_type = self.state.controller_type
            control_mode = getattr(self.state, "control_mode", "Force")
            target = self.state.target_force
            pos_target = getattr(self.state, "position_target", 0.0)
            lift_target = float(getattr(self.state, "lift_target", -0.035))
            prox_w = float(getattr(self.state, "topology_prox_weight", 0.6))
            dist_w = float(getattr(self.state, "topology_dist_weight", 0.4))
            bal_gain = float(getattr(self.state, "topology_balance_gain", 0.15))
            cross_gain = float(getattr(self.state, "topology_cross_coupling", 0.10))
            self.ctrl_left.output_limit = self.state.out_limit
            self.ctrl_right.output_limit = self.state.out_limit
            if ctrl_type == "PID":
                self.ctrl_left.kp, self.ctrl_right.kp = self.state.pid_kp, self.state.pid_kp
                self.ctrl_left.ki, self.ctrl_right.ki = self.state.pid_ki, self.state.pid_ki
                self.ctrl_left.kd, self.ctrl_right.kd = self.state.pid_kd, self.state.pid_kd
            else:
                self.ctrl_left.Q, self.ctrl_right.Q = self.state.mpc_q, self.state.mpc_q
                self.ctrl_left.R, self.ctrl_right.R = self.state.mpc_r, self.state.mpc_r
                self.ctrl_left.L_f, self.ctrl_right.L_f = self.state.mpc_lf, self.state.mpc_lf
                self.ctrl_left.L_d, self.ctrl_right.L_d = self.state.mpc_ld, self.state.mpc_ld
            return {
                "target_force": target,
                "control_type": ctrl_type,
                "control_mode": control_mode,
                "position_target": pos_target,
                "lift_target": lift_target,
                "prox_weight": prox_w,
                "dist_weight": dist_w,
                "balance_gain": bal_gain,
                "cross_gain": cross_gain,
            }

    @staticmethod
    def _normalize_pair(a, b):
        s = abs(a) + abs(b)
        if s <= 1e-9:
            return 0.5, 0.5
        return a / s, b / s

    def _topology_joint_offsets(self, cmd_left, cmd_right, f_left, f_right, model_cfg):
        prox_w, dist_w = self._normalize_pair(model_cfg["prox_weight"], model_cfg["dist_weight"])
        bal_gain = model_cfg["balance_gain"]
        cross_gain = model_cfg["cross_gain"]

        imbalance = f_left - f_right
        left_balance = -bal_gain * imbalance
        right_balance = bal_gain * imbalance

        left_cmd = cmd_left + left_balance + (cross_gain * cmd_right)
        right_cmd = cmd_right + right_balance + (cross_gain * cmd_left)

        offsets = {}
        left_joints = self.joint_map["left"]["j"]
        right_joints = self.joint_map["right"]["j"]
        left_dirs = self.joint_map["left"]["dir"]
        right_dirs = self.joint_map["right"]["dir"]

        if not isinstance(left_dirs, (list, tuple)):
            left_dirs = [float(left_dirs)] * len(left_joints)
        if not isinstance(right_dirs, (list, tuple)):
            right_dirs = [float(right_dirs)] * len(right_joints)

        if len(left_joints) > 0:
            offsets[left_joints[0]] = left_cmd * float(left_dirs[0]) * prox_w
        if len(left_joints) > 1:
            offsets[left_joints[1]] = left_cmd * float(left_dirs[1]) * dist_w

        if len(right_joints) > 0:
            offsets[right_joints[0]] = right_cmd * float(right_dirs[0]) * prox_w
        if len(right_joints) > 1:
            offsets[right_joints[1]] = right_cmd * float(right_dirs[1]) * dist_w

        return offsets

    def _direct_joint_offsets(self, cmd_left, cmd_right):
        offsets = {}

        left_joints = self.joint_map["left"]["j"]
        right_joints = self.joint_map["right"]["j"]
        left_dirs = self.joint_map["left"]["dir"]
        right_dirs = self.joint_map["right"]["dir"]

        if not isinstance(left_dirs, (list, tuple)):
            left_dirs = [float(left_dirs)] * len(left_joints)
        if not isinstance(right_dirs, (list, tuple)):
            right_dirs = [float(right_dirs)] * len(right_joints)

        for j_idx, j_dir in zip(left_joints, left_dirs):
            offsets[int(j_idx)] = float(cmd_left) * float(j_dir)
        for j_idx, j_dir in zip(right_joints, right_dirs):
            offsets[int(j_idx)] = float(cmd_right) * float(j_dir)

        return offsets

    def capture_frame(self):
        if self.renderer is None: return
        try:
            with self.state.lock:
                camera_mode = getattr(self.state, "camera_mode", "auto")
                camera_id = int(getattr(self.state, "camera_id", 0))
                azimuth = float(getattr(self.state, "camera_azimuth", 90.0))
                elevation = float(getattr(self.state, "camera_elevation", -15.0))
                distance = float(getattr(self.state, "camera_distance", 0.5))
                lookat_x = float(getattr(self.state, "camera_lookat_x", 0.0))
                lookat_y = float(getattr(self.state, "camera_lookat_y", 0.0))
                lookat_z = float(getattr(self.state, "camera_lookat_z", 0.05))

            if self.free_camera is None:
                self.free_camera = mujoco.MjvCamera()
                mujoco.mjv_defaultCamera(self.free_camera)

            self.free_camera.azimuth = azimuth
            self.free_camera.elevation = elevation
            self.free_camera.distance = max(0.01, distance)
            self.free_camera.lookat[:] = np.array([lookat_x, lookat_y, lookat_z], dtype=np.float64)

            use_fixed = False
            if camera_mode == "fixed":
                use_fixed = self.env.model.ncam > 0
            elif camera_mode == "free":
                use_fixed = False
            else:
                use_fixed = self.env.model.ncam > 0

            if use_fixed:
                max_cam = max(0, self.env.model.ncam - 1)
                cam_id = int(np.clip(camera_id, 0, max_cam))
                self.renderer.update_scene(self.env.data, camera=cam_id)
            else:
                self.renderer.update_scene(self.env.data, camera=self.free_camera)
                
            pixels = self.renderer.render() # (H, W, 3) uint8
            
            # DearPyGui dynamics textures expect RGBA float32 from 0.0 to 1.0
            rgba = np.ones((self.state.render_h, self.state.render_w, 4), dtype=np.float32)
            rgba[:, :, :3] = pixels / 255.0
            flat = rgba.flatten()
            
            with self.state.lock:
                self.state.frame_buffer = flat
                self.state.frame_ready = True
                
        except Exception as e:
            # Only print occasionally to not flood console
            pass

    def run(self):
        # Wait until XML is set by the UI thread
        while True:
            with self.state.lock:
                if self.state.xml_file: break
            time.sleep(0.1)
            
        self.init_env()
        self.init_controllers()
        
        with self.state.lock:
            last_ctrl_type = self.state.controller_type
            
        while True:
            with self.state.lock:
                mode = self.state.mode
                reset_flag = self.state.reset_flag
                curr_ctrl = self.state.controller_type
                
            if reset_flag:
                self.init_env()
                self.init_controllers()
                with self.state.lock:
                    self.state.reset_flag = False
                    
            if curr_ctrl != last_ctrl_type:
                self.init_controllers()
                last_ctrl_type = curr_ctrl
                
            if mode == "pause":
                time.sleep(0.05)
                continue

            control_cfg = self.sync_controller_params()
            with self.state.lock:
                scenario_id = getattr(self.state, "scenario_id", "manual_hold")
                xml_rel_path = self.state.xml_file
            if scenario_id != self._active_scenario_id:
                self.scenario_player.configure(
                    scenario_id=scenario_id,
                    xml_rel_path=xml_rel_path,
                    nu=self.env.model.nu,
                )
                self._active_scenario_id = self.scenario_player.scenario_id

            target = control_cfg["target_force"]
            ctrl_type = control_cfg["control_type"]
            control_mode = control_cfg["control_mode"]
            position_target = control_cfg["position_target"]
            obs = self.env._get_observations()
            
            f_l, f_r, adc_l, adc_r = 0.0, 0.0, 0.0, 0.0
            tactile_left_key, tactile_right_key = self._pick_tactile_pair(obs)

            if tactile_left_key:
                left_scalar = self._obs_scalar(obs, tactile_left_key)
                if left_scalar is not None:
                    adc_l = left_scalar
                    if tactile_left_key in self.env.sensor_processors:
                        f_l = self.env.sensor_processors[tactile_left_key].infer_force(adc_l)
                    else:
                        f_l = adc_l

            if tactile_right_key:
                right_scalar = self._obs_scalar(obs, tactile_right_key)
                if right_scalar is not None:
                    adc_r = right_scalar
                    if tactile_right_key in self.env.sensor_processors:
                        f_r = self.env.sensor_processors[tactile_right_key].infer_force(adc_r)
                    else:
                        f_r = adc_r
                
            diff = abs(f_l - f_r)
            max_f = max(f_l, f_r)
            avg_f = (f_l + f_r) / 2.0
            blend = np.clip(diff / 0.5, 0.0, 1.0)
            smart_force = (blend * max_f) + ((1.0 - blend) * avg_f)

            if control_mode == "Position":
                u_l = float(position_target)
                u_r = float(position_target)
            else:
                if ctrl_type == "PID":
                    u_l = self.ctrl_left.update(smart_force, 1.0/self.control_rate, target)
                    u_r = self.ctrl_right.update(smart_force, 1.0/self.control_rate, target)
                else:
                    horizon_targets = [target] * getattr(self.ctrl_left, 'N', 4)
                    u_l = self.ctrl_left.update(smart_force, 1.0/self.control_rate, target_force=horizon_targets)
                    u_r = self.ctrl_right.update(smart_force, 1.0/self.control_rate, target_force=horizon_targets)
                
            action = self.scenario_player.sample(self.sys_time)
            if action.shape[0] >= 1 and self._active_scenario_id == "manual_hold":
                action[0] = float(control_cfg.get("lift_target", action[0])) + float(self.lift_zero_offset)

            joint_offsets = {}
            if self.env.model.nu >= 5:
                if control_mode == "Position":
                    joint_offsets = self._direct_joint_offsets(u_l, u_r)
                else:
                    joint_offsets = self._topology_joint_offsets(u_l, u_r, f_l, f_r, control_cfg)
                for idx, delta in joint_offsets.items():
                    if 0 <= idx < action.shape[0]:
                        action[idx] += delta

            joint_offset_named = {}
            for idx, delta in joint_offsets.items():
                act_name = mujoco.mj_id2name(self.env.model, mujoco.mjtObj.mjOBJ_ACTUATOR, idx)
                key = act_name if act_name else f"act_{idx}"
                joint_offset_named[key] = float(delta)
                
            for _ in range(self.control_steps):
                self.env.step(action)
                self.sys_time += self.sim_dt
                
            self.capture_frame()

            with self.state.lock:
                self.state.plot_data["time"].append(self.sys_time)
                self.state.plot_data["target_force"].append(target)
                self.state.plot_data["meas_force"].append(smart_force)
                self.state.plot_data["adc_left"].append(adc_l)
                self.state.plot_data["adc_right"].append(adc_r)
                
                left_torques = [
                    self._torque_scalar(obs, "torque_left_j1"),
                    self._torque_scalar(obs, "torque_left_j2"),
                ]
                right_torques = [
                    self._torque_scalar(obs, "torque_right_j1"),
                    self._torque_scalar(obs, "torque_right_j2"),
                ]
                left_torques = [v for v in left_torques if v is not None]
                right_torques = [v for v in right_torques if v is not None]
                trq_l = float(np.mean(left_torques)) if left_torques else 0.0
                trq_r = float(np.mean(right_torques)) if right_torques else 0.0
                self.state.plot_data["trq_left"].append(trq_l)
                self.state.plot_data["trq_right"].append(trq_r)

                for channel in self.state.torque_channels:
                    val = self._torque_scalar(obs, channel)
                    self.state.torque_data[channel].append(float(val) if val is not None else 0.0)

                self.state.debug_info = {
                    "mode": str(control_mode),
                    "controller": str(ctrl_type),
                    "target_force": float(target),
                    "smart_force": float(smart_force),
                    "left_force": float(f_l),
                    "right_force": float(f_r),
                    "cmd_left": float(u_l),
                    "cmd_right": float(u_r),
                    "position_target": float(position_target),
                    "lift_target": float(control_cfg.get("lift_target", 0.0)),
                    "lift_zero_offset": float(self.lift_zero_offset),
                    "scenario_id": str(self._active_scenario_id),
                    "active_torque_channels": list(self.state.torque_channels),
                    "joint_offsets": joint_offset_named,
                }
                
                self.state.plot_data["ctrl_error"].append(self.ctrl_left.last_error)
                self.state.plot_data["ctrl_total"].append(self.ctrl_left.last_output)
                self.state.plot_data["ctrl_p"].append(self.ctrl_left.last_p)
                self.state.plot_data["ctrl_i"].append(self.ctrl_left.last_i)
                self.state.plot_data["ctrl_d"].append(self.ctrl_left.last_d)

            time.sleep(0.005)
