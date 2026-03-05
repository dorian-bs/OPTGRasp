"""Pinch-task MuJoCo environment wrapper with configurable sensor processors."""

import mujoco
import numpy as np
from pathlib import Path
from robot_grasp.core.paths import DATA_DIR
from robot_grasp.sensing.models import IdealSensor, ModeledDataSensor
from robot_grasp.sensing.utils import resolve_sensor_model_mat_path

class PinchTaskEnv:
    """Environment wrapper used by runtime and validation workflows."""

    def __init__(self, xml_string, sensor_config, xml_path=None, sensor_saturation_limits_enabled=True):
        """
        sensor_config is a dictionary
        Example: {"tactile_left_tip": "N1", "tactile_right_tip": "G1", "torque_left_j1": "ideal"}
        """
        if xml_path:
            self.model = mujoco.MjModel.from_xml_path(str(xml_path))
        else:
            self.model = mujoco.MjModel.from_xml_string(xml_string)
        self.data = mujoco.MjData(self.model)
        
        # We extract just the keys (the names) to use in our MuJoCo loops later
        self.active_sensors = list(sensor_config.keys()) 
        
        self.sensor_processors = {}
        self.sensor_saturation_limits_enabled = bool(sensor_saturation_limits_enabled)
        
        for s_name, config_val in sensor_config.items():
            
            # Unpack dict if channels are specified, else assume it's just a string like before
            if isinstance(config_val, dict):
                s_type = config_val.get("model", "ideal")
                channel = config_val.get("channel", 0)
            else:
                s_type = config_val
                channel = 0
            
            # If the optimizer chose 'ideal' (or if it's a torque sensor)
            if s_type.lower() == "ideal":
                self.sensor_processors[s_name] = IdealSensor()
                
            else:
                # Resolve model ID against recursive sensor database.
                mat_path = resolve_sensor_model_mat_path(s_type, DATA_DIR)
                
                # A quick safety check to ensure the file actually exists
                if mat_path is None or not Path(mat_path).exists():
                    raise FileNotFoundError(f"Missing data file: {mat_path}. Please add it to data/sensor_models/sensor_data/.")
                
                self.sensor_processors[s_name] = ModeledDataSensor(
                    str(mat_path),
                    channel_idx=channel,
                    saturate_limits=self.sensor_saturation_limits_enabled,
                )

    def reset(self):
        """Reset MuJoCo state and return initial observations."""

        mujoco.mj_resetData(self.model, self.data)
        mujoco.mj_forward(self.model, self.data)
        return self._get_observations()

    def step(self, action=None):
        """
        Applies control, steps physics, and calculates the Information Gain (Fitness).
        action: array-like of actuator commands (length should match model control dimension).
        """
        if action is not None:
            self.data.ctrl[:] = action
        mujoco.mj_step(self.model, self.data)
        
        obs = self._get_observations()
        fitness = self._compute_fitness(obs)
        
        return obs, fitness

    def _get_observations(self):
        """Extracts data from MuJoCo and applies the Sim2Real MATLAB filters."""
        obs = {}
        for name in self.active_sensors:
            sensor_id = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_SENSOR, name)
            if sensor_id < 0:
                continue
            adr = self.model.sensor_adr[sensor_id]
            dim = self.model.sensor_dim[sensor_id]
            
            raw_val = self.data.sensordata[adr:adr+dim].copy()
            
            # Apply our MATLAB-based noise/saturation filter
            if dim == 1:
                obs[name] = self.sensor_processors[name].read(raw_val[0])
            else:
                obs[name] = raw_val # Keep Torque 3D arrays as ideal for now
                
        return obs

    def _compute_fitness(self, obs):
        """Return placeholder task fitness value for compatibility."""

        fitness = 0
        return fitness