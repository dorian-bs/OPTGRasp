import json
import threading
import collections
from pathlib import Path
from opt_grasp.config.settings import CONTROLLER_CONFIG_DIR

MAX_HISTORY = 500

class SharedState:
    def __init__(self):
        self.lock = threading.Lock()
        # Simulation playback
        self.mode = "run"
        self.reset_flag = False
        self.xml_file = ""
        
        # Controller IO
        self.save_name = "default_config"
        self.loaded_configs = ["default_config"]
        
        # Controller settings
        self.controller_type = "PID"
        self.target_force = 1.5
        
        # PID
        self.pid_kp = 0.0005
        self.pid_ki = 0.00001
        self.pid_kd = 0.00001
        
        # MPC
        self.mpc_q = 100.0
        self.mpc_r = 1.0
        self.mpc_lf = 0.3
        self.mpc_ld = 0.2
        self.mpc_horizon = 4
        
        # Limits
        self.out_limit = 0.6
        self.max_vel = 2.0
        
        # Render Buffer for UI
        self.render_w = 400
        self.render_h = 400
        self.frame_buffer = None
        self.frame_ready = False

        # Camera settings for MuJoCo preview
        self.camera_mode = "auto"
        self.camera_id = 0
        self.camera_azimuth = 90.0
        self.camera_elevation = -15.0
        self.camera_distance = 0.5
        self.camera_lookat_x = 0.0
        self.camera_lookat_y = 0.0
        self.camera_lookat_z = 0.05
        
        # Live Plot Buffers
        self.plot_data = {
            k: collections.deque([0.0]*MAX_HISTORY, maxlen=MAX_HISTORY)
            for k in [
                "time", "target_force", "meas_force", "adc_left", "adc_right",
                "trq_left", "trq_right", "ctrl_error", "ctrl_total", "ctrl_p", "ctrl_i", "ctrl_d"
            ]
        }

    def save_controller(self):
        with self.lock:
            data = {
                "controller_type": self.controller_type,
                "target_force": self.target_force,
                "pid_kp": self.pid_kp,
                "pid_ki": self.pid_ki,
                "pid_kd": self.pid_kd,
                "mpc_q": self.mpc_q,
                "mpc_r": self.mpc_r,
                "mpc_lf": self.mpc_lf,
                "mpc_ld": self.mpc_ld,
                "mpc_horizon": self.mpc_horizon,
                "out_limit": self.out_limit,
                "max_vel": self.max_vel
            }
            file_name = self.save_name
            if not file_name.endswith('.json'):
                file_name += '.json'
                
        out_dir = CONTROLLER_CONFIG_DIR
        out_dir.mkdir(parents=True, exist_ok=True)
        path = out_dir / file_name
        
        with open(path, 'w') as f:
            json.dump(data, f, indent=4)
        print(f"Saved controller settings to {path}")

    def load_controller(self, name):
        if not name.endswith('.json'):
            name += '.json'
            
        path = CONTROLLER_CONFIG_DIR / name
        if not path.exists():
            print(f"Error: Could not find config {path}")
            return
            
        with open(path, 'r') as f:
            data = json.load(f)
            
        with self.lock:
            self.controller_type = data.get("controller_type", "PID")
            self.target_force = data.get("target_force", 1.5)
            self.pid_kp = data.get("pid_kp", 0.0005)
            self.pid_ki = data.get("pid_ki", 0.00001)
            self.pid_kd = data.get("pid_kd", 0.00001)
            self.mpc_q = data.get("mpc_q", 100.0)
            self.mpc_r = data.get("mpc_r", 1.0)
            self.mpc_lf = data.get("mpc_lf", 0.3)
            self.mpc_ld = data.get("mpc_ld", 0.2)
            self.mpc_horizon = data.get("mpc_horizon", 4)
            self.out_limit = data.get("out_limit", 0.6)
            self.max_vel = data.get("max_vel", 2.0)
            
        print(f"Loaded controller settings from {path}")

    @staticmethod
    def get_saved_configs():
        out_dir = CONTROLLER_CONFIG_DIR
        out_dir.mkdir(parents=True, exist_ok=True)
        return [f.name for f in out_dir.glob('*.json')]
