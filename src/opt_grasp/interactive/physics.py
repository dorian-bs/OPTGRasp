import time
import threading
import numpy as np
import mujoco
import xml.etree.ElementTree as ET
import collections
import scipy.io as sio

from opt_grasp.config.settings import ASSETS_DIR
from opt_grasp.config.settings import DATA_DIR
from opt_grasp.config.settings import CONTROLLER_CONFIG_DIR
from opt_grasp.utils.xml_generator import generate_active_xml
from opt_grasp.envs.pinch_env import PinchTaskEnv
from opt_grasp.control.controllers import PIDController, RobustGraspMPC, tune_pid
from opt_grasp.interactive.scenarios import (
    ScenarioPlayer,
    get_scenario,
    default_camera_for_xml,
    infer_gripper_force_sign,
    infer_sensor_force_signs,
)
from opt_grasp.interactive.topology import (
    BilateralTopology,
    SingleActuatorTopology,
    infer_gripper_topology,
)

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
        self.gripper_topology = None
        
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
        self.lift_actuator_idx = None
        self.gripper_actuator_idx = None
        self.lift_cmd_state = None
        self.lift_cmd_vel = 0.0
        self.lift_ctrl_min = -np.inf
        self.lift_ctrl_max = np.inf
        self.lift_max_vel = 0.06
        self.lift_max_acc = 0.35
        self.gripper_force_sign = 1.0
        self.tactile_force_sign = 1.0
        self.sensor_force_signs = {}
        self._last_xml_rel_path = None

    def _detect_actuator_layout(self):
        self.lift_actuator_idx = None
        self.gripper_actuator_idx = None

        if self.env is None or self.env.model is None:
            return

        try:
            nu = int(self.env.model.nu)
            for idx in range(nu):
                name = mujoco.mj_id2name(self.env.model, mujoco.mjtObj.mjOBJ_ACTUATOR, idx)
                lname = str(name or "").lower()
                if self.lift_actuator_idx is None and "lift" in lname:
                    self.lift_actuator_idx = idx

            if nu < 5:
                for idx in range(nu):
                    name = mujoco.mj_id2name(self.env.model, mujoco.mjtObj.mjOBJ_ACTUATOR, idx)
                    lname = str(name or "").lower()
                    if "finger" in lname or "grip" in lname:
                        self.gripper_actuator_idx = idx
                        break
                if self.gripper_actuator_idx is None and nu == 1:
                    self.gripper_actuator_idx = 0
        except Exception:
            self.lift_actuator_idx = None
            self.gripper_actuator_idx = None

    def _refresh_lift_control_bounds(self):
        self.lift_ctrl_min = -np.inf
        self.lift_ctrl_max = np.inf

        if self.env is None or self.env.model is None or self.lift_actuator_idx is None:
            return

        try:
            idx = int(self.lift_actuator_idx)
            ctrlrange = np.array(self.env.model.actuator_ctrlrange[idx], dtype=np.float64)
            self.lift_ctrl_min = float(ctrlrange[0])
            self.lift_ctrl_max = float(ctrlrange[1])
        except Exception:
            self.lift_ctrl_min = -np.inf
            self.lift_ctrl_max = np.inf

    def _init_lift_command_state(self):
        self.lift_cmd_vel = 0.0
        if self.env is None or self.env.data is None or self.lift_actuator_idx is None:
            self.lift_cmd_state = None
            return

        try:
            idx = int(self.lift_actuator_idx)
            curr = float(self.env.data.ctrl[idx])
        except Exception:
            curr = 0.0

        self.lift_cmd_state = float(np.clip(curr, self.lift_ctrl_min, self.lift_ctrl_max))

    def _step_lift_command(self, desired, dt):
        if dt <= 0.0:
            dt = 1.0 / max(self.control_rate, 1e-6)

        desired = float(np.clip(desired, self.lift_ctrl_min, self.lift_ctrl_max))

        if self.lift_cmd_state is None:
            self.lift_cmd_state = desired
            self.lift_cmd_vel = 0.0
            return desired

        curr = float(self.lift_cmd_state)
        err = desired - curr
        if abs(err) < 1e-6:
            self.lift_cmd_state = desired
            self.lift_cmd_vel = 0.0
            return desired

        v_target = float(np.clip(err / dt, -self.lift_max_vel, self.lift_max_vel))
        max_dv = float(max(1e-6, self.lift_max_acc * dt))
        v_next = float(np.clip(v_target, self.lift_cmd_vel - max_dv, self.lift_cmd_vel + max_dv))

        nxt = float(curr + v_next * dt)
        if (err > 0.0 and nxt > desired) or (err < 0.0 and nxt < desired):
            nxt = desired
            v_next = 0.0

        nxt = float(np.clip(nxt, self.lift_ctrl_min, self.lift_ctrl_max))
        self.lift_cmd_state = nxt
        self.lift_cmd_vel = v_next
        return nxt

    def _map_gripper_command_to_ctrl(self, grip_cmd, actuator_idx=None):
        idx = self.gripper_actuator_idx if actuator_idx is None else actuator_idx
        if self.env is None or self.env.model is None or idx is None:
            return float(grip_cmd)

        idx = int(idx)
        try:
            ctrlrange = np.array(self.env.model.actuator_ctrlrange[idx], dtype=np.float64)
            cmin, cmax = float(ctrlrange[0]), float(ctrlrange[1])
        except Exception:
            return float(grip_cmd)

        with self.state.lock:
            out_limit = float(max(1e-6, abs(getattr(self.state, "out_limit", 0.6))))

        cmd_norm = float(np.clip(float(grip_cmd) / out_limit, -1.0, 1.0))
        mapped = cmin + (0.5 * (cmd_norm + 1.0) * (cmax - cmin))
        return float(np.clip(mapped, cmin, cmax))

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
            if self.lift_actuator_idx is not None and self.env.model is not None:
                idx = int(self.lift_actuator_idx)
                ctrlrange = np.array(self.env.model.actuator_ctrlrange[idx], dtype=np.float64)
                cmin, cmax = float(ctrlrange[0]), float(ctrlrange[1])

                if cmin <= 0.0 <= cmax:
                    return 0.0

                if (cmin >= 0.0 and cmax > 0.0) or (cmax <= 0.0 and cmin < 0.0):
                    return 0.5 * (cmin + cmax)
        except Exception:
            pass
        return 0.0

    def init_env(self):
        with self.state.lock:
            xml_rel_path = self.state.xml_file
            render_w = self.state.render_w
            render_h = self.state.render_h
            scenario_id = getattr(self.state, "scenario_id", "manual_hold")
            preserve_camera_on_reset = bool(getattr(self.state, "preserve_camera_on_reset", False))
            
        print(f"[Physics] Loading env: {xml_rel_path}")
        xml_path = f'{ASSETS_DIR}/{xml_rel_path}'
        try:
            xml_root = ET.parse(xml_path).getroot()
            has_include = any(child.tag == "include" for child in list(xml_root))
        except Exception:
            has_include = False
        available_sensors = self._available_sensor_names_from_xml(xml_path)
        active_config = {k: v for k, v in self.test_config.items() if k in available_sensors}
        xml_rel_lower = str(xml_rel_path).lower()
        if "mujoco_menagerie/robotiq_2f85_v4" in xml_rel_lower:
            for tactile_key in ("tactile_left_tip", "tactile_right_tip"):
                if tactile_key in active_config:
                    active_config[tactile_key] = {"model": "ideal"}
        discovered_plot_channels = sorted([
            s for s in available_sensors
            if s.startswith("torque_") or s.startswith("tendon_")
        ])
        for sensor_name in discovered_plot_channels:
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
            if s.startswith("torque_") or s.startswith("tendon_")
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
        
        if has_include:
            self.env = PinchTaskEnv(xml_string, active_config, xml_path=xml_path)
        else:
            self.env = PinchTaskEnv(xml_string, active_config)

        self.gripper_force_sign = float(infer_gripper_force_sign(xml_rel_path))
        self.sensor_force_signs = infer_sensor_force_signs(
            xml_rel_path,
            self.active_sensor_names,
            default_sign=1.0,
        )
        self.tactile_force_sign = float(self.sensor_force_signs.get("__tactile__", 1.0))
        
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
        self._detect_actuator_layout()
        self.gripper_topology = infer_gripper_topology(
            self.env.model,
            xml_rel_path=xml_rel_path,
            lift_actuator_idx=self.lift_actuator_idx,
            fallback_gripper_idx=self.gripper_actuator_idx,
        )
        self._refresh_lift_control_bounds()
        self._init_lift_command_state()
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

        keep_current_camera = (
            preserve_camera_on_reset
            and self._last_xml_rel_path is not None
            and str(self._last_xml_rel_path) == str(xml_rel_path)
        )
        if not keep_current_camera:
            camera_cfg = default_camera_for_xml(xml_rel_path)
            if not camera_cfg:
                camera_cfg = get_scenario(self._active_scenario_id).default_camera
            if camera_cfg:
                with self.state.lock:
                    self.state.camera_mode = "free"
                    self.state.camera_azimuth = float(camera_cfg.get("azimuth", self.state.camera_azimuth))
                    self.state.camera_elevation = float(camera_cfg.get("elevation", self.state.camera_elevation))
                    self.state.camera_distance = float(camera_cfg.get("distance", self.state.camera_distance))
                    lookat = camera_cfg.get("lookat", None)
                    if isinstance(lookat, (list, tuple)) and len(lookat) >= 3:
                        self.state.camera_lookat_x = float(lookat[0])
                        self.state.camera_lookat_y = float(lookat[1])
                        self.state.camera_lookat_z = float(lookat[2])

        with self.state.lock:
            self.state.preserve_camera_on_reset = False
        self._last_xml_rel_path = str(xml_rel_path)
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
            self.ctrl_left.max_velocity = self.state.max_vel
            self.ctrl_right.max_velocity = self.state.max_vel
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

    @staticmethod
    def _distribute_side_command(cmd, actuator_indices, actuator_dirs, prox_w=None, dist_w=None):
        offsets = {}
        if not actuator_indices:
            return offsets

        n = len(actuator_indices)
        dirs = list(actuator_dirs) if isinstance(actuator_dirs, (list, tuple)) else [float(actuator_dirs)] * n
        if len(dirs) < n:
            dirs = dirs + [float(dirs[-1] if dirs else 1.0)] * (n - len(dirs))

        if prox_w is None or dist_w is None:
            weights = [1.0] * n
        else:
            if n == 1:
                weights = [1.0]
            else:
                residual = float(dist_w)
                tail = n - 1
                per_tail = residual / max(1, tail)
                weights = [float(prox_w)] + [float(per_tail)] * tail

        for idx, direction, weight in zip(actuator_indices, dirs, weights):
            offsets[int(idx)] = float(cmd) * float(direction) * float(weight)
        return offsets

    def _topology_joint_offsets(self, cmd_left, cmd_right, f_left, f_right, model_cfg):
        if not isinstance(self.gripper_topology, BilateralTopology):
            return {}

        prox_w, dist_w = self._normalize_pair(model_cfg["prox_weight"], model_cfg["dist_weight"])
        bal_gain = model_cfg["balance_gain"]
        cross_gain = model_cfg["cross_gain"]

        imbalance = f_left - f_right
        left_balance = -bal_gain * imbalance
        right_balance = bal_gain * imbalance

        left_cmd = cmd_left + left_balance + (cross_gain * cmd_right)
        right_cmd = cmd_right + right_balance + (cross_gain * cmd_left)

        offsets = {}
        offsets.update(
            self._distribute_side_command(
                left_cmd,
                self.gripper_topology.left_indices,
                self.gripper_topology.left_dirs,
                prox_w=prox_w,
                dist_w=dist_w,
            )
        )
        offsets.update(
            self._distribute_side_command(
                right_cmd,
                self.gripper_topology.right_indices,
                self.gripper_topology.right_dirs,
                prox_w=prox_w,
                dist_w=dist_w,
            )
        )

        return offsets

    def _direct_joint_offsets(self, cmd_left, cmd_right):
        if not isinstance(self.gripper_topology, BilateralTopology):
            return {}

        offsets = {}
        offsets.update(
            self._distribute_side_command(
                cmd_left,
                self.gripper_topology.left_indices,
                self.gripper_topology.left_dirs,
            )
        )
        offsets.update(
            self._distribute_side_command(
                cmd_right,
                self.gripper_topology.right_indices,
                self.gripper_topology.right_dirs,
            )
        )

        return offsets

    def _compute_force_observation(self, obs):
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

        f_l = float(self.tactile_force_sign * f_l)
        f_r = float(self.tactile_force_sign * f_r)

        diff = abs(f_l - f_r)
        max_f = max(f_l, f_r)
        avg_f = (f_l + f_r) / 2.0
        blend = np.clip(diff / 0.5, 0.0, 1.0)
        smart_force = (blend * max_f) + ((1.0 - blend) * avg_f)
        return float(f_l), float(f_r), float(adc_l), float(adc_r), float(smart_force)

    def _snapshot_env_state(self):
        snap = {
            "qpos": np.array(self.env.data.qpos, copy=True),
            "qvel": np.array(self.env.data.qvel, copy=True),
            "ctrl": np.array(self.env.data.ctrl, copy=True),
            "time": float(self.env.data.time),
            "sys_time": float(self.sys_time),
            "lift_cmd_state": self.lift_cmd_state,
            "lift_cmd_vel": float(self.lift_cmd_vel),
        }
        if self.env.model.na > 0:
            snap["act"] = np.array(self.env.data.act, copy=True)
        else:
            snap["act"] = None
        return snap

    def _restore_env_state(self, snap):
        self.env.data.qpos[:] = snap["qpos"]
        self.env.data.qvel[:] = snap["qvel"]
        self.env.data.ctrl[:] = snap["ctrl"]
        if snap.get("act") is not None and self.env.model.na > 0:
            self.env.data.act[:] = snap["act"]
        self.env.data.time = float(snap.get("time", 0.0))
        mujoco.mj_forward(self.env.model, self.env.data)
        self.sys_time = float(snap.get("sys_time", self.sys_time))
        self.lift_cmd_state = snap.get("lift_cmd_state", self.lift_cmd_state)
        self.lift_cmd_vel = float(snap.get("lift_cmd_vel", self.lift_cmd_vel))

    def _evaluate_pid_candidate(self, gains, target_force, control_cfg, horizon_steps=80):
        pid_cfg = gains.get("ui_pid", {})
        kp = float(pid_cfg.get("kp", 0.02))
        ki = float(pid_cfg.get("ki", 0.001))
        kd = float(pid_cfg.get("kd", 0.002))

        pid_left = PIDController(kp, ki, kd, target_force, self.state.out_limit, self.state.max_vel)
        pid_right = PIDController(kp, ki, kd, target_force, self.state.out_limit, self.state.max_vel)

        snap = self._snapshot_env_state()
        base_action = np.array(self.env.data.ctrl, dtype=np.float64, copy=True)
        total_sq_err = 0.0

        try:
            for _ in range(int(max(10, horizon_steps))):
                obs = self.env._get_observations()
                f_l, f_r, _, _, smart_force = self._compute_force_observation(obs)
                err = float(target_force - smart_force)
                total_sq_err += err * err

                u_l = pid_left.update(smart_force, 1.0 / self.control_rate, target_force)
                u_r = pid_right.update(smart_force, 1.0 / self.control_rate, target_force)
                u_l = float(self.gripper_force_sign * float(u_l))
                u_r = float(self.gripper_force_sign * float(u_r))

                action = np.array(base_action, copy=True)

                joint_offsets = {}
                if isinstance(self.gripper_topology, BilateralTopology):
                    joint_offsets = self._topology_joint_offsets(u_l, u_r, f_l, f_r, control_cfg)
                    for idx, delta in joint_offsets.items():
                        if 0 <= idx < action.shape[0]:
                            action[idx] += delta
                elif isinstance(self.gripper_topology, SingleActuatorTopology):
                    g_idx = int(self.gripper_topology.gripper_index)
                    if 0 <= g_idx < action.shape[0]:
                        action[g_idx] = self._map_gripper_command_to_ctrl(0.5 * (float(u_l) + float(u_r)), actuator_idx=g_idx)

                for _step in range(self.control_steps):
                    self.env.step(action)

            return float(total_sq_err / max(1, int(horizon_steps)))
        except Exception:
            return 1e9
        finally:
            self._restore_env_state(snap)

    def _run_pid_optimization(self, control_cfg):
        with self.state.lock:
            if getattr(self.state, "pid_optimizing", False):
                self.state.pid_optimize_request = False
                return
            self.state.pid_optimizing = True
            self.state.pid_optimize_status = "running"
            target_force = float(getattr(self.state, "target_force", 1.5))
            xml_rel_path = str(getattr(self.state, "xml_file", ""))
            trials = int(max(5, getattr(self.state, "pid_optimize_trials", 20)))
            baseline_kp = float(getattr(self.state, "pid_kp", 0.02))
            baseline_ki = float(getattr(self.state, "pid_ki", 0.001))
            baseline_kd = float(getattr(self.state, "pid_kd", 0.002))
            kp_bounds = (
                float(getattr(self.state, "pid_kp_min", 1e-4)),
                float(getattr(self.state, "pid_kp_max", 5e-1)),
            )
            ki_bounds = (
                float(getattr(self.state, "pid_ki_min", 1e-5)),
                float(getattr(self.state, "pid_ki_max", 5e-1)),
            )
            kd_bounds = (
                float(getattr(self.state, "pid_kd_min", 1e-6)),
                float(getattr(self.state, "pid_kd_max", 1e-1)),
            )

        baseline_kp = float(np.clip(baseline_kp, kp_bounds[0], kp_bounds[1]))
        baseline_ki = float(np.clip(baseline_ki, ki_bounds[0], ki_bounds[1]))
        baseline_kd = float(np.clip(baseline_kd, kd_bounds[0], kd_bounds[1]))
        baseline_cost = self._evaluate_pid_candidate(
            {"ui_pid": {"kp": baseline_kp, "ki": baseline_ki, "kd": baseline_kd}},
            target_force=target_force,
            control_cfg=control_cfg,
            horizon_steps=120,
        )

        try:
            cache_file = str(CONTROLLER_CONFIG_DIR / "pid_ui_cache.json")
            cfg_key = {
                "xml": xml_rel_path,
                "target_force": round(target_force, 4),
                "out_limit": round(float(getattr(self.state, "out_limit", 0.6)), 4),
                "max_vel": round(float(getattr(self.state, "max_vel", 2.0)), 4),
                "kp_bounds": [round(kp_bounds[0], 8), round(kp_bounds[1], 8)],
                "ki_bounds": [round(ki_bounds[0], 8), round(ki_bounds[1], 8)],
                "kd_bounds": [round(kd_bounds[0], 8), round(kd_bounds[1], 8)],
                "trials": int(trials),
            }

            def _eval(g):
                return self._evaluate_pid_candidate(g, target_force=target_force, control_cfg=control_cfg, horizon_steps=120)

            best = tune_pid(
                eval_callback=_eval,
                config_key=cfg_key,
                active_sensors=["ui_pid"],
                cache_file=cache_file,
                n_trials=trials,
                pid_bounds={
                    "kp": kp_bounds,
                    "ki": ki_bounds,
                    "kd": kd_bounds,
                },
                regularization_weight=0.02,
            )
            params = best.get("ui_pid", {})
            kp = float(params.get("kp", baseline_kp))
            ki = float(params.get("ki", baseline_ki))
            kd = float(params.get("kd", baseline_kd))

            kp = float(np.clip(kp, kp_bounds[0], kp_bounds[1]))
            ki = float(np.clip(ki, ki_bounds[0], ki_bounds[1]))
            kd = float(np.clip(kd, kd_bounds[0], kd_bounds[1]))

            tuned_cost = self._evaluate_pid_candidate(
                {"ui_pid": {"kp": kp, "ki": ki, "kd": kd}},
                target_force=target_force,
                control_cfg=control_cfg,
                horizon_steps=120,
            )
            improve_margin = 0.98
            accept_tuned = bool(np.isfinite(tuned_cost) and (tuned_cost < (improve_margin * baseline_cost)))

            with self.state.lock:
                if accept_tuned:
                    self.state.pid_kp = kp
                    self.state.pid_ki = ki
                    self.state.pid_kd = kd
                    self.state.pid_optimize_status = "done"
                else:
                    self.state.pid_kp = baseline_kp
                    self.state.pid_ki = baseline_ki
                    self.state.pid_kd = baseline_kd
                    self.state.pid_optimize_status = "done_kept_baseline"
        except Exception:
            with self.state.lock:
                self.state.pid_optimize_status = "error"
        finally:
            self.init_controllers()
            with self.state.lock:
                self.state.pid_optimize_request = False
                self.state.pid_optimizing = False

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
                self.capture_frame()
                with self.state.lock:
                    self.state.reset_flag = False
                    mode = self.state.mode
                    
            if curr_ctrl != last_ctrl_type:
                self.init_controllers()
                last_ctrl_type = curr_ctrl

            control_cfg = self.sync_controller_params()
            with self.state.lock:
                pid_opt_request = bool(getattr(self.state, "pid_optimize_request", False))
                ctrl_mode = str(getattr(self.state, "controller_type", "PID"))
            if pid_opt_request and ctrl_mode == "PID":
                self._run_pid_optimization(control_cfg)
                continue
            if pid_opt_request and ctrl_mode != "PID":
                with self.state.lock:
                    self.state.pid_optimize_request = False
                    self.state.pid_optimize_status = "idle"

            if mode == "pause":
                self.capture_frame()
                time.sleep(0.02)
                continue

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
            
            f_l, f_r, adc_l, adc_r, smart_force = self._compute_force_observation(obs)

            if control_mode == "Position":
                u_l = float(self.gripper_force_sign * float(position_target))
                u_r = float(self.gripper_force_sign * float(position_target))
            else:
                if ctrl_type == "PID":
                    u_l = self.ctrl_left.update(smart_force, 1.0/self.control_rate, target)
                    u_r = self.ctrl_right.update(smart_force, 1.0/self.control_rate, target)
                else:
                    horizon_targets = [target] * getattr(self.ctrl_left, 'N', 4)
                    u_l = self.ctrl_left.update(smart_force, 1.0/self.control_rate, target_force=horizon_targets)
                    u_r = self.ctrl_right.update(smart_force, 1.0/self.control_rate, target_force=horizon_targets)
                u_l = float(self.gripper_force_sign * float(u_l))
                u_r = float(self.gripper_force_sign * float(u_r))
                
            action = self.scenario_player.sample(self.sys_time)
            if (
                self.lift_actuator_idx is not None
                and action.shape[0] > int(self.lift_actuator_idx)
            ):
                lift_idx = int(self.lift_actuator_idx)
                if self._active_scenario_id == "manual_hold":
                    desired_lift = float(control_cfg.get("lift_target", action[lift_idx])) + float(self.lift_zero_offset)
                    action[lift_idx] = self._step_lift_command(desired_lift, 1.0 / self.control_rate)
                else:
                    action[lift_idx] = float(np.clip(action[lift_idx], self.lift_ctrl_min, self.lift_ctrl_max))
                    self.lift_cmd_state = float(action[lift_idx])
                    self.lift_cmd_vel = 0.0

            joint_offsets = {}
            if isinstance(self.gripper_topology, BilateralTopology):
                if control_mode == "Position":
                    joint_offsets = self._direct_joint_offsets(u_l, u_r)
                else:
                    joint_offsets = self._topology_joint_offsets(u_l, u_r, f_l, f_r, control_cfg)
                for idx, delta in joint_offsets.items():
                    if 0 <= idx < action.shape[0]:
                        action[idx] += delta
            elif isinstance(self.gripper_topology, SingleActuatorTopology):
                g_idx = int(self.gripper_topology.gripper_index)
                if 0 <= g_idx < action.shape[0]:
                    grip_cmd = 0.5 * (float(u_l) + float(u_r))
                    action[g_idx] = self._map_gripper_command_to_ctrl(grip_cmd, actuator_idx=g_idx)
            elif self.gripper_actuator_idx is not None and action.shape[0] > int(self.gripper_actuator_idx):
                grip_cmd = 0.5 * (float(u_l) + float(u_r))
                action[int(self.gripper_actuator_idx)] = self._map_gripper_command_to_ctrl(grip_cmd)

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
                left_torques = [
                    (float(self.sensor_force_signs.get("torque_left_j1", 1.0)) * left_torques[0]) if left_torques[0] is not None else None,
                    (float(self.sensor_force_signs.get("torque_left_j2", 1.0)) * left_torques[1]) if left_torques[1] is not None else None,
                ]
                right_torques = [
                    (float(self.sensor_force_signs.get("torque_right_j1", 1.0)) * right_torques[0]) if right_torques[0] is not None else None,
                    (float(self.sensor_force_signs.get("torque_right_j2", 1.0)) * right_torques[1]) if right_torques[1] is not None else None,
                ]
                left_torques = [v for v in left_torques if v is not None]
                right_torques = [v for v in right_torques if v is not None]
                trq_l = float(np.mean(left_torques)) if left_torques else 0.0
                trq_r = float(np.mean(right_torques)) if right_torques else 0.0
                self.state.plot_data["trq_left"].append(trq_l)
                self.state.plot_data["trq_right"].append(trq_r)

                for channel in self.state.torque_channels:
                    val = self._obs_scalar(obs, channel)
                    if val is None:
                        signed_val = 0.0
                    else:
                        signed_val = float(val) * float(self.sensor_force_signs.get(channel, 1.0))
                    self.state.torque_data[channel].append(float(signed_val))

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
                    "lift_cmd": float(self.lift_cmd_state if self.lift_cmd_state is not None else 0.0),
                    "lift_cmd_vel": float(self.lift_cmd_vel),
                    "lift_zero_offset": float(self.lift_zero_offset),
                    "gripper_force_sign": float(self.gripper_force_sign),
                    "tactile_force_sign": float(self.tactile_force_sign),
                    "gripper_topology": str(type(self.gripper_topology).__name__),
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
