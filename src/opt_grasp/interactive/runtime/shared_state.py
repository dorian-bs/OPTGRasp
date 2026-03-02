import json
import threading
import collections
from pathlib import Path
from opt_grasp.config.settings import CONTROLLER_CONFIG_DIR

MAX_HISTORY = None
CONTROLLER_CONFIG_SCHEMA_VERSION = 1
SETUP_RECIPE_SCHEMA_VERSION = 1
PROTECTED_CONTROLLER_CONFIGS = {"default_config.json"}

class SharedState:
    def __init__(self):
        self.lock = threading.Lock()
        # Simulation playback
        self.mode = "run"
        self.reset_flag = False
        self.preserve_camera_on_reset = False
        self.xml_file = ""
        self.scenario_id = "manual_hold"
        self.scenario_auto_target_force = True
        self.gravity_scale = 1.0

        # Controller IO
        self.save_name = "default_config"
        self.loaded_configs = ["default_config"]
        self.active_profile = "default_config.json"
        self.loaded_schema_version = CONTROLLER_CONFIG_SCHEMA_VERSION
        self.active_setup_recipe = ""
        self.setup_recipe_name = "default_setup_recipe"

        # Controller settings
        self.controller_type = "PID"
        self.control_mode = "Force"
        self.target_force = 0.0
        self.position_target = 0.0
        self.position_target_left = 0.0
        self.position_target_right = 0.0
        self.finger_target_mode = "shared"
        self.lift_target = -0.035
        self.lift_target_min = -0.15
        self.lift_target_max = 0.10
        self.xml_control_specs = []
        self.xml_control_values = {}
        self.lift_control_name = ""

        # PID
        self.pid_kp = 0.02
        self.pid_ki = 0.001
        self.pid_kd = 0.002
        self.pid_kp_min = 0.0
        self.pid_kp_max = 0.5
        self.pid_ki_min = 0.0
        self.pid_ki_max = 0.2
        self.pid_kd_min = 0.0
        self.pid_kd_max = 0.1

        # MPC
        self.mpc_q = 100.0
        self.mpc_r = 1.0
        self.mpc_lf = 0.3
        self.mpc_ld = 0.1
        self.mpc_horizon = 4

        # _set_lift_presetmits
        self.out_limit = 0.6
        self.max_vel = 2.0

        # Topology-aware effort distribution across finger joints
        self.topology_prox_weight = 0.4
        self.topology_dist_weight = 0.6
        self.topology_balance_gain = 0.12
        self.topology_cross_coupling = 0.05

        # Render Buffer for UI
        self.render_w = 400
        self.render_h = 400
        self.frame_buffer = None
        self.frame_ready = False

        # Camera settings for MuJoCo preview
        self.camera_mode = "auto"
        self.camera_id = 0
        self.camera_azimuth = -90.0
        self.camera_elevation = -15.0
        self.camera_distance = 0.5
        self.camera_lookat_x = 0.0
        self.camera_lookat_y = 0.0
        self.camera_lookat_z = 0.05

        # Plot view controls
        self.plot_time_window = 6.0
        self.plot_full_history = False
        self.plot_auto_pad_ratio = 0.10
        self.plot_layout_preset = "all"
        self.force_auto_ylim = True
        self.force_y_min = -1.0
        self.force_y_max = 6.0
        self.adc_auto_ylim = True
        self.adc_y_min = 0.0
        self.adc_y_max = 4500.0
        self.torque_auto_ylim = True
        self.torque_y_min = -1.0
        self.torque_y_max = 1.0
        self.diag_auto_ylim = True
        self.diag_y_min = -0.7
        self.diag_y_max = 0.7

        # Plot layout visibility
        self.show_force_plot = True
        self.show_adc_plot = True
        self.show_torque_plot = True
        self.show_diag_plot = True

        # Live Plot Buffers
        self.plot_data = {
            k: collections.deque(maxlen=MAX_HISTORY)
            for k in [
                "time", "target_force", "meas_force", "adc_left", "adc_right",
                "trq_left", "trq_right", "ctrl_error", "ctrl_total", "ctrl_p", "ctrl_i", "ctrl_d"
            ]
        }
        self.torque_channels = []
        self.torque_data = {}
        self.debug_info = {}
        self.ui_target_force_active = False

    @staticmethod
    def _last_profile_path():
        out_dir = CONTROLLER_CONFIG_DIR
        out_dir.mkdir(parents=True, exist_ok=True)
        return out_dir / ".last_profile.json"

    @staticmethod
    def _last_xml_path():
        out_dir = CONTROLLER_CONFIG_DIR
        out_dir.mkdir(parents=True, exist_ok=True)
        return out_dir / ".last_xml.json"

    @staticmethod
    def _setup_recipe_dir():
        path = CONTROLLER_CONFIG_DIR / "setup_recipes"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @classmethod
    def _last_setup_recipe_path(cls):
        return cls._setup_recipe_dir() / ".last_setup_recipe.json"

    @staticmethod
    def _normalize_controller_config_name(name):
        file_name = str(name or "").strip()
        if not file_name:
            file_name = "default_config"
        if not file_name.endswith('.json'):
            file_name += '.json'
        return file_name

    @classmethod
    def is_protected_controller_config_name(cls, name):
        return cls._normalize_controller_config_name(name) in PROTECTED_CONTROLLER_CONFIGS

    @staticmethod
    def _write_json(path: Path, payload: dict):
        try:
            with open(path, 'w') as f:
                json.dump(payload, f, indent=2)
            return True
        except OSError:
            return False

    @staticmethod
    def _read_json_field(path: Path, field: str):
        if not path.exists():
            return None
        try:
            with open(path, 'r') as f:
                data = json.load(f)
        except (OSError, json.JSONDecodeError, TypeError):
            return None
        value = data.get(field)
        if isinstance(value, str) and value:
            return value
        return None

    def _set_last_used_profile(self, profile_name):
        if not profile_name:
            return
        name = profile_name if profile_name.endswith('.json') else f"{profile_name}.json"
        self.active_profile = name
        self._write_json(self._last_profile_path(), {"last_profile": name})

    def set_last_used_xml(self, xml_rel_path):
        if not xml_rel_path:
            return
        self._write_json(self._last_xml_path(), {"last_xml": str(xml_rel_path)})

    @classmethod
    def get_last_used_profile(cls):
        return cls._read_json_field(cls._last_profile_path(), "last_profile")

    @classmethod
    def get_last_used_xml(cls):
        return cls._read_json_field(cls._last_xml_path(), "last_xml")

    def _set_last_used_setup_recipe(self, recipe_name):
        if not recipe_name:
            return
        name = recipe_name if recipe_name.endswith('.json') else f"{recipe_name}.json"
        self.active_setup_recipe = name
        self._write_json(self._last_setup_recipe_path(), {"last_setup_recipe": name})

    @classmethod
    def get_last_used_setup_recipe(cls):
        return cls._read_json_field(cls._last_setup_recipe_path(), "last_setup_recipe")

    @classmethod
    def get_saved_setup_recipes(cls):
        out_dir = cls._setup_recipe_dir()
        return sorted([f.name for f in out_dir.glob('*.json') if not f.name.startswith('.')])

    @classmethod
    def load_setup_recipe(cls, name):
        if not name:
            return None
        file_name = name if str(name).endswith('.json') else f"{name}.json"
        path = cls._setup_recipe_dir() / file_name
        if not path.exists():
            return None
        try:
            with open(path, 'r') as f:
                data = json.load(f)
        except (OSError, json.JSONDecodeError, TypeError):
            return None
        if not isinstance(data, dict):
            return None
        return data

    def save_setup_recipe(self, recipe_name, recipe_payload):
        if not recipe_name or not isinstance(recipe_payload, dict):
            return False
        file_name = recipe_name if str(recipe_name).endswith('.json') else f"{recipe_name}.json"
        payload = dict(recipe_payload)
        payload["schema_version"] = int(payload.get("schema_version", SETUP_RECIPE_SCHEMA_VERSION) or SETUP_RECIPE_SCHEMA_VERSION)
        payload["recipe_name"] = str(Path(file_name).stem)

        out_dir = self._setup_recipe_dir()
        path = out_dir / file_name
        try:
            with open(path, 'w') as f:
                json.dump(payload, f, indent=4)
        except OSError:
            return False
        self._set_last_used_setup_recipe(path.name)
        self.setup_recipe_name = str(Path(path.name).stem)
        print(f"Saved setup recipe to {path}")
        return True

    def save_controller(self):
        with self.lock:
            data = {
                "schema_version": CONTROLLER_CONFIG_SCHEMA_VERSION,
                "controller_type": self.controller_type,
                "control_mode": self.control_mode,
                "target_force": self.target_force,
                "position_target": self.position_target,
                "position_target_left": self.position_target_left,
                "position_target_right": self.position_target_right,
                "finger_target_mode": self.finger_target_mode,
                "lift_target": self.lift_target,
                "xml_control_values": self.xml_control_values,
                "pid_kp": self.pid_kp,
                "pid_ki": self.pid_ki,
                "pid_kd": self.pid_kd,
                "mpc_q": self.mpc_q,
                "mpc_r": self.mpc_r,
                "mpc_lf": self.mpc_lf,
                "mpc_ld": self.mpc_ld,
                "mpc_horizon": self.mpc_horizon,
                "out_limit": self.out_limit,
                "max_vel": self.max_vel,
                "topology_prox_weight": self.topology_prox_weight,
                "topology_dist_weight": self.topology_dist_weight,
                "topology_balance_gain": self.topology_balance_gain,
                "topology_cross_coupling": self.topology_cross_coupling,
                "plot_time_window": self.plot_time_window,
                "plot_full_history": self.plot_full_history,
                "force_auto_ylim": self.force_auto_ylim,
                "force_y_min": self.force_y_min,
                "force_y_max": self.force_y_max,
                "adc_auto_ylim": self.adc_auto_ylim,
                "adc_y_min": self.adc_y_min,
                "adc_y_max": self.adc_y_max,
                "torque_auto_ylim": self.torque_auto_ylim,
                "torque_y_min": self.torque_y_min,
                "torque_y_max": self.torque_y_max,
                "diag_auto_ylim": self.diag_auto_ylim,
                "diag_y_min": self.diag_y_min,
                "diag_y_max": self.diag_y_max,
                "show_force_plot": self.show_force_plot,
                "show_adc_plot": self.show_adc_plot,
                "show_torque_plot": self.show_torque_plot,
                "show_diag_plot": self.show_diag_plot,
                "scenario_id": self.scenario_id,
                "scenario_auto_target_force": self.scenario_auto_target_force,
                "gravity_scale": self.gravity_scale,
                "plot_auto_pad_ratio": self.plot_auto_pad_ratio,
                "plot_layout_preset": self.plot_layout_preset,
            }
            file_name = self._normalize_controller_config_name(self.save_name)

        if self.is_protected_controller_config_name(file_name):
            print(f"Refusing to overwrite protected controller config: {file_name}")
            return False

        out_dir = CONTROLLER_CONFIG_DIR
        out_dir.mkdir(parents=True, exist_ok=True)
        path = out_dir / file_name

        with open(path, 'w') as f:
            json.dump(data, f, indent=4)
        self._set_last_used_profile(path.name)
        print(f"Saved controller settings to {path}")
        return True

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
            self.loaded_schema_version = int(data.get("schema_version", 0) or 0)
            self.controller_type = data.get("controller_type", "PID")
            self.control_mode = data.get("control_mode", "Force")
            self.target_force = data.get("target_force", 0.0)
            self.position_target = data.get("position_target", 0.0)
            self.position_target_left = data.get("position_target_left", self.position_target)
            self.position_target_right = data.get("position_target_right", self.position_target)
            self.finger_target_mode = str(data.get("finger_target_mode", "shared") or "shared").lower()
            if self.finger_target_mode not in {"shared", "individual"}:
                self.finger_target_mode = "shared"
            self.lift_target = data.get("lift_target", -0.035)
            loaded_xml_controls = data.get("xml_control_values", {})
            if isinstance(loaded_xml_controls, dict):
                parsed_values = {}
                for key, raw_value in loaded_xml_controls.items():
                    if not isinstance(key, str):
                        continue
                    try:
                        parsed_values[str(key)] = float(raw_value)
                    except (TypeError, ValueError):
                        continue
                self.xml_control_values = parsed_values
            else:
                self.xml_control_values = {}
            self.pid_kp = data.get("pid_kp", 0.02)
            self.pid_ki = data.get("pid_ki", 0.001)
            self.pid_kd = data.get("pid_kd", 0.002)
            self.mpc_q = data.get("mpc_q", 100.0)
            self.mpc_r = data.get("mpc_r", 1.0)
            self.mpc_lf = data.get("mpc_lf", 0.3)
            self.mpc_ld = data.get("mpc_ld", 0.1)
            self.mpc_horizon = data.get("mpc_horizon", 4)
            self.out_limit = data.get("out_limit", 0.6)
            self.max_vel = data.get("max_vel", 2.0)
            self.topology_prox_weight = data.get("topology_prox_weight", 0.4)
            self.topology_dist_weight = data.get("topology_dist_weight", 0.6)
            self.topology_balance_gain = data.get("topology_balance_gain", 0.12)
            self.topology_cross_coupling = data.get("topology_cross_coupling", 0.05)
            self.plot_time_window = data.get("plot_time_window", 6.0)
            self.plot_full_history = data.get("plot_full_history", False)
            self.force_auto_ylim = data.get("force_auto_ylim", True)
            self.force_y_min = data.get("force_y_min", -1.0)
            self.force_y_max = data.get("force_y_max", 6.0)
            self.adc_auto_ylim = data.get("adc_auto_ylim", True)
            self.adc_y_min = data.get("adc_y_min", 0.0)
            self.adc_y_max = data.get("adc_y_max", 4500.0)
            self.torque_auto_ylim = data.get("torque_auto_ylim", True)
            self.torque_y_min = data.get("torque_y_min", -1.0)
            self.torque_y_max = data.get("torque_y_max", 1.0)
            self.diag_auto_ylim = data.get("diag_auto_ylim", True)
            self.diag_y_min = data.get("diag_y_min", -0.7)
            self.diag_y_max = data.get("diag_y_max", 0.7)
            self.show_force_plot = data.get("show_force_plot", True)
            self.show_adc_plot = data.get("show_adc_plot", True)
            self.show_torque_plot = data.get("show_torque_plot", True)
            self.show_diag_plot = data.get("show_diag_plot", True)
            self.scenario_id = data.get("scenario_id", "manual_hold")
            self.scenario_auto_target_force = bool(data.get("scenario_auto_target_force", True))
            self.gravity_scale = data.get("gravity_scale", 1.0)
            self.plot_auto_pad_ratio = data.get("plot_auto_pad_ratio", 0.10)
            self.plot_layout_preset = data.get("plot_layout_preset", "all")
            try:
                self.gravity_scale = float(self.gravity_scale)
            except (TypeError, ValueError):
                self.gravity_scale = 1.0
            self.gravity_scale = max(0.10, min(2.00, self.gravity_scale))

            try:
                self.plot_auto_pad_ratio = float(self.plot_auto_pad_ratio)
            except (TypeError, ValueError):
                self.plot_auto_pad_ratio = 0.10
            self.plot_auto_pad_ratio = max(0.0, min(0.6, self.plot_auto_pad_ratio))

            if str(self.plot_layout_preset) not in {"all", "control", "sensors", "force", "position", "validation"}:
                self.plot_layout_preset = "all"
            self.save_name = Path(name).stem
        self._set_last_used_profile(name)

        print(f"Loaded controller settings from {path}")

    @staticmethod
    def get_saved_configs():
        out_dir = CONTROLLER_CONFIG_DIR
        out_dir.mkdir(parents=True, exist_ok=True)
        return sorted([f.name for f in out_dir.glob('*.json') if not f.name.startswith('.')])
