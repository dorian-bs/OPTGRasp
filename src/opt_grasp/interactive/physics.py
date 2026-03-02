import time
import threading
import numpy as np
import mujoco

from opt_grasp.config.settings import ASSETS_DIR
from opt_grasp.utils.xml_generator import generate_active_xml
from opt_grasp.envs.pinch_env import PinchTaskEnv
from opt_grasp.control.controllers import PIDController, RobustGraspMPC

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
        self.base_action = None
        
        self.ctrl_left = None
        self.ctrl_right = None
        self.joint_map = {
            "left": {"j": [1, 2], "dir": -1.0},
            "right": {"j": [3, 4], "dir": 1.0}
        }
        
        # We rely on this basic configuration mapping that we previously established
        self.test_config = {
            "tactile_left_tip":  {"model": "N1_normal", "channel": 0},
            "tactile_right_tip": {"model": "N1_normal", "channel": 0},
            "torque_left_j1":    {"model": "ideal"},
            "torque_right_j1":   {"model": "ideal"}
        }
        self.sys_time = 0.0

    def init_env(self):
        with self.state.lock:
            xml_rel_path = self.state.xml_file
            render_w = self.state.render_w
            render_h = self.state.render_h
            
        print(f"[Physics] Loading env: {xml_rel_path}")
        xml_string = generate_active_xml(
            f'{ASSETS_DIR}/{xml_rel_path}', 
            list(self.test_config.keys()),
            fingertip_solref="0.015 1",        
            fingertip_solimp="0.95 0.99 0.001 0.5 2"  
        )
        
        self.env = PinchTaskEnv(xml_string, self.test_config)
        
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
        nu = self.env.model.nu
        action = np.zeros(nu)
        
        # Safely try to apply base pinch action on standard layouts
        if nu >= 5:
            a, b = 0.20, -0.20
            action[:5] = np.array([-0.035, -a, -b, a, b])
        self.base_action = action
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
            target = self.state.target_force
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
            return target, ctrl_type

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

            target, ctrl_type = self.sync_controller_params()
            obs = self.env._get_observations()
            
            f_l, f_r, adc_l, adc_r = 0.0, 0.0, 0.0, 0.0
            if "tactile_left_tip" in obs:
                adc_l = float(obs["tactile_left_tip"])
                f_l = self.env.sensor_processors["tactile_left_tip"].infer_force(adc_l)
            if "tactile_right_tip" in obs:
                adc_r = float(obs["tactile_right_tip"])
                f_r = self.env.sensor_processors["tactile_right_tip"].infer_force(adc_r)
                
            diff = abs(f_l - f_r)
            max_f = max(f_l, f_r)
            avg_f = (f_l + f_r) / 2.0
            blend = np.clip(diff / 0.5, 0.0, 1.0)
            smart_force = (blend * max_f) + ((1.0 - blend) * avg_f)

            if ctrl_type == "PID":
                u_l = self.ctrl_left.update(smart_force, 1.0/self.control_rate, target)
                u_r = self.ctrl_right.update(smart_force, 1.0/self.control_rate, target)
            else:
                horizon_targets = [target] * getattr(self.ctrl_left, 'N', 4)
                u_l = self.ctrl_left.update(smart_force, 1.0/self.control_rate, target_force=horizon_targets)
                u_r = self.ctrl_right.update(smart_force, 1.0/self.control_rate, target_force=horizon_targets)
                
            action = self.base_action.copy()
            if self.env.model.nu >= 5:
                for idx in self.joint_map["left"]["j"]: action[idx] += u_l * self.joint_map["left"]["dir"]
                for idx in self.joint_map["right"]["j"]: action[idx] += u_r * self.joint_map["right"]["dir"]
                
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
                
                trq_l = float(obs["torque_left_j1"][1]) if "torque_left_j1" in obs else 0.0
                trq_r = float(obs["torque_right_j1"][1]) if "torque_right_j1" in obs else 0.0
                self.state.plot_data["trq_left"].append(trq_l)
                self.state.plot_data["trq_right"].append(trq_r)
                
                self.state.plot_data["ctrl_error"].append(self.ctrl_left.last_error)
                self.state.plot_data["ctrl_total"].append(self.ctrl_left.last_output)
                self.state.plot_data["ctrl_p"].append(self.ctrl_left.last_p)
                self.state.plot_data["ctrl_i"].append(self.ctrl_left.last_i)
                self.state.plot_data["ctrl_d"].append(self.ctrl_left.last_d)

            time.sleep(0.005)
