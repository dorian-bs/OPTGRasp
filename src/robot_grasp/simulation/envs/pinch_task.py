"""Pinch-task MuJoCo environment wrapper with configurable sensor processors."""

import mujoco

from robot_grasp.core.paths import DATA_DIR
from robot_grasp.sensing.factory import build_sensor_processor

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
        
        self.active_sensors = list(sensor_config.keys())

        self.sensor_processors = {}
        self.sensor_configs = {}
        self.sensor_context = {}
        self._default_sensor_context = {}
        self.sensor_saturation_limits_enabled = bool(sensor_saturation_limits_enabled)

        for s_name, config_val in sensor_config.items():
            processor, normalized_cfg, default_ctx = build_sensor_processor(
                sensor_name=s_name,
                config_value=config_val,
                data_dir=DATA_DIR,
                saturate_limits=self.sensor_saturation_limits_enabled,
            )
            self.sensor_processors[s_name] = processor
            self.sensor_configs[s_name] = normalized_cfg
            self._default_sensor_context[s_name] = dict(default_ctx)

    def set_sensor_context(self, sensor_name=None, **context):
        """Update runtime context for one sensor or all modeled sensors."""

        if sensor_name is None:
            for name in self.active_sensors:
                base = dict(self.sensor_context.get(name, {}))
                base.update(context)
                self.sensor_context[name] = base
            return

        key = str(sensor_name)
        if key not in self.active_sensors:
            return
        base = dict(self.sensor_context.get(key, {}))
        base.update(context)
        self.sensor_context[key] = base

    def clear_sensor_context(self, sensor_name=None):
        """Clear runtime context for one sensor or for all sensors."""

        if sensor_name is None:
            self.sensor_context = {}
            return

        key = str(sensor_name)
        if key in self.sensor_context:
            self.sensor_context.pop(key, None)

    def reset(self):
        """Reset MuJoCo state and return initial observations."""

        mujoco.mj_resetData(self.model, self.data)
        mujoco.mj_forward(self.model, self.data)
        for processor in self.sensor_processors.values():
            if hasattr(processor, "reset"):
                processor.reset()
        self.sensor_context = {}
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
        dt = float(getattr(self.model.opt, "timestep", 0.002))
        sim_time = float(self.data.time)

        for name in self.active_sensors:
            sensor_id = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_SENSOR, name)
            if sensor_id < 0:
                continue
            adr = self.model.sensor_adr[sensor_id]
            dim = self.model.sensor_dim[sensor_id]

            raw_val = self.data.sensordata[adr:adr+dim].copy()

            if dim == 1:
                ctx = dict(self._default_sensor_context.get(name, {}))
                ctx.update(self.sensor_context.get(name, {}))
                ctx.setdefault("sim_time", sim_time)
                obs[name] = self.sensor_processors[name].read(raw_val[0], dt=dt, context=ctx)
            else:
                obs[name] = raw_val

        return obs

    def _compute_fitness(self, obs):
        """Return placeholder task fitness value for compatibility."""

        fitness = 0
        return fitness